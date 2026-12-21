import logging
from collections.abc import Iterable

from jarvis_agent.application.ports import SpeechToText
from jarvis_agent.application.process_utterance import ProcessUtteranceUseCase
from jarvis_agent.domain.audio_clip import AudioClip
from jarvis_agent.domain.errors import TranscriptionError

logger = logging.getLogger(__name__)


class VoiceLoop:
    """Transcribes every clip from the microphones and hands the text to Jarvis.

    A clip that cannot be transcribed is skipped: one bad clip must not stop listening.
    """

    def __init__(
        self,
        clips: Iterable[AudioClip],
        speech_to_text: SpeechToText,
        process_utterance: ProcessUtteranceUseCase,
    ) -> None:
        self._clips = clips
        self._speech_to_text = speech_to_text
        self._process_utterance = process_utterance

    def run(self) -> None:
        for clip in self._clips:
            try:
                text = self._speech_to_text.transcribe(clip)
            except TranscriptionError:
                logger.warning("could not transcribe a clip from %s", clip.source, exc_info=True)
                continue
            logger.info("heard on %s: %r", clip.source, text)
            if text.strip():
                self._process_utterance.execute(text, clip.source)
