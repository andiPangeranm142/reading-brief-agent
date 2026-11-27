"""Unit tests for the summariser: the mock extractive summary, the
label splitter for model replies, and the live path's 429 retry.
No network, no key — the mock path is what judges run with no key
at all, and the live path is fully mocked here."""

import json
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.config import Config
from agent.summarize import _split_summary, live_summary, mock_summary


ABSTRACT = (
    "We present a method for fast retrieval of scientific papers from "
    "large archives. It improves recall by 12% on five benchmarks, and "
    "it needs only a CPU to run."
)


class _FakeResp:
    """A minimal context manager standing in for an HTTP response."""

    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _http_error(code, headers=None):
    return urllib.error.HTTPError(
        "https://openrouter.ai/api/v1/chat/completions",
        code,
        "error",
        headers or {},
        None,
    )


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


class TestLiveSummary429Retry(unittest.TestCase):
    """The live path retries a 429 on the SAME model once, after the
    Retry-After wait, before moving to the next model. urllib and the
    sleep are mocked — no network is touched, and no test ever waits
    a real delay."""

    def _payload(self):
        return {
            "choices": [{
                "message": {
                    "content": "What it does: Builds it. Numbers: 5%. Limits: None."
                }
            }],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "total_tokens": 15,
                "cost": 0,
            },
        }

    def _cfg(self):
        return Config(
            openrouter_api_key="test-key",
            openrouter_models=["model-one", "model-two"],
            mock=False,
        )

    def test_429_with_retry_after_zero_then_success(self):
        calls = []

        def _fake_open(req, timeout=60):
            calls.append(json.loads(req.data.decode("utf-8"))["model"])
            if len(calls) == 1:
                raise _http_error(429, {"Retry-After": "0"})
            return _FakeResp(self._payload())

        with (
            patch.object(urllib.request, "urlopen", side_effect=_fake_open),
            patch.object(time, "sleep") as fake_sleep,
        ):
            result = live_summary(self._cfg(), _paper(ABSTRACT))
        self.assertEqual(calls, ["model-one", "model-one"])
        fake_sleep.assert_called_once_with(0)
        self.assertEqual(result["engine"], "live")
        self.assertEqual(result["model"], "model-one")
        self.assertEqual(result["what_it_does"], "Builds it.")
        self.assertEqual(result["numbers"], "5%.")
        self.assertEqual(result["usage"]["total_tokens"], 15)

    def test_429_twice_then_moves_to_next_model(self):
        calls = []

        def _fake_open(req, timeout=60):
            calls.append(json.loads(req.data.decode("utf-8"))["model"])
            if len(calls) <= 2:
                raise _http_error(429, {"Retry-After": "0"})
            return _FakeResp(self._payload())

        with (
            patch.object(urllib.request, "urlopen", side_effect=_fake_open),
            patch.object(time, "sleep") as fake_sleep,
        ):
            result = live_summary(self._cfg(), _paper(ABSTRACT))
        # model-one: 429, one retry, 429 again — then model-two succeeds.
        self.assertEqual(
            calls, ["model-one", "model-one", "model-two"]
        )
        fake_sleep.assert_called_once_with(0)
        self.assertEqual(result["engine"], "live")
        self.assertEqual(result["model"], "model-two")

    def test_429_without_retry_after_waits_default_five_seconds(self):
        calls = []

        def _fake_open(req, timeout=60):
            calls.append(1)
            if len(calls) == 1:
                raise _http_error(429)
            return _FakeResp(self._payload())

        with (
            patch.object(urllib.request, "urlopen", side_effect=_fake_open),
            patch.object(time, "sleep") as fake_sleep,
        ):
            result = live_summary(self._cfg(), _paper(ABSTRACT))
        self.assertEqual(len(calls), 2)
        fake_sleep.assert_called_once_with(5)
        self.assertEqual(result["engine"], "live")
        self.assertEqual(result["model"], "model-one")


if __name__ == "__main__":
    unittest.main()
