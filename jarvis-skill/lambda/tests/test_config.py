import unittest

from jarvis_skill.infrastructure.config import ConfigError, load_config

COMPLETE_ENVIRONMENT = {
    "MQTT_HOST": "broker.example",
    "MQTT_USERNAME": "jarvis-skill",
    "MQTT_PASSWORD": "secret",
}


class LoadConfigTest(unittest.TestCase):
    def test_reads_the_broker_host(self) -> None:
        config = load_config(COMPLETE_ENVIRONMENT)

        self.assertEqual("broker.example", config.mqtt_host)

    def test_uses_the_tls_port_by_default(self) -> None:
        config = load_config(COMPLETE_ENVIRONMENT)

        self.assertEqual(8883, config.mqtt_port)

    def test_uses_the_commands_topic_by_default(self) -> None:
        config = load_config(COMPLETE_ENVIRONMENT)

        self.assertEqual("jarvis/pc/commands", config.commands_topic)

    def test_uses_ricardo_voice_by_default(self) -> None:
        config = load_config(COMPLETE_ENVIRONMENT)

        self.assertEqual("Ricardo", config.voice_name)

    def test_reads_a_custom_voice(self) -> None:
        config = load_config({**COMPLETE_ENVIRONMENT, "JARVIS_VOICE": "Camila"})

        self.assertEqual("Camila", config.voice_name)

    def test_missing_password_is_an_error(self) -> None:
        environment = {**COMPLETE_ENVIRONMENT, "MQTT_PASSWORD": ""}

        with self.assertRaisesRegex(ConfigError, "MQTT_PASSWORD"):
            load_config(environment)
