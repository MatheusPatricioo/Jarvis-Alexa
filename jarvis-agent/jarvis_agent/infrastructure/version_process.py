"""Starts one installed version of Minerva as its own process (pythonw, no console)."""

import ctypes
import logging
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Protocol

from jarvis_agent.application.ports import Notifier
from jarvis_agent.domain.update import Version, parse_version, update_notice
from jarvis_agent.infrastructure.version_folders import VersionFolders

logger = logging.getLogger(__name__)

# The desktop app holds this mutex while it runs (desktop_main.already_running).
DESKTOP_MUTEX = "Local\\JarvisDesktop"
SYNCHRONIZE = 0x00100000
HEALTH_FILE = "started.ok"
# What the launcher tells the version it starts.
HEALTH_VARIABLE = "MINERVA_HEALTH_FILE"
UPDATED_VARIABLE = "MINERVA_UPDATED_TO"
# Loading Whisper on a slow PC takes a while; past this a new version counts as not started.
TRIAL_TIMEOUT_S = 180.0
# Data the app keeps next to its code by default: kept in the install folder instead, so an
# update does not lose the voiceprint or the avatar presets.
DATA_DEFAULTS = {
    "VOICEPRINT_FILE": "voiceprint.json",
    "AVATAR_PRESETS_FILE": "avatar-presets.json",
    "AVATAR_BROWSER_PROFILE": ".avatar-browser",
    "AVATAR_EXPORTS_DIRECTORY": "avatar-exports",
}


def desktop_running() -> bool:
    """A Minerva already open: the launcher must not start (or judge) a second one."""
    if sys.platform != "win32":
        return False
    handle = ctypes.windll.kernel32.OpenMutexW(SYNCHRONIZE, False, DESKTOP_MUTEX)
    if handle:
        ctypes.windll.kernel32.CloseHandle(handle)
    return bool(handle)


def report_started(environment: Mapping[str, str], notifier: Notifier) -> None:
    """In the app, once it is up: tells the launcher it started, and the user after an update."""
    try:
        health = environment.get(HEALTH_VARIABLE)
        if health:
            Path(health).write_text("ok", encoding="utf-8")
        updated = environment.get(UPDATED_VARIABLE)
        if updated:
            notifier.notify(update_notice(parse_version(updated)))
    except (OSError, ValueError):
        logger.exception("could not report the start to the launcher")


class Process(Protocol):
    def poll(self) -> int | None: ...
    def kill(self) -> None: ...


def _popen(arguments: list[str], cwd: Path, env: dict[str, str]) -> Process:
    # Fixed interpreter and module; the folder comes from the install folder's pointer.
    return subprocess.Popen(arguments, cwd=cwd, env=env)  # noqa: S603


class SubprocessVersionStarter:
    def __init__(
        self,
        root: Path,
        environment: Mapping[str, str],
        python: str = sys.executable,
        popen: Callable[[list[str], Path, dict[str, str]], Process] = _popen,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        timeout_s: float = TRIAL_TIMEOUT_S,
    ) -> None:
        self._root = root
        self._environment = environment
        self._folders = VersionFolders(root)
        self._python = python
        self._popen = popen
        self._sleep = sleep
        self._clock = clock
        self._timeout_s = timeout_s

    def start(self, version: Version, trial: bool) -> bool:
        folder = self._folders.folder(version)
        health = self._root / HEALTH_FILE
        health.unlink(missing_ok=True)
        env = {
            **{name: str(self._root / file) for name, file in DATA_DEFAULTS.items()},
            **self._environment,
            "PYTHONPATH": str(folder),
        }
        if trial:
            env |= {HEALTH_VARIABLE: str(health), UPDATED_VARIABLE: str(version)}
        logger.info("starting %s%s", version, " (first run)" if trial else "")
        process = self._popen([self._python, "-m", "jarvis_agent.desktop_main"], folder, env)
        if not trial:
            return True
        deadline = self._clock() + self._timeout_s
        while self._clock() < deadline:
            if health.exists():
                return True
            if process.poll() is not None:
                logger.error("%s closed before it started", version)
                return False
            self._sleep(1.0)
        logger.error("%s did not start in %.0f s", version, self._timeout_s)
        process.kill()
        return False
