import unittest

from minerva_agent.application.actions.open_app import OpenAppAction
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from tests.fakes import DictionaryAppCatalog, FailingAppLauncher, RecordingAppLauncher


class OpenAppActionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app_catalog = DictionaryAppCatalog({"vscode": "D:/Programs/Code.exe"})
        self.app_launcher = RecordingAppLauncher()
        self.open_app = OpenAppAction(self.app_catalog, self.app_launcher)

    def test_is_registered_under_open_app_name(self) -> None:
        self.assertEqual("open_app", self.open_app.name)

    def test_opens_app_from_allowlist(self) -> None:
        result = self.open_app.execute(Command(action="open_app", target="vscode"))

        self.assertEqual(ActionResult.done("opened 'vscode'"), result)
        self.assertEqual(["D:/Programs/Code.exe"], self.app_launcher.launched_paths)

    def test_refuses_app_outside_allowlist(self) -> None:
        result = self.open_app.execute(Command(action="open_app", target="notepad"))

        self.assertEqual(ActionResult.failed("app 'notepad' is not in the allowlist"), result)
        self.assertEqual([], self.app_launcher.launched_paths)

    def test_fails_when_target_is_missing(self) -> None:
        result = self.open_app.execute(Command(action="open_app"))

        self.assertEqual(ActionResult.failed("field 'target' is required for open_app"), result)
        self.assertEqual([], self.app_launcher.launched_paths)

    def test_fails_when_launcher_cannot_start_app(self) -> None:
        open_app = OpenAppAction(self.app_catalog, FailingAppLauncher())

        result = open_app.execute(Command(action="open_app", target="vscode"))

        self.assertEqual(
            ActionResult.failed("could not open 'vscode': executable was not found"), result
        )
