"""Unit tests for the dashboard generator: it renders on a fresh
directory with no run at all, and it shows a finished run with its
brief. No server is started here — generate() only writes the HTML."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.dashboard import generate


class TestGenerate(unittest.TestCase):
    def test_generate_on_fresh_dir_renders_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = generate(root)
            self.assertEqual(path, root / "dashboard" / "index.html")
            html = path.read_text(encoding="utf-8")
            self.assertIn("Reading Brief Agent", html)
            self.assertIn("No run yet", html)
            for section in (
                "Latest run",
                "Sources &amp; engine",
                "Latest briefs",
                "This week",
                "Reading queue",
                "Deadlines",
                "Trap Pack",
                "Trace",
                "Stop the agent",
            ):
                self.assertIn(section, html)
            self.assertIn('http-equiv="refresh"', html)

    def test_generate_with_finished_run_shows_brief_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            traces_dir = root / "traces"
            traces_dir.mkdir(parents=True)
            events = [
                {"ts": "2026-11-28T03:00:00+00:00", "run_id": "abc123",
                 "event": "run-start", "engine": "mock",
                 "model": "mock-extractive-v1"},
                {"ts": "2026-11-28T03:00:01+00:00", "run_id": "abc123",
                 "event": "paper-fetched", "arxiv_id": "2611.25583"},
                {"ts": "2026-11-28T03:00:02+00:00", "run_id": "abc123",
                 "event": "summarised", "arxiv_id": "2611.25583",
                 "engine": "mock",
                 "usage": {"total_tokens": 100, "cost": 0}},
                {"ts": "2026-11-28T03:00:03+00:00", "run_id": "abc123",
                 "event": "brief-filed", "arxiv_id": "2611.25583"},
                {"ts": "2026-11-28T03:00:04+00:00", "run_id": "abc123",
                 "event": "run-end", "outcome": "ok", "filed": 1},
            ]
            (traces_dir / "abc123.jsonl").write_text(
                "\n".join(json.dumps(e) for e in events), encoding="utf-8"
            )
            briefs_dir = root / "briefs"
            briefs_dir.mkdir(parents=True)
            (briefs_dir / "2611.25583.json").write_text(
                json.dumps({
                    "arxiv_id": "2611.25583",
                    "title": "DriftGuard",
                    "url": "https://arxiv.org/abs/2611.25583",
                    "read_by": "2026-11-26",
                    "engine": "mock",
                    "summary": {"what_it_does": "Detects memory drift."},
                }),
                encoding="utf-8",
            )
            path = generate(root)
            html = path.read_text(encoding="utf-8")
            self.assertIn("Finished", html)
            self.assertIn("DriftGuard", html)
            self.assertIn("Latest step", html)
            self.assertIn("Tokens so far", html)
            self.assertIn("100", html)


if __name__ == "__main__":
    unittest.main()
