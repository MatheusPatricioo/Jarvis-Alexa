import unittest
from pathlib import Path

from minerva_agent.application.actions.open_app_context import OpenAppContextAction
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from tests.fakes import DictionaryAppCatalog, RecordingAppLauncher

ROOT = Path("D:/projetos")


class ScriptedConfirmer:
    def __init__(self, *answers: bool) -> None:
        self.answers = list(answers)
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answers.pop(0)


class OpenAppContextTest(unittest.TestCase):
    def build(self, *answers: bool) -> OpenAppContextAction:
        self.launcher = RecordingAppLauncher()
        self.confirmer = ScriptedConfirmer(*answers)
        self.ran: list[Command] = []

        def run(command: Command) -> ActionResult:
            self.ran.append(command)
            return ActionResult.done("tarefa em andamento")

        return OpenAppContextAction(
            DictionaryAppCatalog({"Godot": "D:/Godot.exe", "Spotify": "shell:AppsFolder\\S!S"}),
            self.launcher,
            ROOT,
            ["capivara-pipeline", "jarvis-alexa", "jarvis-old"],
            self.confirmer,
            lambda program, folder: ["--path", str(folder)],
            run,
        )

    def test_opens_on_the_project_and_hands_over_the_rest(self) -> None:
        action = self.build()
        rest = "porque eu quero testar uma coisa na capivara"

        result = action.execute(Command("open_app_context", target="Godot", text=rest))

        self.assertEqual(["D:/Godot.exe"], self.launcher.launched_paths)
        self.assertEqual(
            [["--path", str(ROOT / "capivara-pipeline")]], self.launcher.launched_arguments
        )
        self.assertEqual([Command("project_task", target="capivara-pipeline", text=rest)], self.ran)
        self.assertEqual("done", result.status)

    def test_only_opening_runs_no_task(self) -> None:
        action = self.build()

        action.execute(Command("open_app_context", target="Godot", text="no projeto capivara"))

        self.assertEqual([], self.ran)
        self.assertEqual(1, len(self.launcher.launched_paths))

    def test_asks_which_project_when_several_match(self) -> None:
        action = self.build(False, True)

        action.execute(Command("open_app_context", target="Godot", text="no jarvis"))

        self.assertEqual(
            ["É o projeto jarvis-alexa?", "É o projeto jarvis-old?"], self.confirmer.questions
        )
        self.assertEqual([["--path", str(ROOT / "jarvis-old")]], self.launcher.launched_arguments)

    def test_no_to_every_project_opens_nothing(self) -> None:
        action = self.build(False, False)

        result = action.execute(Command("open_app_context", target="Godot", text="no jarvis"))

        self.assertEqual([], self.launcher.launched_paths)
        self.assertTrue(result.shown)

    def test_an_app_without_an_exe_just_opens(self) -> None:
        action = self.build()

        action.execute(Command("open_app_context", target="Spotify", text="na capivara"))

        self.assertEqual(["shell:AppsFolder\\S!S"], self.launcher.launched_paths)
        self.assertEqual([[]], self.launcher.launched_arguments)


if __name__ == "__main__":
    unittest.main()
