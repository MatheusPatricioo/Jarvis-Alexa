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
            "LOG_DIRECTORY": "D:/dev/jarvis-alexa/jarvis-agent/logs",
        }

    def test_reads_paths_on_drive_d(self) -> None:
        config = load_config(self.environment)

        self.assertEqual(Path("D:/dev/jarvis-alexa/jarvis-agent/apps.json"), config.apps_file)
        self.assertEqual(Path("D:/dev/jarvis-alexa/jarvis-agent/logs"), config.log_directory)

    def test_uses_default_port_and_topics(self) -> None:
        config = load_config(self.environment)

        self.assertEqual(8883, config.mqtt_port)
        self.assertEqual("jarvis/pc/commands", config.commands_topic)
        self.assertEqual("jarvis/pc/events", config.events_topic)

    def test_fails_when_required_variable_is_missing(self) -> None:
        del self.environment["MQTT_PASSWORD"]

        with self.assertRaisesRegex(ConfigError, "MQTT_PASSWORD"):
            load_config(self.environment)
