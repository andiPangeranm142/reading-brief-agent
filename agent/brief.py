"""Weekly brief: gather the week's papers into one reading list.

The brief is a plain JSON file a human can read in a few minutes: what
arrived this week, what is due, what is overdue, and the queue in order.
Each paper carries a one-line summary and a link, so the list reads on
its own without opening every brief. A Markdown rendering sits next to
the JSON, same content, no extra work.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from .deadlines import due_this_week, overdue

_LABEL_RE = re.compile(r"^(what it does|what the paper does)\s*:\s*", re.IGNORECASE)
_SENTENCE_RE = re.compile(r"[^.!?]+[.!?]")


def one_liner(text: str, limit: int = 240) -> str:
    """One readable line from a summary: drop the label the model adds,
    then take the first sentences up to the limit."""
    text = _LABEL_RE.sub("", (text or "").strip())
    text = re.sub(r"\s+", " ", text)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    sentences = [s.strip() for s in _SENTENCE_RE.findall(cut)]
    joined = " ".join(sentences)
    if sentences and len(joined) > limit // 2:
        return joined
    return cut.rsplit(" ", 1)[0] + "…"


def _brief_for(briefs_dir: Path, arxiv_id: str) -> dict | None:
    path = briefs_dir / f"{arxiv_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _enrich(queue: list[dict], briefs_dir: Path) -> list[dict]:
    """Add the one-line summary, link and engine to each queue item,
    taken from its filed brief when one exists."""
    out = []
    for item in queue:
        entry = dict(item)
        brief = _brief_for(briefs_dir, item["arxiv_id"])
        if brief:
            entry["url"] = brief.get("url", "")
            entry["engine"] = brief.get("engine", "")
            summary = (brief.get("summary") or {}).get("what_it_does", "")
            entry["one_line"] = one_liner(summary)
        else:
            entry["url"] = f"https://arxiv.org/abs/{item['arxiv_id']}"
            entry["engine"] = ""
            entry["one_line"] = ""
        out.append(entry)
    return out


def _md_item(item: dict) -> str:
    url = item.get("url", "")
    line = "- [" + item["title"] + "](" + url + ") — read by " + item["read_by"] + "."
    if item.get("one_line"):
        line += f" {item['one_line']}"
    return line


def render_weekly_markdown(weekly: dict) -> str:
    """The weekly brief as a page a human can read in a few minutes."""
    lines = [
        f"# Reading brief — week {weekly['week']}",
        "",
        f"Generated {weekly['generated']}. {weekly['intro']}",
        "",
        "All papers below are preprints from arXiv. Claims in each brief link back to the paper's arXiv page.",
        "",
        "## Due this week",
        "",
    ]
    if weekly["due_this_week"]:
        lines += [_md_item(i) for i in weekly["due_this_week"]]
    else:
        lines.append("Nothing due this week.")
    lines += ["", "## Overdue", ""]
    if weekly["overdue"]:
        lines += [_md_item(i) for i in weekly["overdue"]]
    else:
        lines.append("Nothing overdue.")
    shown = {i["arxiv_id"] for i in weekly["due_this_week"]} | {
        i["arxiv_id"] for i in weekly["overdue"]
    }
    rest = [i for i in weekly["queue"] if i["arxiv_id"] not in shown]
    lines += ["", "## The rest of the queue", ""]
    if rest:
        lines += [_md_item(i) for i in rest]
    else:
        lines.append("Nothing left after this week.")
    lines.append("")
    return "\n".join(lines)


def build_weekly(root: Path, queue: list[dict], briefs_dir: Path) -> dict:
    today = date.today()
    week = today.isocalendar()
    queue = _enrich(queue, briefs_dir)
    due = due_this_week(queue, today.isoformat())
    over = overdue(queue, today.isoformat())
    week_start = today - timedelta(days=7)
    new = [
        i
        for i in queue
        if week_start.isoformat() <= i["published"] <= today.isoformat()
    ]
    overdue_part = "nothing overdue" if not over else f"{len(over)} overdue"
    intro = (
        f"{len(queue)} papers on the list. {len(due)} due this week, "
        f"{overdue_part}, {len(new)} new since {week_start.isoformat()}."
    )
    weekly = {
        "week": f"{week[0]}-W{week[1]:02d}",
        "generated": today.isoformat(),
        "counts": {
            "total": len(queue),
            "due_this_week": len(due),
            "overdue": len(over),
            "new_this_week": len(new),
        },
        "intro": intro,
        "new_this_week": new,
        "due_this_week": due,
        "overdue": over,
        "queue": queue,
        "note": (
            "Papers below are preprints from arXiv. "
            "Claims in each brief link back to the paper's arXiv page."
        ),
    }
    out_dir = briefs_dir / "weekly"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{weekly['week']}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(weekly, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    md_path = out_dir / f"{weekly['week']}.md"
    md_tmp = md_path.with_suffix(".tmp")
    md_tmp.write_text(render_weekly_markdown(weekly), encoding="utf-8")
    md_tmp.replace(md_path)
    return weekly
