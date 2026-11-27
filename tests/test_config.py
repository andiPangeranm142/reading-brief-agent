"""Unit tests for configuration: no .env still runs in mock mode,
invalid numbers fail loudly, empty env values fall back to defaults,
and .env never overrides a real environment variable. The temp root
is always a fresh directory, so the repo's own .env is never read."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.config import DEFAULT_MODELS, load_config


def _clean_env(**extra):
    """A patcher for os.environ: empty except the given variables."""
    return patch.dict(os.environ, extra, clear=True)


class TestLoadConfig(unittest.TestCase):
    def test_no_env_file_runs_in_mock_mode(self):
        with tempfile.TemporaryDirectory() as tmp, _clean_env():
            cfg = load_config(Path(tmp))
            self.assertEqual(cfg.openrouter_api_key, "")
            self.assertFalse(cfg.live_summaries)
            self.assertFalse(cfg.mock)
            self.assertEqual(cfg.categories, ["cs.AI", "cs.CL"])
            self.assertEqual(cfg.read_by_days, 7)
            self.assertEqual(cfg.max_papers_per_run, 5)
            self.assertEqual(cfg.dashboard_port, 8000)
            self.assertEqual(cfg.openrouter_models, list(DEFAULT_MODELS))
            self.assertEqual(cfg.keenable_mode, "off")
            self.assertFalse(cfg.keenable_enabled)

    def test_dotenv_key_is_loaded(self):
        with tempfile.TemporaryDirectory() as tmp, _clean_env():
            (Path(tmp) / ".env").write_text(
                "OPENROUTER_API_KEY=dotenv-key\n", encoding="utf-8"
            )
            cfg = load_config(Path(tmp))
            self.assertEqual(cfg.openrouter_api_key, "dotenv-key")
            self.assertTrue(cfg.live_summaries)

    def test_real_env_wins_over_dotenv(self):
        with tempfile.TemporaryDirectory() as tmp, _clean_env(
            OPENROUTER_API_KEY="env-key"
        ):
            (Path(tmp) / ".env").write_text(
                "OPENROUTER_API_KEY=dotenv-key\n", encoding="utf-8"
            )
            cfg = load_config(Path(tmp))
            self.assertEqual(cfg.openrouter_api_key, "env-key")

    def test_invalid_read_by_days_raises(self):
        with tempfile.TemporaryDirectory() as tmp, _clean_env(
            READ_BY_DAYS="abc"
        ):
            with self.assertRaises(ValueError):
                load_config(Path(tmp))

    def test_empty_category_list_falls_back_to_default(self):
        with tempfile.TemporaryDirectory() as tmp, _clean_env(
            ARXIV_CATEGORIES="   "
        ):
            cfg = load_config(Path(tmp))
            self.assertEqual(cfg.categories, ["cs.AI", "cs.CL"])

    def test_mock_env_flag_and_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            with _clean_env(
                OPENROUTER_API_KEY="some-key", AGENTWARE_MOCK="1"
            ):
                cfg = load_config(Path(tmp))
                self.assertTrue(cfg.mock)
                self.assertFalse(cfg.live_summaries)
            # An explicit override beats the env flag.
            with _clean_env(
                OPENROUTER_API_KEY="some-key", AGENTWARE_MOCK="1"
            ):
                cfg = load_config(Path(tmp), mock_override=False)
                self.assertFalse(cfg.mock)
                self.assertTrue(cfg.live_summaries)

    def test_keenable_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            with _clean_env():
                cfg = load_config(Path(tmp))
                self.assertEqual(cfg.keenable_mode, "off")
                self.assertFalse(cfg.keenable_enabled)
            with _clean_env(KEENABLE_KEYLESS="1"):
                cfg = load_config(Path(tmp))
                self.assertEqual(cfg.keenable_mode, "keyless")
                self.assertTrue(cfg.keenable_enabled)
            with _clean_env(KEENABLE_API_KEY="key-123"):
                cfg = load_config(Path(tmp))
                self.assertEqual(cfg.keenable_mode, "keyed")
                self.assertTrue(cfg.keenable_enabled)

    def test_openrouter_models_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            with _clean_env(OPENROUTER_MODELS="alpha, beta ,gamma"):
                cfg = load_config(Path(tmp))
                self.assertEqual(cfg.openrouter_models, ["alpha", "beta", "gamma"])
                self.assertEqual(cfg.openrouter_model, "alpha")
            with _clean_env(OPENROUTER_MODEL="single-model"):
                cfg = load_config(Path(tmp))
                self.assertEqual(cfg.openrouter_models, ["single-model"])
                self.assertEqual(cfg.openrouter_model, "single-model")


if __name__ == "__main__":
    unittest.main()
