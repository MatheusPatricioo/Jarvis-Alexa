"""Jarvis as a desktop app: a tray icon that keeps the voice channel listening and opens
the avatar in its own window.

Start it with Jarvis.cmd (no console window), or: python -m jarvis_agent.desktop_main
"""

import ctypes
import logging
import os
import sys
import threading

from dotenv import load_dotenv

from jarvis_agent.composition import configure_logging, start_local_model
from jarvis_agent.infrastructure.app_window import BrowserAppWindow
from jarvis_agent.infrastructure.config import ConfigError
from jarvis_agent.infrastructure.tray_icon import TrayIcon
from jarvis_agent.infrastructure.voice_config import load_voice_config
from jarvis_agent.voice_main import build_voice_channel

logger = logging.getLogger(__name__)


def show_error(message: str) -> None:
    """Started without a console, so a bad setup must say so on screen."""
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, message, "Jarvis", 0x10)  # MB_ICONERROR
    else:
        print(message, file=sys.stderr)


def main() -> None:
    load_dotenv()
    try:
        config = load_voice_config(os.environ)
    except ConfigError as error:
        show_error(f"Jarvis não abriu: {error}.\nConfira o .env (veja o .env.example).")
        raise SystemExit(1) from error
    configure_logging(config.log_directory, "jarvis-desktop.log")
    start_local_model(config.ai)

    # The lambdas reach the window and the channel built below (late binding).
    tray = TrayIcon(
        config.avatar_directory / "icon.png",
        lambda: window.open(),
        lambda: channel.avatar_server.close(),
    )
    try:
        channel = build_voice_channel(config, notifier=tray)
    except ConfigError as error:
        show_error(f"Jarvis não abriu: {error}.")
        raise SystemExit(1) from error
    channel.start_background()

    def listen() -> None:
        try:
            channel.listen()
        except Exception:
            logger.exception("the voice channel stopped")

    threading.Thread(target=listen, daemon=True, name="jarvis-voice").start()

    window = BrowserAppWindow(channel.avatar_server.url)
    window.open()
    # The listening thread is a daemon: leaving the tray ends the whole app.
    tray.run()


if __name__ == "__main__":
    main()
