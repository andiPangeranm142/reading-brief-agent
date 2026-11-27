"""Unit tests for the weekly brief: an empty queue, and a queue with
due, overdue and new papers. Dates are relative to today so the tests
do not go stale."""

import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.brief import build_weekly


def _item(arxiv_id, title, published, read_by, status="to-read"):
    return {
        "arxiv_id": arxiv_id,
        "title": title,
        "authors": "A. Researcher",
        "published": published,
        "read_by": read_by,
        "status": status,
    }


def _days(delta):
    return (date.today() + timedelta(days=delta)).isoformat()


class TestBuildWeekly(unittest.TestCase):
    def test_empty_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            briefs_dir = root / "briefs"
            weekly = build_weekly(root, [], briefs_dir)
            self.assertEqual(weekly["counts"], {
                "total": 0,
                "due_this_week": 0,
                "overdue": 0,
                "new_this_week": 0,
            })
            self.assertTrue(weekly["intro"].startswith("0 papers on the list."))
            md = (briefs_dir / "weekly" / f"{weekly['week']}.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("Nothing due this week.", md)
            self.assertIn("Nothing overdue.", md)

    def test_counts_due_overdue_new_and_enrich(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            briefs_dir = root / "briefs"
            briefs_dir.mkdir(parents=True)
            # B has a filed brief, so enrich fills its one-liner and engine.
            (briefs_dir / "2611.00002.json").write_text(
                json.dumps({
                    "arxiv_id": "2611.00002",
                    "url": "https://arxiv.org/abs/2611.00002",
                    "engine": "mock",
                    "summary": {"what_it_does": "Does things well."},
                }),
                encoding="utf-8",
            )
            queue = [
                _item("2611.00001", "Overdue Paper", _days(-2), _days(-1)),
                _item("2611.00002", "Due Paper", _days(-1), _days(3)),
                _item("2611.00003", "Later Paper", _days(-30), _days(30)),
            ]
            weekly = build_weekly(root, queue, briefs_dir)
            self.assertEqual(weekly["counts"], {
                "total": 3,
                "due_this_week": 1,
                "overdue": 1,
                "new_this_week": 2,
            })
            self.assertIn("1 overdue", weekly["intro"])
            due = weekly["due_this_week"]
            self.assertEqual([d["arxiv_id"] for d in due], ["2611.00002"])
            self.assertEqual(due[0]["one_line"], "Does things well.")
            self.assertEqual(due[0]["engine"], "mock")
            over = weekly["overdue"]
            self.assertEqual([o["arxiv_id"] for o in over], ["2611.00001"])
            # No filed brief: url falls back to the arXiv page, no one-liner.
            self.assertEqual(over[0]["url"], "https://arxiv.org/abs/2611.00001")
            self.assertEqual(over[0]["one_line"], "")
            md = (briefs_dir / "weekly" / f"{weekly['week']}.md").read_text(
                encoding="utf-8"
            )
            self.assertIn("Due Paper", md)
            self.assertIn("Overdue Paper", md)
            # The later paper is neither due nor overdue: it sits in the rest.
            self.assertIn("Later Paper", md)
            self.assertNotIn("Nothing due this week.", md)
            self.assertNotIn("Nothing overdue.", md)


if __name__ == "__main__":
    unittest.main()
