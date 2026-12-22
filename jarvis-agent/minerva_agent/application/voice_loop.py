import logging
from collections.abc import Iterable

from minerva_agent.application.ports import AvatarDisplay, SpeechToText
from minerva_agent.application.process_utterance import ProcessUtteranceUseCase
from minerva_agent.application.speaker_gate import SpeakerGate
from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.errors import TranscriptionError
from minerva_agent.domain.heard_text import is_hallucination

logger = logging.getLogger(__name__)


class VoiceLoop:
    """Transcribes every clip from the microphones and hands the text to Minerva.

    A clip that cannot be transcribed is skipped: one bad clip must not stop listening.
    After every clip the avatar goes back to idle (the display decides how long a reply
    stays on screen).
    """

    def __init__(
        self,
        clips: Iterable[AudioClip],
        speech_to_text: SpeechToText,
        process_utterance: ProcessUtteranceUseCase,
        avatar: AvatarDisplay,
        speaker_gate: SpeakerGate | None = None,
    ) -> None:
        self._clips = clips
        self._speaker_gate = speaker_gate
        self._speech_to_text = speech_to_text
        self._process_utterance = process_utterance
        self._avatar = avatar

    def run(self) -> None:
        for clip in self._clips:
            try:
                self._handle(clip)
            finally:
                self._avatar.show(AvatarState.IDLE)

    def _handle(self, clip: AudioClip) -> None:
        try:
            text = self._speech_to_text.transcribe(clip)
        except TranscriptionError:
            logger.warning("could not transcribe a clip from %s", clip.source, exc_info=True)
            return
        logger.info("heard on %s: %r", clip.source, text)
        if not text.strip() or is_hallucination(text):
            return
        gate = self._speaker_gate
        self._process_utterance.execute(
            text, clip.source, (lambda: gate.is_owner(clip)) if gate else None
        )
