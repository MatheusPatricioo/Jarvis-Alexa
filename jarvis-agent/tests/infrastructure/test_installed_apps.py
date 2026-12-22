import json
import tempfile
import unittest
from pathlib import Path

from minerva_agent.infrastructure.folder_arguments import folder_arguments
from minerva_agent.infrastructure.installed_apps import (
    InstalledAppCatalog,
    keep_app,
    load_installed_apps,
    program_path,
)
from minerva_agent.infrastructure.subprocess_app_launcher import EXPLORER, SubprocessAppLauncher
from minerva_agent.infrastructure.taskkill_app_closer import image_name


class InstalledAppsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_only_real_apps_are_kept(self) -> None:
        self.assertTrue(keep_app("Counter-Strike 2", "steam://rungameid/730"))
        self.assertFalse(keep_app("Uninstall Steam", "C:/Steam/uninstall.exe"))
        self.assertFalse(keep_app("Godot", "::{20D04FE0-3AEA-1069-A2D8-08002B30309D}"))
        self.assertFalse(keep_app("Site", "https://example.com"))

    def test_the_cached_list_comes_at_once_and_a_missing_one_is_read(self) -> None:
        cache = self.root / "installed-apps.json"
        self.assertEqual(
            {"FACEIT": "com.faceit.desktop"},
            load_installed_apps(cache, lambda: {"FACEIT": "com.faceit.desktop"}),
        )
        self.assertEqual({"FACEIT": "com.faceit.desktop"}, json.loads(cache.read_text("utf-8")))

    def test_apps_json_wins_and_the_start_menu_opens_through_the_shell(self) -> None:
        catalog = InstalledAppCatalog(
            {"chrome": "C:/chrome.exe"}, {"chrome": "Chrome", "Spotify": "Spotify!App"}
        )

        self.assertEqual(["Spotify", "chrome"], catalog.app_names())
        self.assertEqual("C:/chrome.exe", catalog.find_executable("chrome"))
        self.assertEqual("shell:AppsFolder\\Spotify!App", catalog.find_executable("Spotify"))
        self.assertIsNone(catalog.find_program("Spotify"))

    def test_a_shortcut_that_repeats_the_file_name_still_finds_the_program(self) -> None:
        program = self.root / "Godot.exe"
        program.write_bytes(b"")

        self.assertEqual(str(program), program_path(str(program / "Godot.exe")))

    def test_godot_opens_the_folder_that_holds_project_godot(self) -> None:
        (self.root / "game").mkdir()
        (self.root / "game" / "project.godot").write_text("", "utf-8")

        self.assertEqual(
            ["--editor", "--path", str(self.root / "game")],
            folder_arguments("D:/Godot_v4.7.exe", self.root),
        )
        self.assertEqual([str(self.root)], folder_arguments("C:/Code.exe", self.root))


class LaunchAndCloseTest(unittest.TestCase):
    def test_a_start_menu_app_opens_with_explorer(self) -> None:
        started: list[list[str]] = []
        SubprocessAppLauncher(started.append).launch("shell:AppsFolder\\com.faceit.desktop")

        self.assertEqual([[EXPLORER, "shell:AppsFolder\\com.faceit.desktop"]], started)

    def test_a_store_app_is_closed_by_its_entry_point(self) -> None:
        self.assertEqual("chrome.exe", image_name("C:/Google/chrome.exe"))
        self.assertEqual(
            "Spotify.exe", image_name("shell:AppsFolder\\SpotifyAB.SpotifyMusic_x!Spotify")
        )


if __name__ == "__main__":
    unittest.main()
