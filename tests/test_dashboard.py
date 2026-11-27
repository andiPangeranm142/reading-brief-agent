"""Unit tests for the dashboard generator: it renders on a fresh
directory with no run at all, and it shows a finished run with its
brief. No server is started here — generate() only writes the HTML.

The stop-button tests do start a real server: serve() on a random
port in a daemon thread, then real HTTP calls against it."""

import http.client
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent.dashboard import generate, serve


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_up(port: int, timeout: float = 5.0) -> bytes:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/", timeout=1
            ) as resp:
                if resp.status == 200:
                    return resp.read()
        except Exception:
            time.sleep(0.1)
    raise AssertionError("dashboard did not come up")


class TestGenerate(unittest.TestCase):
    def test_generate_on_fresh_dir_renders_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = generate(root)
            self.assertEqual(path, root / "dashboard" / "index.html")
            html = path.read_text(encoding="utf-8")
            self.assertIn("Reading Brief Agent", html)
            self.assertIn("No run yet", html)
            for section in (
                "Latest run",
                "Sources &amp; engine",
                "Latest briefs",
                "This week",
                "Reading queue",
                "Deadlines",
                "Trap Pack",
                "Trace",
                "Stop the agent",
            ):
                self.assertIn(section, html)
            self.assertIn('http-equiv="refresh"', html)

    def test_generate_with_finished_run_shows_brief_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            traces_dir = root / "traces"
            traces_dir.mkdir(parents=True)
            events = [
                {"ts": "2026-11-28T03:00:00+00:00", "run_id": "abc123",
                 "event": "run-start", "engine": "mock",
                 "model": "mock-extractive-v1"},
                {"ts": "2026-11-28T03:00:01+00:00", "run_id": "abc123",
                 "event": "paper-fetched", "arxiv_id": "2611.25583"},
                {"ts": "2026-11-28T03:00:02+00:00", "run_id": "abc123",
                 "event": "summarised", "arxiv_id": "2611.25583",
                 "engine": "mock",
                 "usage": {"total_tokens": 100, "cost": 0}},
                {"ts": "2026-11-28T03:00:03+00:00", "run_id": "abc123",
                 "event": "brief-filed", "arxiv_id": "2611.25583"},
                {"ts": "2026-11-28T03:00:04+00:00", "run_id": "abc123",
                 "event": "run-end", "outcome": "ok", "filed": 1},
            ]
            (traces_dir / "abc123.jsonl").write_text(
                "\n".join(json.dumps(e) for e in events), encoding="utf-8"
            )
            briefs_dir = root / "briefs"
            briefs_dir.mkdir(parents=True)
            (briefs_dir / "2611.25583.json").write_text(
                json.dumps({
                    "arxiv_id": "2611.25583",
                    "title": "DriftGuard",
                    "url": "https://arxiv.org/abs/2611.25583",
                    "read_by": "2026-11-26",
                    "engine": "mock",
                    "summary": {"what_it_does": "Detects memory drift."},
                }),
                encoding="utf-8",
            )
            path = generate(root)
            html = path.read_text(encoding="utf-8")
            self.assertIn("Finished", html)
            self.assertIn("DriftGuard", html)
            self.assertIn("Latest step", html)
            self.assertIn("Tokens so far", html)
            self.assertIn("100", html)


class TestServe(unittest.TestCase):
    def test_stop_button_writes_flag_and_page_shows_stopped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            port = _free_port()
            thread = threading.Thread(
                target=serve, args=(root, port), daemon=True
            )
            thread.start()
            first = _wait_up(port)
            self.assertIn(b"Reading Brief Agent", first)
            self.assertIn(b"Stop the agent", first)
            self.assertFalse((root / "STOP").exists())

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("POST", "/stop")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 303)
            self.assertEqual(resp.getheader("Location"), "/")
            resp.read()
            conn.close()

            self.assertTrue((root / "STOP").exists())
            self.assertEqual(
                (root / "STOP").read_text(encoding="utf-8"),
                "stopped from dashboard\n",
            )
            after = _wait_up(port)
            self.assertIn(b"Agent <b>Stopped</b>", after)

    def test_get_serves_dashboard_and_unknown_paths_404(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            port = _free_port()
            thread = threading.Thread(
                target=serve, args=(root, port), daemon=True
            )
            thread.start()
            _wait_up(port)
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            self.assertIn("text/html", resp.getheader("Content-Type"))
            self.assertIn(b"Reading Brief Agent", resp.read())
            conn.request("GET", "/nope")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 404)
            resp.read()
            conn.request("POST", "/other")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 404)
            resp.read()
            conn.close()


if __name__ == "__main__":
    unittest.main()
