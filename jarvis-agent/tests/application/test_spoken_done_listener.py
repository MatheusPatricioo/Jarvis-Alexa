import unittest

from minerva_agent.application.spoken_done_listener import DONE_WORD, SpokenDoneListener
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command_outcome import CommandOutcome


class SpokenDoneListenerTest(unittest.TestCase):
    def test_says_pronto_only_for_silent_successes(self) -> None:
        said: list[str] = []
        listener = SpokenDoneListener(said.append)
        for result in (
            ActionResult.done("opened 'Spotify'"),
            ActionResult.reply("São 10 horas"),  # the notifier speaks answers
            ActionResult.failed("não achei"),  # and failures
        ):
            listener.on_outcome(CommandOutcome("voice:pc-mic-1", "open_app", result))

        self.assertEqual([DONE_WORD], said)


if __name__ == "__main__":
    unittest.main()
