"""Unit tests for the library: add/seen, no duplicates on re-add, and
the queue ordered by deadline. SQLite on a temp dir — no network."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.library import Library


def _paper(arxiv_id, title="A Paper"):
    return {
        "arxiv_id": arxiv_id,
        "title": title,
        "authors": ["A. One", "B. Two"],
        "published": "2026-11-19",
        "categories": ["cs.AI"],
        "url": f"https://arxiv.org/abs/{arxiv_id}",
    }


class TestLibrary(unittest.TestCase):
    def test_add_then_seen_and_readd_never_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = Library(root)
            self.assertFalse(lib.seen("2611.25583"))
            lib.add(_paper("2611.25583"), "2026-11-26", "briefs/x.json", "2026-11-20T00:00:00")
            self.assertTrue(lib.seen("2611.25583"))
            self.assertEqual(lib.count(), 1)
            # Re-adding the same paper replaces the row, never doubles it.
            lib.add(_paper("2611.25583"), "2026-11-27", "briefs/x.json", "2026-11-21T00:00:00")
            self.assertEqual(lib.count(), 1)
            self.assertFalse(lib.seen("2611.99999"))
            lib.close()
            # Rows survive reopening the library.
            lib2 = Library(root)
            self.assertTrue(lib2.seen("2611.25583"))
            self.assertEqual(lib2.count(), 1)
            lib2.close()

    def test_queue_ordered_by_read_by(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = Library(root)
            lib.add(_paper("2611.00010", "Late"), "2026-11-30", "", "2026-11-20T00:00:00")
            lib.add(_paper("2611.00001", "Soon"), "2026-11-21", "", "2026-11-20T00:00:00")
            lib.add(_paper("2611.00005", "Middle"), "2026-11-25", "", "2026-11-20T00:00:00")
            queue = lib.queue()
            self.assertEqual(
                [q["arxiv_id"] for q in queue],
                ["2611.00001", "2611.00005", "2611.00010"],
            )
            # Authors are stored joined, and status defaults to to-read.
            self.assertEqual(queue[0]["authors"], "A. One, B. Two")
            self.assertEqual(queue[0]["status"], "to-read")
            lib.close()


if __name__ == "__main__":
    unittest.main()
