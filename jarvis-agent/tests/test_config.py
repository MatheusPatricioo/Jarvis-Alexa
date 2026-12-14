import tempfile
import unittest
from pathlib import Path

from jarvis_agent.config import ConfigError, load_app_paths, load_config


class LoadConfigTest(unittest.TestCase):
    def setUp(self):
        self.environment = {
            "MQTT_HOST": "broker.example.com",
            "MQTT_USERNAME": "jarvis-pc",
            "MQTT_PASSWORD": "secret",
            "APPS_FILE": "D:/dev/jarvis-alexa/jarvis-agent/apps.json",
            "LOG_DIRECTORY": "D:/dev/jarvis-alexa/jarvis-agent/logs",
        }

    def test_uses_default_port_and_topics(self):
        config = load_config(self.environment)

        self.assertEqual(8883, config.mqtt_port)
        self.assertEqual("jarvis/pc/commands", config.commands_topic)
        self.assertEqual("jarvis/pc/events", config.events_topic)

    def test_fails_when_required_variable_is_missing(self):
        del self.environment["MQTT_PASSWORD"]

        with self.assertRaisesRegex(ConfigError, "MQTT_PASSWORD"):
            load_config(self.environment)


class LoadAppPathsTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.apps_file = Path(self.temporary_directory.name) / "apps.json"

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_loads_app_paths_from_json_file(self):
        self.apps_file.write_text('{"vscode": "D:/Programs/Code.exe"}', encoding="utf-8")

        self.assertEqual({"vscode": "D:/Programs/Code.exe"}, load_app_paths(self.apps_file))

    def test_fails_when_apps_file_does_not_exist(self):
        with self.assertRaises(ConfigError):
            load_app_paths(self.apps_file)

    def test_fails_when_apps_file_is_not_an_object(self):
        self.apps_file.write_text('["vscode"]', encoding="utf-8")

        with self.assertRaises(ConfigError):
            load_app_paths(self.apps_file)
