import tempfile
import unittest
from pathlib import Path

from jarvis_agent.infrastructure.app_window import BrowserAppWindow


class BrowserAppWindowTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.launched: list[list[str]] = []
        self.tabs: list[str] = []

    def window(self, browsers: list[Path]) -> BrowserAppWindow:
        return BrowserAppWindow(
            "http://127.0.0.1:8766/", browsers, self.launched.append, self.tabs.append
        )

    def test_opens_the_first_installed_browser_in_app_mode(self) -> None:
        chrome = self.folder / "chrome.exe"
        chrome.write_bytes(b"")

        self.window([self.folder / "msedge.exe", chrome]).open()

        self.assertEqual(
            [[str(chrome), "--app=http://127.0.0.1:8766/", "--window-size=520,640"]],
            self.launched,
        )
        self.assertEqual([], self.tabs)

    def test_falls_back_to_a_browser_tab(self) -> None:
        self.window([self.folder / "msedge.exe"]).open()

        self.assertEqual([], self.launched)
        self.assertEqual(["http://127.0.0.1:8766/"], self.tabs)
