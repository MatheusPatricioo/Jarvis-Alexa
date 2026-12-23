import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from minerva_agent.infrastructure.weekly_cleanup import WeeklyCleanup
from minerva_agent.infrastructure.windows_game_boost import (
    BACKGROUND_APPS,
    HIGH_PERFORMANCE,
    POWERCFG,
    PROTECTED,
    TASKKILL,
    GameBoost,
    to_close,
)

BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"


class FakeWindows:
    def __init__(self, running: set[str]) -> None:
        self.running = running
        self.plan = BALANCED
        self.calls: list[list[str]] = []
        self.priorities: list[int] = []

    def run(self, arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
        self.calls.append(arguments)
        out = b""
        if arguments == [POWERCFG, "/getactivescheme"]:
            out = f"Power Scheme GUID: {self.plan}  (Balanced)".encode()
        elif arguments[:2] == [POWERCFG, "/setactive"]:
            self.plan = arguments[2]
        elif arguments[0] == TASKKILL:
            self.running.discard(arguments[2])
        return subprocess.CompletedProcess(arguments, 0, out, b"")

    def boost(self, state: Path) -> GameBoost:
        return GameBoost(state, lambda: set(self.running), lambda: [4242], self.run, self._priority)

    def _priority(self, pid: int) -> bool:
        self.priorities.append(pid)
        return True


class GameBoostTest(unittest.TestCase):
    def test_never_closes_what_must_stay_open(self) -> None:
        self.assertEqual(set(), BACKGROUND_APPS & PROTECTED)
        running = {"cs2.exe", "steam.exe", "discord.exe", "faceitclient.exe", "vgc.exe", "spotify.exe"}
        self.assertEqual(["spotify.exe"], to_close(running))

    def test_a_match_closes_background_apps_boosts_and_puts_the_plan_back(self) -> None:
        windows = FakeWindows({"cs2.exe", "spotify.exe", "googledrivefs.exe", "ollama.exe", "steam.exe"})
        with tempfile.TemporaryDirectory() as work:
            state = Path(work, "game-boost.json")
            boost = windows.boost(state)

            boost.start()
            self.assertEqual({"cs2.exe", "steam.exe"}, windows.running)
            self.assertEqual(HIGH_PERFORMANCE, windows.plan)
            self.assertEqual([4242], windows.priorities)

            windows.running.add("riotclientservices.exe")  # started during the match
            boost.keep()
            self.assertNotIn("riotclientservices.exe", windows.running)
            self.assertEqual([4242], windows.priorities)  # the same cs2.exe is not raised twice

            # A Minerva restarted mid-match still knows the plan to put back.
            windows.boost(state).stop()
            self.assertEqual(BALANCED, windows.plan)
            self.assertFalse(state.exists())


class Clock:
    def __init__(self, start: datetime) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now


class CountingCleaner:
    def __init__(self) -> None:
        self.runs = 0

    def measure(self) -> object:
        raise AssertionError("the scheduled run does not measure or ask")

    def clean(self) -> int:
        self.runs += 1
        return 1024**2


THURSDAY_2AM = datetime(2026, 12, 24, 2, 0)


class WeeklyCleanupTest(unittest.TestCase):
    def test_waits_hour_by_hour_while_the_pc_is_in_use_then_cleans_once(self) -> None:
        clock, cleaner, busy = Clock(THURSDAY_2AM), CountingCleaner(), [True, True, False]
        with tempfile.TemporaryDirectory() as work:
            weekly = WeeklyCleanup(cleaner, Path(work, "w.json"), lambda: busy.pop(0), clock)  # type: ignore[arg-type]

            weekly.tick()  # 02:00, in use
            clock.now += timedelta(minutes=30)
            weekly.tick()  # 02:30: not an hour yet, nothing asked
            clock.now = THURSDAY_2AM + timedelta(hours=1)
            weekly.tick()  # 03:00, still in use
            clock.now = THURSDAY_2AM + timedelta(hours=2)
            weekly.tick()  # 04:00, free: cleans
            clock.now = THURSDAY_2AM + timedelta(hours=2, minutes=1)
            weekly.tick()

            self.assertEqual(1, cleaner.runs)
            self.assertEqual([], busy)

            # The same Thursday's slot again (a restart at 02:01) does not clean twice.
            again = WeeklyCleanup(cleaner, Path(work, "w.json"), lambda: False, Clock(THURSDAY_2AM + timedelta(minutes=1)))  # type: ignore[arg-type]
            again.tick()
            self.assertEqual(1, cleaner.runs)

    def test_the_scan_reports_first_then_the_cleanup_runs_even_if_the_scan_fails(self) -> None:
        cleaner, steps = CountingCleaner(), []

        def failing_scan() -> str:
            steps.append(("scan", cleaner.runs))
            raise OSError("powershell fora")

        with tempfile.TemporaryDirectory() as work:
            weekly = WeeklyCleanup(cleaner, Path(work, "w.json"), lambda: False, Clock(THURSDAY_2AM), scan=failing_scan)  # type: ignore[arg-type]
            weekly.tick()

        self.assertEqual(([("scan", 0)], 1), (steps, cleaner.runs))

    def test_a_pc_off_at_2am_skips_the_week(self) -> None:
        cleaner = CountingCleaner()
        with tempfile.TemporaryDirectory() as work:
            clock = Clock(THURSDAY_2AM + timedelta(hours=7))  # turned on at 9 a.m.
            weekly = WeeklyCleanup(cleaner, Path(work, "w.json"), lambda: False, clock)  # type: ignore[arg-type]
            weekly.tick()
            clock.now = datetime(2026, 12, 25, 2, 0)  # Friday 2 a.m.
            weekly.tick()

        self.assertEqual(0, cleaner.runs)
