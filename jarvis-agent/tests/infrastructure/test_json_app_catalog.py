import tempfile
import unittest
from pathlib import Path

from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.json_app_catalog import JsonAppCatalog


class JsonAppCatalogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.apps_file = Path(self.temporary_directory.name) / "apps.json"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_finds_executable_listed_in_file(self) -> None:
        self.apps_file.write_text('{"vscode": "D:/Programs/Code.exe"}', encoding="utf-8")

        app_catalog = JsonAppCatalog.from_file(self.apps_file)

        self.assertEqual("D:/Programs/Code.exe", app_catalog.find_executable("vscode"))

    def test_returns_none_for_app_not_listed(self) -> None:
        self.apps_file.write_text('{"vscode": "D:/Programs/Code.exe"}', encoding="utf-8")

        app_catalog = JsonAppCatalog.from_file(self.apps_file)

        self.assertIsNone(app_catalog.find_executable("notepad"))

    def test_fails_when_apps_file_does_not_exist(self) -> None:
        with self.assertRaises(ConfigError):
            JsonAppCatalog.from_file(self.apps_file)

    def test_fails_when_apps_file_is_not_valid_json(self) -> None:
        self.apps_file.write_text("vscode = D:/Programs/Code.exe", encoding="utf-8")

        with self.assertRaises(ConfigError):
            JsonAppCatalog.from_file(self.apps_file)

    def test_fails_when_apps_file_is_not_an_object(self) -> None:
        self.apps_file.write_text('["vscode"]', encoding="utf-8")

        with self.assertRaises(ConfigError):
            JsonAppCatalog.from_file(self.apps_file)
