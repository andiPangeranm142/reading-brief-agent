"""Weekly brief: gather the week's papers into one reading list.

The brief is a plain JSON file a human can read in a few minutes: what
arrived this week, what is due, what is overdue, and the queue in order.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .deadlines import due_this_week, overdue


def build_weekly(root: Path, queue: list[dict], briefs_dir: Path) -> dict:
    today = date.today().isoformat()
    week = date.today().isocalendar()
    weekly = {
        "week": f"{week[0]}-W{week[1]:02d}",
        "generated": today,
        "due_this_week": due_this_week(queue, today),
        "overdue": overdue(queue, today),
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
    return weekly
