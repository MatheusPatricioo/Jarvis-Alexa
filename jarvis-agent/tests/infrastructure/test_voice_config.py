import unittest
from pathlib import Path

from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.voice_config import load_voice_config


class LoadVoiceConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = {
            "APPS_FILE": "D:/dev/jarvis-alexa/jarvis-agent/apps.json",
            "ROUTINES_FILE": "D:/dev/jarvis-alexa/jarvis-agent/routines.json",
            "LOG_DIRECTORY": "D:/dev/jarvis-alexa/jarvis-agent/logs",
            "WHISPER_MODEL_DIRECTORY": "D:/dev/models/whisper",
            "VOICE_PHONE_TOKEN": "a-long-pairing-token",
        }

    def test_needs_no_mqtt_settings_and_keeps_models_on_drive_d(self) -> None:
        config = load_voice_config(self.environment)

        self.assertEqual(Path("D:/dev/models/whisper"), config.whisper_model_directory)
        self.assertEqual("minerva", config.wake_word)
        self.assertEqual(8775, config.phone_port)
        self.assertEqual([], config.microphones)

    def test_reads_extra_room_microphones(self) -> None:
        self.environment["VOICE_MICROPHONES"] = "default, USB Mic ,3"

        config = load_voice_config(self.environment)

        self.assertEqual(["default", "USB Mic", "3"], config.microphones)

    def test_refuses_short_phone_token(self) -> None:
        self.environment["VOICE_PHONE_TOKEN"] = "1234"

        with self.assertRaisesRegex(ConfigError, "at least 16"):
            load_voice_config(self.environment)

    def test_refuses_nothing_to_listen_to(self) -> None:
        del self.environment["VOICE_PHONE_TOKEN"]

        with self.assertRaisesRegex(ConfigError, "nothing to listen to"):
            load_voice_config(self.environment)

    def test_activation_hotkey_defaults_to_ctrl_alt_j(self) -> None:
        self.assertEqual("ctrl+alt+j", load_voice_config(self.environment).hotkey)

    def test_activation_hotkey_can_change_or_turn_off(self) -> None:
        self.environment["VOICE_HOTKEY"] = "ctrl+shift+space"
        self.assertEqual("ctrl+shift+space", load_voice_config(self.environment).hotkey)
        self.environment["VOICE_HOTKEY"] = ""
        self.assertIsNone(load_voice_config(self.environment).hotkey)

    def test_refuses_a_hotkey_without_modifier(self) -> None:
        self.environment["VOICE_HOTKEY"] = "j"
        with self.assertRaises(ConfigError):
            load_voice_config(self.environment)

    def test_end_of_phrase_silence_defaults_to_400_ms_and_is_bounded(self) -> None:
        self.assertEqual(400, load_voice_config(self.environment).silence_ms)
        self.environment["VOICE_SILENCE_MS"] = "600"
        self.assertEqual(600, load_voice_config(self.environment).silence_ms)
        for bad in ("100", "abc", "5000"):
            self.environment["VOICE_SILENCE_MS"] = bad
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                load_voice_config(self.environment)


class ProjectFollowUpConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = {
            "APPS_FILE": "D:/a.json",
            "ROUTINES_FILE": "D:/r.json",
            "LOG_DIRECTORY": "D:/logs",
            "WHISPER_MODEL_DIRECTORY": "D:/whisper",
            "VOICE_MICROPHONES": "default",
        }

    def test_off_by_default_with_safe_defaults(self) -> None:
        config = load_voice_config(self.environment)

        self.assertIsNone(config.code_projects_root)
        self.assertEqual("acceptEdits", config.project_permission_mode)
        self.assertEqual(30 * 60, config.project_task_timeout_s)

    def test_reads_root_and_exclusions(self) -> None:
        self.environment["CODE_PROJECTS_ROOT"] = "D:/projetos"
        self.environment["PROJECTS_EXCLUDE"] = "ollama, ci-templates"

        config = load_voice_config(self.environment)

        self.assertEqual(Path("D:/projetos"), config.code_projects_root)
        self.assertEqual(("ollama", "ci-templates"), config.projects_excluded)

    def test_refuses_bypass_permissions_for_spoken_tasks(self) -> None:
        self.environment["PROJECT_PERMISSION_MODE"] = "bypassPermissions"

        with self.assertRaisesRegex(ConfigError, "PROJECT_PERMISSION_MODE"):
            load_voice_config(self.environment)
