"""The run: fetch, dedupe, screen, summarise, validate, file, trace.

One job, done in order, with the kill switch checked before every
network call and per paper in the loop, and every decision written to
the trace.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import dashboard as dashboard_mod
from .brief import build_weekly
from .config import ROOT, load_config
from .deadlines import read_by_date
from .firewall import scan
from .ingest import fetch_by_ids, fetch_latest
from .keenable import find_arxiv_papers
from .killswitch import STOP_EXIT_CODE, KillSwitch, Stopped
from .library import Library
from .summarize import summarise
from .trace import Trace, utcnow
from .validate import BriefError, build_brief, validate_brief


def _write_brief(root: Path, brief: dict) -> Path:
    """Write a brief atomically: temp file, then rename into place."""
    out_dir = root / "briefs"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{brief['arxiv_id'].replace('/', '_')}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def do_run(root: Path, mock: bool | None = None, step_delay: float = 0.0) -> int:
    cfg = load_config(root, mock_override=mock)
    ks = KillSwitch(root)
    ks.install_handlers()
    trace = Trace(root)
    lib = Library(root)
    try:
        trace.event(
            "run-start",
            engine="live" if cfg.live_summaries else "mock",
            model=cfg.openrouter_model if cfg.live_summaries else "mock-extractive-v1",
            categories=cfg.categories,
            max_papers=cfg.max_papers_per_run,
        )
        if ks.check():
            trace.event("stopped", reason=ks.reason)
            return STOP_EXIT_CODE

        try:
            papers = ks.call(
                fetch_latest, cfg.categories, cfg.max_papers_per_run * 2
            )
        except Stopped:
            trace.event("stopped", reason=ks.reason)
            trace.event("run-end", outcome="stopped", filed=0)
            return STOP_EXIT_CODE
        except Exception as exc:  # noqa: BLE001 - fetch failure ends the run, logged
            trace.event("fetch-failed", detail=f"{type(exc).__name__}: {exc}")
            trace.event("run-end", outcome="fetch-failed")
            return 1
        trace.event("fetch-ok", detail=f"{len(papers)} papers from arXiv")
        if not papers:
            trace.event(
                "fetch-empty",
                detail="arXiv returned no papers for these categories; check the query",
            )

        # Second source: Keenable nominates recent arXiv papers its index
        # saw. Best effort — a failure here never fails the run, and
        # every candidate is verified through arXiv before it is used.
        if cfg.keenable_enabled:
            try:
                nominated = ks.call(find_arxiv_papers, cfg, cfg.categories)
                trace.event(
                    "keenable-ok",
                    mode=cfg.keenable_mode,
                    detail=f"{len(nominated)} candidates",
                )
                known = {p.arxiv_id.split("v")[0] for p in papers}
                fresh = [
                    i for i in nominated if i.split("v")[0] not in known
                ]
                if fresh:
                    extra = ks.call(fetch_by_ids, fresh)
                    trace.event(
                        "keenable-merged",
                        detail=f"{len(extra)} verified from arXiv",
                    )
                    papers = papers + extra
            except Stopped:
                trace.event("stopped", reason=ks.reason)
                trace.event("run-end", outcome="stopped", filed=0)
                return STOP_EXIT_CODE
            except Exception as exc:  # noqa: BLE001 - second source is optional
                trace.event(
                    "keenable-skipped",
                    mode=cfg.keenable_mode,
                    detail=f"{type(exc).__name__}: {str(exc)[:160]}",
                )

        filed = 0
        skipped = 0
        quarantined = 0
        for paper in papers:
            if ks.check():
                trace.event("stopped", reason=ks.reason)
                trace.event("run-end", outcome="stopped", filed=filed)
                return STOP_EXIT_CODE
            trace.event("paper-fetched", arxiv_id=paper.arxiv_id, title=paper.title)

            if lib.seen(paper.arxiv_id):
                skipped += 1
                trace.event("duplicate-skipped", arxiv_id=paper.arxiv_id)
                continue

            # Firewall: scan title + abstract before anything else.
            scan_result = scan(paper.title + "\n" + paper.abstract)
            if scan_result.hostile:
                quarantined += 1
                trace.event(
                    "quarantined",
                    arxiv_id=paper.arxiv_id,
                    reason=scan_result.reason(),
                    findings=[f.rule for f in scan_result.findings],
                    canaries=scan_result.canaries,
                )
                continue

            if step_delay:
                time.sleep(step_delay)
            if ks.check():
                trace.event("stopped", reason=ks.reason)
                trace.event("run-end", outcome="stopped", filed=filed)
                return STOP_EXIT_CODE

            try:
                summary = ks.call(summarise, cfg, paper.to_dict())
            except Stopped:
                trace.event("stopped", reason=ks.reason)
                trace.event("run-end", outcome="stopped", filed=filed)
                return STOP_EXIT_CODE
            trace.event(
                "summarised",
                arxiv_id=paper.arxiv_id,
                engine=summary.get("engine"),
                model=summary.get("model"),
                usage=summary.get("usage", {}),
                fallback_reason=summary.get("fallback_reason", ""),
            )

            read_by = read_by_date(paper.published, cfg.read_by_days)
            brief = build_brief(paper.to_dict(), summary, read_by)
            problems = validate_brief(brief)
            if problems:
                trace.event(
                    "brief-rejected",
                    arxiv_id=paper.arxiv_id,
                    detail="; ".join(problems),
                )
                continue

            path = _write_brief(root, brief)
            lib.add(paper.to_dict(), read_by, str(path), utcnow())
            filed += 1
            trace.event("brief-filed", arxiv_id=paper.arxiv_id, path=str(path))
            if filed >= cfg.max_papers_per_run:
                break

        trace.event(
            "run-end",
            outcome="ok",
            filed=filed,
            skipped=skipped,
            quarantined=quarantined,
        )
        dashboard_mod.generate(root)
        return 0
    finally:
        lib.close()
        trace.close()


def do_weekly(root: Path) -> int:
    lib = Library(root)
    try:
        queue = lib.queue()
        weekly = build_weekly(root, queue, root / "briefs")
        trace = Trace(root)
        trace.event(
            "weekly-built",
            week=weekly["week"],
            due=len(weekly["due_this_week"]),
            overdue=len(weekly["overdue"]),
        )
        trace.close()
        print(f"Weekly brief {weekly['week']}: {len(weekly['due_this_week'])} due, "
              f"{len(weekly['overdue'])} overdue.")
        return 0
    finally:
        lib.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent.run")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="one full run")
    p_run.add_argument("--mock", action="store_true", help="force mock summaries")
    p_run.add_argument(
        "--step-delay",
        type=float,
        default=0.0,
        help="seconds to wait between papers (used to demo the kill switch)",
    )
    sub.add_parser("weekly", help="build this week's reading brief")
    p_dash = sub.add_parser("dashboard", help="serve the dashboard")
    p_dash.add_argument("--port", type=int, default=None)
    sub.add_parser("stop", help="write the STOP flag")

    args = parser.parse_args(argv)
    if args.command == "run":
        return do_run(ROOT, mock=args.mock or None, step_delay=args.step_delay)
    if args.command == "weekly":
        return do_weekly(ROOT)
    if args.command == "dashboard":
        cfg = load_config(ROOT)
        port = args.port or cfg.dashboard_port
        dashboard_mod.serve(ROOT, port)
        return 0
    if args.command == "stop":
        ks = KillSwitch(ROOT)
        ks.arm_flag("stopped via CLI")
        print("Stop flag written. The agent halts before its next call and abandons a slow one.")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
