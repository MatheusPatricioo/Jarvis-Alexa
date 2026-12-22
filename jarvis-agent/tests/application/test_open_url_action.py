import unittest

from minerva_agent.application.actions.open_url import OpenUrlAction
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from tests.fakes import FailingUrlOpener, RecordingUrlOpener


class OpenUrlActionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.url_opener = RecordingUrlOpener()
        self.action = OpenUrlAction(self.url_opener)

    def test_opens_https_url(self) -> None:
        result = self.action.execute(Command("open_url", target="https://www.youtube.com"))

        self.assertEqual(ActionResult.done("opened 'https://www.youtube.com'"), result)
        self.assertEqual(["https://www.youtube.com"], self.url_opener.opened_urls)

    def test_rejects_http_url(self) -> None:
        result = self.action.execute(Command("open_url", target="http://www.youtube.com"))

        self.assertEqual("failed", result.status)
        self.assertEqual([], self.url_opener.opened_urls)

    def test_rejects_local_file_url(self) -> None:
        result = self.action.execute(Command("open_url", target="file:///C:/Windows/System32"))

        self.assertEqual("failed", result.status)
        self.assertEqual([], self.url_opener.opened_urls)

    def test_fails_without_target(self) -> None:
        result = self.action.execute(Command("open_url"))

        self.assertEqual(ActionResult.failed("field 'target' is required for open_url"), result)

    def test_fails_when_browser_cannot_open_url(self) -> None:
        action = OpenUrlAction(FailingUrlOpener())

        result = action.execute(Command("open_url", target="https://www.youtube.com"))

        self.assertEqual("failed", result.status)
