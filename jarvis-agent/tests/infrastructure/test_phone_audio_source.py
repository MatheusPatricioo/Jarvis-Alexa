import socket
import threading
import unittest

from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.infrastructure.phone_audio_source import PhoneAudioSource
from minerva_agent.infrastructure.speech_segmenter import SpeechSegmenter
from tests.infrastructure.test_speech_segmenter import silence, tone

TOKEN = "pairing-token-0123456789"


class PhoneAudioSourceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.source = PhoneAudioSource("127.0.0.1", 0, TOKEN, SpeechSegmenter())
        self.addCleanup(self.source.close)
        self.clips: list[AudioClip] = []
        self.first_clip = threading.Event()

        def listen() -> None:
            for clip in self.source.clips():
                self.clips.append(clip)
                self.first_clip.set()

        threading.Thread(target=listen, daemon=True).start()

    def stream(self, first_line: bytes, pcm: bytes) -> None:
        with socket.create_connection(("127.0.0.1", self.source.port)) as phone:
            phone.sendall(first_line + pcm)

    def test_wrong_token_is_ignored_and_the_paired_phone_is_heard(self) -> None:
        speech = silence(0.5) + tone(1.0) + silence(1)

        self.stream(b"wrong-token-0123456789\n", speech)
        self.stream(TOKEN.encode() + b"\n", speech)

        self.assertTrue(self.first_clip.wait(timeout=5))
        self.assertEqual(1, len(self.clips))
        self.assertEqual("phone", self.clips[0].source)
