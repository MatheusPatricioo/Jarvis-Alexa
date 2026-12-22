import shutil
import tempfile
import unittest
from pathlib import Path

from minerva_agent.domain.voiceprint import Voiceprint
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.json_voiceprint_store import JsonVoiceprintStore
from minerva_agent.infrastructure.voice_config import load_speaker_settings


class JsonVoiceprintStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
        self.addCleanup(shutil.rmtree, self.folder)
        self.store = JsonVoiceprintStore(self.folder / "voice" / "voiceprint.json")

    def test_nothing_enrolled_yet_is_none(self) -> None:
        self.assertIsNone(self.store.load())

    def test_saves_and_loads_the_same_voiceprint(self) -> None:
        voiceprint = Voiceprint((0.6, 0.8), "speaker.onnx")

        self.store.save(voiceprint, samples=6)

        self.assertEqual(voiceprint, self.store.load())

    def test_damaged_file_is_an_error(self) -> None:
        self.store.path.parent.mkdir()
        self.store.path.write_text('{"embedding": []}', encoding="utf-8")

        with self.assertRaises(ValueError):
            self.store.load()


class SpeakerSettingsTest(unittest.TestCase):
    def test_off_without_a_model_and_default_threshold(self) -> None:
        settings = load_speaker_settings({})

        self.assertIsNone(settings.model_path)
        self.assertEqual(0.5, settings.threshold)
        self.assertEqual("voiceprint.json", settings.voiceprint_file.name)

    def test_reads_model_file_and_threshold(self) -> None:
        settings = load_speaker_settings(
            {
                "SPEAKER_MODEL": "D:/m.onnx",
                "VOICEPRINT_FILE": "D:/v.json",
                "SPEAKER_THRESHOLD": "0.62",
            }
        )

        self.assertEqual(
            (Path("D:/m.onnx"), Path("D:/v.json"), 0.62),
            (settings.model_path, settings.voiceprint_file, settings.threshold),
        )

    def test_threshold_must_be_between_zero_and_one(self) -> None:
        for value in ("1.5", "0", "alto"):
            with self.subTest(value=value), self.assertRaises(ConfigError):
                load_speaker_settings({"SPEAKER_THRESHOLD": value})
