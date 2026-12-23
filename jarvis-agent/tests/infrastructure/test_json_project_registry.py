import tempfile
import unittest
from pathlib import Path

from minerva_agent.domain.registered_project import RegisteredProject
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.json_project_registry import JsonProjectRegistry

VALID = (
    '{"id": "capivara", "name": "Capivara IA", "path": "D:\\\\capivara", "open_with": ["vscode"]'
)


class JsonProjectRegistryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.projects_file = Path(self.temporary_directory.name) / "projects.json"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def load(self, text: str) -> list[RegisteredProject]:
        self.projects_file.write_text(text, encoding="utf-8")
        return JsonProjectRegistry.from_file(self.projects_file).projects()

    def assert_refused(self, text: str, message: str) -> None:
        with self.assertRaisesRegex(ConfigError, message):
            self.load(text)

    def test_reads_a_minimal_project(self) -> None:
        projects = self.load(f"[{VALID}}}]")

        self.assertEqual(
            [RegisteredProject("capivara", "Capivara IA", Path("D:\\capivara"), ("vscode",))],
            projects,
        )

    def test_reads_the_optional_fields(self) -> None:
        project = self.load(
            f'[{VALID}, "aliases": ["capi"], "repository": "https://github.com/x/capivara",'
            ' "cluster": "agents", "agents": ["brain"], "tools": ["godot"]}]'
        )[0]

        self.assertEqual(
            (("capi",), "https://github.com/x/capivara", "agents", ("brain",), ("godot",)),
            (project.aliases, project.repository, project.cluster, project.agents, project.tools),
        )

    def test_fails_when_the_file_does_not_exist(self) -> None:
        with self.assertRaisesRegex(ConfigError, "projects file not found"):
            JsonProjectRegistry.from_file(self.projects_file)

    def test_fails_when_the_file_is_not_valid_json(self) -> None:
        self.assert_refused("capivara = D:/capivara", "not valid JSON")

    def test_fails_when_the_file_is_not_a_list(self) -> None:
        self.assert_refused(f"{VALID}}}", "must be a list")

    def test_fails_on_an_unknown_field(self) -> None:
        self.assert_refused(f'[{VALID}, "command": "rm -rf"}}]', "unknown fields: command")

    def test_fails_on_an_id_that_is_not_a_slug(self) -> None:
        self.assert_refused(f"[{VALID.replace('"capivara"', '"Capi Vara"', 1)}}}]", "'id'")

    def test_fails_on_a_relative_path(self) -> None:
        relative = VALID.replace("D:\\\\capivara", "capivara")
        self.assert_refused(f"[{relative}}}]", "absolute 'path'")

    def test_fails_without_an_app_to_open_with(self) -> None:
        self.assert_refused(f"[{VALID.replace('["vscode"]', '[]')}}}]", "at least one app")

    def test_fails_on_a_repository_that_is_not_https(self) -> None:
        self.assert_refused(f'[{VALID}, "repository": "http://x"}}]', "https://")

    def test_fails_on_a_list_field_that_is_not_text(self) -> None:
        self.assert_refused(f'[{VALID}, "aliases": [7]}}]', "'aliases' must be a list of text")

    def test_fails_on_repeated_ids(self) -> None:
        self.assert_refused(f"[{VALID}}}, {VALID}}}]", "unique: capivara")

    def test_the_example_file_is_valid(self) -> None:
        example_file = Path(__file__).parents[2] / "projects.example.json"

        projects = JsonProjectRegistry.from_file(example_file).projects()

        self.assertEqual(["minerva", "capivara"], [project.id for project in projects])
