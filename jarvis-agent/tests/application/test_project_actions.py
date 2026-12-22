import unittest
from collections.abc import Callable
from pathlib import Path

from minerva_agent.application.actions.project_question import (
    MODEL_DOWN_REPLY,
    NOTHING_WRITTEN_REPLY,
    ProjectQuestionAction,
)
from minerva_agent.application.actions.project_task import ProjectTaskAction
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import PlannerUnavailableError
from tests.fakes import ScriptedModel

ROOT = Path(__file__).resolve().parents[3]  # jarvis-alexa: its folders act as projects


class FakeAgent:
    def __init__(self, reply: str | None = "Li o código.\n\nRodei os testes.") -> None:
        self.reply = reply
        self.runs: list[tuple[Path, str]] = []

    def run(self, project_directory: Path, task: str) -> str:
        self.runs.append((project_directory, task))
        if self.reply is None:
            raise PlannerUnavailableError("claude exit 1")
        return self.reply


class FakeStatus:
    def __init__(self, finished: bool = False) -> None:
        self.finished = finished
        self.ignored: list[Path] = []
        self.deleted: list[Path] = []

    def keep_out_of_git(self, project_directory: Path) -> None:
        self.ignored.append(project_directory)

    def read(self, project_directory: Path) -> str:
        return ""

    def is_finished(self, project_directory: Path) -> bool:
        return self.finished

    def delete(self, project_directory: Path) -> None:
        self.deleted.append(project_directory)


class FixedConfirmer:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answer


class RecordingNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, message: str) -> None:
        self.messages.append(message)


class LaterRunner:
    """Holds the background work so a test can run it when it wants."""

    def __init__(self) -> None:
        self.pending: list[Callable[[], None]] = []

    def __call__(self, work: Callable[[], None]) -> None:
        self.pending.append(work)

    def run_all(self) -> None:
        while self.pending:
            self.pending.pop(0)()


class ProjectTaskActionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.agent = FakeAgent()
        self.status = FakeStatus()
        self.confirmer = FixedConfirmer(answer=False)
        self.notifier = RecordingNotifier()
        self.runner = LaterRunner()

    def action(self) -> ProjectTaskAction:
        return ProjectTaskAction(
            ROOT, self.agent, self.status, self.confirmer, self.notifier, self.runner
        )

    def test_runs_the_task_in_the_project_folder_in_background_and_notifies(self) -> None:
        result = self.action().execute(
            Command("project_task", "jarvis-agent", text="roda os testes")
        )
        self.assertEqual(
            ActionResult.done("comecei no projeto jarvis-agent, aviso quando terminar"), result
        )
        self.assertEqual([], self.agent.runs)

        self.runner.run_all()

        self.assertEqual([(ROOT / "jarvis-agent", "roda os testes")], self.agent.runs)
        self.assertEqual([ROOT / "jarvis-agent"], self.status.ignored)
        self.assertEqual(["Projeto jarvis-agent: Rodei os testes."], self.notifier.messages)
        self.assertEqual([], self.confirmer.questions)

    def test_refuses_a_second_task_while_one_runs(self) -> None:
        action = self.action()
        action.execute(Command("project_task", "jarvis-agent", text="a"))

        second = action.execute(Command("project_task", "jarvis-agent", text="b"))

        self.assertEqual("failed", second.status)
        self.runner.run_all()
        self.assertEqual(
            "done", action.execute(Command("project_task", "jarvis-agent", text="c")).status
        )

    def test_refuses_folders_outside_the_root(self) -> None:
        for project in ("..", "../..", "nao-existe", "jarvis-agent/../.."):
            with self.subTest(project=project):
                result = self.action().execute(Command("project_task", project, text="apaga tudo"))
                self.assertEqual("failed", result.status)
        self.assertEqual([], self.runner.pending)

    def test_deletes_status_of_a_finished_project_only_after_yes(self) -> None:
        self.status.finished = True
        self.action().execute(Command("project_task", "jarvis-agent", text="fecha"))
        self.runner.run_all()
        self.assertEqual(1, len(self.confirmer.questions))
        self.assertEqual([], self.status.deleted)

        self.confirmer.answer = True
        self.action().execute(Command("project_task", "jarvis-agent", text="fecha"))
        self.runner.run_all()
        self.assertEqual([ROOT / "jarvis-agent"], self.status.deleted)

    def test_agent_failure_is_notified_and_frees_the_slot(self) -> None:
        self.agent.reply = None
        action = self.action()
        action.execute(Command("project_task", "jarvis-agent", text="x"))

        self.runner.run_all()

        self.assertEqual(
            ["Projeto jarvis-agent: não consegui terminar, veja o log"], self.notifier.messages
        )
        self.assertEqual(
            "done", action.execute(Command("project_task", "jarvis-agent", text="y")).status
        )


class FixedKnowledge:
    def __init__(self, passages: list[str]) -> None:
        self.passages = passages
        self.searches: list[tuple[str, str | None]] = []

    def search(self, question: str, project: str | None) -> list[str]:
        self.searches.append((question, project))
        return self.passages


class ProjectQuestionActionTest(unittest.TestCase):
    def test_answers_from_the_notes_with_the_local_model(self) -> None:
        model = ScriptedModel("local", "Parou no modo piloto.")
        notifier = RecordingNotifier()
        knowledge = FixedKnowledge(["[minerva status]\nParei no piloto."])

        result = ProjectQuestionAction(knowledge, model, notifier).execute(
            Command("project_question", "minerva", text="onde parei na minerva")
        )

        self.assertEqual(ActionResult.done("Parou no modo piloto."), result)
        self.assertEqual([("onde parei na minerva", "minerva")], knowledge.searches)
        self.assertIn("Parei no piloto.", model.prompts[0][1])
        self.assertEqual(["Parou no modo piloto."], notifier.messages)

    def test_no_notes_means_no_model_call(self) -> None:
        model = ScriptedModel("local", "x")

        result = ProjectQuestionAction(FixedKnowledge([]), model, RecordingNotifier()).execute(
            Command("project_question", text="quais projetos estao parados")
        )

        self.assertEqual(ActionResult.done(NOTHING_WRITTEN_REPLY), result)
        self.assertEqual([], model.prompts)

    def test_local_model_down_fails_without_calling_claude(self) -> None:
        action = ProjectQuestionAction(
            FixedKnowledge(["n"]), ScriptedModel("local", None), RecordingNotifier()
        )

        result = action.execute(Command("project_question", text="onde parei"))

        self.assertEqual(ActionResult.failed(MODEL_DOWN_REPLY), result)
