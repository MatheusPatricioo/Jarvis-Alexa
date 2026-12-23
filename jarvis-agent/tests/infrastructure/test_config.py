import unittest
from pathlib import Path

from minerva_agent.domain.complexity_rule import ComplexityRule
from minerva_agent.infrastructure.config import ConfigError, load_config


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

    def test_routes_free_models_first_and_claude_code_for_complex_by_default(self) -> None:
        ai = load_config(self.environment).ai

        self.assertEqual(("cloud", "local_fast", "local", "claude_code"), ai.simple_order)
        self.assertEqual(("claude_code", "cloud", "local"), ai.complex_order)
        self.assertEqual("huihui_ai/qwen3-abliterated:4b", ai.local_model)
        self.assertEqual("http://127.0.0.1:11434", ai.ollama_url)
        self.assertIsNone(ai.ollama_executable)

    def test_reads_model_order_and_complexity_from_environment(self) -> None:
        self.environment["AI_SIMPLE_ORDER"] = "claude_code"
        self.environment["AI_COMPLEX_TASKS"] = "pilot, free_text"
        self.environment["AI_COMPLEX_MIN_WORDS"] = "0"
        self.environment["AI_COMPLEX_KEYWORDS"] = "analisa"

        ai = load_config(self.environment).ai

        self.assertEqual(("claude_code",), ai.simple_order)
        self.assertEqual(
            ComplexityRule(frozenset({"pilot", "free_text"}), 0, ("analisa",)), ai.complexity
        )

    def test_unknown_model_in_order_is_an_error(self) -> None:
        self.environment["AI_COMPLEX_ORDER"] = "claude_code,gpt"

        with self.assertRaisesRegex(ConfigError, "AI_COMPLEX_ORDER"):
            load_config(self.environment)

    def test_non_http_ollama_url_is_an_error(self) -> None:
        self.environment["OLLAMA_URL"] = "file:///C:/secrets"

        with self.assertRaisesRegex(ConfigError, "OLLAMA_URL"):
            load_config(self.environment)

    def test_keeps_projects_on_drive_d_by_default(self) -> None:
        config = load_config(self.environment)

        self.assertEqual(Path("D:/dev/jarvis-projects"), config.projects_root)

    def test_fails_when_required_variable_is_missing(self) -> None:
        del self.environment["MQTT_PASSWORD"]

        with self.assertRaisesRegex(ConfigError, "MQTT_PASSWORD"):
            load_config(self.environment)
