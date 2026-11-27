"""Configuration: read from .env (and the environment), with safe defaults.

No secrets are ever printed or logged from here. The key is held in memory
only long enough to build a request.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Load KEY=VALUE lines into os.environ without overwriting real env."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class Config:
    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    mock: bool = False
    categories: list = field(default_factory=lambda: ["cs.AI", "cs.CL"])
    max_papers_per_run: int = 5
    read_by_days: int = 7
    dashboard_port: int = 8000

    @property
    def live_summaries(self) -> bool:
        """True only when a key is present and mock mode is off."""
        return bool(self.openrouter_api_key) and not self.mock


def load_config(root: Path = ROOT, mock_override: bool | None = None) -> Config:
    _load_dotenv(root / ".env")
    mock_env = os.environ.get("AGENTWARE_MOCK", "").strip() == "1"
    mock = mock_override if mock_override is not None else mock_env
    categories = [
        c.strip()
        for c in os.environ.get("ARXIV_CATEGORIES", "cs.AI,cs.CL").split(",")
        if c.strip()
    ]
    return Config(
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        openrouter_model=os.environ.get(
            "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"
        ).strip(),
        mock=mock,
        categories=categories or ["cs.AI", "cs.CL"],
        max_papers_per_run=int(os.environ.get("MAX_PAPERS_PER_RUN", "5")),
        read_by_days=int(os.environ.get("READ_BY_DAYS", "7")),
        dashboard_port=int(os.environ.get("DASHBOARD_PORT", "8000")),
    )
