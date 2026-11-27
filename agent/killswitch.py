"""Kill switch: a STOP flag file checked between steps, plus signal
handlers so SIGINT/SIGTERM stop a run cleanly mid-flight.

Stopping is a normal outcome, not a crash: the run records a `stopped`
event in the trace and exits with code 3.
"""

from __future__ import annotations

import signal
import threading
from pathlib import Path

STOP_FILENAME = "STOP"
STOP_EXIT_CODE = 3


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
