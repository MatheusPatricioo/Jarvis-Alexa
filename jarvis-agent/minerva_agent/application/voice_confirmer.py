import logging
import time
from collections.abc import Callable

from minerva_agent.application.ports import ClipChannel, Notifier, SpeechToText
from minerva_agent.application.speaker_gate import SpeakerGate
from minerva_agent.domain.errors import TranscriptionError
from minerva_agent.domain.phrase import normalize_phrase

YES_WORDS = frozenset({
    "sim", "confirmo", "confirma", "confirmado", "pode", "claro", "isso", "ok", "positivo",
    # Repeating the order is a yes too: "fecha o CS2", "pode fechar", "sim, apaga".
    "fechar", "fecha", "feche", "apagar", "apaga", "apague", "encerrar", "encerra", "desligar",
    "desliga", "mandar", "manda", "enviar", "envia", "fazer", "faz", "rodar", "roda",
})  # fmt: skip
"""At least one of these must be said ..."""
ALLOWED_WORDS = YES_WORDS | {
    "minerva", "seguir", "por", "favor", "eu", "voce", "o", "a", "os", "as", "pra", "para",
    "mim", "ja", "agora", "ai", "ele", "ela", "programa", "app", "aplicativo", "jogo", "que",
}  # fmt: skip
"""... and nothing outside this set, so "pode nao" or "sim, mas espera" is a no. Words of
the question itself ("Fechar o Counter-Strike 2?") and names with digits ("cs2") are
allowed too, so the owner can repeat what he wants done."""
# Never allowed, even when the question itself has them ("Não salvo. Fecho mesmo assim?").
NO_WORDS = frozenset({"nao", "mas", "espera", "pera", "cancela", "cancelar", "deixa", "talvez"})
CANCELLED_NOTICE = "cancelado"

logger = logging.getLogger(__name__)


def is_spoken_yes(text: str, question: str = "") -> bool:
    words = set(normalize_phrase(text).split())
    allowed = (ALLOWED_WORDS | set(normalize_phrase(question).split())) - NO_WORDS
    others = {word for word in words - allowed if not any(char.isdigit() for char in word)}
    return bool(words & YES_WORDS) and not others


class VoiceConfirmer:
    """Asks "confirma? ..." and goes on only on a spoken yes in the owner's voice.

    It runs on the voice loop's thread, inside the action that asks, so it reads the next
    clips itself. Anything but a clear yes (silence, "não", another voice) is a no.
    """

    def __init__(
        self,
        clips: ClipChannel,
        speech_to_text: SpeechToText,
        notifier: Notifier,
        speaker_gate: SpeakerGate | None,
        timeout_s: float = 10.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._clips = clips
        self._speech_to_text = speech_to_text
        self._notifier = notifier
        self._speaker_gate = speaker_gate
        self._timeout_s = timeout_s
        self._clock = clock

    def confirm(self, question: str) -> bool:
        # A "sim" said before the question was asked must not answer it.
        dropped = self._clips.drop_pending()
        if dropped:
            logger.info("dropped %d clip(s) heard before the question", dropped)
        # Most questions already end in "Confirma?"; said twice it sounds broken.
        asked = question if "confirma" in question.lower() else f"confirma, senhor? {question}"
        self._notifier.notify(asked)
        confirmed = self._heard_yes(question)
        if not confirmed:
            self._notifier.notify(CANCELLED_NOTICE)
        return confirmed

    def _heard_yes(self, question: str) -> bool:
        deadline = self._clock() + self._timeout_s
        while (remaining := deadline - self._clock()) > 0:
            clip = self._clips.next_clip(remaining)
            if clip is None:
                break
            try:
                text = self._speech_to_text.transcribe(clip)
            except TranscriptionError:
                logger.warning("could not transcribe the answer on %s", clip.source)
                continue
            if not text.strip():
                continue
            if self._speaker_gate and not self._speaker_gate.is_owner(clip):
                logger.info("confirmation refused: not the owner's voice")
                return False
            logger.info("confirmation answer on %s: %r", clip.source, text)
            return is_spoken_yes(text, question)
        logger.info("confirmation timed out after %.0f s", self._timeout_s)
        return False
