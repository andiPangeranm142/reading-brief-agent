"""End-to-end tests for one run: fetch, dedupe, screen, summarise,
validate, file, trace — with the network calls monkeypatched away.
Everything runs in a temp dir; no network, no key."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent.run as run_mod
from agent.config import Config
from agent.ingest import Paper
from agent.library import Library
from agent.run import STOP_EXIT_CODE, do_run


def _paper(arxiv_id, title):
    return Paper(
        arxiv_id=arxiv_id,
        title=title,
        authors=["A. One"],
        abstract=(
            "We present a method for fast retrieval of papers. "
            "It improves recall on standard benchmarks and needs no training data."
        ),
        published="2026-11-20",
        categories=["cs.AI"],
        url=f"https://arxiv.org/abs/{arxiv_id}",
    )


def _fake_summarise(cfg, paper):
    return {
        "what_it_does": "Retrieves papers fast.",
        "numbers": "The abstract reports no headline numbers.",
        "limits": "Only tested on one benchmark.",
        "engine": "mock",
        "model": "mock-extractive-v1",
        "usage": {},
    }


def _trace_events(root: Path):
    events = []
    for path in (root / "traces").glob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            events.append(json.loads(line))
    return events


class TestRunEndToEnd(unittest.TestCase):
    def test_full_run_files_briefs_and_traces_run_end_ok(self):
        cfg = Config(mock=True, categories=["cs.AI"], max_papers_per_run=5)
        papers = [
            _paper("2611.00001", "A Method for Fast Paper Retrieval"),
            _paper("2611.00002", "Reading Lists That Write Themselves"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (
                patch.object(run_mod, "load_config", return_value=cfg),
                patch.object(run_mod, "fetch_latest", return_value=papers),
                patch.object(run_mod, "summarise", side_effect=_fake_summarise),
            ):
                code = do_run(root, mock=True)
            self.assertEqual(code, 0)
            for arxiv_id in ("2611.00001", "2611.00002"):
                path = root / "briefs" / f"{arxiv_id}.json"
                self.assertTrue(path.exists(), f"missing brief {path}")
                brief = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(brief["arxiv_id"], arxiv_id)
                self.assertTrue(brief["preprint"])
                self.assertEqual(brief["engine"], "mock")
            lib = Library(root)
            self.assertEqual(lib.count(), 2)
            self.assertTrue(lib.seen("2611.00001"))
            lib.close()
            events = _trace_events(root)
            kinds = [e["event"] for e in events]
            self.assertIn("run-start", kinds)
            self.assertIn("fetch-ok", kinds)
            self.assertEqual(kinds.count("brief-filed"), 2)
            run_end = [e for e in events if e["event"] == "run-end"][-1]
            self.assertEqual(run_end["outcome"], "ok")
            self.assertEqual(run_end["filed"], 2)
            self.assertEqual(run_end["skipped"], 0)

    def test_stop_flag_armed_before_run_halts_with_code_3(self):
        cfg = Config(mock=True, categories=["cs.AI"], max_papers_per_run=5)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "STOP").write_text("stopped in test\n", encoding="utf-8")
            with (
                patch.object(run_mod, "load_config", return_value=cfg),
                patch.object(
                    run_mod, "fetch_latest", return_value=[_paper("2611.00001", "X")]
                ),
                patch.object(run_mod, "summarise", side_effect=_fake_summarise),
            ):
                code = do_run(root, mock=True)
            self.assertEqual(code, STOP_EXIT_CODE)
            self.assertEqual(code, 3)
            events = _trace_events(root)
            kinds = [e["event"] for e in events]
            self.assertIn("run-start", kinds)
            self.assertNotIn("run-end", kinds)
            self.assertNotIn("fetch-ok", kinds)
            stopped = [e for e in events if e["event"] == "stopped"]
            self.assertEqual(len(stopped), 1)
            self.assertEqual(stopped[0]["reason"], "STOP flag file present")
            self.assertFalse((root / "briefs" / "2611.00001.json").exists())


if __name__ == "__main__":
    unittest.main()
