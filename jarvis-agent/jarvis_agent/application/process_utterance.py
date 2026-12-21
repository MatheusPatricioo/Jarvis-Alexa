import logging
from collections.abc import Callable
from dataclasses import replace

from jarvis_agent.application.action_registry import ActionRegistry
from jarvis_agent.application.manual_activation import ManualActivation
from jarvis_agent.application.ports import (
    AvatarDisplay,
    CommandOutcomeListener,
    KnownCommandMatcher,
)
from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.command_outcome import CommandOutcome
from jarvis_agent.domain.phrase import normalize_phrase

FREE_TEXT_ACTION = "free_text"

logger = logging.getLogger(__name__)


class ProcessUtteranceUseCase:
    """Turns one transcribed phrase into one action.

    Only phrases that start with the wake word, or come right after the activation hotkey,
    are for Jarvis, and with a voiceprint only in the owner's voice; the rest of the room is
    ignored. A simple, known phrase runs at once without any model. Anything else goes to
    free_text, the only path that reaches an AI model.
    """

    def __init__(
        self,
        wake_word: str,
        matcher: KnownCommandMatcher,
        action_registry: ActionRegistry,
        listeners: list[CommandOutcomeListener],
        avatar: AvatarDisplay,
        manual_activation: ManualActivation | None = None,
    ) -> None:
        self._wake_word = normalize_phrase(wake_word)
        self._matcher = matcher
        self._action_registry = action_registry
        self._listeners = listeners
        self._avatar = avatar
        self._manual_activation = manual_activation or ManualActivation()

    def execute(
        self, text: str, source: str, is_owner: Callable[[], bool] | None = None
    ) -> CommandOutcome | None:
        """`is_owner` checks the speaker's voice; it runs only for addressed phrases."""
        phrase = self._addressed_phrase(text)
        if phrase is None:
            # A known command without "Jarvis" first is still ignored, but never silently.
            if self._matcher.match(normalize_phrase(text)):
                logger.info("ignored on %s: a command without the wake word", source)
                self._avatar.heard(f'Diga "Jarvis" antes do comando: {text.strip()}')
            return None
        if is_owner is not None and not is_owner():
            logger.info("ignored on %s: not the owner's voice", source)
            return None
        if not phrase:
            # "Jarvis..." and a pause: the command comes in the next clip.
            self._manual_activation.arm()
            self._avatar.show(AvatarState.LISTENING)
            logger.info("wake word alone on %s: listening for the command", source)
            return None

        self._avatar.heard(text)
        request_id = f"voice:{source}"
        known_command = self._matcher.match(phrase)
        if known_command:
            self._avatar.doing(known_command.action)
        else:
            self._avatar.show(AvatarState.THINKING)
        command = (
            replace(known_command, request_id=request_id)
            if known_command
            else Command(FREE_TEXT_ACTION, request_id=request_id, text=phrase)
        )

        outcome = CommandOutcome(
            request_id=request_id,
            action=command.action,
            result=self._action_registry.execute(command),
        )
        for listener in self._listeners:
            listener.on_outcome(outcome)
        self._avatar.show(AvatarState.SPEAKING)
        return outcome

    def _addressed_phrase(self, text: str) -> str | None:
        """The phrase after the wake word, or None when it was not said first.

        Right after the activation hotkey the wake word is optional.
        """
        words = normalize_phrase(text).split()
        wake_words = self._wake_word.split()
        manual = self._manual_activation.consume()
        if words[: len(wake_words)] == wake_words:
            return " ".join(words[len(wake_words) :])
        return " ".join(words) if manual else None
