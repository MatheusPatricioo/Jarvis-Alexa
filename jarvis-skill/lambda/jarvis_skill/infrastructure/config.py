from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class SkillConfig:
    mqtt_host: str
    mqtt_port: int
    mqtt_username: str
    mqtt_password: str
    commands_topic: str
    voice_name: str


REQUIRED_VARIABLES = ("MQTT_HOST", "MQTT_USERNAME", "MQTT_PASSWORD")


def load_config(environment: Mapping[str, str]) -> SkillConfig:
    missing_variables = [name for name in REQUIRED_VARIABLES if not environment.get(name)]
    if missing_variables:
        raise ConfigError(f"missing environment variables: {', '.join(missing_variables)}")

    return SkillConfig(
        mqtt_host=environment["MQTT_HOST"],
        mqtt_port=int(environment.get("MQTT_PORT", "8883")),
        mqtt_username=environment["MQTT_USERNAME"],
        mqtt_password=environment["MQTT_PASSWORD"],
        commands_topic=environment.get("MQTT_COMMANDS_TOPIC", "jarvis/pc/commands"),
        voice_name=environment.get("JARVIS_VOICE", "Ricardo"),
    )
