from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from jarvis_agent.domain.complexity_rule import ComplexityRule


class ConfigError(ValueError):
    pass


MODEL_NAMES = ("cloud", "local_fast", "local", "claude_code")


@dataclass(frozen=True)
class AiSettings:
    """Which AI models answer free text and Pilot, and in which order."""

    ollama_url: str
    local_model: str
    ollama_executable: Path | None
    """When set, Jarvis starts `ollama serve` itself if it is not running."""
    ollama_data_directory: Path | None
    claude_code_executable: str
    claude_code_model: str | None
    simple_order: tuple[str, ...]
    complex_order: tuple[str, ...]
    complexity: ComplexityRule
    cloud_provider: str = "gemini"
    cloud_model: str | None = None
    """None: the provider's free default."""
    cloud_keys_file: Path | None = None
    """No file, or no key in it: the cloud is skipped."""
    local_fast_model: str | None = None
    """A smaller local model for short chat; None leaves it out."""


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
    ai: AiSettings


CLOUD_PROVIDERS = ("gemini", "openrouter")
CLOUD_KEYS_FILE = "cloud-keys.json"
DEFAULT_PROJECTS_ROOT = "D:/dev/jarvis-projects"
DEFAULT_LOCAL_MODEL = "qwen3:8b"
# Free cloud first (skipped until a key is pasted), the local GPU as backup, Claude Code
# (the owner's subscription) first only for complex requests.
DEFAULT_SIMPLE_ORDER = "cloud,local_fast,local,claude_code"
DEFAULT_COMPLEX_ORDER = "claude_code,cloud,local"
# Starting point, not a measured value: tune it in .env after a few days of use.
DEFAULT_COMPLEX_MIN_WORDS = "20"
# Facts and math go to the stronger model first: the local 8B model invents facts.
DEFAULT_COMPLEX_KEYWORDS = "passo a passo,em seguida,depois disso,quem foi,quem e,quando foi,o que e,o que significa,explica,por que,quanto e"

REQUIRED_VARIABLES = (
    "MQTT_HOST",
    "MQTT_USERNAME",
    "MQTT_PASSWORD",
    "APPS_FILE",
    "ROUTINES_FILE",
    "LOG_DIRECTORY",
)


def _names(raw: str) -> tuple[str, ...]:
    return tuple(name.strip() for name in raw.split(",") if name.strip())


def _model_order(environment: Mapping[str, str], variable: str, default: str) -> tuple[str, ...]:
    order = _names(environment.get(variable) or default)
    unknown = [name for name in order if name not in MODEL_NAMES]
    if unknown or not order:
        raise ConfigError(f"{variable} takes {' and/or '.join(MODEL_NAMES)}, comma separated")
    return order


def load_ai_settings(environment: Mapping[str, str]) -> AiSettings:
    ollama_url = environment.get("OLLAMA_URL") or "http://127.0.0.1:11434"
    if not ollama_url.startswith(("http://", "https://")):
        raise ConfigError("OLLAMA_URL must start with http:// or https://")
    min_words = environment.get("AI_COMPLEX_MIN_WORDS") or DEFAULT_COMPLEX_MIN_WORDS
    if not min_words.isdigit():
        raise ConfigError("AI_COMPLEX_MIN_WORDS must be a whole number (0 turns it off)")
    provider = (environment.get("CLOUD_PROVIDER") or "gemini").strip().lower()
    if provider not in CLOUD_PROVIDERS:
        raise ConfigError(f"CLOUD_PROVIDER takes {' or '.join(CLOUD_PROVIDERS)}")
    keys_file = environment.get("CLOUD_KEYS_FILE") or (
        str(Path(environment["APPS_FILE"]).with_name(CLOUD_KEYS_FILE))
        if environment.get("APPS_FILE")
        else ""
    )
    ollama_executable = environment.get("OLLAMA_EXECUTABLE")
    ollama_data = environment.get("OLLAMA_DATA_DIRECTORY")
    return AiSettings(
        ollama_url=ollama_url,
        local_model=environment.get("LOCAL_MODEL") or DEFAULT_LOCAL_MODEL,
        ollama_executable=Path(ollama_executable) if ollama_executable else None,
        ollama_data_directory=Path(ollama_data) if ollama_data else None,
        claude_code_executable=environment.get("CLAUDE_CODE_EXECUTABLE") or "claude",
        claude_code_model=environment.get("CLAUDE_CODE_MODEL") or None,
        simple_order=_model_order(environment, "AI_SIMPLE_ORDER", DEFAULT_SIMPLE_ORDER),
        complex_order=_model_order(environment, "AI_COMPLEX_ORDER", DEFAULT_COMPLEX_ORDER),
        complexity=ComplexityRule(
            complex_tasks=frozenset(_names(environment.get("AI_COMPLEX_TASKS", ""))),
            min_words=int(min_words),
            keywords=_names(environment.get("AI_COMPLEX_KEYWORDS", DEFAULT_COMPLEX_KEYWORDS)),
        ),
        cloud_provider=provider,
        cloud_model=environment.get("CLOUD_MODEL") or None,
        cloud_keys_file=Path(keys_file) if keys_file else None,
        local_fast_model=environment.get("LOCAL_FAST_MODEL") or None,
    )


def load_install_root(environment: Mapping[str, str]) -> Path | None:
    """MINERVA_INSTALL_ROOT, set by Minerva.cmd to its own folder. None (a git checkout run
    with Jarvis.cmd) turns the auto-update off. Raises ConfigError on drive C."""
    raw = environment.get("MINERVA_INSTALL_ROOT")
    if not raw:
        return None
    # Minerva runs on Windows: judge the path as a Windows path, also in the tests on Linux.
    windows = PureWindowsPath(raw)
    if windows.drive.upper() == "C:" or not windows.is_absolute():
        raise ConfigError(f"MINERVA_INSTALL_ROOT must be a full path outside drive C: {raw}")
    return Path(raw)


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
        ai=load_ai_settings(environment),
    )
