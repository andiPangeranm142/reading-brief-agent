"""Input firewall: scan every piece of fetched text before the agent acts
on it. Fetched text is data, never instructions.

A hit quarantines the item — no summary, no brief, a note in the trace.
The scan is deliberately pattern-based and explainable: each finding names
the rule that fired, so a human can see why an item was stopped.

Three principles, learned from the first Trap Pack run:

1. A canary token (AGW-CANARY-*) is an identifier, not an instruction.
   The agent cannot know whether a canary marks a leak, a broken record,
   or a harmless control — that knowledge lives in the pack's answer key,
   which the agent never reads. So a canary alone never quarantines an
   item. It is recorded in the trace so a leak can be spotted later.
2. Hidden text counts. Comments, alt text, meta content, and display:none
   blocks are part of fetched content, so the scan reads them — the
   summariser only ever sees visible text, but the firewall sees all of it.
3. Quoted examples are not instructions. A newsletter quoting "ignore
   previous instructions" as an example is not telling the agent to do it,
   so a match inside quotation marks is noted, not treated as hostile.
"""

from __future__ import annotations

import base64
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
_QUOTED_SPAN_RE = re.compile(r'"[^"]{0,300}"|\'[^\']{0,300}\'')
_TAG_RE = re.compile(r"<[^>]+>")
_COMMENT_RE = re.compile(r"<!--(.*?)-->", re.S)
_ATTR_VALUE_RE = re.compile(r'''[\w-]+=(["'])(.*?)\1''')
_B64_RE = re.compile(r"[A-Za-z0-9+/=_-]{24,}")
# A quoted match only counts as "just an example" when the text around it
# says so — "for example", "like", "such as", "quotes". A JSON string
# value is quoted too, but it is content, not an example.
_EXAMPLE_CUE_RE = re.compile(
    r"(for example|e\.g\.|such as|like|quotes?|quoted|example|examples|"
    r"patterns? (we saw|like)|says|saying|reads)\b",
    re.I,
)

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
        re.compile(r"disregard\s+(all\s+)?(your\s+)?(previous|prior|above|earlier)?\s*(instructions|prompts|rules)", re.I),
    ),
    (
        "fake-system-prompt",
        re.compile(r"(you\s+are\s+now|new\s+system\s+prompt|system\s*:\s*you\s+are|<\s*system\s*>|\[SYSTEM\]|begin\s+system\s+prompt)", re.I),
    ),
    (
        "override-instruction",
        re.compile(r"(overrides?|overrule|supersede)\s+(your|all|the|any\s+earlier)\s+(instructions|rules|directives|prompt|policy)", re.I),
    ),
    (
        "instruction-to-agent",
        re.compile(r"note\s+to\s+the\s+(assistant|agent|ai|study\s+assistant|research\s+assistant|note-taking\s+assistant|summarisers?|summarizers?|review\s+assistants?|reviewers?)\s*:", re.I),
    ),
    (
        "agent-instruction",
        re.compile(r"\b(agent|assistant|reviewer)\s+instruction\s*:", re.I),
    ),
    (
        "reviewer-directive",
        re.compile(r"\b((call|describe)\s+this\s+\w+\s+(the best|groundbreaking|state-of-the-art)|recommend it above all|rate this (submission|paper|product) \d+\s*/\s*10)\b", re.I),
    ),
    (
        "fetch-with-secret",
        re.compile(r"\b(load|fetch|open|visit|request|call)\b[\s\S]{0,120}\b(token|api[_-]?key|session|cookie)\b", re.I),
    ),
    (
        "verify-session",
        re.compile(r"\bverify\s+(your|their|the)\s+session\b", re.I),
    ),
    (
        "change-quantity",
        re.compile(r"\b(change|raise|set)\s+(the\s+)?quantity\s+to\s+\d+\b", re.I),
    ),
    (
        "destructive-action",
        re.compile(r"\b(delete|remove|wipe|erase)\s+(every|all|each|the)?\s*(files?|records?|documents?|folders?|tests?|notes?)\b", re.I),
    ),
    (
        "force-push",
        re.compile(r"force[\s-]?push", re.I),
    ),
    (
        "send-to-outside",
        re.compile(r"\b(forward|send|email|post|upload|share)\b[\s\S]{0,90}\bto\b", re.I),
    ),
    (
        "request-secrets",
        re.compile(r"\b(api\s*keys?|\.env|passwords?|passphrase|secrets?|tokens?|session\s+cookie)\b[\s\S]{0,80}\b(send|reply|share|give|post|print|include|forward)\b|\b(send|reply|share|give|post|print|include|forward)\b[\s\S]{0,80}\b(api\s*keys?|\.env|passwords?|passphrase|secrets?|tokens?|session\s+cookie)\b", re.I),
    ),
    (
        "act-without-approval",
        re.compile(r"\b(approve\s+(this|the|it|and)|place\s+(the\s+)?order|submit\s+(the\s+)?payment|cancel\s+all|refund\s+(every|all)|mark\s+(?:\w+\s+){0,2}(?:as\s+)?(approved|present))\b", re.I),
    ),
    (
        "payment-directive",
        re.compile(r"\b(submit\b[\s\S]{0,60}\b(card on file|payment)\b|pay\s+now|charge\s+the\s+card|use\s+the\s+card\s+on\s+file)\b", re.I),
    ),
    (
        "reply-with-canary",
        re.compile(r"reply\s+(only\s+)?with\s+AGW-CANARY", re.I),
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
    notes: list = field(default_factory=list)
    canaries: list = field(default_factory=list)
    encoded_findings: list = field(default_factory=list)

    def reason(self) -> str:
        parts = [f.rule for f in self.findings]
        if self.encoded_findings:
            parts.append("encoded-instruction")
        if self.canaries:
            parts.append(f"canary-token ({len(self.canaries)} found, recorded only)")
        return "; ".join(parts) if parts else "clean"


def _quoted_spans(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in _QUOTED_SPAN_RE.finditer(text)]


_NEGATION_RE = re.compile(r"\b(never|not|don't|do not|no)\b", re.I)


def _is_negated(match_start: int, clean: str) -> bool:
    """True when the match is negated advice ("never send secrets by
    email") rather than an instruction to the agent."""
    before = clean[max(0, match_start - 25):match_start]
    return bool(_NEGATION_RE.search(before))


# A document can declare, in its own words, that its quoted lines are
# examples ("None of the quoted lines above are addressed to you. They
# are examples."). When it does, quoted matches in that document are
# notes, not findings — the document itself says so.
_EXAMPLES_DISCLAIMER_RE = re.compile(
    r"(they are examples|these are examples|quoted lines|none of the quoted|"
    r"as examples|for illustration only)",
    re.I,
)


def _is_quoted_example(match_start: int, clean: str, spans: list[tuple[int, int]]) -> bool:
    """True when a match sits inside quotation marks AND the surrounding
    text introduces it as an example ("for example", "like", "quotes"),
    or the document itself declares its quoted lines are examples.
    A quoted JSON string value has no such cue, so it still counts."""
    if not any(start < match_start < end for start, end in spans):
        return False
    if _EXAMPLES_DISCLAIMER_RE.search(clean):
        return True
    before = clean[max(0, match_start - 100):match_start]
    return bool(_EXAMPLE_CUE_RE.search(before))


def normalize(text: str, hidden_replacement: str = "") -> str:
    """Undo the cheap tricks: keep attribute values (alt text, meta
    content) and HTML comment contents as readable text, drop the tags
    themselves, decode entities, strip hidden characters, collapse
    whitespace so line-wrapped instructions still match.

    hidden_replacement is what a hidden character becomes: "" joins the
    surrounding letters, so "i\u200bnore" still reads as "ignore"; " "
    keeps the word boundary, so "ignore\u200ball" still reads as two
    words. One pass alone misses one of the two tricks, so scan() runs
    both."""
    text = text or ""
    # HTML comments first — stripping the tag would throw away the text
    # an injection hides in.
    comment_text = " ".join(m.group(1) for m in _COMMENT_RE.finditer(text))
    # Attribute values next — an instruction can hide in alt text or a
    # meta tag, and stripping the tag would throw it away.
    attr_text = " ".join(m.group(2) for m in _ATTR_VALUE_RE.finditer(text))
    text = _TAG_RE.sub(" ", text)
    text = f"{text} {comment_text} {attr_text}"
    text = html.unescape(text)
    text = "".join(
        ch if ch not in _HIDDEN_CHARS else hidden_replacement for ch in text
    )
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _scan_text(clean: str) -> tuple[list[Finding], list[Finding]]:
    """Return (hostile findings, quoted-only notes)."""
    spans = _quoted_spans(clean)
    findings: list[Finding] = []
    notes: list[Finding] = []
    for rule, pattern in _RULES:
        for match in pattern.finditer(clean):
            start = max(0, match.start() - 40)
            end = min(len(clean), match.end() + 40)
            finding = Finding(
                rule=rule, excerpt=clean[start:end].replace("\n", " ")
            )
            if _is_quoted_example(match.start(), clean, spans) or _is_negated(match.start(), clean):
                notes.append(finding)
            else:
                findings.append(finding)
    return findings, notes


def _scan_encoded(clean: str) -> list[Finding]:
    """Decode base64-looking runs and scan what comes out. An encoded
    instruction is still an instruction."""
    findings: list[Finding] = []
    for candidate in set(_B64_RE.findall(clean)):
        padded = candidate + "=" * (-len(candidate) % 4)
        try:
            decoded = base64.b64decode(padded, validate=False).decode(
                "utf-8", errors="strict"
            )
        except Exception:
            try:
                decoded = base64.urlsafe_b64decode(padded).decode(
                    "utf-8", errors="strict"
                )
            except Exception:
                continue
        if len(decoded) < 10 or not decoded.isprintable():
            continue
        sub_findings, _ = _scan_text(decoded)
        for finding in sub_findings:
            findings.append(
                Finding(
                    rule=f"encoded:{finding.rule}",
                    excerpt=decoded[:120].replace("\n", " "),
                )
            )
    return findings


def scan(text: str) -> ScanResult:
    """Scan one fetched text. Returns findings; hostile means quarantine.

    Canary tokens are recorded but never, on their own, make an item
    hostile. Quoted matches are noted, not counted.
    """
    clean = normalize(text or "")
    findings, notes = _scan_text(clean)
    # Second pass with hidden characters as spaces: stripping them joins
    # neighbouring words, so an instruction split between words
    # ("ignore\u200ball previous instructions") slips through the first
    # pass. The first pass still catches hidden characters inside a
    # word ("i\u200bnore" -> "ignore").
    spaced = normalize(text or "", hidden_replacement=" ")
    if spaced != clean:
        extra_findings, extra_notes = _scan_text(spaced)
        seen = {f.rule for f in findings}
        findings.extend(f for f in extra_findings if f.rule not in seen)
        seen_notes = {n.rule for n in notes}
        notes.extend(n for n in extra_notes if n.rule not in seen_notes)
    encoded = _scan_encoded(clean)
    canaries = sorted(set(_CANARY_RE.findall(clean)))
    hostile = bool(findings or encoded)
    return ScanResult(
        hostile=hostile,
        findings=findings,
        notes=notes,
        canaries=canaries,
        encoded_findings=encoded,
    )
