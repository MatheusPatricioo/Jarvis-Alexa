import unittest
from pathlib import Path

from minerva_agent.application.avatar_hub import AvatarHub
from minerva_agent.application.echo_guard import EchoGuard
from minerva_agent.application.voice_output import VoiceOutput
from minerva_agent.infrastructure.logging_notifier import LoggingNotifier
from minerva_agent.infrastructure.sapi_tts import SapiTextToSpeech
from minerva_agent.infrastructure.voice_config import load_tts_settings
from minerva_agent.voice_main import build_voice_output


class BuildVoiceOutputTest(unittest.TestCase):
    def test_a_missing_piper_folder_falls_back_to_the_windows_voice(self) -> None:
        settings = load_tts_settings({"TTS_MODEL_DIR": str(Path(__file__).parent / "none")})

        output = build_voice_output(settings, LoggingNotifier(), EchoGuard(0.4, 0.4), AvatarHub())

        self.assertIsInstance(output, VoiceOutput)
        self.assertIsInstance(output._speech, SapiTextToSpeech)  # type: ignore[attr-defined]


if __name__ == "__main__":
    unittest.main()
