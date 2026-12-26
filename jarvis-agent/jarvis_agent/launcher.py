"""Starts the installed Minerva: a new version first if one was downloaded, the previous one
again if the new one does not start. Minerva.cmd runs it from the current version.

Layout and pointer files: jarvis_agent/infrastructure/version_folders.py.
"""

import ctypes
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from jarvis_agent.application.auto_update import LaunchVersion
from jarvis_agent.infrastructure.config import ConfigError, load_install_root
from jarvis_agent.infrastructure.version_folders import VersionFolders
from jarvis_agent.infrastructure.version_process import SubprocessVersionStarter, desktop_running

logger = logging.getLogger(__name__)


def _show_error(message: str) -> None:
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, "Minerva", 0x10)  # MB_ICONERROR
    else:
        print(message, file=sys.stderr)


def main() -> None:
    if desktop_running():
        return
    try:
        root = load_install_root(os.environ)
    except ConfigError as error:
        _show_error(f"Minerva não abriu: {error}.")
        raise SystemExit(1) from error
    if root is None:
        _show_error("Minerva não abriu: abra pelo Minerva.cmd da pasta de instalação.")
        raise SystemExit(1)
    load_dotenv(root / ".env")
    log_directory = Path(os.environ.get("LOG_DIRECTORY") or root / "logs")
    log_directory.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_directory / "minerva-launcher.log", encoding="utf-8")],
    )
    try:
        LaunchVersion(VersionFolders(root), SubprocessVersionStarter(root, os.environ)).run()
    except Exception:
        logger.exception("the launcher failed")
        _show_error("Minerva não abriu; veja minerva-launcher.log na pasta de logs.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
