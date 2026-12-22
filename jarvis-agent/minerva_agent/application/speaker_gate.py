import logging

from minerva_agent.application.ports import VoiceEmbedder
from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.domain.errors import SpeakerCheckError
from minerva_agent.domain.voiceprint import Voiceprint

logger = logging.getLogger(__name__)


class SpeakerGate:
    """Lets a command through only when the voice matches the owner's voiceprint.

    A video playing "Minerva, ..." near a microphone says the wake word too, but with
    another voice, so it stops here. Any doubt (an unreadable clip) is a no.
    """

    def __init__(self, embedder: VoiceEmbedder, voiceprint: Voiceprint, threshold: float) -> None:
        if voiceprint.model != embedder.model:
            raise ValueError(
                f"the voiceprint was made with {voiceprint.model}, not {embedder.model}: "
                "enroll the voice again"
            )
        self._embedder = embedder
        self._voiceprint = voiceprint
        self._threshold = threshold

    def score(self, clip: AudioClip) -> float:
        """Raises SpeakerCheckError when the clip cannot be checked."""
        try:
            return self._voiceprint.similarity(self._embedder.embed(clip))
        except ValueError as error:
            raise SpeakerCheckError(str(error)) from error

    def is_owner(self, clip: AudioClip) -> bool:
        try:
            score = self.score(clip)
        except SpeakerCheckError:
            logger.warning("could not check the voice on %s", clip.source, exc_info=True)
            return False
        accepted = score >= self._threshold
        logger.info(
            "voice on %s: similarity %.2f, %s (threshold %.2f)",
            clip.source,
            score,
            "owner" if accepted else "ignored",
            self._threshold,
        )
        return accepted
