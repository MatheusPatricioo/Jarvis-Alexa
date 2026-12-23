import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.conversation import Conversation
from minerva_agent.application.manual_activation import ManualActivation
from minerva_agent.application.ports import (
    AvatarDisplay,
    CommandOutcomeListener,
    KnownCommandMatcher,
)
from minerva_agent.domain.action_result import STATUS_FAILED, ActionResult
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.command import Command
from minerva_agent.domain.command_outcome import CommandOutcome
from minerva_agent.domain.phrase import normalize_phrase

FREE_TEXT_ACTION = "free_text"
# Said before the wake word without making the phrase about Minerva ("não, Minerva, ...");
# "em" is how Whisper wrote "Ei, Minerva". "o" and "a" stay out so "a Minerva abre o Chrome"
# (talking about her) is still ignored.
LEAD_INS = frozenset({"nao", "e", "ei", "em", "oi", "ok", "mas", "entao", "po", "ah", "opa", "acorda",
                      "acorde", "ola", "fala", "hey", "alo", "bom", "dia", "boa", "tarde", "noite"})  # fmt: skip
# Said to wake him or to check he is there: "Minerva, acorda", "acorda, Minerva", "tá aí?",
# "você tá me escutando?". He answers at once and listens for the command that follows,
# without any model (a model took 24 s for "você tá me escutando" with CS2 on the GPU).
WAKE_UP = re.compile(
    r"^(?:(?:e )?(?:ai|oi|ola|fala|acorda|acorde|desperta|bom dia|boa tarde|boa noite)"
    r"|(?:voce |tu )?(?:ta |esta )?(?:ai|ligad[ao]|acordad[ao]|online|me (?:escutando|ouvindo|escuta|ouve)"
    r"|(?:escutando|ouvindo)(?: eu| me)?)(?: ai)?)$"
)
LISTENING_REPLY = "Estou ouvindo, senhor."
# How a correction or adjustment of the last request starts, after an optional wake word.
FOLLOW_UP_STARTS = (
    "nao", "na verdade", "mas ", "e mas", "errado", "eu quis dizer", "quis dizer", "so que",
    "edita", "edite", "muda", "mude", "troca", "troque", "altera", "altere", "corrige",
    "corrija", "agora", "coloca", "bota", "poe",
)  # fmt: skip
# ...or it asks, anywhere in the phrase, to change the search ("mude a pesquisa pra 2025").
EDIT_WORDS = frozenset({"edita", "edite", "editar", "muda", "mude", "mudar", "troca", "troque",
                        "trocar", "altera", "altere", "alterar"})  # fmt: skip
SEARCH_WORDS = frozenset({"pesquisa", "busca", "procura", "video", "videos"})
FOLLOW_UP_S = 60.0
# How Whisper tiny misspelled "Minerva" in synthesized test phrases (no audio played).
MINERVA_SPELLINGS = frozenset({"meneva", "nenerva", "ninerva", "mineva"})
# Starts of misspellings not seen yet ("minervas", "menervo"): enough for the light wake check.
MINERVA_STARTS = ("minerv", "menerv")


def says_minerva(phrase: str) -> bool:
    """Whether a normalized phrase has "Minerva" in it, however Whisper spelled it."""
    return any(
        word == "minerva" or word in MINERVA_SPELLINGS or word.startswith(MINERVA_STARTS)
        for word in phrase.split()
    )


# After an answer, the next phrase within ManualActivation's window needs no "Minerva":
# "qual a previsão do tempo?" ... "e para amanhã?".
YOUTUBE = "youtube.com"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _LastRequest:
    at: float
    phrase: str
    detail: str


class ProcessUtteranceUseCase:
    """Turns one transcribed phrase into one action.

    Only phrases that start with the wake word, or come right after the activation hotkey,
    are for Minerva, and with a voiceprint only in the owner's voice; the rest of the room is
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
        clock: Callable[[], float] = time.monotonic,
        conversation: Conversation | None = None,
    ) -> None:
        self._conversation = conversation
        self._clock = clock
        self._last: _LastRequest | None = None
        self._wake_word = normalize_phrase(wake_word)
        self._matcher = matcher
        self._action_registry = action_registry
        self._listeners = listeners
        self._avatar = avatar
        self._manual_activation = manual_activation or ManualActivation()

    def takes_phrases_without_wake_word(self) -> bool:
        """Right after the hotkey or an answer, or while a correction may still come, a
        phrase needs no "Minerva": the light wake check must let it through."""
        last = self._last
        recent = last is not None and self._clock() - last.at <= FOLLOW_UP_S
        return self._manual_activation.is_armed or recent

    def execute(
        self, text: str, source: str, is_owner: Callable[[], bool] | None = None
    ) -> CommandOutcome | None:
        """`is_owner` checks the speaker's voice; it runs only for addressed phrases."""
        phrase = self._addressed_phrase(text)
        correction = self._correction(text) if phrase != "" else None
        if correction is not None:
            body = phrase or normalize_phrase(text)
            if self._matcher.match(body) is None:
                return self._correct(correction, body, source, is_owner)
            # A known command ("muda o avatar para Ultron") runs as itself, at full speed.
            phrase = body
        if phrase is None:
            # A known command without "Minerva" first is still ignored, but never silently.
            if self._matcher.match(normalize_phrase(text)):
                logger.info("ignored on %s: a command without the wake word", source)
                self._avatar.heard(f'Diga "Minerva" antes do comando: {text.strip()}')
            return None
        if is_owner is not None and not is_owner():
            logger.info("ignored on %s: not the owner's voice", source)
            return None
        if not phrase or WAKE_UP.match(phrase):
            # "Minerva..." and a pause, or "Minerva, acorda": the command comes in the next clip.
            if normalize_phrase(text) not in ("", self._wake_word):
                # Asked out loud, so answered out loud; a bare "Minerva" stays silent, or the
                # answer would talk over the command said right after the pause.
                self._tell(LISTENING_REPLY, source)
            self._manual_activation.arm()
            self._avatar.show(AvatarState.LISTENING)
            logger.info("wake word alone on %s: listening for the command", source)
            return None

        self._avatar.heard(text)
        known_command = self._on_open_site(self._matcher.match(phrase))
        if known_command:
            self._avatar.doing(known_command.action)
        else:
            self._avatar.show(AvatarState.THINKING)
        command = known_command or Command(FREE_TEXT_ACTION, text=phrase)
        return self._run(command, phrase, source)

    def _run(
        self, command: Command, phrase: str, source: str, said: str | None = None
    ) -> CommandOutcome:
        request_id = f"voice:{source}"
        command = replace(command, request_id=request_id)
        outcome = CommandOutcome(
            request_id=request_id,
            action=command.action,
            result=self._action_registry.execute(command),
        )
        if outcome.result.status != STATUS_FAILED and outcome.result.remembered:
            # Only a request that worked can be adjusted ("mas ...", "agora pesquisa ..."): after a
            # failure, "mas eu não te pedi nada" is a complaint, not a new order for the AI.
            self._last = _LastRequest(self._clock(), phrase, outcome.result.detail)
        if self._conversation is not None and outcome.result.remembered:
            self._conversation.add(said or phrase, outcome.result.detail)
        for listener in self._listeners:
            listener.on_outcome(outcome)  # the spoken answer: the window opens after it
        if outcome.result.status != STATUS_FAILED:
            self._manual_activation.arm()
        self._avatar.show(AvatarState.SPEAKING)
        return outcome

    def _tell(self, answer: str, source: str) -> None:
        """A reply that is not a command: spoken and shown, never a request to adjust."""
        outcome = CommandOutcome(f"voice:{source}", "answer", ActionResult.reply(answer))
        for listener in self._listeners:
            listener.on_outcome(outcome)

    def _on_open_site(self, command: Command | None) -> Command | None:
        """ "abre o youtube" then "agora pesquisa x": the search goes to the site just opened."""
        last = self._last
        recent = last is not None and self._clock() - last.at <= FOLLOW_UP_S
        if (
            command
            and command.action == "search_web"
            and recent
            and last
            and YOUTUBE in last.detail
        ):
            return replace(command, action="search_youtube")
        return command

    def _correction(self, text: str) -> "_LastRequest | None":
        """The request a phrase corrects: it starts like "não, ..." or "mas ..." and comes
        within FOLLOW_UP_S of the last command; the wake word is optional then."""
        last = self._last
        if last is None or self._clock() - last.at > FOLLOW_UP_S:
            return None
        words = normalize_phrase(text).split()
        wake_words = self._wake_word.split()
        if words[: len(wake_words)] == wake_words:
            words = words[len(wake_words) :]
        start = " ".join(words[:3])
        if any(start.startswith(marker) for marker in FOLLOW_UP_STARTS):
            return last
        return last if EDIT_WORDS & set(words) and SEARCH_WORDS & set(words) else None

    def _correct(
        self,
        last: "_LastRequest",
        phrase: str,
        source: str,
        is_owner: Callable[[], bool] | None,
    ) -> CommandOutcome | None:
        if is_owner is not None and not is_owner():
            logger.info("ignored on %s: not the owner's voice", source)
            return None
        self._manual_activation.consume()
        self._avatar.heard(phrase)
        self._avatar.show(AvatarState.THINKING)
        # Only the AI can merge an adjustment with the request it changes. By default an
        # adjusted search stays in its tab; a new tab only when asked or the subject changes.
        text = (
            f'pedido logo depois do anterior "{last.phrase}" (o que foi feito: {last.detail}). '
            f"novo pedido: {phrase}. se ele ajusta ou corrige a pesquisa aberta (troca, muda, "
            "edita, outro ano, outro idioma, corrige), use edit_search com a pesquisa completa "
            "nova. so use search_web ou search_youtube (aba nova) se ele pedir nova pesquisa, "
            "outra aba, outro assunto ou outro site"
        )
        logger.info("correction on %s of %r", source, last.phrase)
        return self._run(Command(FREE_TEXT_ACTION, text=text), last.phrase, source, phrase)

    def _addressed_phrase(self, text: str) -> str | None:
        """The phrase after the wake word, or None when it was not said first.

        A short interjection may come before it ("não, Minerva, ..."), or it may close the
        phrase ("que horas são, Minerva?"). Right after the activation hotkey or an answer the
        wake word is optional.
        """
        words = normalize_phrase(text).split()
        wake_words = self._wake_word.split()
        if wake_words == ["minerva"]:
            words = ["minerva" if word in MINERVA_SPELLINGS else word for word in words]
        manual = self._manual_activation.consume()
        # Up to three short words may come first: "acorda", "bom dia", "e ai".
        for skip in range(4):
            if skip and (len(words) <= skip or words[skip - 1] not in LEAD_INS):
                break
            if words[skip : skip + len(wake_words)] == wake_words:
                return " ".join(words[skip + len(wake_words) :])
        if len(words) > len(wake_words) and words[-len(wake_words) :] == wake_words:
            return " ".join(words[: -len(wake_words)])  # "qual a previsão do tempo, Minerva?"
        return " ".join(words) if manual else None
