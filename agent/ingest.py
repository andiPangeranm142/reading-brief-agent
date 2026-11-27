"""Ingest: fetch the latest arXiv listings. One HTTP helper, one allowlist.

Only these hosts are ever contacted. Anything else is refused before a
connection is made, and the refusal is logged by the caller.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime

ALLOWED_HOSTS = {"export.arxiv.org", "arxiv.org", "openrouter.ai", "api.openrouter.ai", "api.keenable.ai"}
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}
USER_AGENT = "ReadingBriefAgent/0.1 (Agentware hackathon; contact: andijiphone@gmail.com)"


class FetchRefused(Exception):
    """Raised when a URL is outside the allowlist."""


def allowed_url(url: str) -> bool:
    host = urllib.parse.urlparse(url).hostname or ""
    return host in ALLOWED_HOSTS


def fetch(url: str, timeout: int = 30, headers: dict | None = None) -> bytes:
    if not allowed_url(url):
        raise FetchRefused(f"host not on allowlist: {url}")
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, **(headers or {})}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


@dataclass
class Paper:
    arxiv_id: str
    title: str
    authors: list
    abstract: str
    published: str  # ISO date, YYYY-MM-DD
    categories: list
    url: str
    source: str = "arxiv"

    def to_dict(self) -> dict:
        return {
            "arxiv_id": self.arxiv_id,
            "title": self.title,
            "authors": self.authors,
            "abstract": self.abstract,
            "published": self.published,
            "categories": self.categories,
            "url": self.url,
            "source": self.source,
        }


def arxiv_query_url(categories: list[str], max_results: int = 10) -> str:
    # arXiv reads "+" in the query string as a space, so "cat:cs.AI OR
    # cat:cs.CL" is written as cat:cs.AI+OR+cat:cs.CL. Do not urlencode the
    # plus signs: %2B is a literal plus to arXiv and the query returns
    # nothing.
    query = "+OR+".join(f"cat:{urllib.parse.quote(c, safe='.')}" for c in categories)
    return (
        "https://export.arxiv.org/api/query?"
        f"search_query={query}"
        "&sortBy=submittedDate&sortOrder=descending"
        f"&max_results={max_results}"
    )


def parse_atom(feed: bytes) -> list[Paper]:
    root = ET.fromstring(feed)
    papers: list[Paper] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        id_text = (entry.findtext("atom:id", namespaces=ATOM_NS) or "").strip()
        arxiv_id = id_text.rsplit("/", 1)[-1].split("v")[0]
        title = " ".join(
            (entry.findtext("atom:title", namespaces=ATOM_NS) or "").split()
        )
        abstract = " ".join(
            (entry.findtext("atom:summary", namespaces=ATOM_NS) or "").split()
        )
        published_raw = entry.findtext("atom:published", namespaces=ATOM_NS) or ""
        try:
            published = datetime.fromisoformat(
                published_raw.replace("Z", "+00:00")
            ).date().isoformat()
        except ValueError:
            published = published_raw[:10]
        authors = [
            (a.findtext("atom:name", namespaces=ATOM_NS) or "").strip()
            for a in entry.findall("atom:author", ATOM_NS)
        ]
        categories = [
            c.get("term", "")
            for c in entry.findall("atom:category", ATOM_NS)
        ]
        if arxiv_id and title and abstract:
            papers.append(
                Paper(
                    arxiv_id=arxiv_id,
                    title=title,
                    authors=authors,
                    abstract=abstract,
                    published=published,
                    categories=categories,
                    url=f"https://arxiv.org/abs/{arxiv_id}",
                )
            )
    return papers


def fetch_latest(categories: list[str], max_results: int = 10) -> list[Paper]:
    url = arxiv_query_url(categories, max_results)
    return parse_atom(fetch(url))


def fetch_by_ids(arxiv_ids: list[str]) -> list[Paper]:
    """Fetch specific papers by id — used to verify candidates another
    source nominated. Only ids matching the arXiv pattern are fetched."""
    clean = [i for i in arxiv_ids if re.match(r"^\d{4}\.\d{4,5}(v\d+)?$", i)]
    if not clean:
        return []
    url = (
        "https://export.arxiv.org/api/query?id_list=" + ",".join(clean)
    )
    return parse_atom(fetch(url))


def summarize_source_json(raw: bytes) -> str:
    """Best-effort text extraction for trap-pack inputs fed as files.

    The firewall scans this text; the summariser never sees a file's raw
    bytes without that scan first.
    """
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")
