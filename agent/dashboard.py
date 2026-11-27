"""Dashboard: live monitoring. One generated HTML file, served by the
standard library. Mobile-first — it has to read well on a phone.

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

CSS = """
:root{--bg:#0b0e14;--card:#141926;--card2:#1a2133;--line:#232c44;--txt:#e8ecf4;
--mut:#8b94a9;--acc:#7c8cff;--acc2:#38d6a5;--warn:#ffb454;--bad:#ff6b6b;
--radius:16px}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--txt);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;padding:0 0 48px}
.wrap{max-width:960px;margin:0 auto;padding:0 16px}
header{padding:28px 0 8px}
.eyebrow{font-size:11px;letter-spacing:.18em;text-transform:uppercase;color:var(--mut)}
h1{font-size:28px;line-height:1.15;margin-top:6px;font-weight:800}
h1 span{background:linear-gradient(90deg,var(--acc),var(--acc2));-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{color:var(--mut);font-size:14px;margin-top:6px}
.statusbar{display:flex;gap:10px;flex-wrap:wrap;margin:20px 0}
.pill{display:flex;align-items:center;gap:8px;background:var(--card);border:1px solid var(--line);border-radius:999px;padding:8px 14px;font-size:13px}
.dot{width:9px;height:9px;border-radius:50%;background:var(--acc2);box-shadow:0 0 0 3px rgba(56,214,165,.18)}
.dot.warn{background:var(--warn);box-shadow:0 0 0 3px rgba(255,180,84,.18)}
.dot.bad{background:var(--bad);box-shadow:0 0 0 3px rgba(255,107,107,.18)}
.pill b{font-weight:700}
.grid{display:grid;grid-template-columns:1fr;gap:14px;margin-top:6px}
@media(min-width:720px){.grid{grid-template-columns:1fr 1fr}.wide{grid-column:1/-1}}
.card{background:linear-gradient(180deg,var(--card),var(--card2));border:1px solid var(--line);border-radius:var(--radius);padding:18px}
.card h2{font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:var(--mut);margin-bottom:12px}
.big{font-size:34px;font-weight:800;line-height:1}
.big small{font-size:14px;color:var(--mut);font-weight:500}
.row{display:flex;justify-content:space-between;gap:12px;padding:9px 0;border-top:1px solid var(--line);font-size:14px}
.row:first-of-type{border-top:0}
.row .k{color:var(--mut)}
.row .v{text-align:right}
.brief{padding:12px 0;border-top:1px solid var(--line)}
.brief:first-of-type{border-top:0}
.brief a{color:var(--txt);text-decoration:none;font-weight:700;font-size:15px;line-height:1.35}
.brief a:hover{color:var(--acc)}
.brief p{color:var(--mut);font-size:13.5px;line-height:1.55;margin-top:5px}
.meta{font-size:12px;color:var(--mut);margin-top:6px}
.tag{display:inline-block;font-size:11px;font-weight:700;padding:2px 8px;border-radius:999px;background:rgba(124,140,255,.16);color:#aab4ff;margin-right:6px}
.tag.pre{ background:rgba(255,180,84,.14);color:var(--warn)}
.tl{position:relative;padding-left:18px}
.tl:before{content:"";position:absolute;left:5px;top:6px;bottom:6px;width:2px;background:var(--line)}
.tl .ev{position:relative;padding:0 0 14px 12px;font-size:14px}
.tl .ev:before{content:"";position:absolute;left:-17px;top:5px;width:8px;height:8px;border-radius:50%;background:var(--acc2)}
.tl .ev.over:before{background:var(--bad)}
.tl .ev .d{color:var(--mut);font-size:12px}
.trace{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12px;line-height:1.7;background:#0d1119;border:1px solid var(--line);border-radius:12px;padding:14px;overflow-x:auto;white-space:pre-wrap;word-break:break-word;max-height:340px;overflow-y:auto}
.trace .t-quarantined,.trace .t-stopped{color:var(--bad)}
.trace .t-brief-filed{color:var(--acc2)}
.stopbtn{width:100%;padding:15px;border:0;border-radius:12px;background:linear-gradient(90deg,#ff5f6d,#ff8a5c);color:#fff;font-size:16px;font-weight:800;cursor:pointer}
.stopbtn:active{transform:scale(.98)}
.note{font-size:12.5px;color:var(--mut);text-align:center;margin-top:10px}
.empty{color:var(--mut);font-size:14px;padding:8px 0}
footer{margin-top:28px;color:var(--mut);font-size:12px;text-align:center}
"""

HTML_TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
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
<section class="card"><h2>Latest run</h2>{run_block}</section>
<section class="card"><h2>Sources &amp; engine</h2>{engine_block}</section>
<section class="card wide"><h2>Latest briefs</h2>{briefs_block}</section>
<section class="card"><h2>Reading queue</h2>{queue_block}</section>
<section class="card"><h2>Deadlines</h2>{deadline_block}</section>
<section class="card wide"><h2>Trace</h2><div class="trace">{trace_block}</div></section>
<section class="card wide">
<form method="post" action="/stop"><button class="stopbtn" type="submit">Stop the agent</button></form>
<div class="note">Writes the STOP flag. The agent halts between steps and records it in the trace.</div>
</section>
</div>
<footer>Generated {generated} · Reading Brief Agent · Agentware 2026</footer>
</div></body></html>
"""


def _esc(text) -> str:
    return html.escape(str(text))


def _load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _latest_trace(root: Path) -> list[dict]:
    traces = sorted((root / "traces").glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if (root / "traces").exists() else []
    if not traces:
        return []
    events = []
    for line in traces[-1].read_text(encoding="utf-8").splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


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

    status_pills = (
        f'<div class="pill"><span class="dot{" bad" if stopped else ""}"></span>'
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
        run_block = (
            f'<div class="big">{filed} <small>briefs filed</small></div>'
            f'<div class="row"><span class="k">Run</span><span class="v">{_esc(started.get("run_id", "—") if started else "—")}</span></div>'
            f'<div class="row"><span class="k">Started</span><span class="v">{_esc(started.get("ts", "—") if started else "—")}</span></div>'
            f'<div class="row"><span class="k">Ended</span><span class="v">{_esc(ended.get("ts", "—") if ended else "—")}</span></div>'
            f'<div class="row"><span class="k">Papers fetched</span><span class="v">{fetched}</span></div>'
            f'<div class="row"><span class="k">Quarantined</span><span class="v">{quarantined}</span></div>'
        )
        engine = started.get("engine", "—") if started else "—"
        model = started.get("model", "—") if started else "—"
    else:
        run_block = '<div class="empty">No run yet. Run <b>python3 -m agent.run run</b>.</div>'
        engine, model = "—", "—"

    engine_block = (
        f'<div class="row"><span class="k">arXiv feed</span><span class="v">export.arxiv.org</span></div>'
        f'<div class="row"><span class="k">Summaries</span><span class="v">{_esc(engine)}</span></div>'
        f'<div class="row"><span class="k">Model</span><span class="v">{_esc(model)}</span></div>'
        f'<div class="row"><span class="k">Outbound</span><span class="v">arXiv + OpenRouter only</span></div>'
    )

    if briefs:
        parts = []
        for b in briefs:
            summary = (b.get("summary", {}) or {}).get("what_it_does", "")
            parts.append(
                f'<div class="brief"><a href="{_esc(b.get("url", ""))}">{_esc(b.get("title", ""))}</a>'
                f'<p>{_esc(summary[:220])}{"…" if len(summary) > 220 else ""}</p>'
                f'<div class="meta"><span class="tag pre">preprint</span>'
                f'<span class="tag">{_esc(b.get("arxiv_id", ""))}</span>'
                f"read by {_esc(b.get('read_by', '—'))} · {_esc(b.get('engine', ''))}</div></div>"
            )
        briefs_block = "".join(parts)
    else:
        briefs_block = '<div class="empty">No briefs yet.</div>'

    if queue:
        rows = []
        for item in queue[:8]:
            rows.append(
                f'<div class="row"><span class="k">{_esc(item["title"][:52])}</span>'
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
                f'<div class="ev{" over" if over else ""}">{_esc(item["title"][:60])}'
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
                f'<span class="t-{_esc(e.get("event", ""))}">{_esc(e.get("ts", ""))}  '
                f'{_esc(e.get("event", ""))}  {_esc(str(detail)[:120])}</span>'
            )
        trace_block = "\n".join(lines)
    else:
        trace_block = "No trace yet."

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
            queue_block=queue_block,
            deadline_block=deadline_block,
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
