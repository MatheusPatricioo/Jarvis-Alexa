from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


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
    routines_file: Path
    log_directory: Path
    projects_root: Path
    anthropic_api_key: str | None
    claude_fast_model: str
    claude_strong_model: str


DEFAULT_PROJECTS_ROOT = "D:/dev/jarvis-projects"
# Fast and cheap model first; the strong one only for complex phrases.
DEFAULT_CLAUDE_FAST_MODEL = "claude-haiku-5-5"
DEFAULT_CLAUDE_STRONG_MODEL = "claude-opus-5-5"

REQUIRED_VARIABLES = (
    "MQTT_HOST",
    "MQTT_USERNAME",
    "MQTT_PASSWORD",
    "APPS_FILE",
    "ROUTINES_FILE",
    "LOG_DIRECTORY",
)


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
        routines_file=Path(environment["ROUTINES_FILE"]),
        log_directory=Path(environment["LOG_DIRECTORY"]),
        projects_root=Path(environment.get("PROJECTS_ROOT", DEFAULT_PROJECTS_ROOT)),
        anthropic_api_key=environment.get("ANTHROPIC_API_KEY") or None,
        claude_fast_model=environment.get("CLAUDE_FAST_MODEL", DEFAULT_CLAUDE_FAST_MODEL),
        claude_strong_model=environment.get("CLAUDE_STRONG_MODEL", DEFAULT_CLAUDE_STRONG_MODEL),
    )
