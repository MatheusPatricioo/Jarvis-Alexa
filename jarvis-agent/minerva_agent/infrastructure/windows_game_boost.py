"""The owner's rule while Counter-Strike 2 runs: the PC is tuned for the game.

When cs2.exe opens: background apps that have no business running during a match are closed
(and closed again if one starts during the match), the power plan goes to High performance
and cs2.exe gets high priority. When it closes: the power plan the PC had comes back (the
priority went away with the process). Minerva itself lets the GPU go (watch_games).

Only the names in BACKGROUND_APPS are ever closed; PROTECTED lists what must never be,
and a test checks the two lists never meet.
"""

import ctypes
import json
import logging
import re
import subprocess
from collections.abc import Callable, Collection
from pathlib import Path

logger = logging.getLogger(__name__)

GAME = "cs2.exe"
BACKGROUND_APPS: frozenset[str] = frozenset({
    # Riot (the client and its games; not Vanguard, which is an anti-cheat)
    "riotclientservices.exe", "riotclientux.exe", "riotclientuxrender.exe",
    "riotclientcrashhandler.exe", "riot client.exe", "leagueclient.exe",
    "leagueclientux.exe", "leagueclientuxrender.exe", "valorant.exe",
    "valorant-win64-shipping.exe",
    "spotify.exe",
    "googledrivefs.exe",
    "ollama.exe", "ollama app.exe", "ollama_llama_server.exe",
    # The same kind: sync clients and other launchers left open in the background
    "onedrive.exe", "epicgameslauncher.exe", "eadesktop.exe", "battle.net.exe",
    "wallpaper32.exe", "wallpaper64.exe",
})
PROTECTED: frozenset[str] = frozenset({
    GAME, "csgo.exe",
    "steam.exe", "steamwebhelper.exe", "steamservice.exe", "gameoverlayui.exe",
    "discord.exe",
    "faceit.exe", "faceitclient.exe", "faceitservice.exe", "faceit-launcher.exe", "gcac.exe",
    "vgc.exe", "vgtray.exe", "vgk.sys",
    "msmpeng.exe", "nissrv.exe", "securityhealthsystray.exe", "securityhealthservice.exe",
    "explorer.exe", "dwm.exe", "csrss.exe", "winlogon.exe", "services.exe", "lsass.exe",
    "svchost.exe", "system", "smss.exe", "wininit.exe", "fontdrvhost.exe", "audiodg.exe",
    "nvcontainer.exe", "nvdisplay.container.exe", "rtkauduservice64.exe",
    "pythonw.exe", "python.exe",  # Minerva herself
})
HIGH_PERFORMANCE = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
POWERCFG = r"C:\Windows\System32\powercfg.exe"
TASKKILL = r"C:\Windows\System32\taskkill.exe"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
HIGH_PRIORITY_CLASS = 0x80
_PROCESS_SET_INFORMATION = 0x0200
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

Runner = Callable[[list[str]], subprocess.CompletedProcess[bytes]]


def _run(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
    # Fixed executables and names from the lists above only; no window, no focus taken.
    return subprocess.run(  # noqa: S603
        arguments, capture_output=True, check=False, timeout=20, creationflags=NO_WINDOW
    )


def to_close(running: Collection[str]) -> list[str]:
    """The running background apps to close, never a protected one."""
    return sorted(name for name in running if name in BACKGROUND_APPS and name not in PROTECTED)


class GameBoost:
    """start() when cs2.exe opens, keep() every check while it runs, stop() when it closes.
    The power plan to restore is kept in a file, so a Minerva restarted mid-match still
    puts it back."""

    def __init__(
        self,
        state_file: Path,
        running: Callable[[], set[str]],
        game_pids: Callable[[], list[int]],
        runner: Runner = _run,
        set_priority: Callable[[int], bool] | None = None,
    ) -> None:
        self._state_file = state_file
        self._running = running
        self._game_pids = game_pids
        self._runner = runner
        self._set_priority = set_priority or _set_high_priority
        self._boosted_pids: set[int] = set()

    def start(self) -> None:
        self.keep()
        self._high_performance()

    def keep(self) -> None:
        """Closes what reopened during the match and raises a new cs2.exe's priority."""
        closing = to_close(self._running())
        for name in closing:
            result = self._runner([TASKKILL, "/IM", name, "/T", "/F"])
            logger.info("game mode closed %s (code %s)", name, result.returncode)
        for pid in self._game_pids():
            if pid not in self._boosted_pids and self._set_priority(pid):
                self._boosted_pids.add(pid)
                logger.info("game mode: cs2.exe (%s) at high priority", pid)

    def stop(self) -> None:
        self._boosted_pids.clear()
        previous = self._saved_plan()
        if previous is None:
            return
        result = self._runner([POWERCFG, "/setactive", previous])
        logger.info("game over: power plan %s back (code %s)", previous, result.returncode)
        if result.returncode == 0:
            self._state_file.unlink(missing_ok=True)

    def _high_performance(self) -> None:
        current = self._active_plan()
        if current is None or current == HIGH_PERFORMANCE:
            return
        if self._saved_plan() is None:
            self._state_file.parent.mkdir(parents=True, exist_ok=True)
            self._state_file.write_text(json.dumps({"power_plan": current}), encoding="utf-8")
        result = self._runner([POWERCFG, "/setactive", HIGH_PERFORMANCE])
        logger.info("game mode: High performance power plan (code %s)", result.returncode)

    def _active_plan(self) -> str | None:
        result = self._runner([POWERCFG, "/getactivescheme"])
        found = _GUID.search(result.stdout.decode("oem", errors="replace"))
        return found.group(0).lower() if result.returncode == 0 and found else None

    def _saved_plan(self) -> str | None:
        try:
            plan = json.loads(self._state_file.read_text(encoding="utf-8")).get("power_plan")
        except (OSError, ValueError):
            return None
        return plan if isinstance(plan, str) and _GUID.fullmatch(plan) else None


def _set_high_priority(pid: int) -> bool:
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(
        _PROCESS_SET_INFORMATION | _PROCESS_QUERY_LIMITED_INFORMATION, False, pid
    )
    if not handle:
        return False
    try:
        return bool(kernel32.SetPriorityClass(handle, HIGH_PRIORITY_CLASS))
    finally:
        kernel32.CloseHandle(handle)
