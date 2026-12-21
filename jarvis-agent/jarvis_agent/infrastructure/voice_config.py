from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from jarvis_agent.infrastructure.config import (
    DEFAULT_CLAUDE_FAST_MODEL,
    DEFAULT_CLAUDE_STRONG_MODEL,
    DEFAULT_PROJECTS_ROOT,
    ConfigError,
)
from jarvis_agent.infrastructure.windows_hotkey import parse_hotkey

MIN_PHONE_TOKEN_LENGTH = 16
DEFAULT_HOTKEY = "ctrl+alt+j"
# The placeholder drawings shipped with the agent; AVATAR_DIRECTORY points to your own.
DEFAULT_AVATAR_DIRECTORY = Path(__file__).resolve().parents[2] / "avatar"

REQUIRED_VARIABLES = ("APPS_FILE", "ROUTINES_FILE", "LOG_DIRECTORY", "WHISPER_MODEL_DIRECTORY")


@dataclass(frozen=True)
class VoiceConfig:
    apps_file: Path
    routines_file: Path
    log_directory: Path
    projects_root: Path
    anthropic_api_key: str | None
    claude_fast_model: str
    claude_strong_model: str
    wake_word: str
    whisper_model: str
    whisper_model_directory: Path
    phone_host: str
    phone_port: int
    phone_token: str | None
    microphones: list[str]
    avatar_directory: Path
    avatar_port: int
    hotkey: str | None
    """PC microphones by sounddevice name or index; "default" is the Windows default."""


def load_voice_config(environment: Mapping[str, str]) -> VoiceConfig:
    missing_variables = [name for name in REQUIRED_VARIABLES if not environment.get(name)]
    if missing_variables:
        raise ConfigError(f"missing environment variables: {', '.join(missing_variables)}")

    phone_token = environment.get("VOICE_PHONE_TOKEN") or None
    if phone_token is not None and len(phone_token) < MIN_PHONE_TOKEN_LENGTH:
        raise ConfigError(
            f"VOICE_PHONE_TOKEN must have at least {MIN_PHONE_TOKEN_LENGTH} characters"
        )
    microphones = [
        name.strip() for name in environment.get("VOICE_MICROPHONES", "").split(",") if name.strip()
    ]
    if phone_token is None and not microphones:
        raise ConfigError("set VOICE_PHONE_TOKEN, VOICE_MICROPHONES or both: nothing to listen to")

    # The activation hotkey; set VOICE_HOTKEY= (empty) to turn it off.
    hotkey = environment.get("VOICE_HOTKEY", DEFAULT_HOTKEY).strip() or None
    if hotkey is not None:
        try:
            parse_hotkey(hotkey)
        except ValueError as error:
            raise ConfigError(f"VOICE_HOTKEY: {error}") from error

    return VoiceConfig(
        apps_file=Path(environment["APPS_FILE"]),
        routines_file=Path(environment["ROUTINES_FILE"]),
        log_directory=Path(environment["LOG_DIRECTORY"]),
        projects_root=Path(environment.get("PROJECTS_ROOT", DEFAULT_PROJECTS_ROOT)),
        anthropic_api_key=environment.get("ANTHROPIC_API_KEY") or None,
        claude_fast_model=environment.get("CLAUDE_FAST_MODEL", DEFAULT_CLAUDE_FAST_MODEL),
        claude_strong_model=environment.get("CLAUDE_STRONG_MODEL", DEFAULT_CLAUDE_STRONG_MODEL),
        wake_word=environment.get("VOICE_WAKE_WORD", "jarvis"),
        whisper_model=environment.get("WHISPER_MODEL", "large-v3-turbo"),
        whisper_model_directory=Path(environment["WHISPER_MODEL_DIRECTORY"]),
        # All interfaces: the phone reaches the PC over the home Wi-Fi. The token guards it.
        phone_host=environment.get("VOICE_PHONE_HOST", "0.0.0.0"),  # noqa: S104
        phone_port=int(environment.get("VOICE_PHONE_PORT", "8765")),
        phone_token=phone_token,
        microphones=microphones,
        avatar_directory=Path(environment.get("AVATAR_DIRECTORY") or DEFAULT_AVATAR_DIRECTORY),
        avatar_port=int(environment.get("AVATAR_PORT", "8766")),
        hotkey=hotkey,
    )
