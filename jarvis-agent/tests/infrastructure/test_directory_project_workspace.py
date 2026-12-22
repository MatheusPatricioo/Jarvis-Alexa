import tempfile
import unittest
from pathlib import Path

from minerva_agent.domain.errors import ProjectAlreadyExistsError
from minerva_agent.infrastructure.directory_project_workspace import DirectoryProjectWorkspace


class DirectoryProjectWorkspaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.projects_root = Path(self.temporary_directory.name) / "jarvis-projects"
        self.workspace = DirectoryProjectWorkspace(self.projects_root)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_creates_project_folder_inside_root(self) -> None:
        project_path = self.workspace.create("my-api")

        self.assertEqual(str(self.projects_root / "my-api"), project_path)
        self.assertTrue((self.projects_root / "my-api").is_dir())

    def test_refuses_existing_project_folder(self) -> None:
        (self.projects_root / "my-api").mkdir(parents=True)

        with self.assertRaises(ProjectAlreadyExistsError):
            self.workspace.create("my-api")
