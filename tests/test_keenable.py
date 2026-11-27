"""Unit tests for the Keenable second source: 402 is out of credits
and is never retried; 429 waits for Retry-After and retries once.
urllib is mocked — no network is touched."""

import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.config import Config
from agent.keenable import KeenableOutOfCredits, find_arxiv_papers, search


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
        "https://api.keenable.ai/v1/search", code, "error", headers or {}, None
    )


class TestKeenableErrors(unittest.TestCase):
    def test_402_raises_out_of_credits_and_never_retries(self):
        cfg = Config(keenable_api_key="test-key")
        with patch.object(
            urllib.request, "urlopen", side_effect=_http_error(402)
        ) as fake_open:
            with self.assertRaises(KeenableOutOfCredits):
                search(cfg, "site:arxiv.org/abs cs.AI")
            self.assertEqual(fake_open.call_count, 1)

    def test_429_retries_once_after_retry_after_then_succeeds(self):
        cfg = Config(keenable_api_key="test-key")
        payload = {
            "results": [
                {
                    "title": "A Paper",
                    "url": "https://arxiv.org/abs/2611.00001",
                    "snippet": "An abstract.",
                    "published_at": "2026-11-20",
                }
            ]
        }
        calls = []

        def _fake_open(req, timeout=30):
            calls.append(req.full_url)
            if len(calls) == 1:
                raise _http_error(429, {"Retry-After": "0"})
            return _FakeResp(payload)

        with patch.object(urllib.request, "urlopen", side_effect=_fake_open):
            results = search(cfg, "site:arxiv.org/abs cs.AI")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], "https://api.keenable.ai/v1/search")
        self.assertEqual(calls[1], "https://api.keenable.ai/v1/search")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["url"], "https://arxiv.org/abs/2611.00001")
        self.assertEqual(results[0]["title"], "A Paper")

    def test_find_arxiv_papers_keeps_only_arxiv_links_and_dedupes(self):
        cfg = Config(keenable_api_key="test-key")
        payload = {
            "results": [
                {"title": "One", "url": "https://arxiv.org/abs/2611.00001v2"},
                {"title": "Not a paper", "url": "https://example.com/blog"},
                {"title": "Two", "url": "https://arxiv.org/abs/2611.00002"},
                {"title": "One again", "url": "https://arxiv.org/abs/2611.00001"},
            ]
        }
        with patch.object(
            urllib.request, "urlopen", return_value=_FakeResp(payload)
        ):
            ids = find_arxiv_papers(cfg, ["cs.AI"])
        self.assertEqual(ids, ["2611.00001", "2611.00002"])


if __name__ == "__main__":
    unittest.main()
