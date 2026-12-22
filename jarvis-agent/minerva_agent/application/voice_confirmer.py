import logging
import time
from collections.abc import Callable

from minerva_agent.application.ports import ClipChannel, Notifier, SpeechToText
from minerva_agent.application.speaker_gate import SpeakerGate
from minerva_agent.domain.errors import TranscriptionError
from minerva_agent.domain.phrase import normalize_phrase

YES_WORDS = frozenset({"sim", "confirmo", "pode"})
"""At least one of these must be said ..."""
ALLOWED_WORDS = YES_WORDS | {
    "minerva", "seguir", "confirma", "confirmado", "claro", "isso", "ok", "por", "favor",
    # Repeating the action is still a yes: "sim, pode fechar", "sim, apaga".
    "fechar", "fecha", "apagar", "apaga", "encerrar", "encerra", "desligar", "desliga",
    "mandar", "manda", "enviar", "envia", "fazer", "faz", "rodar", "roda",
}  # fmt: skip
"""... and nothing outside this set, so "pode nao" or "sim, mas espera" is a no."""
CANCELLED_NOTICE = "cancelado"

logger = logging.getLogger(__name__)


def is_spoken_yes(text: str) -> bool:
    words = set(normalize_phrase(text).split())
    return bool(words & YES_WORDS) and words <= ALLOWED_WORDS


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
        confirmed = self._heard_yes()
        if not confirmed:
            self._notifier.notify(CANCELLED_NOTICE)
        return confirmed

    def _heard_yes(self) -> bool:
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
            return is_spoken_yes(text)
        logger.info("confirmation timed out after %.0f s", self._timeout_s)
        return False
