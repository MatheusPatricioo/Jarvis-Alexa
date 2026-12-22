import logging
import threading
from collections.abc import Callable
from typing import Protocol

from minerva_agent.application.echo_guard import EchoGuard
from minerva_agent.application.ports import SpeechToText
from minerva_agent.application.speaker_gate import SpeakerGate
from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.domain.errors import TranscriptionError
from minerva_agent.domain.heard_text import is_barge_in
from minerva_agent.domain.phrase import normalize_phrase

logger = logging.getLogger(__name__)


class Interruptible(Protocol):
    def stop(self) -> None: ...
    def recently_said(self) -> list[str]: ...


class BargeIn:
    """A clip recorded while Minerva speaks is usually his own voice and is dropped. It is
    kept, and his speech cut off, when it says "Minerva" or is the owner talking over him
    (mostly words he did not just say). Same rule as Open Ultron's barge-in (Apache-2.0,
    see third_party/open-ultron). Changed: `interrupt` runs it on the clip while it is still
    being recorded, so Minerva stops as soon as the owner starts, not when he finishes."""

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

        # Sources whose open clip already cut Minerva off: that clip is the owner's request.
        self._cut: set[str] = set()
        self._lock = threading.Lock()

    def keep(self, clip: AudioClip) -> bool:
        with self._lock:
            if clip.source in self._cut:
                self._cut.discard(clip.source)
                return True
        return self._guard.keep(clip) or self._talks_over(clip)

    def interrupt(self, partial: AudioClip) -> bool:
        """Checked while a clip is still open: True cuts Minerva off now, without waiting
        for the owner to finish; that clip is then kept whole."""
        with self._lock:
            if partial.source in self._cut:
                return False
        if not self._guard.speaking or not self._talks_over(partial):
            return False
        with self._lock:
            self._cut.add(partial.source)
        return True

    def _talks_over(self, clip: AudioClip) -> bool:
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
