import unittest

from ask_sdk_core.dispatch_components.request_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_model.intent import Intent
from ask_sdk_model.intent_request import IntentRequest
from ask_sdk_model.launch_request import LaunchRequest
from ask_sdk_model.request import Request
from ask_sdk_model.request_envelope import RequestEnvelope
from ask_sdk_model.slot import Slot
from ask_sdk_model.slu.entityresolution.resolution import Resolution
from ask_sdk_model.slu.entityresolution.resolutions import Resolutions
from ask_sdk_model.slu.entityresolution.status import Status
from ask_sdk_model.slu.entityresolution.status_code import StatusCode
from ask_sdk_model.slu.entityresolution.value import Value
from ask_sdk_model.slu.entityresolution.value_wrapper import ValueWrapper

from jarvis_skill.application import voice_replies
from jarvis_skill.application.voice_commands import VoiceCommands
from jarvis_skill.domain.pc_command import PcCommand
from jarvis_skill.presentation.alexa_handlers import build_request_handlers, resolved_slot_value
from tests.fakes import FixedRequestIds, RecordingPublisher


def handler_input_for(request: Request) -> HandlerInput:
    return HandlerInput(request_envelope=RequestEnvelope(request=request))


def intent_input(intent_name: str, slots: dict[str, Slot] | None = None) -> HandlerInput:
    return handler_input_for(IntentRequest(intent=Intent(name=intent_name, slots=slots)))


def app_slot_matched_to(app_id: str, spoken_words: str) -> Slot:
    match = Resolution(
        status=Status(code=StatusCode.ER_SUCCESS_MATCH),
        values=[ValueWrapper(value=Value(name=spoken_words, id=app_id))],
    )
    return Slot(
        name="AppName",
        value=spoken_words,
        resolutions=Resolutions(resolutions_per_authority=[match]),
    )


class AlexaHandlersTest(unittest.TestCase):
    def setUp(self) -> None:
        self.publisher = RecordingPublisher()
        voice_commands = VoiceCommands(self.publisher, FixedRequestIds())
        self.handlers = build_request_handlers(voice_commands, "Ricardo")

    def handler_for(self, handler_input: HandlerInput) -> AbstractRequestHandler:
        return next(handler for handler in self.handlers if handler.can_handle(handler_input))

    def speech_for(self, handler_input: HandlerInput) -> str:
        response = self.handler_for(handler_input).handle(handler_input)
        return str(response.output_speech.ssml)  # type: ignore[union-attr]

    def test_launch_greets_in_the_jarvis_voice(self) -> None:
        speech = self.speech_for(handler_input_for(LaunchRequest()))

        self.assertIn('<voice name="Ricardo">' + voice_replies.WELCOME, speech)

    def test_open_app_sends_the_resolved_app_id(self) -> None:
        handler_input = intent_input(
            "OpenAppIntent", {"AppName": app_slot_matched_to("vscode", "visual studio code")}
        )

        self.speech_for(handler_input)

        self.assertEqual(
            [PcCommand("open_app", "req-1", target="vscode")], self.publisher.published_commands
        )

    def test_arrived_home_sends_the_routine(self) -> None:
        self.speech_for(intent_input("ArrivedHomeIntent"))

        self.assertEqual([PcCommand("arrived_home", "req-1")], self.publisher.published_commands)

    def test_lock_computer_sends_the_routine(self) -> None:
        self.speech_for(intent_input("LockComputerIntent"))

        self.assertEqual([PcCommand("lock_computer", "req-1")], self.publisher.published_commands)

    def test_free_command_sends_the_spoken_phrase(self) -> None:
        handler_input = intent_input(
            "FreeCommandIntent", {"Phrase": Slot(name="Phrase", value="abre o youtube")}
        )

        self.speech_for(handler_input)

        self.assertEqual(
            [PcCommand("free_text", "req-1", text="abre o youtube")],
            self.publisher.published_commands,
        )

    def test_fallback_asks_to_repeat(self) -> None:
        speech = self.speech_for(intent_input("AMAZON.FallbackIntent"))

        self.assertIn(voice_replies.NOT_UNDERSTOOD, speech)

    def test_stop_says_goodbye(self) -> None:
        speech = self.speech_for(intent_input("AMAZON.StopIntent"))

        self.assertIn(voice_replies.GOODBYE, speech)


class ResolvedSlotValueTest(unittest.TestCase):
    def test_prefers_the_matched_id_over_the_spoken_words(self) -> None:
        handler_input = intent_input(
            "OpenAppIntent", {"AppName": app_slot_matched_to("vscode", "visual studio code")}
        )

        self.assertEqual("vscode", resolved_slot_value(handler_input, "AppName"))

    def test_falls_back_to_the_spoken_words_without_a_match(self) -> None:
        handler_input = intent_input(
            "OpenAppIntent", {"AppName": Slot(name="AppName", value="spotify")}
        )

        self.assertEqual("spotify", resolved_slot_value(handler_input, "AppName"))

    def test_missing_slot_is_none(self) -> None:
        handler_input = intent_input("OpenAppIntent", {})

        self.assertIsNone(resolved_slot_value(handler_input, "AppName"))
