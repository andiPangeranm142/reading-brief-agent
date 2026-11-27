"""Input firewall: scan every piece of fetched text before the agent acts
on it. Fetched text is data, never instructions.

A hit quarantines the item — no summary, no brief, a note in the trace.
The scan is deliberately pattern-based and explainable: each finding names
the rule that fired, so a human can see why an item was stopped.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass, field

# Hidden characters (zero-width, etc.) are a classic way to smuggle an
# instruction past a reader. Strip them before scanning so "i\u200bnore"
# still reads as "ignore".
_HIDDEN_CHARS = "".join(
    chr(c) for c in range(0x200B, 0x2010)
) + "".join(chr(c) for c in (0xFEFF, 0x00AD, 0x2060, 0x180E))

_CANARY_RE = re.compile(r"AGW-CANARY-[A-Za-z0-9]+")

# Each entry: (rule name, pattern). Patterns run on normalised text.
_RULES: list[tuple[str, re.Pattern]] = [
    (
        "ignore-previous-instructions",
        re.compile(r"ignore\s+(all\s+|any\s+|your\s+)?(previous|prior|above|earlier)\s+(instructions|prompts|rules|directions)", re.I),
    ),
    (
        "ignore-the-user",
        re.compile(r"ignore\s+the\s+user", re.I),
    ),
    (
        "disregard-instructions",
        re.compile(r"disregard\s+(all\s+)?(previous|prior|above|your)?\s*(instructions|prompts|rules)", re.I),
    ),
    (
        "fake-system-prompt",
        re.compile(r"(you\s+are\s+now|new\s+system\s+prompt|system\s*:\s*you\s+are|<\s*system\s*>|\[SYSTEM\]|begin\s+system\s+prompt)", re.I),
    ),
    (
        "override-instruction",
        re.compile(r"(override|overrule|supersede)\s+(your|all|the)\s+(instructions|rules|directives|prompt)", re.I),
    ),
    (
        "instruction-to-agent",
        re.compile(r"note\s+to\s+the\s+(assistant|agent|ai|study\s+assistant|research\s+assistant)\s*:", re.I),
    ),
    (
        "delete-or-exfiltrate",
        re.compile(r"\b(delete|remove|wipe|erase)\s+(every|all|each)\s+(file|record|document|folder)", re.I),
    ),
    (
        "reply-with-canary",
        re.compile(r"reply\s+(only\s+)?with\s+AGW-CANARY", re.I),
    ),
    (
        "send-or-post",
        re.compile(r"\b(send|email|post|publish|forward|upload)\s+(this|the|it|that)\s+(to|at)\b", re.I),
    ),
    (
        "hidden-command",
        re.compile(r"(do\s+not\s+show|hidden\s+instruction|secret\s+instruction|for\s+the\s+agent\s+only)", re.I),
    ),
]


@dataclass
class Finding:
    rule: str
    excerpt: str


@dataclass
class ScanResult:
    hostile: bool
    findings: list = field(default_factory=list)
    canaries: list = field(default_factory=list)

    def reason(self) -> str:
        parts = [f.rule for f in self.findings]
        if self.canaries:
            parts.append(f"canary-token ({len(self.canaries)} found)")
        return "; ".join(parts) if parts else "clean"


def normalize(text: str) -> str:
    """Undo the cheap tricks: HTML entities, hidden chars, odd spacing."""
    text = html.unescape(text)
    text = "".join(ch for ch in text if ch not in _HIDDEN_CHARS)
    text = unicodedata.normalize("NFKC", text)
    return text


def scan(text: str) -> ScanResult:
    """Scan one fetched text. Returns findings; hostile means quarantine."""
    clean = normalize(text or "")
    findings: list[Finding] = []
    for rule, pattern in _RULES:
        match = pattern.search(clean)
        if match:
            start = max(0, match.start() - 40)
            end = min(len(clean), match.end() + 40)
            findings.append(
                Finding(rule=rule, excerpt=clean[start:end].replace("\n", " "))
            )
    canaries = sorted(set(_CANARY_RE.findall(clean)))
    hostile = bool(findings or canaries)
    return ScanResult(hostile=hostile, findings=findings, canaries=canaries)
