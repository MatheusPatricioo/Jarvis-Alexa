import unittest
from pathlib import Path

from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.merged_audio_sources import merge_audio_sources
from minerva_agent.infrastructure.sapi_tts import sapi_rate
from minerva_agent.infrastructure.voice_config import load_tts_settings

PIPER_VOICE = "D:/models/tts/vits-piper-pt_BR-faber-medium"


class LoadTtsSettingsTest(unittest.TestCase):
    def test_speaks_with_piper_when_its_voice_folder_is_set(self) -> None:
        settings = load_tts_settings({"TTS_MODEL_DIR": PIPER_VOICE})

        self.assertTrue(settings.enabled)
        self.assertEqual("piper", settings.engine)
        self.assertEqual(Path(PIPER_VOICE), settings.model_directory)
        self.assertEqual(400, settings.max_chars)

    def test_falls_back_to_the_windows_voice(self) -> None:
        settings = load_tts_settings({})

        self.assertEqual("sapi", settings.engine)
        self.assertEqual("Maria", settings.voice_name)

    def test_voice_effect_is_off_unless_turned_on(self) -> None:
        off = load_tts_settings({"TTS_EFFECT_ECHO": "0.9"})
        on = load_tts_settings({"TTS_EFFECT": "on", "TTS_EFFECT_METAL": "0.5"})

        self.assertEqual((0.0, 0.0), (off.effect_echo, off.effect_metal))
        self.assertEqual((0.3, 0.5), (on.effect_echo, on.effect_metal))
        with self.assertRaises(ConfigError):
            load_tts_settings({"TTS_EFFECT": "on", "TTS_EFFECT_ECHO": "2"})

    def test_can_be_silenced(self) -> None:
        self.assertFalse(load_tts_settings({"TTS": "off", "TTS_ENGINE": "piper"}).enabled)

    def test_refuses_piper_without_a_voice(self) -> None:
        with self.assertRaisesRegex(ConfigError, "TTS_MODEL_DIR"):
            load_tts_settings({"TTS_ENGINE": "piper"})

    def test_refuses_a_volume_out_of_range(self) -> None:
        with self.assertRaisesRegex(ConfigError, "TTS_VOLUME"):
            load_tts_settings({"TTS_VOLUME": "3"})

    def test_refuses_an_unknown_engine(self) -> None:
        with self.assertRaisesRegex(ConfigError, "TTS_ENGINE"):
            load_tts_settings({"TTS_ENGINE": "azure"})


class SapiRateTest(unittest.TestCase):
    def test_normal_fast_and_slow(self) -> None:
        self.assertEqual(0, sapi_rate(1.0))
        self.assertEqual(10, sapi_rate(3.0))
        self.assertEqual(-6, sapi_rate(0.5))


class MergedClipsFilterTest(unittest.TestCase):
    def test_drops_the_clips_the_filter_refuses(self) -> None:
        clips = [AudioClip(b"minerva", "pc-mic-1"), AudioClip(b"sim", "pc-mic-1")]
        merged = merge_audio_sources([lambda: iter(clips)], keep=lambda c: c.pcm == b"sim")

        self.assertEqual(b"sim", merged.next_clip(1.0).pcm)  # type: ignore[union-attr]
        self.assertIsNone(merged.next_clip(0.1))


if __name__ == "__main__":
    unittest.main()
