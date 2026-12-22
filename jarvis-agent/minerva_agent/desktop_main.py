"""Minerva as a desktop app: a tray icon that keeps the voice channel listening and shows
the avatar borderless on its monitor (monitor 2 by default), with the Avatar Studio a
click away.

Start it with Minerva.cmd (no console window), or: python -m minerva_agent.desktop_main
"""

import ctypes
import logging
import os
import sys
import threading

from dotenv import load_dotenv

from minerva_agent.composition import configure_logging, start_local_model
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.tray_icon import TrayIcon
from minerva_agent.infrastructure.voice_config import load_voice_config
from minerva_agent.infrastructure.windows_avatar_window import WindowsAvatarWindow
from minerva_agent.infrastructure.windows_monitors import make_dpi_aware
from minerva_agent.voice_main import build_voice_channel

logger = logging.getLogger(__name__)


ERROR_ALREADY_EXISTS = 183


def show_error(message: str) -> None:
    """Started without a console, so a bad setup must say so on screen."""
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, "Minerva", 0x10)  # MB_ICONERROR
    else:
        print(message, file=sys.stderr)


def already_running() -> bool:
    """A second Minerva would hear and run every phrase twice: only one per Windows session."""
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.windll.kernel32
    # The handle stays open for the life of the process; Windows frees the mutex on exit.
    kernel32.CreateMutexW(None, False, "Local\\MinervaDesktop")
    return bool(kernel32.GetLastError() == ERROR_ALREADY_EXISTS)


def main() -> None:
    if already_running():
        return
    load_dotenv()
    make_dpi_aware()
    try:
        config = load_voice_config(os.environ)
    except ConfigError as error:
        show_error(f"Minerva não abriu: {error}.\nConfira o .env (veja o .env.example).")
        raise SystemExit(1) from error
    configure_logging(config.log_directory, "minerva-desktop.log")
    # pythonw has no console: a crash anywhere must at least reach the log.
    sys.excepthook = lambda kind, error, trace: logger.critical(
        "Minerva crashed", exc_info=(kind, error, trace)
    )
    threading.excepthook = lambda hook: logger.critical(
        "thread %s crashed",
        hook.thread.name if hook.thread else "?",
        exc_info=(hook.exc_type, hook.exc_value, hook.exc_traceback),  # type: ignore[arg-type]
    )
    logger.info("Minerva started")
    start_local_model(config.ai)

    # The lambdas reach the window and the channel built below (late binding).
    def quit_minerva() -> None:
        logger.info("quit (tray or voice)")
        window.close_all()
        channel.avatar_server.close()

    muted = threading.Event()
    tray = TrayIcon(
        config.avatar_directory / "icon.png",
        on_open=lambda: window.show(),
        on_quit=quit_minerva,
        on_hide=lambda: window.hide(),
        on_studio=lambda: window.open_studio(),
        muted=muted,
    )
    try:
        channel = build_voice_channel(config, notifier=tray, quit_app=tray.quit, muted=muted)
    except ConfigError as error:
        show_error(f"Minerva não abriu: {error}.")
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

    def listen() -> None:
        try:
            channel.listen()
        except Exception:
            logger.exception("the voice channel stopped")

    threading.Thread(target=listen, daemon=True, name="minerva-voice").start()

    def color_tray() -> None:
        version = -1
        while True:
            version, frame = server.hub.wait_change(version, timeout_s=2.0)
            tray.show_state(str(frame.state))

    threading.Thread(target=color_tray, daemon=True, name="minerva-tray-color").start()

    threading.Thread(target=window.show, daemon=True, name="minerva-avatar-window").start()
    # The listening thread is a daemon: leaving the tray ends the whole app.
    tray.run()


if __name__ == "__main__":
    main()
