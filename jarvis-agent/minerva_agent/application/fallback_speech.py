import logging
import time
from collections.abc import Callable

from minerva_agent.application.ports import TextToSpeech
from minerva_agent.domain.errors import SpeechError
from minerva_agent.domain.speech import SpokenAudio

# After a failure the preferred voice rests this long, so a closed VoiceStudio does not
# make every reply wait for its timeout.
RETRY_AFTER_S = 60.0

logger = logging.getLogger(__name__)


class FallbackSpeech:
    """The preferred voice (VoiceStudio), and the reliable one (Piper) when it fails."""

    def __init__(
        self,
        preferred: TextToSpeech,
        fallback: TextToSpeech,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._preferred = preferred
        self._fallback = fallback
        self._clock = clock
        self._resting_until = 0.0

    def synthesize(self, text: str) -> SpokenAudio:
        if self._clock() >= self._resting_until:
            try:
                return self._preferred.synthesize(text)
            except SpeechError:
                logger.warning("preferred voice failed, using the fallback", exc_info=True)
                self._resting_until = self._clock() + RETRY_AFTER_S
        return self._fallback.synthesize(text)
