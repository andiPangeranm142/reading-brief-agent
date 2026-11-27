"""Keenable web search as a second source for the literature watch.

Keenable's own index finds arXiv papers the RSS feed can miss. The
agent asks for recent arXiv pages, takes only arxiv.org/abs links,
and verifies every candidate through arXiv itself — Keenable never
decides what gets filed, it only nominates candidates.

Keyless search works without an account (1,000 requests/hour per IP,
shared with other traffic from that IP). With a key the limits are
the account's own. The agent uses the key when KEENABLE_API_KEY is
set, and keyless only when KEENABLE_KEYLESS=1: keyless queries are
logged and stored by Keenable, so that is an explicit opt-in, not a
silent default.

Docs: https://docs.keenable.ai/ — base URL https://api.keenable.ai,
keyed search POST /v1/search with X-API-Key, keyless POST
/v1/search/public with X-Keenable-Title. A 402 means out of credits:
never retry. A 429 means wait for Retry-After, then retry once.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

from .config import Config
from .ingest import allowed_url

BASE_URL = "https://api.keenable.ai"
APP_TITLE = "Reading Brief Agent"
_ARXIV_URL_RE = re.compile(r"arxiv\.org/abs/(\d{4}\.\d{4,5}(?:v\d+)?)")


class KeenableOutOfCredits(Exception):
    """402: the organisation is out of credits. Do not retry."""


def _post(path: str, cfg: Config, body: dict) -> dict:
    url = BASE_URL + path
    if not allowed_url(url):
        raise RuntimeError("keenable host not on allowlist")
    headers = {"Content-Type": "application/json"}
    if cfg.keenable_api_key:
        headers["X-API-Key"] = cfg.keenable_api_key
    else:
        headers["X-Keenable-Title"] = APP_TITLE
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 402:
            raise KeenableOutOfCredits("Keenable is out of credits (402)")
        if exc.code == 429:
            wait = exc.headers.get("Retry-After")
            delay = min(int(wait), 60) if wait and wait.isdigit() else 10
            time.sleep(delay)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        raise


def search(cfg: Config, query: str, max_results: int = 5, extra: dict | None = None) -> list:
    """Search the web. Returns normalised results: title, url, snippet,
    published_at. Raises on failure so the caller can skip the source."""
    path = "/v1/search" if cfg.keenable_api_key else "/v1/search/public"
    body = {"query": query, "max_results": max_results}
    if extra:
        body.update(extra)
    payload = _post(path, cfg, body)
    raw = payload.get("results") or payload.get("data") or []
    results = []
    for item in raw:
        url = item.get("url") or item.get("link") or ""
        if not url:
            continue
        results.append(
            {
                "title": item.get("title") or "",
                "url": url,
                "snippet": item.get("snippet") or item.get("excerpt") or item.get("description") or "",
                "published_at": item.get("published_at") or item.get("published") or "",
            }
        )
    return results


def find_arxiv_papers(cfg: Config, categories: list, days: int = 7, max_results: int = 10) -> list:
    """Nominate recent arXiv papers via Keenable search. Returns arXiv
    ids in search order, deduplicated. Only arxiv.org/abs links count;
    everything else is ignored."""
    query = "site:arxiv.org/abs " + " OR ".join(categories)
    results = search(
        cfg, query, max_results=max_results, extra={"published_after": f"{days}d"}
    )
    ids: list = []
    for item in results:
        match = _ARXIV_URL_RE.search(item["url"])
        if not match:
            continue
        arxiv_id = match.group(1).split("v")[0]
        if arxiv_id not in ids:
            ids.append(arxiv_id)
    return ids
