"""Every app on the Start menu (desktop programs, Store apps, Steam games, anti-cheat
clients...) as a catalog Minerva can open by name.

Windows' own list (Get-StartApps) is the source: an AppID opens through the shell exactly
like a click on the Start menu (shell:AppsFolder\\<AppID>), so Store apps, Steam games
(steam://rungameid/...) and programs all work the same way, and nothing is installed or
configured. apps.json still wins: names and paths the owner set by hand come first.
The list is kept in a JSON file on drive D and refreshed in the background at each start.
"""

import json
import logging
import os
import re
import subprocess
import threading
from collections.abc import Callable
from functools import cache
from pathlib import Path

from minerva_agent.infrastructure.json_app_catalog import JsonAppCatalog
from minerva_agent.infrastructure.subprocess_app_launcher import SHELL_PREFIX

logger = logging.getLogger(__name__)
# Not apps: links to web pages, uninstallers, read-me and help entries.
_NOT_AN_APP = re.compile(
    r"\b(?:uninstall|desinstalar|desinstala\w*|readme|leia ?me|help|ajuda|manual|"
    r"documentation|documentacao|website|release notes|license|licenca)\b",
    re.IGNORECASE,
)
# Windows' ids for the folders an AppID path may start with.
_FOLDER_IDS = {
    "{6D809377-6AF0-444B-8957-A3773F02200E}": "ProgramW6432",
    "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": "ProgramFiles(x86)",
    "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}": "SystemRoot\\System32",
    "{F38BF404-1D43-42F2-9305-67DE0B28FC23}": "SystemRoot",
    "{D65231B0-B2F1-4857-A4CE-A8E7C6EA7D27}": "SystemRoot\\SysWOW64",
}
_READ_COMMAND = (
    "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
    "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"
)
READ_TIMEOUT_S = 30
# Get-StartApps took ~0.7 s on the owner's PC; every five minutes costs nothing.
REFRESH_INTERVAL_S = 300
POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
INSTALLED_APPS_FILE = "installed-apps.json"
Reader = Callable[[], dict[str, str]]


def keep_app(name: str, app_id: str) -> bool:
    return (
        bool(name and app_id)
        and not app_id.startswith(("http", "::{"))
        and not (_NOT_AN_APP.search(name))
    )


def read_start_apps() -> dict[str, str]:
    """Start menu name -> AppID, from Windows itself."""
    output = subprocess.run(  # noqa: S603 - fixed command, no user input
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", _READ_COMMAND],
        capture_output=True,
        timeout=READ_TIMEOUT_S,
        check=True,
        # Minerva runs without a console: without this a PowerShell window flashes up
        # every refresh and steals the focus, also in the middle of a match.
        creationflags=NO_WINDOW,
    ).stdout.decode("utf-8")
    entries = json.loads(output or "[]")
    if isinstance(entries, dict):
        entries = [entries]
    return {
        str(e["Name"]).strip(): str(e["AppID"]).strip()
        for e in entries
        if isinstance(e, dict) and keep_app(str(e.get("Name", "")), str(e.get("AppID", "")))
    }


def program_path(app_id: str) -> str | None:
    """The .exe behind an AppID, when there is one (Store apps and games have none)."""
    path = app_id
    for folder_id, variable in _FOLDER_IDS.items():
        if app_id.upper().startswith(folder_id):
            base, _, rest = variable.partition("\\")
            root = os.environ.get(base, "")
            path = str(Path(root, rest, app_id[len(folder_id) :].lstrip("\\")))
            break
    candidate = Path(path)
    if candidate.suffix.lower() != ".exe" or not candidate.is_absolute():
        return None
    # Some shortcuts repeat the file name: "D:\\Godot.exe\\Godot.exe".
    for option in (candidate, candidate.parent):
        if option.suffix.lower() == ".exe" and option.is_file():
            return str(option)
    return None


class InstalledAppCatalog:
    """apps.json (name -> .exe) plus the Start menu (name -> AppID)."""

    def __init__(self, explicit: dict[str, str], installed: dict[str, str]) -> None:
        self._explicit = explicit
        self.update(installed)

    def update(self, installed: dict[str, str]) -> None:
        """A fresh Start menu list; swapped whole, so readers never see half of it."""
        self._installed = {k: v for k, v in installed.items() if k not in self._explicit}

    def app_names(self) -> list[str]:
        return sorted({*self._explicit, *self._installed})

    def find_executable(self, app_name: str) -> str | None:
        """What to launch: an .exe path, or shell:AppsFolder\\<AppID> for the Start menu."""
        if app_name in self._explicit:
            return self._explicit[app_name]
        app_id = self._installed.get(app_name)
        if not app_id:
            return None
        return program_path(app_id) or SHELL_PREFIX + app_id

    def find_program(self, app_name: str) -> str | None:
        """The app's .exe, needed to open it on a folder; None when it has no .exe."""
        if app_name in self._explicit:
            return self._explicit[app_name]
        app_id = self._installed.get(app_name)
        return program_path(app_id) if app_id else None


def load_installed_apps(cache_file: Path, read: Reader = read_start_apps) -> dict[str, str]:
    """The cached list at once; read fresh when there is none."""
    try:
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        if isinstance(cached, dict):
            return {str(k): str(v) for k, v in cached.items()}
    except (OSError, ValueError):
        pass
    return refresh_installed_apps(cache_file, read) or {}


def refresh_installed_apps(
    cache_file: Path, read: Reader = read_start_apps
) -> dict[str, str] | None:
    """Reads the Start menu and saves the list; None (and the old list kept) on failure."""
    try:
        apps = read()
    except (OSError, ValueError, subprocess.SubprocessError):
        logger.warning("could not list the installed apps", exc_info=True)
        return None
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(apps, ensure_ascii=False, indent=1), encoding="utf-8")
        temporary.replace(cache_file)
    except OSError:
        logger.warning("could not save the installed apps list", exc_info=True)
    return apps


def watch_installed_apps(
    catalog: InstalledAppCatalog, cache_file: Path, stop: threading.Event, interval_s: float
) -> None:
    """Re-reads the Start menu now and every `interval_s`, so an app installed while Minerva
    runs can be opened by name a few minutes later, without a restart."""
    while not stop.is_set():
        if (apps := refresh_installed_apps(cache_file)) is not None:
            catalog.update(apps)
        stop.wait(interval_s)


@cache
def build_app_catalog(apps_file: Path) -> InstalledAppCatalog:
    """apps.json plus the Start menu (cached next to apps.json, kept up to date in the
    background). One catalog per file, shared by opening and closing apps."""
    explicit = JsonAppCatalog.from_file(apps_file)
    paths = {name: explicit.find_executable(name) or "" for name in explicit.app_names()}
    cache_file = apps_file.with_name(INSTALLED_APPS_FILE)
    catalog = InstalledAppCatalog(paths, load_installed_apps(cache_file))
    threading.Thread(
        target=watch_installed_apps,
        args=(catalog, cache_file, threading.Event(), REFRESH_INTERVAL_S),
        daemon=True,
        name="minerva-apps",
    ).start()
    return catalog
