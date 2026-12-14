from __future__ import annotations

import logging

from ask_sdk_core.dispatch_components.exception_components import AbstractExceptionHandler
from ask_sdk_core.dispatch_components.request_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils.predicate import is_intent_name, is_request_type
from ask_sdk_core.utils.request_util import get_slot
from ask_sdk_model.response import Response
from ask_sdk_model.slu.entityresolution.status_code import StatusCode

from jarvis_skill.application import voice_replies
from jarvis_skill.application.routines import (
    ARRIVED_HOME,
    LOCK_COMPUTER,
    START_GAME_MODE,
    START_WORK_SETUP,
    Routine,
)
from jarvis_skill.application.voice_commands import VoiceCommands
from jarvis_skill.presentation.speech import to_ssml

logger = logging.getLogger(__name__)


def resolved_slot_value(handler_input: HandlerInput, slot_name: str) -> str | None:
    """Returns the slot id when Alexa matched a synonym (for example "vscode"), else the words."""
    slot = get_slot(handler_input, slot_name)
    if slot is None:
        return None
    authorities = slot.resolutions.resolutions_per_authority if slot.resolutions else None
    for authority in authorities or []:
        matched = (
            authority.status is not None and authority.status.code == StatusCode.ER_SUCCESS_MATCH
        )
        first_value = authority.values[0].value if authority.values else None
        if matched and first_value is not None:
            return str(first_value.id)
    return str(slot.value) if slot.value else None


class SpeakingHandler(AbstractRequestHandler):
    """Base for the handlers: they only translate Alexa requests and speak the reply."""

    def __init__(self, voice_commands: VoiceCommands, voice_name: str) -> None:
        self._voice_commands = voice_commands
        self._voice_name = voice_name

    def speak(self, handler_input: HandlerInput, text: str, keep_listening: bool) -> Response:
        builder = handler_input.response_builder.speak(to_ssml(text, self._voice_name))
        if keep_listening:
            builder.ask(to_ssml(text, self._voice_name))
        return builder.set_should_end_session(not keep_listening).response


class LaunchRequestHandler(SpeakingHandler):
    def can_handle(self, handler_input: HandlerInput) -> bool:
        return bool(is_request_type("LaunchRequest")(handler_input))

    def handle(self, handler_input: HandlerInput) -> Response:
        return self.speak(handler_input, voice_replies.WELCOME, keep_listening=True)


class OpenAppIntentHandler(SpeakingHandler):
    def can_handle(self, handler_input: HandlerInput) -> bool:
        return bool(is_intent_name("OpenAppIntent")(handler_input))

    def handle(self, handler_input: HandlerInput) -> Response:
        app_name = resolved_slot_value(handler_input, "AppName")
        reply = self._voice_commands.open_app(app_name)
        return self.speak(handler_input, reply, keep_listening=reply == voice_replies.WHICH_APP)


class RoutineIntentHandler(SpeakingHandler):
    """One class for every fixed routine; each instance knows its intent and routine."""

    def __init__(
        self, voice_commands: VoiceCommands, voice_name: str, intent_name: str, routine: Routine
    ) -> None:
        super().__init__(voice_commands, voice_name)
        self._intent_name = intent_name
        self._routine = routine

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return bool(is_intent_name(self._intent_name)(handler_input))

    def handle(self, handler_input: HandlerInput) -> Response:
        reply = self._voice_commands.run_routine(self._routine)
        return self.speak(handler_input, reply, keep_listening=False)


class FreeCommandIntentHandler(SpeakingHandler):
    def can_handle(self, handler_input: HandlerInput) -> bool:
        return bool(is_intent_name("FreeCommandIntent")(handler_input))

    def handle(self, handler_input: HandlerInput) -> Response:
        phrase = resolved_slot_value(handler_input, "Phrase")
        reply = self._voice_commands.free_text(phrase)
        return self.speak(handler_input, reply, keep_listening=reply == voice_replies.WHAT_TO_DO)


class HelpIntentHandler(SpeakingHandler):
    def can_handle(self, handler_input: HandlerInput) -> bool:
        return bool(is_intent_name("AMAZON.HelpIntent")(handler_input))

    def handle(self, handler_input: HandlerInput) -> Response:
        return self.speak(handler_input, voice_replies.HELP, keep_listening=True)


class StopIntentHandler(SpeakingHandler):
    def can_handle(self, handler_input: HandlerInput) -> bool:
        return bool(
            is_intent_name("AMAZON.CancelIntent")(handler_input)
            or is_intent_name("AMAZON.StopIntent")(handler_input)
        )

    def handle(self, handler_input: HandlerInput) -> Response:
        return self.speak(handler_input, voice_replies.GOODBYE, keep_listening=False)


class FallbackIntentHandler(SpeakingHandler):
    def can_handle(self, handler_input: HandlerInput) -> bool:
        return bool(is_intent_name("AMAZON.FallbackIntent")(handler_input))

    def handle(self, handler_input: HandlerInput) -> Response:
        return self.speak(handler_input, voice_replies.NOT_UNDERSTOOD, keep_listening=True)


class SessionEndedRequestHandler(AbstractRequestHandler):
    def can_handle(self, handler_input: HandlerInput) -> bool:
        return bool(is_request_type("SessionEndedRequest")(handler_input))

    def handle(self, handler_input: HandlerInput) -> Response:
        return handler_input.response_builder.response


class LoggingExceptionHandler(AbstractExceptionHandler):
    def __init__(self, voice_name: str) -> None:
        self._voice_name = voice_name

    def can_handle(self, handler_input: HandlerInput, exception: Exception) -> bool:
        return True

    def handle(self, handler_input: HandlerInput, exception: Exception) -> Response:
        logger.exception("skill request failed", exc_info=exception)
        ssml = to_ssml(voice_replies.SOMETHING_WENT_WRONG, self._voice_name)
        return handler_input.response_builder.speak(ssml).response


def build_request_handlers(
    voice_commands: VoiceCommands, voice_name: str
) -> list[AbstractRequestHandler]:
    routines = [
        ("StartWorkSetupIntent", START_WORK_SETUP),
        ("StartGameModeIntent", START_GAME_MODE),
        ("LockComputerIntent", LOCK_COMPUTER),
        ("ArrivedHomeIntent", ARRIVED_HOME),
    ]
    routine_handlers: list[AbstractRequestHandler] = [
        RoutineIntentHandler(voice_commands, voice_name, intent_name, routine)
        for intent_name, routine in routines
    ]
    return [
        LaunchRequestHandler(voice_commands, voice_name),
        OpenAppIntentHandler(voice_commands, voice_name),
        *routine_handlers,
        FreeCommandIntentHandler(voice_commands, voice_name),
        HelpIntentHandler(voice_commands, voice_name),
        StopIntentHandler(voice_commands, voice_name),
        FallbackIntentHandler(voice_commands, voice_name),
        SessionEndedRequestHandler(),
    ]
