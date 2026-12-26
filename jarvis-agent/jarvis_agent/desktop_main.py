"""Jarvis as a desktop app: a tray icon that keeps the voice channel listening and shows
the avatar borderless on its monitor (monitor 2 by default), with the Avatar Studio a
click away.

Start it with Jarvis.cmd (no console window), or: python -m jarvis_agent.desktop_main
"""

import ctypes
import logging
import os
import sys
import threading
from datetime import UTC, datetime

from dotenv import load_dotenv

from jarvis_agent import __version__
from jarvis_agent.application.auto_update import CheckForUpdate
from jarvis_agent.composition import configure_logging, start_local_model
from jarvis_agent.domain.update import parse_version
from jarvis_agent.infrastructure.config import ConfigError, load_install_root
from jarvis_agent.infrastructure.github_releases import GitHubReleases
from jarvis_agent.infrastructure.tray_icon import TrayIcon
from jarvis_agent.infrastructure.version_folders import VersionFolders
from jarvis_agent.infrastructure.version_process import DESKTOP_MUTEX, report_started
from jarvis_agent.infrastructure.voice_config import load_voice_config
from jarvis_agent.infrastructure.windows_avatar_window import WindowsAvatarWindow
from jarvis_agent.infrastructure.windows_monitors import make_dpi_aware
from jarvis_agent.voice_main import build_voice_channel

logger = logging.getLogger(__name__)


ERROR_ALREADY_EXISTS = 183


def show_error(message: str) -> None:
    """Started without a console, so a bad setup must say so on screen."""
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, "Jarvis", 0x10)  # MB_ICONERROR
    else:
        print(message, file=sys.stderr)


def already_running() -> bool:
    """A second Jarvis would hear and run every phrase twice: only one per Windows session."""
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.windll.kernel32
    # The handle stays open for the life of the process; Windows frees the mutex on exit.
    kernel32.CreateMutexW(None, False, DESKTOP_MUTEX)
    return bool(kernel32.GetLastError() == ERROR_ALREADY_EXISTS)


def check_for_update() -> None:
    """Background thread of an installed Minerva (Minerva.cmd): a newer release is downloaded
    and checked now and starts next time. Any failure only reaches the log."""
    try:
        root = load_install_root(os.environ)
        if root is None:
            return
        releases = GitHubReleases()
        CheckForUpdate(
            parse_version(__version__),
            releases,
            releases,
            VersionFolders(root),
            lambda: datetime.now(UTC),
        ).run()
    except Exception:
        logger.exception("the update check failed; this version keeps running")


def main() -> None:
    if already_running():
        return
    load_dotenv()
    make_dpi_aware()
    try:
        config = load_voice_config(os.environ)
    except ConfigError as error:
        show_error(f"Jarvis não abriu: {error}.\nConfira o .env (veja o .env.example).")
        raise SystemExit(1) from error
    configure_logging(config.log_directory, "jarvis-desktop.log")
    # pythonw has no console: a crash anywhere must at least reach the log.
    sys.excepthook = lambda kind, error, trace: logger.critical(
        "Jarvis crashed", exc_info=(kind, error, trace)
    )
    threading.excepthook = lambda hook: logger.critical(
        "thread %s crashed",
        hook.thread.name if hook.thread else "?",
        exc_info=(hook.exc_type, hook.exc_value, hook.exc_traceback),  # type: ignore[arg-type]
    )
    logger.info("Jarvis started")
    start_local_model(config.ai)

    # The lambdas reach the window and the channel built below (late binding).
    def quit_jarvis() -> None:
        logger.info("quit (tray or voice)")
        window.close_all()
        channel.avatar_server.close()

    muted = threading.Event()
    tray = TrayIcon(
        config.avatar_directory / "icon.png",
        on_open=lambda: window.show(),
        on_quit=quit_jarvis,
        on_hide=lambda: window.hide(),
        on_studio=lambda: window.open_studio(),
        muted=muted,
    )
    try:
        channel = build_voice_channel(config, notifier=tray, quit_app=tray.quit, muted=muted)
    except ConfigError as error:
        show_error(f"Jarvis não abriu: {error}.")
        raise SystemExit(1) from error
    server = channel.avatar_server
    window = WindowsAvatarWindow(
        server.url,
        server.studio_url,
        config.avatar_browser_profile,
        config.avatar_monitor,
        server.active_screen,
    )
    server.window = window
    channel.start_background()
    report_started(os.environ, channel.notifier)
    threading.Thread(target=check_for_update, daemon=True, name="minerva-update").start()

    def listen() -> None:
        try:
            channel.listen()
        except Exception:
            logger.exception("the voice channel stopped")

    threading.Thread(target=listen, daemon=True, name="jarvis-voice").start()

    def color_tray() -> None:
        version = -1
        while True:
            version, frame = server.hub.wait_change(version, timeout_s=2.0)
            tray.show_state(str(frame.state))

    threading.Thread(target=color_tray, daemon=True, name="jarvis-tray-color").start()

    threading.Thread(target=window.show, daemon=True, name="jarvis-avatar-window").start()
    # The listening thread is a daemon: leaving the tray ends the whole app.
    tray.run()


if __name__ == "__main__":
    main()
