import subprocess
import sys
import unittest
from pathlib import Path

from minerva_agent.domain.errors import AppCloseError, UrlOpenError
from minerva_agent.infrastructure.taskkill_app_closer import TASKKILL, TaskkillAppCloser
from minerva_agent.infrastructure.windows_known_folders import (
    WindowsFolderOpener,
    known_folder_path,
)


class WindowsFolderOpenerTest(unittest.TestCase):
    def test_opens_the_resolved_path(self) -> None:
        started: list[str] = []
        opener = WindowsFolderOpener(lambda folder: f"D:/{folder}", started.append)

        self.assertEqual("D:/music", opener.open("music"))
        self.assertEqual(["D:/music"], started)

    def test_os_error_becomes_url_open_error(self) -> None:
        def missing(folder: str) -> str:
            raise OSError("no such folder")

        with self.assertRaises(UrlOpenError):
            WindowsFolderOpener(missing, print).open("music")

    @unittest.skipUnless(sys.platform == "win32", "Windows API")
    def test_real_known_folders_exist(self) -> None:
        for folder in ("downloads", "documents", "desktop", "pictures", "music", "videos"):
            with self.subTest(folder):
                self.assertTrue(Path(known_folder_path(folder)).is_dir())


class TaskkillAppCloserTest(unittest.TestCase):
    def closer(self, code: int, stderr: bytes = b"") -> tuple[TaskkillAppCloser, list[list[str]]]:
        calls: list[list[str]] = []

        def run(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
            calls.append(arguments)
            return subprocess.CompletedProcess(arguments, code, b"", stderr)

        return TaskkillAppCloser(run), calls

    def test_polite_close_has_no_force_flag(self) -> None:
        closer, calls = self.closer(0)

        closer.close("C:/Program Files/Spotify/Spotify.exe", force=False)

        self.assertEqual([[TASKKILL, "/IM", "Spotify.exe"]], calls)

    def test_force_close_kills(self) -> None:
        closer, calls = self.closer(0)

        closer.close(r"C:\chrome.exe", force=True)

        self.assertEqual([[TASKKILL, "/IM", "chrome.exe", "/F"]], calls)

    @unittest.skipUnless(sys.platform == "win32", "taskkill answers in the Windows OEM code page")
    def test_not_running_and_other_errors_are_raised(self) -> None:
        with self.assertRaisesRegex(AppCloseError, "não está aberto"):
            self.closer(128)[0].close("C:/a.exe", force=False)
        with self.assertRaisesRegex(AppCloseError, "only forcefully"):
            self.closer(1, b"can be terminated only forcefully")[0].close("C:/a.exe", False)
