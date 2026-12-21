import logging
import threading

from jarvis_agent.application.echo_guard import EchoGuard
from jarvis_agent.application.ports import AudioPlayer, Notifier, TextToSpeech, VoiceAvatar
from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.domain.errors import SpeechError
from jarvis_agent.domain.speech import speakable

logger = logging.getLogger(__name__)


class VoiceOutput:
    """Jarvis speaks what he shows: answers, "confirma?" questions, failures and project
    news. It wraps the notifier (tray balloon, log), so the text still appears too.

    Speaking blocks the caller until the audio ends: a "confirma?" must be heard before
    the answer is awaited. One phrase at a time (project news come from other threads).
    While speaking the orb pulses with the voice and the microphones' clips are dropped.
    A voice that fails is logged and Jarvis goes on silently: the text was already shown.
    """

    def __init__(
        self,
        notifier: Notifier,
        speech: TextToSpeech,
        player: AudioPlayer,
        guard: EchoGuard,
        avatar: VoiceAvatar,
        max_chars: int,
    ) -> None:
        self._notifier = notifier
        self._speech = speech
        self._player = player
        self._guard = guard
        self._avatar = avatar
        self._max_chars = max_chars
        self._one_at_a_time = threading.Lock()

    def notify(self, message: str) -> None:
        self._notifier.notify(message)
        self.say(message)

    def say(self, text: str) -> None:
        text = speakable(text, self._max_chars)
        if not text:
            return
        with self._one_at_a_time:
            try:
                audio = self._speech.synthesize(text)
            except SpeechError:
                logger.warning("could not synthesize %r", text, exc_info=True)
                return
            self._guard.start()
            self._avatar.show(AvatarState.SPEAKING)
            try:
                self._player.play(audio, self._avatar.level)
            except SpeechError:
                logger.warning("could not play the voice", exc_info=True)
            finally:
                self._guard.stop()
                self._avatar.level(0.0)
