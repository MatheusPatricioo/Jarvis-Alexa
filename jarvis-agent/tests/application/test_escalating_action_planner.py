import unittest

from jarvis_agent.application.escalating_action_planner import EscalatingActionPlanner
from jarvis_agent.domain.action_plan import ActionPlan
from tests.fakes import FixedPlanner


class EscalatingActionPlannerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.strong_planner = FixedPlanner(ActionPlan.run("open_url", "https://www.youtube.com"))

    def test_uses_fast_plan_when_fast_model_is_confident(self) -> None:
        fast_planner = FixedPlanner(ActionPlan.run("open_app", "vscode"))
        planner = EscalatingActionPlanner(fast_planner, self.strong_planner)

        plan = planner.plan("abre o vs code")

        self.assertEqual(ActionPlan.run("open_app", "vscode"), plan)
        self.assertEqual([], self.strong_planner.received_texts)

    def test_asks_strong_model_when_fast_model_escalates(self) -> None:
        fast_planner = FixedPlanner(ActionPlan.needs_stronger_model())
        planner = EscalatingActionPlanner(fast_planner, self.strong_planner)

        plan = planner.plan("põe aquele vídeo de ontem")

        self.assertEqual(ActionPlan.run("open_url", "https://www.youtube.com"), plan)
        self.assertEqual(["põe aquele vídeo de ontem"], self.strong_planner.received_texts)

    def test_keeps_no_matching_action_without_asking_strong_model(self) -> None:
        fast_planner = FixedPlanner(ActionPlan.no_matching_action())
        planner = EscalatingActionPlanner(fast_planner, self.strong_planner)

        plan = planner.plan("faz um café")

        self.assertEqual(ActionPlan.no_matching_action(), plan)
        self.assertEqual([], self.strong_planner.received_texts)
