"""Unit tests for the summariser: the mock extractive summary and the
label splitter for model replies. No network, no key — the mock path
is what judges run with no key at all."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.summarize import _split_summary, mock_summary


def _paper(abstract):
    return {
        "arxiv_id": "2611.00001",
        "title": "A Paper",
        "authors": ["A. One"],
        "published": "2026-11-20",
        "abstract": abstract,
    }


class TestSplitSummary(unittest.TestCase):
    def test_full_labels(self):
        parts = _split_summary(
            "What it does: Builds widgets. "
            "Numbers: 92% accuracy. "
            "Limits: Only English."
        )
        self.assertEqual(parts["what_it_does"], "Builds widgets.")
        self.assertEqual(parts["numbers"], "92% accuracy.")
        self.assertEqual(parts["limits"], "Only English.")

    def test_no_labels_becomes_what_it_does(self):
        parts = _split_summary("A plain summary with no labels at all.")
        self.assertEqual(parts["what_it_does"], "A plain summary with no labels at all.")
        self.assertEqual(parts["numbers"], "")
        self.assertEqual(parts["limits"], "")

    def test_text_before_first_label_joins_what_it_does(self):
        parts = _split_summary("A short intro here. What it does: Does the thing.")
        self.assertEqual(parts["what_it_does"], "A short intro here. Does the thing.")
        self.assertEqual(parts["numbers"], "")
        self.assertEqual(parts["limits"], "")

    def test_all_labels_on_one_line(self):
        parts = _split_summary("What it does: A Numbers: 5% Limits: B")
        self.assertEqual(parts["what_it_does"], "A")
        self.assertEqual(parts["numbers"], "5%")
        self.assertEqual(parts["limits"], "B")

    def test_doesnt_do_and_case_insensitive_labels(self):
        parts = _split_summary(
            "What it does: X. What it doesn't do: Y. NUMBERS: 10% faster."
        )
        self.assertEqual(parts["what_it_does"], "X.")
        self.assertEqual(parts["limits"], "Y.")
        self.assertEqual(parts["numbers"], "10% faster.")

    def test_the_numbers_it_reports_label(self):
        parts = _split_summary("The numbers it reports: 3 wins, 1 loss.")
        self.assertEqual(parts["numbers"], "3 wins, 1 loss.")


class TestMockSummary(unittest.TestCase):
    def test_long_sentences_and_numbers(self):
        abstract = (
            "We present a new method for fast retrieval of scientific papers "
            "from large archives. "
            "It improves recall by 12% on five benchmarks and reaches AUROC "
            "0.92 on held-out queries. "
            "The method runs in a single pass and needs no training data. "
            "We release the code and the evaluation harness."
        )
        result = mock_summary(_paper(abstract))
        self.assertEqual(result["engine"], "mock")
        self.assertEqual(result["model"], "mock-extractive-v1")
        self.assertEqual(
            result["what_it_does"],
            "We present a new method for fast retrieval of scientific papers "
            "from large archives. "
            "It improves recall by 12% on five benchmarks and reaches AUROC "
            "0.92 on held-out queries.",
        )
        # Percentages and decimals are found; a bare integer is not a number.
        self.assertEqual(
            result["numbers"],
            "Numbers as written in the abstract: 12%, 0.92",
        )
        self.assertEqual(
            result["limits"],
            "The method runs in a single pass and needs no training data. "
            "We release the code and the evaluation harness.",
        )

    def test_no_numbers_says_so_plainly(self):
        abstract = (
            "We study how readers choose what to read next in a large digital library. "
            "Our interviews show that short summaries matter more than full abstracts "
            "for daily triage."
        )
        result = mock_summary(_paper(abstract))
        self.assertEqual(
            result["numbers"], "The abstract reports no headline numbers."
        )
        self.assertEqual(
            result["what_it_does"],
            "We study how readers choose what to read next in a large digital library. "
            "Our interviews show that short summaries matter more than full abstracts "
            "for daily triage.",
        )
        self.assertEqual(
            result["limits"], "The abstract does not state its limits here."
        )

    def test_short_sentences_fall_back_to_abstract(self):
        result = mock_summary(_paper("Fast. Small. Neat."))
        self.assertEqual(result["what_it_does"], "Fast. Small. Neat.")
        self.assertEqual(
            result["numbers"], "The abstract reports no headline numbers."
        )
        self.assertEqual(
            result["limits"], "The abstract does not state its limits here."
        )

    def test_deterministic(self):
        abstract = (
            "We present a new method for fast retrieval of scientific papers "
            "from large archives. It improves recall by 12% on five benchmarks."
        )
        paper = _paper(abstract)
        self.assertEqual(mock_summary(paper), mock_summary(paper))


if __name__ == "__main__":
    unittest.main()
