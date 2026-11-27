"""Kill switch: a STOP flag file checked before every network call and
per paper in the loop, plus signal handlers so SIGINT/SIGTERM stop a
run cleanly mid-flight. A slow call is abandoned when stop is
requested — pending calls are cancelled, not finished.

Stopping is a normal outcome, not a crash: the run records a `stopped`
event in the trace and exits with code 3.
"""

from __future__ import annotations

import signal
import threading
from pathlib import Path

STOP_FILENAME = "STOP"
STOP_EXIT_CODE = 3


class Stopped(Exception):
    """Raised when a stop is requested while waiting on a slow call."""


class KillSwitch:
    def __init__(self, root: Path):
        self.root = root
        self.flag_path = root / STOP_FILENAME
        self._stop = threading.Event()
        self.reason: str | None = None
        self._installed = False

    def install_handlers(self) -> None:
        """Catch SIGINT/SIGTERM so a stop lands in the trace, not as a crash."""
        if self._installed:
            return
        self._installed = True

        def _handler(signum, _frame):
            self.request_stop(f"signal {signum} ({signal.Signals(signum).name})")

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, _handler)
            except (ValueError, OSError):
                # Not on the main thread (e.g. inside a test harness) — the
                # flag file still works, so stopping is not lost.
                pass

    def request_stop(self, reason: str) -> None:
        if not self._stop.is_set():
            self.reason = reason
        self._stop.set()

    def check(self) -> bool:
        """True when the run must stop now. Also picks up the flag file."""
        if self.flag_path.exists():
            self.request_stop("STOP flag file present")
        return self._stop.is_set()

    def call(self, fn, *args, **kwargs):
        """Run fn on a daemon thread; abandon it promptly on stop.

        A blocking network call cannot be interrupted from outside, so
        it runs on a daemon thread while this thread watches the stop
        state in short slices. If stop is requested, Stopped is raised
        right away and the run records `stopped` instead of waiting
        out the call. The abandoned thread is a daemon: it dies with
        the process, and nothing it returns is ever used.
        """
        if self.check():
            raise Stopped(self.reason or "stop requested")
        result: dict = {}

        def _target() -> None:
            try:
                result["value"] = fn(*args, **kwargs)
            except BaseException as exc:  # noqa: BLE001 - re-raised below
                result["error"] = exc

        worker = threading.Thread(target=_target, daemon=True)
        worker.start()
        while worker.is_alive():
            worker.join(timeout=0.2)
            if self.check():
                raise Stopped(self.reason or "stop requested")
        if "error" in result:
            raise result["error"]
        return result.get("value")

    def arm_flag(self, reason: str = "stopped via CLI") -> Path:
        """Write the STOP flag file (what the CLI and dashboard button do)."""
        self.flag_path.write_text(reason + "\n", encoding="utf-8")
        return self.flag_path

    def disarm_flag(self) -> None:
        try:
            self.flag_path.unlink()
        except FileNotFoundError:
            pass
        self._stop.clear()
        self.reason = None
