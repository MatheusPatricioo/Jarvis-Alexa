import os
import subprocess
import webbrowser
from collections.abc import Callable, Sequence
from pathlib import Path


def installed_browsers() -> list[Path]:
    """Edge first (it ships with Windows), then Chrome, in their usual install places."""
    roots = [os.environ.get(name, "") for name in ("PROGRAMFILES(X86)", "PROGRAMFILES")]
    local = os.environ.get("LOCALAPPDATA", "")
    return [
        *(Path(root, "Microsoft/Edge/Application/msedge.exe") for root in roots if root),
        *(Path(root, "Google/Chrome/Application/chrome.exe") for root in roots if root),
        *([Path(local, "Google/Chrome/Application/chrome.exe")] if local else []),
    ]


class BrowserAppWindow:
    """Opens a local page as its own window: no tabs, no address bar, like an app.

    Uses the browser's app mode; without Edge or Chrome it opens a normal browser tab.
    shortcut: opening twice gives two windows; find and raise the open one if that annoys.
    """

    def __init__(
        self,
        url: str,
        browsers: Sequence[Path] | None = None,
        launch: Callable[[list[str]], object] = subprocess.Popen,
        open_tab: Callable[[str], object] = webbrowser.open,
        size: tuple[int, int] = (520, 640),
    ) -> None:
        self._url = url
        self._browsers = installed_browsers() if browsers is None else browsers
        self._launch = launch
        self._open_tab = open_tab
        self._size = size

    def open(self) -> None:
        browser = next((path for path in self._browsers if path.is_file()), None)
        if browser is None:
            self._open_tab(self._url)
            return
        width, height = self._size
        self._launch([str(browser), f"--app={self._url}", f"--window-size={width},{height}"])
