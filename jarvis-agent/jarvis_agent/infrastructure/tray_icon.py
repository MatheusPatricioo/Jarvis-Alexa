import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)

ICON_SIZE = 64


def load_icon_image(path: Path) -> Image.Image:
    """The tray picture from the avatar folder, or a plain blue dot when there is none."""
    if path.is_file():
        with Image.open(path) as picture:
            return picture.convert("RGBA").resize((ICON_SIZE, ICON_SIZE))
    image = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((6, 6, ICON_SIZE - 6, ICON_SIZE - 6), fill=(63, 182, 242))
    return image


class TrayIcon:
    """The icon near the clock: Jarvis keeps listening while it is there.

    Double-click (or "Abrir Jarvis") opens the avatar window; "Sair" stops Jarvis.
    """

    def __init__(
        self,
        icon_path: Path,
        on_open: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._icon_path = icon_path
        self._on_open = on_open
        self._on_quit = on_quit
        self._icon: Any = None

    def notify(self, message: str) -> None:
        """A Windows notification from the tray; before the icon is up, only the log."""
        logger.info("notice: %s", message)
        if self._icon is not None:
            self._icon.notify(message, "Jarvis")

    def run(self) -> None:
        """Blocks until "Sair"."""
        import pystray  # imported here: it reaches for the desktop as soon as it loads

        def quit_jarvis(icon: pystray.Icon) -> None:
            icon.stop()
            self._on_quit()

        menu = pystray.Menu(
            pystray.MenuItem("Abrir Jarvis", lambda: self._on_open(), default=True),
            pystray.MenuItem("Sair", quit_jarvis),
        )
        self._icon = pystray.Icon("jarvis", load_icon_image(self._icon_path), "Jarvis", menu)
        self._icon.run()
