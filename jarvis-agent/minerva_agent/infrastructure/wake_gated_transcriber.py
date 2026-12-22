"""Whisper's big model only for phrases meant for Minerva.

A small model on the CPU reads every clip first; only a clip that says "Minerva" (or one
heard while Minerva takes phrases without it) goes on to the big model on the GPU. Same
split as Open Ultron's Ears (tiny Whisper for the wake word, a bigger one after;
Apache-2.0, see third_party/open-ultron).
"""

import logging
from collections.abc import Callable

from minerva_agent.application.ports import SpeechToText
from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.domain.errors import TranscriptionError
from minerva_agent.domain.phrase import normalize_phrase

logger = logging.getLogger(__name__)


class WakeGatedTranscriber:
    def __init__(
        self,
        light: SpeechToText,
        full: SpeechToText,
        open_without_wake_word: Callable[[], bool],
        says_wake_word: Callable[[str], bool],
    ) -> None:
        self._light = light
        self._full = full
        self._open = open_without_wake_word
        self._says_wake_word = says_wake_word

    def transcribe(self, clip: AudioClip) -> str:
        """The big model's text, or "" for a clip not meant for Minerva."""
        if not self._open():
            try:
                heard = self._light.transcribe(clip)
            except TranscriptionError:
                # A small model that can't load must not make Minerva deaf: the big one decides.
                logger.warning("wake check failed on %s; using the full model", clip.source)
                return self._full.transcribe(clip)
            if not self._says_wake_word(normalize_phrase(heard)):
                logger.info("not for Minerva on %s: %r", clip.source, heard)
                return ""
        return self._full.transcribe(clip)
