import collections
import logging
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from minerva_agent.application.echo_guard import EchoGuard
from minerva_agent.application.ports import AudioPlayer, Notifier, TextToSpeech, VoiceAvatar
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.errors import SpeechError
from minerva_agent.domain.speech import SpokenAudio, speakable

logger = logging.getLogger(__name__)

SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
# What the owner may still be answering to: Open Ultron keeps 20 s of its own words.
RECENT_S = 20.0


def sentences(text: str) -> list[str]:
    return [part for part in SENTENCE_END.split(text) if part.strip()]


class VoiceOutput:
    """Minerva speaks what he shows: answers, "confirma?" questions, failures and project
    news. It wraps the notifier (tray balloon, log), so the text still appears too.

    Speaking blocks the caller until the audio ends: a "confirma?" must be heard before
    the answer is awaited. One phrase at a time (project news come from other threads).
    Each sentence is synthesized while the one before it plays, so the first one starts
    soon, and `stop()` cuts him off between or inside sentences (the owner talked over
    him). The pipelining and the stop by generation follow Open Ultron's Mouth
    (Apache-2.0, see third_party/open-ultron).
    While speaking the orb pulses with the voice and the microphones' clips are dropped.
    A voice that fails is logged and Minerva goes on silently: the text was already shown.
    """

    def __init__(
        self,
        notifier: Notifier,
        speech: TextToSpeech,
        player: AudioPlayer,
        guard: EchoGuard,
        avatar: VoiceAvatar,
        max_chars: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._notifier = notifier
        self._speech = speech
        self._player = player
        self._guard = guard
        self._avatar = avatar
        self._max_chars = max_chars
        self._clock = clock
        self._one_at_a_time = threading.Lock()
        self._synthesis = ThreadPoolExecutor(max_workers=1, thread_name_prefix="minerva-voice")
        self._generation = 0
        self._said: collections.deque[tuple[float, str]] = collections.deque(maxlen=8)

    def notify(self, message: str) -> None:
        self._notifier.notify(message)
        self.say(message)

    def stop(self) -> None:
        """Stops the sentence playing now and drops the rest of the reply."""
        self._generation += 1
        self._player.stop()

    def recently_said(self) -> list[str]:
        now = self._clock()
        return [text for at, text in self._said if now - at < RECENT_S]

    def say(self, text: str) -> None:
        parts = sentences(speakable(text, self._max_chars))
        if not parts:
            return
        with self._one_at_a_time:
            generation = self._generation
            upcoming = self._synthesis.submit(self._synthesize, parts[0])
            for index, part in enumerate(parts):
                audio = upcoming.result()
                if index + 1 < len(parts):
                    upcoming = self._synthesis.submit(self._synthesize, parts[index + 1])
                if generation != self._generation:
                    return
                if audio is not None:
                    self._play(part, audio)

    def _synthesize(self, text: str) -> SpokenAudio | None:
        try:
            return self._speech.synthesize(text)
        except SpeechError:
            logger.warning("could not synthesize %r", text, exc_info=True)
            return None

    def _play(self, text: str, audio: SpokenAudio) -> None:
        self._said.append((self._clock(), text))
        self._guard.start()
        self._avatar.show(AvatarState.SPEAKING)
        try:
            self._player.play(audio, self._avatar.level)
        except SpeechError:
            logger.warning("could not play the voice", exc_info=True)
        finally:
            self._guard.stop()
            self._avatar.level(0.0)
