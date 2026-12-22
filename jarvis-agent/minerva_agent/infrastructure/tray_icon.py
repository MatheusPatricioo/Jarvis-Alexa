import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)

ICON_SIZE = 64
# The dot in the icon's corner says what Minerva is doing (Open Ultron's tray does the same).
STATE_COLORS = {
    "idle": (63, 182, 242),
    "listening": (46, 204, 113),
    "thinking": (241, 196, 15),
    "speaking": (155, 220, 255),
    "executing": (155, 89, 182),
    "error": (231, 76, 60),
    "locked": (120, 120, 120),
    "muted": (120, 120, 120),
}


def load_icon_image(path: Path) -> Image.Image:
    """The tray picture from the avatar folder, or a plain blue dot when there is none."""
    if path.is_file():
        with Image.open(path) as picture:
            return picture.convert("RGBA").resize((ICON_SIZE, ICON_SIZE))
    image = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((6, 6, ICON_SIZE - 6, ICON_SIZE - 6), fill=(63, 182, 242))
    return image


def with_state_dot(image: Image.Image, state: str) -> Image.Image:
    """The tray picture with a colored dot in the lower right corner."""
    marked = image.copy()
    size = ICON_SIZE // 3
    corner = (ICON_SIZE - size - 1, ICON_SIZE - size - 1, ICON_SIZE - 1, ICON_SIZE - 1)
    draw = ImageDraw.Draw(marked)
    draw.ellipse(corner, fill=(*STATE_COLORS.get(state, STATE_COLORS["idle"]), 255))
    draw.ellipse(corner, outline=(0, 0, 0, 255), width=2)
    return marked


class TrayIcon:
    """The icon near the clock: Minerva keeps listening while it is there.

    Double-click (or "Mostrar avatar") shows the avatar; "Esconder avatar" hides it;
    "Avatar Studio" opens the editor; "Microfone mudo" stops listening until clicked again;
    "Sair" stops Minerva. Menu clicks run on their own thread: opening a window may wait for
    the browser.
    """

    def __init__(
        self,
        icon_path: Path,
        on_open: Callable[[], None],
        on_quit: Callable[[], None],
        on_hide: Callable[[], None] = lambda: None,
        on_studio: Callable[[], None] = lambda: None,
        muted: threading.Event | None = None,
    ) -> None:
        self._icon_path = icon_path
        self._on_open = on_open
        self._on_quit = on_quit
        self._on_hide = on_hide
        self._on_studio = on_studio
        self._muted = muted or threading.Event()
        self._picture: Image.Image | None = None
        self._state = "idle"
        self._icon: Any = None

    def notify(self, message: str) -> None:
        """A Windows notification from the tray; before the icon is up, only the log."""
        logger.info("notice: %s", message)
        if self._icon is not None:
            self._icon.notify(message, "Minerva")

    def show_state(self, state: str) -> None:
        """Recolors the dot; muted wins over every state."""
        shown = "muted" if self._muted.is_set() else state
        if shown == self._state or self._icon is None or self._picture is None:
            return
        self._state = shown
        self._icon.icon = with_state_dot(self._picture, shown)

    def quit(self) -> None:
        """ "Sair" without the menu ("Minerva, vai dormir")."""
        if self._icon is not None:
            self._icon.stop()
        self._on_quit()

    def run(self) -> None:
        """Blocks until "Sair"."""
        import pystray  # imported here: it reaches for the desktop as soon as it loads

        def quit_minerva(icon: pystray.Icon) -> None:
            icon.stop()
            self._on_quit()

        def later(action: Callable[[], None]) -> Callable[[], None]:
            return lambda: threading.Thread(target=action, daemon=True).start()

        def toggle_mute() -> None:
            if self._muted.is_set():
                self._muted.clear()
            else:
                self._muted.set()
            logger.info("microphone %s", "muted" if self._muted.is_set() else "on")
            self.show_state(self._state if self._state != "muted" else "idle")

        menu = pystray.Menu(
            pystray.MenuItem("Mostrar avatar", later(self._on_open), default=True),
            pystray.MenuItem("Esconder avatar", later(self._on_hide)),
            pystray.MenuItem("Avatar Studio", later(self._on_studio)),
            pystray.MenuItem("Microfone mudo", toggle_mute, checked=lambda _: self._muted.is_set()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair", quit_minerva),
        )
        self._picture = load_icon_image(self._icon_path)
        picture = with_state_dot(self._picture, self._state)
        self._icon = pystray.Icon("minerva", picture, "Minerva", menu)
        self._icon.run()
