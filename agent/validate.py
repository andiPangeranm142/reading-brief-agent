"""Brief validation: a strict schema. A brief that fails is rejected,
never filed as if it were good.

Every claim carrying a number must link to the arXiv page it came from.
"""

from __future__ import annotations

import re
from datetime import date

ARXIV_ID_RE = re.compile(r"^\d{4}\.\d{4,5}(v\d+)?$")
URL_RE = re.compile(r"^https://arxiv\.org/abs/\d{4}\.\d{4,5}(v\d+)?$")

REQUIRED_FIELDS = {
    "arxiv_id": str,
    "title": str,
    "authors": list,
    "published": str,
    "url": str,
    "preprint": bool,
    "summary": dict,
    "claims": list,
    "read_by": str,
    "engine": str,
}


class BriefError(ValueError):
    pass


def validate_brief(brief: dict) -> list[str]:
    """Return a list of problems; empty means the brief is valid."""
    problems: list[str] = []
    for field_name, field_type in REQUIRED_FIELDS.items():
        if field_name not in brief:
            problems.append(f"missing field: {field_name}")
        elif not isinstance(brief[field_name], field_type):
            problems.append(f"field {field_name} has wrong type")
    if problems:
        return problems
    if not ARXIV_ID_RE.match(brief["arxiv_id"]):
        problems.append(f"bad arxiv_id: {brief['arxiv_id']!r}")
    if not URL_RE.match(brief["url"]):
        problems.append(f"bad url: {brief['url']!r}")
    if not brief["title"].strip():
        problems.append("empty title")
    if not brief["authors"]:
        problems.append("no authors")
    if brief["preprint"] is not True:
        problems.append("preprint flag must be true for arXiv papers")
    try:
        date.fromisoformat(brief["published"])
        date.fromisoformat(brief["read_by"])
    except ValueError:
        problems.append("published/read_by must be ISO dates")
    summary = brief["summary"]
    if not summary.get("what_it_does", "").strip():
        problems.append("summary.what_it_does is empty")
    for claim in brief["claims"]:
        if not isinstance(claim, dict):
            problems.append("claim is not an object")
            continue
        if not claim.get("text", "").strip():
            problems.append("claim without text")
        source = claim.get("source", "")
        if not URL_RE.match(source or ""):
            problems.append(f"claim without arXiv source link: {claim.get('text', '')[:60]!r}")
    return problems


def build_brief(paper: dict, summary: dict, read_by: str) -> dict:
    """Assemble a brief from a paper + summary. Claims quote the summary
    and always point back at the arXiv page."""
    url = paper["url"]
    claims = []
    text = summary.get("what_it_does", "").strip()
    if text:
        claims.append({"text": text[:500], "source": url})
    numbers = summary.get("numbers", "").strip()
    if numbers:
        claims.append({"text": numbers[:500], "source": url})
    limits = summary.get("limits", "").strip()
    if limits:
        claims.append({"text": limits[:500], "source": url})
    return {
        "arxiv_id": paper["arxiv_id"],
        "title": paper["title"],
        "authors": paper["authors"],
        "published": paper["published"],
        "url": url,
        "preprint": True,
        "summary": {
            "what_it_does": summary.get("what_it_does", ""),
            "numbers": summary.get("numbers", ""),
            "limits": summary.get("limits", ""),
        },
        "claims": claims,
        "read_by": read_by,
        "engine": summary.get("engine", "mock"),
        "model": summary.get("model", ""),
        "usage": summary.get("usage", {}),
    }
