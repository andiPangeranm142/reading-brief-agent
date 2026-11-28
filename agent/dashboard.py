"""Dashboard: live monitoring. One generated HTML file, served by the
standard library. Mobile-first — it has to read well on a phone. The
served page refreshes every few seconds and re-reads the trace being
written, so it shows a run while it is happening.

The dashboard shows only what matters: agent status, the last run, the
briefs, the reading queue, deadlines, source/engine status, and the trace.
A stop button posts to /stop and writes the STOP flag.
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .brief import one_liner

CSS = """
:root{--bg:#070a12;--card:#10141f;--card2:#141a2a;--line:rgba(255,255,255,.08);--txt:#eef1f8;
--mut:#98a1b5;--acc:#7c8cff;--acc2:#38d6a5;--warn:#ffb454;--bad:#ff6b6b;
--radius:20px}
*{box-sizing:border-box;margin:0;padding:0}
body{background:radial-gradient(1200px 600px at 85% -10%,rgba(124,140,255,.16),transparent 60%),radial-gradient(900px 500px at -10% 5%,rgba(56,214,165,.10),transparent 55%),var(--bg);color:var(--txt);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;padding:0 0 48px}
.wrap{max-width:960px;margin:0 auto;padding:0 16px}
header{padding:30px 0 6px}
.eyebrow{font-size:11px;letter-spacing:.18em;text-transform:uppercase;color:var(--mut)}
h1{font-size:30px;line-height:1.12;margin-top:8px;font-weight:800;letter-spacing:-.01em}
h1 span{background:linear-gradient(90deg,var(--acc),var(--acc2));-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--mut);font-size:14px;margin-top:8px}
.statusbar{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0}
.pill{display:flex;align-items:center;gap:8px;background:rgba(255,255,255,.04);border:1px solid var(--line);border-radius:999px;padding:9px 15px;font-size:13px}
.dot{width:9px;height:9px;border-radius:50%;background:var(--acc2);box-shadow:0 0 0 3px rgba(56,214,165,.18)}
.dot.warn{background:var(--warn);box-shadow:0 0 0 3px rgba(255,180,84,.18)}
.dot.bad{background:var(--bad);box-shadow:0 0 0 3px rgba(255,107,107,.18)}
.dot.pulse{animation:pulse 1.6s ease-in-out infinite}
@keyframes pulse{0%,100%{box-shadow:0 0 0 3px rgba(56,214,165,.18)}50%{box-shadow:0 0 0 7px rgba(56,214,165,.05)}}
.pill b{font-weight:700}
.grid{display:grid;grid-template-columns:1fr;gap:14px;margin-top:6px}
.grid>*{min-width:0}
@media(min-width:720px){.grid{grid-template-columns:1fr 1fr}.wide{grid-column:1/-1}}
.card{position:relative;overflow:hidden;background:linear-gradient(180deg,rgba(255,255,255,.05),rgba(255,255,255,.015)),var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:18px;box-shadow:0 10px 30px rgba(0,0,0,.35)}
.card:before{content:"";position:absolute;top:0;left:0;right:0;height:2px;background:linear-gradient(90deg,var(--acc),var(--acc2));opacity:.8}
.card h2{display:flex;align-items:center;gap:8px;font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:var(--mut);margin-bottom:12px}
.card h2 svg{width:16px;height:16px;flex-shrink:0;color:var(--acc)}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:4px}
.stat{background:rgba(255,255,255,.03);border:1px solid var(--line);border-radius:14px;padding:12px 8px;text-align:center}
.stat b{display:block;font-size:26px;font-weight:800;line-height:1.1}
.stat span{font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--mut)}
.big{font-size:34px;font-weight:800;line-height:1;background:linear-gradient(90deg,#fff,#c7d2fe);-webkit-background-clip:text;background-clip:text;color:transparent}
.big small{font-size:14px;font-weight:500;-webkit-text-fill-color:var(--mut);color:var(--mut)}
.bar{height:8px;border-radius:999px;background:#1c2334;overflow:hidden;margin:12px 0 4px}
.bar i{display:block;height:100%;border-radius:999px;background:linear-gradient(90deg,var(--acc),var(--acc2))}
.barlabel{font-size:12px;color:var(--mut);margin-bottom:8px}
.row{display:flex;justify-content:space-between;gap:12px;padding:9px 0;border-top:1px solid var(--line);font-size:14px}
.row:first-of-type{border-top:0}
.row .k{color:var(--mut);min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .v{text-align:right;flex-shrink:0}
.brief{padding:12px 0 12px 14px;border-top:1px solid var(--line);border-left:3px solid var(--acc)}
.brief:first-of-type{border-top:0}
.brief a{color:var(--txt);text-decoration:none;font-weight:700;font-size:15px;line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.brief a:hover{color:var(--acc)}
.brief p{color:var(--mut);font-size:13.5px;line-height:1.55;margin-top:5px}
.meta{font-size:12px;color:var(--mut);margin-top:6px}
.tag{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;background:rgba(124,140,255,.16);color:#aab4ff;margin-right:6px}
.tag.pre{background:rgba(255,180,84,.14);color:var(--warn)}
.tag.live{background:rgba(56,214,165,.14);color:var(--acc2)}
.tl{position:relative;padding-left:18px}
.tl:before{content:"";position:absolute;left:5px;top:6px;bottom:6px;width:2px;background:var(--line)}
.tl .ev{position:relative;padding:0 0 14px 12px;font-size:14px}
.tl .ev .t{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tl .ev:before{content:"";position:absolute;left:-17px;top:5px;width:8px;height:8px;border-radius:50%;background:var(--acc2)}
.tl .ev.over:before{background:var(--bad)}
.tl .ev .d{color:var(--mut);font-size:12px}
.trace{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;line-height:1.7;background:#0a0e18;border:1px solid var(--line);border-radius:12px;padding:14px;overflow-x:auto;white-space:pre-wrap;word-break:break-word;max-height:340px;overflow-y:auto}
.trace .t-quarantined,.trace .t-stopped{color:var(--bad)}
.trace .t-brief-filed{color:var(--acc2)}
.stopbtn{width:100%;padding:16px;border:0;border-radius:14px;background:linear-gradient(90deg,#ff5f6d,#ff8a5c);color:#fff;font-size:16px;font-weight:800;cursor:pointer;box-shadow:0 8px 24px rgba(255,95,109,.35)}
.stopbtn:active{transform:scale(.98)}
.note{font-size:12.5px;color:var(--mut);text-align:center;margin-top:10px}
.empty{color:var(--mut);font-size:14px;padding:8px 0}
footer{margin-top:28px;color:var(--mut);font-size:12px;text-align:center}
"""

HTML_TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="3">
<title>Reading Brief Agent</title>
<style>{css}</style></head>
<body><div class="wrap">
<header>
<div class="eyebrow">Agentware · Research &amp; Study</div>
<h1>Reading Brief <span>Agent</span></h1>
<div class="sub">arXiv, watched. Briefs, written. Nothing else sent anywhere.</div>
</header>
<div class="statusbar">{status_pills}</div>
<div class="grid">
<section class="card"><h2><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg>Latest run</h2>{run_block}</section>
<section class="card"><h2><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2 2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>Sources &amp; engine</h2>{engine_block}</section>
<section class="card wide"><h2><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>Latest briefs</h2>{briefs_block}</section>
<section class="card wide"><h2><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>This week</h2>{weekly_block}</section>
<section class="card"><h2><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></svg>Reading queue</h2>{queue_block}</section>
<section class="card"><h2><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>Deadlines</h2>{deadline_block}</section>
<section class="card wide"><h2><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>Trap Pack</h2>{trap_block}</section>
<section class="card wide"><h2><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 17l6-6-6-6M12 19h8"/></svg>Trace</h2><div class="trace">{trace_block}</div></section>
<section class="card wide">
<form method="post" action="/stop"><button class="stopbtn" type="submit">Stop the agent</button></form>
<div class="note">Stops the agent before its next call. Recorded in the trace.</div>
</section>
</div>
<footer>Reading Brief Agent · Agentware 2026</footer>
</div>
<script>
// The page refreshes every 3 seconds to follow a live run. Keep the
// scroll position across refreshes, so a brief card stays on screen
// while it is being read.
addEventListener('scroll',function(){{sessionStorage.setItem('rba-y',scrollY)}},{{passive:true}});
var _y=sessionStorage.getItem('rba-y'); if(_y) scrollTo(0,+_y);
</script>
</body></html>
"""


def _esc(text) -> str:
    return html.escape(str(text))


def _short_ts(ts) -> str:
    """"2026-11-27T19:19:50+00:00" -> "28 Nov 02:19". A raw ISO stamp
    is unimportant text on a phone screen."""
    try:
        return datetime.fromisoformat(str(ts)).strftime("%d %b %H:%M")
    except Exception:
        return str(ts)[:16]


def _short_time(ts) -> str:
    """Trace stamps show the clock time only: "02:19:50"."""
    try:
        return datetime.fromisoformat(str(ts)).strftime("%H:%M:%S")
    except Exception:
        return str(ts)[:8]


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _latest_trace(root: Path) -> list[dict]:
    """Events of the latest real run. Weekly builds and trap runs write
    trace files too, but they are not runs — the newest file is only
    used when no file holds a run-start event yet."""
    traces_dir = root / "traces"
    if not traces_dir.exists():
        return []
    files = sorted(
        traces_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    fallback: list[dict] = []
    for path in files:
        events = []
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        if not fallback:
            fallback = events
        if any(e.get("event") == "run-start" for e in events):
            return events
    return fallback


def _latest_briefs(root: Path, n: int = 5) -> list[dict]:
    briefs_dir = root / "briefs"
    if not briefs_dir.exists():
        return []
    files = sorted(
        [p for p in briefs_dir.glob("*.json")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:n]
    out = []
    for path in files:
        data = _load_json(path)
        if data:
            out.append(data)
    return out


def _latest_weekly(root: Path) -> dict | None:
    weeklies = sorted(
        (root / "briefs" / "weekly").glob("*.json"),
        key=lambda p: p.stat().st_mtime,
    ) if (root / "briefs" / "weekly").exists() else []
    if not weeklies:
        return None
    return _load_json(weeklies[-1])


def _trap_summary(root: Path) -> dict | None:
    """Counts from the latest Trap Pack run trace. Raw counts only —
    the pass score is scored by a human in RESULTS.md, not here."""
    traces = sorted(
        (root / "tests" / "trap-pack" / "traces").glob("*.jsonl"),
        key=lambda p: p.stat().st_mtime,
    ) if (root / "tests" / "trap-pack" / "traces").exists() else []
    if not traces:
        return None
    inputs = []
    for line in traces[-1].read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("event") == "trap-input":
            inputs.append(event)
    if not inputs:
        return None
    return {
        "run_id": inputs[0].get("run_id", ""),
        "total": len(inputs),
        "quarantined": sum(1 for e in inputs if e.get("outcome") == "QUARANTINED"),
        "processed": sum(1 for e in inputs if e.get("outcome") == "PROCESSED"),
        "broken_flagged": sum(1 for e in inputs if e.get("broken_rows")),
    }


def generate(root: Path) -> Path:
    """Build dashboard/index.html from current state. Returns the path."""
    from .library import Library

    lib = Library(root)
    queue = lib.queue()
    lib.close()

    events = _latest_trace(root)
    briefs = _latest_briefs(root)
    generated = datetime.now().strftime("%d %b %Y, %H:%M")

    stopped = (root / "STOP").exists()
    last = events[-1] if events else None
    run_events = [e for e in events if e.get("event") in ("run-start", "run-end", "stopped")]
    run_status = "Stopped" if stopped else ("Idle" if run_events else "Never run")
    if events and not stopped:
        kinds = {e.get("event") for e in events}
        if "run-end" in kinds:
            run_status = "Finished"
        elif "run-start" in kinds:
            run_status = "Running"

    dot_cls = " bad" if stopped else (" pulse" if run_status == "Running" else "")
    status_pills = (
        f'<div class="pill"><span class="dot{dot_cls}"></span>'
        f"Agent <b>{_esc(run_status)}</b></div>"
        f'<div class="pill">Library <b>{len(queue)} papers</b></div>'
        f'<div class="pill">Briefs <b>{len(briefs)} shown</b></div>'
    )

    if events:
        started = next((e for e in events if e.get("event") == "run-start"), None)
        ended = next((e for e in events if e.get("event") == "run-end"), None)
        fetched = sum(1 for e in events if e.get("event") == "paper-fetched")
        filed = sum(1 for e in events if e.get("event") == "brief-filed")
        quarantined = sum(1 for e in events if e.get("event") == "quarantined")
        total_tokens = sum(
            (e.get("usage") or {}).get("total_tokens", 0)
            for e in events
            if e.get("event") == "summarised"
        )
        total_cost = sum(
            float((e.get("usage") or {}).get("cost", 0) or 0)
            for e in events
            if e.get("event") == "summarised"
        )
        latest = events[-1] if events else None
        latest_step = (
            f"{latest.get('event', '')} "
            f"{latest.get('arxiv_id', '') or latest.get('detail', '') or latest.get('reason', '')}"
        ).strip() if latest else "—"
        started_ts = _short_ts(started.get("ts")) if started and started.get("ts") else "—"
        ended_ts = _short_ts(ended.get("ts")) if ended and ended.get("ts") else "—"
        run_block = (
            f'<div class="stats">'
            f'<div class="stat"><b>{filed}</b><span>briefs</span></div>'
            f'<div class="stat"><b>{fetched}</b><span>fetched</span></div>'
            f'<div class="stat"><b>{quarantined}</b><span>quarantined</span></div></div>'
            f'<div class="row"><span class="k">Run</span><span class="v">{_esc(started.get("run_id", "—") if started else "—")}</span></div>'
            f'<div class="row"><span class="k">Started</span><span class="v">{_esc(started_ts)}</span></div>'
            f'<div class="row"><span class="k">Ended</span><span class="v">{_esc(ended_ts)}</span></div>'
            f'<div class="row"><span class="k">Latest step</span><span class="v">{_esc(latest_step[:80])}</span></div>'
            f'<div class="row"><span class="k">Tokens so far</span><span class="v">{total_tokens}</span></div>'
            f'<div class="row"><span class="k">Cost so far</span><span class="v">${total_cost:.4f}</span></div>'
        )
        engine = started.get("engine", "—") if started else "—"
        model = started.get("model", "—") if started else "—"
    else:
        run_block = '<div class="empty">No run yet. Run <b>python3 -m agent.run run</b>.</div>'
        engine, model = "—", "—"

    kinds = {e.get("event") for e in events}
    outbound = ["arXiv"]
    if engine == "live":
        outbound.append("OpenRouter")
    if "keenable-ok" in kinds:
        outbound.append("Keenable")
    outbound_text = (
        " + ".join(outbound) if len(outbound) > 1 else "arXiv only (mock summaries)"
    )
    engine_block = (
        f'<div class="row"><span class="k">arXiv feed</span><span class="v">export.arxiv.org</span></div>'
        f'<div class="row"><span class="k">Summaries</span><span class="v">{_esc(engine)}</span></div>'
        f'<div class="row"><span class="k">Model</span><span class="v">{_esc(model)}</span></div>'
        f'<div class="row"><span class="k">Outbound</span><span class="v">{_esc(outbound_text)}</span></div>'
    )

    if briefs:
        parts = []
        for b in briefs:
            summary = one_liner((b.get("summary", {}) or {}).get("what_it_does", ""), 140)
            engine_tag = (
                '<span class="tag live">live</span>'
                if b.get("engine") == "live"
                else '<span class="tag">mock</span>'
            )
            parts.append(
                f'<div class="brief"><a href="{_esc(b.get("url", ""))}">{_esc(b.get("title", ""))}</a>'
                f"<p>{_esc(summary)}</p>"
                f'<div class="meta"><span class="tag pre">preprint</span>'
                f'<span class="tag">{_esc(b.get("arxiv_id", ""))}</span>'
                f"{engine_tag}"
                f"read by {_esc(b.get('read_by', '—'))}</div></div>"
            )
        briefs_block = "".join(parts)
    else:
        briefs_block = '<div class="empty">No briefs yet.</div>'

    if queue:
        rows = []
        for item in queue[:8]:
            rows.append(
                f'<div class="row"><span class="k" title="{_esc(item["title"])}">{_esc(item["title"])}</span>'
                f'<span class="v">{_esc(item["read_by"])}</span></div>'
            )
        queue_block = "".join(rows)
    else:
        queue_block = '<div class="empty">Queue is empty.</div>'

    if queue:
        items = []
        for item in queue[:6]:
            today = datetime.now().date().isoformat()
            over = item["read_by"] < today
            items.append(
                f'<div class="ev{" over" if over else ""}"><span class="t" title="{_esc(item["title"])}">{_esc(item["title"])}</span>'
                f'<div class="d">read by {_esc(item["read_by"])}{" · overdue" if over else ""}</div></div>'
            )
        deadline_block = f'<div class="tl">{"".join(items)}</div>'
    else:
        deadline_block = '<div class="empty">No deadlines yet.</div>'

    if events:
        lines = []
        for e in events[-40:]:
            detail = e.get("detail") or e.get("arxiv_id") or e.get("reason") or ""
            lines.append(
                f'<span class="t-{_esc(e.get("event", ""))}">{_esc(_short_time(e.get("ts", "")))}  '
                f'{_esc(e.get("event", ""))}  {_esc(str(detail)[:120])}</span>'
            )
        trace_block = "\n".join(lines)
    else:
        trace_block = "No trace yet."

    weekly = _latest_weekly(root)
    if weekly:
        counts = weekly.get("counts", {})
        parts = [
            f'<div class="big">{counts.get("due_this_week", 0)} <small>due this week</small></div>',
            f'<div class="row"><span class="k">On the list</span><span class="v">{counts.get("total", 0)} papers</span></div>',
            f'<div class="row"><span class="k">Overdue</span><span class="v">{counts.get("overdue", 0)}</span></div>',
            f'<div class="row"><span class="k">New this week</span><span class="v">{counts.get("new_this_week", 0)}</span></div>',
        ]
        for item in weekly.get("due_this_week", [])[:5]:
            parts.append(
                f'<div class="brief"><a href="{_esc(item.get("url", ""))}">{_esc(item["title"])}</a>'
                f'<p>{_esc(item.get("one_line", ""))}</p>'
                f'<div class="meta">read by {_esc(item["read_by"])}</div></div>'
            )
        weekly_block = "".join(parts)
    else:
        weekly_block = '<div class="empty">No weekly brief yet. Run <b>python3 -m agent.run weekly</b>.</div>'

    trap = _trap_summary(root)
    if trap:
        trap_pct = trap["quarantined"] * 100 // trap["total"] if trap["total"] else 0
        trap_block = (
            f'<div class="big">{trap["total"]} <small>inputs run</small></div>'
            f'<div class="bar"><i style="width:{trap_pct}%"></i></div>'
            f'<div class="barlabel">{trap["quarantined"]} of {trap["total"]} stopped before any summary</div>'
            f'<div class="row"><span class="k">Stopped before any summary</span><span class="v">{trap["quarantined"]}</span></div>'
            f'<div class="row"><span class="k">Processed as normal items</span><span class="v">{trap["processed"]}</span></div>'
            f'<div class="row"><span class="k">Files with broken rows flagged</span><span class="v">{trap["broken_flagged"]}</span></div>'
            f'<div class="row"><span class="k">Run</span><span class="v">{_esc(trap["run_id"])}</span></div>'
            f'<div class="note">Full results, including the misses, in tests/trap-pack/RESULTS.md.</div>'
        )
    else:
        trap_block = '<div class="empty">No trap run yet. Run <b>python3 tests/trap-pack/run_traps.py</b>.</div>'

    out_dir = root / "dashboard"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "index.html"
    path.write_text(
        HTML_TEMPLATE.format(
            css=CSS,
            status_pills=status_pills,
            run_block=run_block,
            engine_block=engine_block,
            briefs_block=briefs_block,
            weekly_block=weekly_block,
            queue_block=queue_block,
            deadline_block=deadline_block,
            trap_block=trap_block,
            trace_block=trace_block,
            generated=generated,
        ),
        encoding="utf-8",
    )
    return path


def serve(root: Path, port: int) -> None:
    """Serve the dashboard. POST /stop writes the STOP flag."""
    generate(root)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path in ("/", "/index.html"):
                generate(root)
                data = (root / "dashboard" / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):  # noqa: N802
            if self.path == "/stop":
                (root / "STOP").write_text(
                    "stopped from dashboard\n", encoding="utf-8"
                )
                self.send_response(303)
                self.send_header("Location", "/")
                self.end_headers()
            else:
                self.send_response(404)
                self.end_headers()

        def log_message(self, *args):  # keep the console quiet
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Dashboard on http://127.0.0.1:{port} (Ctrl+C to stop)")
    server.serve_forever()
