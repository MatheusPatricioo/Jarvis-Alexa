import json
import unittest
from pathlib import Path

from minerva_agent.application.avatar_hub import AvatarHub
from minerva_agent.application.echo_guard import EchoGuard
from minerva_agent.application.fallback_speech import RETRY_AFTER_S, FallbackSpeech
from minerva_agent.domain.errors import SpeechError
from minerva_agent.domain.speech import SpokenAudio
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.logging_notifier import LoggingNotifier
from minerva_agent.infrastructure.sapi_tts import SapiTextToSpeech
from minerva_agent.infrastructure.voice_config import load_tts_settings
from minerva_agent.infrastructure.voicestudio_tts import VoiceStudioTextToSpeech
from minerva_agent.voice_main import build_voice_output


class RecordingSend:
    def __init__(self, reply: bytes | Exception) -> None:
        self._reply = reply
        self.calls: list[tuple[str, dict[str, object], float]] = []

    def __call__(self, url: str, body: bytes, timeout_s: float) -> bytes:
        self.calls.append((url, json.loads(body), timeout_s))
        if isinstance(self._reply, Exception):
            raise self._reply
        return self._reply


class FixedSpeech:
    def __init__(self, fails: bool = False) -> None:
        self.fails = fails
        self.said: list[str] = []

    def synthesize(self, text: str) -> SpokenAudio:
        self.said.append(text)
        if self.fails:
            raise SpeechError("closed")
        return SpokenAudio(b"\x00\x00", 22050)


class VoiceStudioTextToSpeechTest(unittest.TestCase):
    def test_asks_the_local_app_for_raw_pcm_in_portuguese(self) -> None:
        send = RecordingSend(b"\x01\x00\x02\x00\x03")
        tts = VoiceStudioTextToSpeech("http://127.0.0.1:3900/", "minerva", "omnivoice", send=send)

        audio = tts.synthesize("Pronto.")

        url, body, _ = send.calls[0]
        self.assertEqual("http://127.0.0.1:3900/v1/audio/speech", url)
        self.assertEqual("Pronto.", body["input"])
        self.assertEqual("minerva", body["voice"])
        self.assertEqual("pcm", body["response_format"])
        self.assertEqual("pt", body["language"])
        self.assertEqual(SpokenAudio(b"\x01\x00\x02\x00", 24000), audio)  # odd byte dropped

    def test_a_closed_app_is_a_speech_error(self) -> None:
        tts = VoiceStudioTextToSpeech(
            "http://localhost:3900", "default", "omnivoice", send=RecordingSend(OSError("refused"))
        )

        with self.assertRaises(SpeechError):
            tts.synthesize("oi")

    def test_only_a_voicestudio_on_this_pc(self) -> None:
        for url in ("http://192.168.0.10:3900", "https://api.example.com", "ftp://127.0.0.1"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                VoiceStudioTextToSpeech(url, "default", "omnivoice")
        with self.assertRaises(ConfigError):
            load_tts_settings({"TTS_ENGINE": "voicestudio", "TTS_VOICESTUDIO_URL": "http://x:1"})


class FallbackSpeechTest(unittest.TestCase):
    def test_piper_speaks_while_voicestudio_is_down_and_it_is_retried_later(self) -> None:
        now = [0.0]
        studio, piper = FixedSpeech(fails=True), FixedSpeech()
        speech = FallbackSpeech(studio, piper, clock=lambda: now[0])

        speech.synthesize("um")
        speech.synthesize("dois")  # resting: not asked again
        now[0] += RETRY_AFTER_S
        studio.fails = False
        speech.synthesize("tres")

        self.assertEqual(["um", "tres"], studio.said)
        self.assertEqual(["um", "dois"], piper.said)

    def test_voicestudio_engine_falls_back_to_the_windows_voice_without_piper(self) -> None:
        settings = load_tts_settings(
            {"TTS_ENGINE": "voicestudio", "TTS_MODEL_DIR": str(Path(__file__).parent / "none")}
        )

        output = build_voice_output(settings, LoggingNotifier(), EchoGuard(0.4, 0.4), AvatarHub())

        speech = output._speech  # type: ignore[attr-defined]
        self.assertIsInstance(speech, FallbackSpeech)
        self.assertIsInstance(speech._fallback, SapiTextToSpeech)


if __name__ == "__main__":
    unittest.main()
