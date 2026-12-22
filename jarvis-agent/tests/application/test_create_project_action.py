import unittest

from minerva_agent.application.actions.create_project import CreateProjectAction
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from tests.fakes import FullProjectWorkspace, RecordingProjectWorkspace


class CreateProjectActionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.project_workspace = RecordingProjectWorkspace()
        self.action = CreateProjectAction(self.project_workspace)

    def test_creates_project_with_valid_name(self) -> None:
        result = self.action.execute(Command("create_project", target="my-api"))

        self.assertEqual(
            ActionResult.done("created project at 'D:/dev/jarvis-projects/my-api'"), result
        )

    def test_rejects_name_that_leaves_projects_folder(self) -> None:
        result = self.action.execute(Command("create_project", target="../Windows"))

        self.assertEqual("failed", result.status)
        self.assertEqual([], self.project_workspace.created_projects)

    def test_rejects_name_with_drive_letter(self) -> None:
        result = self.action.execute(Command("create_project", target="C:"))

        self.assertEqual("failed", result.status)
        self.assertEqual([], self.project_workspace.created_projects)

    def test_fails_without_target(self) -> None:
        result = self.action.execute(Command("create_project"))

        self.assertEqual(
            ActionResult.failed("field 'target' is required for create_project"), result
        )

    def test_fails_when_project_already_exists(self) -> None:
        action = CreateProjectAction(FullProjectWorkspace())

        result = action.execute(Command("create_project", target="my-api"))

        self.assertEqual(ActionResult.failed("project 'my-api' already exists"), result)
