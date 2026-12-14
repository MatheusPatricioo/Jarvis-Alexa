import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class AgentConfig:
    mqtt_host: str
    mqtt_port: int
    mqtt_username: str
    mqtt_password: str
    commands_topic: str
    events_topic: str
    apps_file: Path
    log_directory: Path


REQUIRED_VARIABLES = ("MQTT_HOST", "MQTT_USERNAME", "MQTT_PASSWORD", "APPS_FILE", "LOG_DIRECTORY")


def load_config(environment: Mapping[str, str]) -> AgentConfig:
    missing_variables = [name for name in REQUIRED_VARIABLES if not environment.get(name)]
    if missing_variables:
        raise ConfigError(f"missing environment variables: {', '.join(missing_variables)}")

    return AgentConfig(
        mqtt_host=environment["MQTT_HOST"],
        mqtt_port=int(environment.get("MQTT_PORT", "8883")),
        mqtt_username=environment["MQTT_USERNAME"],
        mqtt_password=environment["MQTT_PASSWORD"],
        commands_topic=environment.get("MQTT_COMMANDS_TOPIC", "jarvis/pc/commands"),
        events_topic=environment.get("MQTT_EVENTS_TOPIC", "jarvis/pc/events"),
        apps_file=Path(environment["APPS_FILE"]),
        log_directory=Path(environment["LOG_DIRECTORY"]),
    )


def load_app_paths(apps_file: Path) -> dict[str, str]:
    try:
        app_paths = json.loads(apps_file.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ConfigError(f"apps file not found: {apps_file}") from error
    except json.JSONDecodeError as error:
        raise ConfigError(f"apps file is not valid JSON: {apps_file}") from error

    if not isinstance(app_paths, dict):
        raise ConfigError("apps file must map app names to executable paths")
    return app_paths


def load_config_from_os() -> AgentConfig:
    return load_config(os.environ)
