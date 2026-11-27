"""Unit tests for arXiv ingest: feed parsing, the host allowlist, and
the query URL. No network — parse_atom works on bytes, fetch is never
called here (fetch_by_ids with bad ids returns before any request)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.ingest import allowed_url, arxiv_query_url, parse_atom


def _entry(id_text, title, summary=None, published="2026-11-19T10:00:00Z"):
    summary_el = f"<summary>{summary}</summary>" if summary is not None else ""
    return (
        "<entry>"
        f"<id>{id_text}</id>"
        f"<title>{title}</title>"
        f"{summary_el}"
        f"<published>{published}</published>"
        "<author><name>A. Researcher</name></author>"
        '<category term="cs.AI" />'
        "</entry>"
    )


def _feed(*entries):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom">'
        + "".join(entries)
        + "</feed>"
    ).encode("utf-8")


class TestParseAtom(unittest.TestCase):
    def test_two_entries_parse_in_order(self):
        feed = _feed(
            _entry(
                "http://arxiv.org/abs/2611.25583v2",
                "  DriftGuard:  Online Memory-Drift\n      Detection ",
                "We detect memory drift in LLM agents. It works well.",
            ),
            _entry(
                "http://arxiv.org/abs/2611.08483v1",
                "SwarmEvolve",
                "Swarm methods evolve.",
                published="2026-11-10T08:30:00Z",
            ),
        )
        papers = parse_atom(feed)
        self.assertEqual(len(papers), 2)
        first, second = papers
        # Version suffix stripped from id and url.
        self.assertEqual(first.arxiv_id, "2611.25583")
        self.assertEqual(first.url, "https://arxiv.org/abs/2611.25583")
        # Title whitespace collapsed, authors and categories kept.
        self.assertEqual(first.title, "DriftGuard: Online Memory-Drift Detection")
        self.assertEqual(first.authors, ["A. Researcher"])
        self.assertEqual(first.categories, ["cs.AI"])
        self.assertEqual(first.published, "2026-11-19")
        self.assertEqual(second.arxiv_id, "2611.08483")
        self.assertEqual(second.published, "2026-11-10")

    def test_entries_missing_required_fields_skipped(self):
        feed = _feed(
            _entry(
                "http://arxiv.org/abs/2611.25583v1",
                "Good Paper",
                "Has everything.",
            ),
            _entry(
                "http://arxiv.org/abs/2611.25584v1",
                "No Abstract",
                summary=None,
            ),
            _entry(
                "http://arxiv.org/abs/2611.25585v1",
                "   ",
                "Has an abstract but no title.",
            ),
        )
        papers = parse_atom(feed)
        self.assertEqual([p.arxiv_id for p in papers], ["2611.25583"])

    def test_bad_published_date_falls_back_to_raw_prefix(self):
        feed = _feed(
            _entry(
                "http://arxiv.org/abs/2611.25583v1",
                "Bad Date",
                "Abstract here.",
                published="2026-13-45T99:99:99Z",
            )
        )
        papers = parse_atom(feed)
        self.assertEqual(len(papers), 1)
        self.assertEqual(papers[0].published, "2026-13-45")


class TestAllowlistAndQuery(unittest.TestCase):
    def test_allowed_url(self):
        self.assertTrue(allowed_url("https://export.arxiv.org/api/query?x=1"))
        self.assertTrue(allowed_url("https://api.openrouter.ai/v1/chat"))
        self.assertTrue(allowed_url("https://arxiv.org/abs/2611.25583"))
        self.assertFalse(allowed_url("https://evil.example.com/x"))
        # A lookalike domain is not the real host.
        self.assertFalse(allowed_url("https://arxiv.org.evil.com/abs/1"))
        self.assertFalse(allowed_url("not a url"))

    def test_query_url_keeps_plus_signs(self):
        url = arxiv_query_url(["cs.AI", "cs.CL"], 5)
        self.assertIn("search_query=cat:cs.AI+OR+cat:cs.CL", url)
        self.assertIn("max_results=5", url)
        self.assertIn("sortBy=submittedDate", url)
        # arXiv reads %2B as a literal plus and returns nothing.
        self.assertNotIn("%2B", url)


if __name__ == "__main__":
    unittest.main()
