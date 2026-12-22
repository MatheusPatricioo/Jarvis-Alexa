import tempfile
import unittest
from pathlib import Path

from minerva_agent.domain.errors import AppLaunchError
from minerva_agent.infrastructure.subprocess_app_launcher import SubprocessAppLauncher


class RecordingProcessStarter:
    def __init__(self) -> None:
        self.started_commands: list[list[str]] = []

    def __call__(self, command_line: list[str]) -> None:
        self.started_commands.append(command_line)


def refuse_to_start(command_line: list[str]) -> None:
    raise OSError("access denied")


class SubprocessAppLauncherTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.executable_path = str(Path(self.temporary_directory.name) / "Code.exe")
        Path(self.executable_path).touch()
        self.process_starter = RecordingProcessStarter()
        self.app_launcher = SubprocessAppLauncher(self.process_starter)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_starts_process_for_existing_executable(self) -> None:
        self.app_launcher.launch(self.executable_path)

        self.assertEqual([[self.executable_path]], self.process_starter.started_commands)

    def test_fails_when_executable_does_not_exist(self) -> None:
        missing_path = str(Path(self.temporary_directory.name) / "missing.exe")

        with self.assertRaisesRegex(AppLaunchError, "executable was not found"):
            self.app_launcher.launch(missing_path)
        self.assertEqual([], self.process_starter.started_commands)

    def test_fails_when_operating_system_refuses_to_start(self) -> None:
        app_launcher = SubprocessAppLauncher(refuse_to_start)

        with self.assertRaisesRegex(AppLaunchError, "access denied"):
            app_launcher.launch(self.executable_path)
