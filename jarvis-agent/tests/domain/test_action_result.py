import unittest

from minerva_agent.domain.action_result import ActionResult


class ActionResultTest(unittest.TestCase):
    def test_done_result_has_done_status(self) -> None:
        self.assertEqual("done", ActionResult.done("opened 'vscode'").status)

    def test_failed_result_has_failed_status(self) -> None:
        self.assertEqual("failed", ActionResult.failed("not allowed").status)
