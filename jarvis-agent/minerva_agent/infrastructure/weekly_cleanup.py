"""The weekly 'otimizar o PC': every Thursday at 2 a.m., without asking.

First the security scan, which only writes its report (nothing is disabled or deleted:
that stays the owner's choice), then the cleanup.

The owner authorized this scheduled run to skip "confirma?" (the spoken command still asks);
it deletes the same things only: temporary files, caches and recycle bin items, all over a day
old. If he is using the PC (any input in the last IDLE_S) or CS2 is open, it tries again an
hour later, until he stops. If the PC is off or asleep at 2 a.m., that week is skipped.
"""

import ctypes
import json
import logging
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from minerva_agent.application.actions.optimize_pc import PcCleaner, spoken_size
from minerva_agent.infrastructure.game_watcher import running_process_names

logger = logging.getLogger(__name__)
actions = logging.getLogger("minerva_agent.actions")

WEEKLY_CLEANUP_FILE = "weekly-cleanup.json"
THURSDAY = 3
HOUR = 2
# The slot counts only when Minerva is awake in its first minutes (the check runs every minute).
SLOT_MINUTES = 5
IDLE_S = 10 * 60
RETRY = timedelta(hours=1)
CHECK_EVERY_S = 60.0


def seconds_since_input() -> float:
    if sys.platform != "win32":
        return float("inf")

    class _LastInput(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    info = _LastInput(ctypes.sizeof(_LastInput), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    ticks = int(ctypes.windll.kernel32.GetTickCount()) & 0xFFFFFFFF
    return float(((ticks - info.dwTime) & 0xFFFFFFFF) / 1000)


def owner_busy() -> bool:
    return seconds_since_input() < IDLE_S or "cs2.exe" in running_process_names()


class WeeklyCleanup:
    def __init__(
        self,
        cleaner: PcCleaner,
        state_file: Path,
        busy: Callable[[], bool] = owner_busy,
        now: Callable[[], datetime] = datetime.now,
        scan: Callable[[], str] | None = None,
    ) -> None:
        """`scan` runs first and only reports (what to do about a finding is the owner's
        choice, later); it returns its summary."""
        self._scan = scan
        self._cleaner = cleaner
        self._state_file = state_file
        self._busy = busy
        self._now = now
        # shortcut: a pending run lives in memory only, so a Minerva restart while it waits
        # skips that week; keep it in the state file if that ever matters.
        self._next_try: datetime | None = None

    def tick(self) -> None:
        now = self._now()
        year, week_number, _ = now.isocalendar()
        week = f"{year}-W{week_number:02d}"
        in_slot = now.weekday() == THURSDAY and now.hour == HOUR and now.minute < SLOT_MINUTES
        if in_slot and self._next_try is None and self._done_week() != week:
            self._next_try = now
        if self._next_try is None or now < self._next_try:
            return
        if self._busy():
            self._next_try = now + RETRY
            logger.info("weekly cleanup: the PC is in use, trying again at %s", self._next_try)
            return
        self._next_try = None
        if self._scan is not None:
            try:
                actions.info("weekly scan (only reported, nothing changed): %s", self._scan())
            except OSError:
                logger.warning("weekly scan failed; cleaning anyway", exc_info=True)
        try:
            freed = self._cleaner.clean()
        except OSError:
            logger.warning("weekly cleanup failed", exc_info=True)
            return
        self._save_week(week)
        actions.info("weekly cleanup (scheduled, authorized without asking): %s freed", spoken_size(freed))

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="weekly-cleanup").start()

    def _run(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:
                logger.exception("weekly cleanup check failed")
            time.sleep(CHECK_EVERY_S)

    def _done_week(self) -> str | None:
        try:
            value = json.loads(self._state_file.read_text(encoding="utf-8")).get("done_week")
        except (OSError, ValueError):
            return None
        return value if isinstance(value, str) else None

    def _save_week(self, week: str) -> None:
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        self._state_file.write_text(json.dumps({"done_week": week}), encoding="utf-8")
