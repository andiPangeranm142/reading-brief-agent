"""JSONL trace writer. The trace is the receipt for an unattended run:
what the agent saw, what it decided, which tool it called, what came back.

Secrets are redacted before anything is written.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

_KEY_RE = re.compile(r"(sk-[A-Za-z0-9\-_]{8,}|[A-Za-z0-9\-_]{32,})")


def _redact(obj):
    if isinstance(obj, str):
        return _KEY_RE.sub("[redacted]", obj)
    if isinstance(obj, dict):
        return {k: _redact(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact(v) for v in obj]
    return obj


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Trace:
    def __init__(self, root: Path, run_id: str | None = None):
        self.run_id = run_id or uuid.uuid4().hex[:12]
        self.dir = root / "traces"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / f"{self.run_id}.jsonl"
        self._handle = self.path.open("a", encoding="utf-8")

    def event(self, kind: str, **fields) -> None:
        record = {
            "ts": utcnow(),
            "run_id": self.run_id,
            "event": kind,
            **_redact(fields),
        }
        self._handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._handle.flush()

    def close(self) -> None:
        self._handle.close()
