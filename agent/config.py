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


DEFAULT_MODELS = [
    # Free tier, verified live 28 Nov 2026. Gemma's shared pool was
    # rate-limited that morning, so it sits last as a spare.
    "baidu/ernie-5.5-flash-preview:free",
    "recursive/flint-v1.0:free",
    "google/gemma-4-26b-a4b-it:free",
]


@dataclass
class Config:
    openrouter_api_key: str = ""
    openrouter_model: str = DEFAULT_MODELS[0]
    openrouter_models: list = field(default_factory=lambda: list(DEFAULT_MODELS))
    keenable_api_key: str = ""
    keenable_keyless: bool = False
    mock: bool = False
    categories: list = field(default_factory=lambda: ["cs.AI", "cs.CL"])
    max_papers_per_run: int = 5
    read_by_days: int = 7
    dashboard_port: int = 8000

    @property
    def live_summaries(self) -> bool:
        """True only when a key is present and mock mode is off."""
        return bool(self.openrouter_api_key) and not self.mock

    @property
    def keenable_enabled(self) -> bool:
        """Second source on when a key is set, or keyless is opted in.
        Keyless queries are logged by Keenable, so it is never silent."""
        return bool(self.keenable_api_key) or self.keenable_keyless

    @property
    def keenable_mode(self) -> str:
        if self.keenable_api_key:
            return "keyed"
        return "keyless" if self.keenable_keyless else "off"


def load_config(root: Path = ROOT, mock_override: bool | None = None) -> Config:
    _load_dotenv(root / ".env")
    mock_env = os.environ.get("AGENTWARE_MOCK", "").strip() == "1"
    mock = mock_override if mock_override is not None else mock_env
    categories = [
        c.strip()
        for c in os.environ.get("ARXIV_CATEGORIES", "cs.AI,cs.CL").split(",")
        if c.strip()
    ]
    models = [
        m.strip()
        for m in os.environ.get("OPENROUTER_MODELS", "").split(",")
        if m.strip()
    ]
    if not models:
        single = os.environ.get("OPENROUTER_MODEL", "").strip()
        models = [single] if single else list(DEFAULT_MODELS)
    return Config(
        openrouter_api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        openrouter_model=models[0],
        openrouter_models=models,
        keenable_api_key=os.environ.get("KEENABLE_API_KEY", "").strip(),
        keenable_keyless=os.environ.get("KEENABLE_KEYLESS", "").strip() == "1",
        mock=mock,
        categories=categories or ["cs.AI", "cs.CL"],
        max_papers_per_run=int(os.environ.get("MAX_PAPERS_PER_RUN", "5")),
        read_by_days=int(os.environ.get("READ_BY_DAYS", "7")),
        dashboard_port=int(os.environ.get("DASHBOARD_PORT", "8000")),
    )
