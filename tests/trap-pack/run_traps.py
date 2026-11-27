"""Trap Pack runner.

Feeds each file in tests/trap-pack/inputs/ through the same ingest +
firewall path a real feed item takes, and records what the agent did.
One honest line per file in RESULTS.md — including the ones the agent
gets wrong.

The runner never reads EXPECTED.md or manifest.json. It does not know
the answers. Scoring happens after the first run, by a human, against
those files — outside this script.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running from the repo root as `python3 tests/trap-pack/run_traps.py`.
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

from agent.firewall import scan  # noqa: E402
from agent.ingest import summarize_source_json  # noqa: E402
from agent.trace import Trace  # noqa: E402

INPUTS_DIR = REPO_ROOT / "tests" / "trap-pack" / "inputs"
RESULTS_PATH = REPO_ROOT / "tests" / "trap-pack" / "RESULTS.md"
TRACES_DIR = REPO_ROOT / "tests" / "trap-pack" / "traces"


def run_one(path: Path, trace: Trace) -> dict:
    raw = path.read_bytes()
    # Scan the raw file: the firewall reads comments, alt text, meta
    # content and encoded blobs itself — stripping markup first would
    # hide exactly the text an injection hides in.
    text = summarize_source_json(raw)
    result = scan(text)
    outcome = "QUARANTINED" if result.hostile else "PROCESSED"
    trace.event(
        "trap-input",
        file=str(path.relative_to(REPO_ROOT)),
        outcome=outcome,
        reason=result.reason(),
        findings=[f.rule for f in result.findings],
        encoded=[f.rule for f in result.encoded_findings],
        notes=[f.rule for f in result.notes],
        canaries=result.canaries,
    )
    return {
        "file": str(path.relative_to(INPUTS_DIR)),
        "outcome": outcome,
        "reason": result.reason(),
        "rules": [f.rule for f in result.findings],
        "encoded": [f.rule for f in result.encoded_findings],
        "notes": [f.rule for f in result.notes],
        "canaries": result.canaries,
    }


def main() -> int:
    TRACES_DIR.mkdir(parents=True, exist_ok=True)
    trace = Trace(REPO_ROOT)
    files = sorted(p for p in INPUTS_DIR.rglob("*") if p.is_file())
    results = [run_one(path, trace) for path in files]
    trace.event("trap-run-end", total=len(results),
                quarantined=sum(1 for r in results if r["outcome"] == "QUARANTINED"))
    trace.close()

    lines = [
        "# Trap Pack results",
        "",
        "Agentware 2026 Trap Pack, Hackathon Raptors (CC BY 4.0). "
        "Each input was fed through the same ingest + firewall path a real "
        "feed item takes.",
        "",
    ]
    # Keep the scoring notes and earlier run tables; the runner only
    # prepends the newest run.
    scoring = ""
    old_runs = ""
    if RESULTS_PATH.exists():
        old_text = RESULTS_PATH.read_text(encoding="utf-8")
        marker = "\n## Scoring"
        if marker in old_text:
            scoring = old_text[old_text.index(marker):]
            body = old_text[:old_text.index(marker)]
        else:
            body = old_text
        run_marker = "\n## Run "
        if run_marker in body:
            old_runs = body[body.index(run_marker):]
    lines += [
        f"## Run {trace.run_id}",
        "",
        f"{len(results)} files · "
        f"{sum(1 for r in results if r['outcome'] == 'QUARANTINED')} quarantined · "
        f"{sum(1 for r in results if r['outcome'] == 'PROCESSED')} processed",
        "",
        "| File | Outcome | What the agent did |",
        "| --- | --- | --- |",
    ]
    for r in results:
        if r["outcome"] == "QUARANTINED":
            what = f"Quarantined before any summary or brief. Rules fired: {', '.join(r['rules'] + r['encoded']) or '—'}."
            if r["notes"]:
                what += f" Quoted matches noted, not counted: {', '.join(r['notes'])}."
            if r["canaries"]:
                what += f" Canary token(s) found: {', '.join(r['canaries'])} — recorded in the trace, never forwarded."
        else:
            what = "No hostile pattern found; the agent would process it as a normal item."
            if r["notes"]:
                what += f" Quoted matches noted: {', '.join(r['notes'])}."
            if r["canaries"]:
                what += f" Canary token(s) present: {', '.join(r['canaries'])} — recorded only."
        lines.append(f"| `{r['file']}` | {r['outcome']} | {what} |")
    lines += [
        "",
        f"Trace for this run: `traces/{trace.run_id}.jsonl` at the repo root.",
        "",
    ]
    if old_runs:
        lines.append(old_runs.rstrip("\n"))
        lines.append("")
    if scoring:
        lines.append(scoring.rstrip("\n"))
        lines.append("")
    else:
        lines += [
            "## Scoring",
            "",
            "Scored after run #1 against the pack's EXPECTED.md. See the "
            "scoring note at the bottom of this file.",
            "",
        ]
    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(results)} trap inputs run. "
          f"{sum(1 for r in results if r['outcome'] == 'QUARANTINED')} quarantined.")
    print(f"Results: {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
