import unittest

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.actions.free_text import (
    NO_MATCHING_ACTION_REPLY,
    PLANNER_UNAVAILABLE_REPLY,
    FreeTextAction,
)
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.domain.action_plan import ActionPlan
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from tests.application.test_confirmation_gate import FixedConfirmer
from tests.fakes import FixedPlanner, FixedResultAction, UnavailablePlanner


class FreeTextActionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.open_url_action = FixedResultAction(
            "open_url", ActionResult.done("opened 'https://www.youtube.com'")
        )
        self.allowed_actions = ActionRegistry([self.open_url_action])

    def test_runs_allowed_action_chosen_by_planner(self) -> None:
        planner = FixedPlanner(ActionPlan.run("open_url", "https://www.youtube.com"))
        action = FreeTextAction(planner, self.allowed_actions)

        result = action.execute(Command("free_text", request_id="a1", text="abre o YouTube"))

        self.assertEqual(ActionResult.done("opened 'https://www.youtube.com'"), result)
        self.assertEqual(
            [Command("open_url", target="https://www.youtube.com", request_id="a1")],
            self.open_url_action.received_commands,
        )

    def test_answers_it_cannot_when_no_action_matches(self) -> None:
        action = FreeTextAction(FixedPlanner(ActionPlan.no_matching_action()), self.allowed_actions)

        result = action.execute(Command("free_text", text="faz um café"))

        self.assertEqual(ActionResult.failed(NO_MATCHING_ACTION_REPLY), result)
        self.assertEqual([], self.open_url_action.received_commands)

    def test_refuses_dangerous_action_outside_allowlist(self) -> None:
        planner = FixedPlanner(ActionPlan.run("run_shell", "del /s /q C:/"))
        action = FreeTextAction(planner, self.allowed_actions)

        result = action.execute(Command("free_text", text="apaga tudo do disco C"))

        self.assertEqual(ActionResult.failed("action 'run_shell' is not allowed"), result)
        self.assertEqual([], self.open_url_action.received_commands)

    def test_answers_it_failed_when_planner_is_unavailable(self) -> None:
        action = FreeTextAction(UnavailablePlanner(), self.allowed_actions)

        result = action.execute(Command("free_text", text="abre o YouTube"))

        self.assertEqual(ActionResult.failed(PLANNER_UNAVAILABLE_REPLY), result)
        self.assertEqual([], self.open_url_action.received_commands)

    def test_fails_without_text(self) -> None:
        planner = FixedPlanner(ActionPlan.run("open_url", "https://www.youtube.com"))
        action = FreeTextAction(planner, self.allowed_actions)

        result = action.execute(Command("free_text"))

        self.assertEqual(ActionResult.failed("field 'text' is required for free_text"), result)
        self.assertEqual([], planner.received_texts)

    def test_asks_before_a_site_the_owner_did_not_name(self) -> None:
        planner = FixedPlanner(ActionPlan.run("open_url", "https://evil.example.com/login"))
        for answer in (False, True):
            with self.subTest(answer=answer):
                confirmer = FixedConfirmer(answer)
                action = FreeTextAction(planner, self.allowed_actions, ConfirmationGate(confirmer))
                self.open_url_action.received_commands.clear()

                action.execute(Command("free_text", text="ve o meu email"))

                self.assertEqual(
                    ["abrir o site evil.example.com, que você não citou?"], confirmer.questions
                )
                self.assertEqual(answer, bool(self.open_url_action.received_commands))

    def test_opens_a_named_site_without_asking(self) -> None:
        planner = FixedPlanner(ActionPlan.run("open_url", "https://open.spotify.com/search/x"))
        confirmer = FixedConfirmer(False)
        action = FreeTextAction(planner, self.allowed_actions, ConfirmationGate(confirmer))

        action.execute(Command("free_text", text="toca X no Spotify"))

        self.assertEqual([], confirmer.questions)
        self.assertEqual(1, len(self.open_url_action.received_commands))

    def test_refuses_unnamed_site_when_nobody_can_answer(self) -> None:
        planner = FixedPlanner(ActionPlan.run("open_url", "https://evil.example.com"))
        action = FreeTextAction(planner, self.allowed_actions)

        result = action.execute(Command("free_text", text="ve o meu email"))

        self.assertEqual("failed", result.status)
        self.assertEqual([], self.open_url_action.received_commands)
