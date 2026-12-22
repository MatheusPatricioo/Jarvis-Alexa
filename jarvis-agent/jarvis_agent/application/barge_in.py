import logging
from collections.abc import Callable
from typing import Protocol

from jarvis_agent.application.echo_guard import EchoGuard
from jarvis_agent.application.ports import SpeechToText
from jarvis_agent.application.speaker_gate import SpeakerGate
from jarvis_agent.domain.audio_clip import AudioClip
from jarvis_agent.domain.errors import TranscriptionError
from jarvis_agent.domain.heard_text import is_barge_in
from jarvis_agent.domain.phrase import normalize_phrase

logger = logging.getLogger(__name__)


class Interruptible(Protocol):
    def stop(self) -> None: ...
    def recently_said(self) -> list[str]: ...


class BargeIn:
    """A clip recorded while Jarvis speaks is usually his own voice and is dropped. It is
    kept, and his speech cut off, when it says "Jarvis" or is the owner talking over him
    (mostly words he did not just say). Same rule as Open Ultron's barge-in (Apache-2.0,
    see third_party/open-ultron)."""

    def __init__(
        self,
        guard: EchoGuard,
        speech_to_text: SpeechToText,
        voice: Interruptible,
        wake_words: Callable[[str], bool],
        speaker_gate: SpeakerGate | None = None,
    ) -> None:
        self._guard = guard
        self._speech_to_text = speech_to_text
        self._voice = voice
        self._wake_words = wake_words
        self._speaker_gate = speaker_gate

    def keep(self, clip: AudioClip) -> bool:
        if self._guard.keep(clip):
            return True
        try:
            heard = self._speech_to_text.transcribe(clip)
        except TranscriptionError:
            return False
        said = self._voice.recently_said()
        if not (self._wake_words(normalize_phrase(heard)) or is_barge_in(heard, said)):
            return False
        if self._speaker_gate is not None and not self._speaker_gate.is_owner(clip):
            return False
        logger.info("barge-in on %s: %r", clip.source, heard)
        self._voice.stop()
        return True
