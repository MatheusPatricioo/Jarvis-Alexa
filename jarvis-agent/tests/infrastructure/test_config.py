import unittest
from pathlib import Path

from jarvis_agent.infrastructure.config import ConfigError, load_config


class LoadConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.environment = {
            "MQTT_HOST": "broker.example.com",
            "MQTT_USERNAME": "jarvis-pc",
            "MQTT_PASSWORD": "secret",
            "APPS_FILE": "D:/dev/jarvis-alexa/jarvis-agent/apps.json",
            "ROUTINES_FILE": "D:/dev/jarvis-alexa/jarvis-agent/routines.json",
            "LOG_DIRECTORY": "D:/dev/jarvis-alexa/jarvis-agent/logs",
        }

    def test_reads_paths_on_drive_d(self) -> None:
        config = load_config(self.environment)

        self.assertEqual(Path("D:/dev/jarvis-alexa/jarvis-agent/apps.json"), config.apps_file)
        self.assertEqual(Path("D:/dev/jarvis-alexa/jarvis-agent/logs"), config.log_directory)

    def test_reads_routines_file_on_drive_d(self) -> None:
        config = load_config(self.environment)

        self.assertEqual(
            Path("D:/dev/jarvis-alexa/jarvis-agent/routines.json"), config.routines_file
        )

    def test_missing_routines_file_setting_is_an_error(self) -> None:
        del self.environment["ROUTINES_FILE"]

        with self.assertRaisesRegex(ConfigError, "ROUTINES_FILE"):
            load_config(self.environment)

    def test_uses_default_port_and_topics(self) -> None:
        config = load_config(self.environment)

        self.assertEqual(8883, config.mqtt_port)
        self.assertEqual("jarvis/pc/commands", config.commands_topic)
        self.assertEqual("jarvis/pc/events", config.events_topic)

    def test_uses_fast_and_strong_claude_models_by_default(self) -> None:
        config = load_config(self.environment)

        self.assertEqual("claude-haiku-5-5", config.claude_fast_model)
        self.assertEqual("claude-opus-5-5", config.claude_strong_model)

    def test_reads_claude_models_from_environment(self) -> None:
        self.environment["CLAUDE_FAST_MODEL"] = "claude-sonnet-5-5"
        self.environment["CLAUDE_STRONG_MODEL"] = "claude-fable-5-2"

        config = load_config(self.environment)

        self.assertEqual("claude-sonnet-5-5", config.claude_fast_model)
        self.assertEqual("claude-fable-5-2", config.claude_strong_model)

    def test_leaves_free_text_off_without_anthropic_key(self) -> None:
        config = load_config(self.environment)

        self.assertIsNone(config.anthropic_api_key)

    def test_keeps_projects_on_drive_d_by_default(self) -> None:
        config = load_config(self.environment)

        self.assertEqual(Path("D:/dev/jarvis-projects"), config.projects_root)

    def test_fails_when_required_variable_is_missing(self) -> None:
        del self.environment["MQTT_PASSWORD"]

        with self.assertRaisesRegex(ConfigError, "MQTT_PASSWORD"):
            load_config(self.environment)
