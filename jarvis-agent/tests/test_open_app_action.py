import tempfile
import unittest
from pathlib import Path

from jarvis_agent.action_result import ActionResult
from jarvis_agent.actions.open_app import OpenAppAction
from jarvis_agent.command import Command


class RecordingLauncher:
    def __init__(self):
        self.launched_paths = []

    def __call__(self, executable_path):
        self.launched_paths.append(executable_path)


class OpenAppActionTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.vscode_path = Path(self.temporary_directory.name) / "Code.exe"
        self.vscode_path.touch()
        self.launcher = RecordingLauncher()
        self.open_app = OpenAppAction(
            app_paths={
                "vscode": str(self.vscode_path),
                "phpstorm": str(Path(self.temporary_directory.name) / "missing.exe"),
            },
            launcher=self.launcher,
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_opens_app_from_allowlist(self):
        result = self.open_app(Command(action="open_app", target="vscode", request_id="a1"))

        self.assertEqual(ActionResult.done("opened 'vscode'"), result)
        self.assertEqual([str(self.vscode_path)], self.launcher.launched_paths)

    def test_refuses_app_outside_allowlist(self):
        result = self.open_app(Command(action="open_app", target="notepad", request_id="a1"))

        self.assertEqual(ActionResult.failed("app 'notepad' is not in the allowlist"), result)
        self.assertEqual([], self.launcher.launched_paths)

    def test_fails_when_executable_does_not_exist(self):
        result = self.open_app(Command(action="open_app", target="phpstorm", request_id="a1"))

        self.assertEqual(ActionResult.failed("executable for 'phpstorm' was not found"), result)
        self.assertEqual([], self.launcher.launched_paths)

    def test_fails_when_target_is_missing(self):
        result = self.open_app(Command(action="open_app", target=None, request_id="a1"))

        self.assertEqual(ActionResult.failed("field 'target' is required for open_app"), result)
        self.assertEqual([], self.launcher.launched_paths)
