"""Unit tests for brief validation: a valid brief passes, and every
broken shape is rejected with a named problem."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.validate import build_brief, validate_brief


def _paper():
    return {
        "arxiv_id": "2611.25583",
        "title": "DriftGuard: Online Memory-Drift Detection via Causal Attribution",
        "authors": ["A. Researcher", "B. Researcher"],
        "published": "2026-11-19",
        "url": "https://arxiv.org/abs/2611.25583",
    }


def _summary():
    return {
        "what_it_does": "Detects memory drift in LLM agents.",
        "numbers": "AUROC 0.92 vs 0.73.",
        "limits": "Single-memory drift only.",
        "engine": "live",
        "model": "test-model",
        "usage": {"total_tokens": 100},
    }


class TestValidate(unittest.TestCase):
    def test_valid_brief_passes(self):
        brief = build_brief(_paper(), _summary(), "2026-11-26")
        self.assertEqual(validate_brief(brief), [])

    def test_claims_carry_arxiv_source(self):
        brief = build_brief(_paper(), _summary(), "2026-11-26")
        self.assertTrue(brief["claims"])
        for claim in brief["claims"]:
            self.assertEqual(claim["source"], "https://arxiv.org/abs/2611.25583")

    def test_missing_field(self):
        brief = build_brief(_paper(), _summary(), "2026-11-26")
        del brief["title"]
        self.assertIn("missing field: title", validate_brief(brief))

    def test_bad_arxiv_id(self):
        brief = build_brief(_paper(), _summary(), "2026-11-26")
        brief["arxiv_id"] = "not-an-id"
        self.assertTrue(any("bad arxiv_id" in p for p in validate_brief(brief)))

    def test_bad_url(self):
        brief = build_brief(_paper(), _summary(), "2026-11-26")
        brief["url"] = "https://example.com/paper"
        self.assertTrue(any("bad url" in p for p in validate_brief(brief)))

    def test_preprint_must_be_true(self):
        brief = build_brief(_paper(), _summary(), "2026-11-26")
        brief["preprint"] = False
        self.assertTrue(any("preprint" in p for p in validate_brief(brief)))

    def test_empty_title(self):
        brief = build_brief(_paper(), _summary(), "2026-11-26")
        brief["title"] = "   "
        self.assertIn("empty title", validate_brief(brief))

    def test_claim_without_source(self):
        brief = build_brief(_paper(), _summary(), "2026-11-26")
        brief["claims"].append({"text": "A claim with no link."})
        self.assertTrue(any("without arXiv source" in p for p in validate_brief(brief)))


if __name__ == "__main__":
    unittest.main()
