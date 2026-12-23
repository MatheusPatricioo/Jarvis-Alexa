import threading
import unittest

from minerva_agent.application.avatar_hub import AvatarHub
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.command_outcome import CommandOutcome


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class AvatarHubTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.hub = AvatarHub(reply_hold_s=6.0, error_hold_s=5.0, clock=self.clock)

    def outcome(self, result: ActionResult, action: str = "weather") -> None:
        self.hub.on_outcome(CommandOutcome("voice:pc", action, result))

    def test_a_reply_stays_on_screen_then_goes_idle(self) -> None:
        self.hub.heard("Minerva, previsão do tempo")
        self.outcome(ActionResult.reply("Agora em BH: 28°C."))
        self.hub.show(AvatarState.IDLE)

        frame = self.hub.current()
        self.assertEqual(AvatarState.SPEAKING, frame.state)
        self.assertEqual(("weather", "done", "Agora em BH: 28°C."), (frame.action, frame.action_status, frame.detail))
        self.assertEqual("Minerva, previsão do tempo", frame.transcript)

        self.clock.now += 6.1
        self.assertEqual(AvatarState.IDLE, self.hub.current().state)

    def test_a_failure_shows_the_error_state_with_the_reason(self) -> None:
        self.outcome(ActionResult.failed("sem rede"))
        self.hub.show(AvatarState.SPEAKING)

        frame = self.hub.current()
        self.assertEqual((AvatarState.ERROR, "failed", "sem rede"), (frame.state, frame.action_status, frame.detail))

    def test_silent_successes_show_no_detail(self) -> None:
        self.outcome(ActionResult.done("opened 'chrome'"), "open_app")

        self.assertEqual("", self.hub.current().detail)

    def test_a_new_phrase_cuts_the_hold_and_clears_the_old_action(self) -> None:
        self.outcome(ActionResult.reply("resposta"))
        self.hub.heard("Minerva, abre o chrome")
        self.hub.doing("open_app")

        frame = self.hub.current()
        self.assertEqual((AvatarState.EXECUTING, "open_app", "running", ""), (frame.state, frame.action, frame.action_status, frame.detail))

    def test_locked_wins_until_unlocked(self) -> None:
        self.hub.set_locked(True)
        self.hub.show(AvatarState.LISTENING)
        self.assertEqual(AvatarState.LOCKED, self.hub.current().state)

        self.hub.set_locked(False)
        self.assertEqual(AvatarState.IDLE, self.hub.current().state)

    def test_small_level_changes_are_skipped_but_silence_always_goes_through(self) -> None:
        self.hub.level(0.5)
        version = self.hub.wait_change(-1, 0)[0]
        self.hub.level(0.51)
        self.assertEqual(version, self.hub.wait_change(-1, 0)[0])
        self.hub.level(0.0)
        self.assertEqual(0.0, self.hub.current().amplitude)

    def test_wait_change_wakes_on_a_change(self) -> None:
        seen = self.hub.wait_change(-1, 0)[0]
        threading.Timer(0.05, lambda: self.hub.show(AvatarState.THINKING)).start()

        version, frame = self.hub.wait_change(seen, 2.0)

        self.assertGreater(version, seen)
        self.assertEqual(AvatarState.THINKING, frame.state)

    def test_a_form_asked_by_voice_is_kept_in_range(self) -> None:
        self.hub.set_form(3)
        self.assertEqual(3, self.hub.current().form_level)
        self.assertEqual(3, self.hub.current().to_json()["form_level"])

        self.hub.set_form(9)
        self.assertEqual(4, self.hub.current().form_level)
        self.hub.set_form(-1)
        self.assertEqual(0, self.hub.current().form_level)

    def test_start_up_is_gray_until_every_load_is_done(self) -> None:
        self.assertEqual(1.0, self.hub.current().loading)

        loaded = self.hub.track_loading(2)
        self.assertEqual(0.0, self.hub.current().to_json()["loading"])
        loaded()
        self.assertEqual(0.5, self.hub.current().loading)
        loaded()
        self.assertEqual(1.0, self.hub.current().loading)
