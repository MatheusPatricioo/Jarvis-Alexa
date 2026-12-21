from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from jarvis_agent.infrastructure.config import (
    DEFAULT_PROJECTS_ROOT,
    AiSettings,
    ConfigError,
    load_ai_settings,
)
from jarvis_agent.infrastructure.windows_hotkey import parse_hotkey

MIN_PHONE_TOKEN_LENGTH = 16
DEFAULT_HOTKEY = "ctrl+alt+j"
# Claude Code permission modes; bypassPermissions is left out on purpose for spoken tasks.
PROJECT_PERMISSION_MODES = ("default", "acceptEdits", "plan", "auto", "dontAsk")
# The placeholder drawings shipped with the agent; AVATAR_DIRECTORY points to your own.
DEFAULT_AVATAR_DIRECTORY = Path(__file__).resolve().parents[2] / "avatar"

REQUIRED_VARIABLES = ("APPS_FILE", "ROUTINES_FILE", "LOG_DIRECTORY", "WHISPER_MODEL_DIRECTORY")

# Git-ignored: the voiceprint is biometric data and stays on this PC.
DEFAULT_VOICEPRINT_FILE = Path(__file__).resolve().parents[2] / "voiceprint.json"
# Starting point, not a measured value: tune it with `voice_enroll --test` (see README).
DEFAULT_SPEAKER_THRESHOLD = "0.5"


@dataclass(frozen=True)
class SpeakerSettings:
    model_path: Path | None
    """The speaker embedding model (.onnx); None turns voice checking off."""
    voiceprint_file: Path
    threshold: float
    """Minimum cosine similarity to the owner's voiceprint, between 0 and 1."""


def load_speaker_settings(environment: Mapping[str, str]) -> SpeakerSettings:
    raw_threshold = environment.get("SPEAKER_THRESHOLD") or DEFAULT_SPEAKER_THRESHOLD
    try:
        threshold = float(raw_threshold)
    except ValueError:
        threshold = -1.0
    if not 0 < threshold < 1:
        raise ConfigError("SPEAKER_THRESHOLD must be a number between 0 and 1, e.g. 0.5")
    model = environment.get("SPEAKER_MODEL")
    return SpeakerSettings(
        model_path=Path(model) if model else None,
        voiceprint_file=Path(environment.get("VOICEPRINT_FILE") or DEFAULT_VOICEPRINT_FILE),
        threshold=threshold,
    )


@dataclass(frozen=True)
class VoiceConfig:
    apps_file: Path
    routines_file: Path
    log_directory: Path
    projects_root: Path
    ai: AiSettings
    wake_word: str
    whisper_model: str
    whisper_model_directory: Path
    phone_host: str
    phone_port: int
    phone_token: str | None
    microphones: list[str]
    """PC microphones by sounddevice name or index; "default" is the Windows default."""
    avatar_directory: Path
    avatar_port: int
    hotkey: str | None
    code_projects_root: Path | None
    """Folder whose subfolders are the projects Jarvis follows up; None turns it off."""
    projects_excluded: tuple[str, ...]
    project_permission_mode: str
    project_task_timeout_s: float
    speaker: SpeakerSettings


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

    permission_mode = environment.get("PROJECT_PERMISSION_MODE") or "acceptEdits"
    if permission_mode not in PROJECT_PERMISSION_MODES:
        raise ConfigError(f"PROJECT_PERMISSION_MODE takes {', '.join(PROJECT_PERMISSION_MODES)}")
    timeout_min = environment.get("PROJECT_TASK_TIMEOUT_MIN") or "30"
    if not timeout_min.isdigit() or int(timeout_min) == 0:
        raise ConfigError("PROJECT_TASK_TIMEOUT_MIN must be a whole number of minutes")
    code_projects_root = environment.get("CODE_PROJECTS_ROOT")

    return VoiceConfig(
        apps_file=Path(environment["APPS_FILE"]),
        routines_file=Path(environment["ROUTINES_FILE"]),
        log_directory=Path(environment["LOG_DIRECTORY"]),
        projects_root=Path(environment.get("PROJECTS_ROOT", DEFAULT_PROJECTS_ROOT)),
        ai=load_ai_settings(environment),
        wake_word=environment.get("VOICE_WAKE_WORD", "jarvis"),
        whisper_model=environment.get("WHISPER_MODEL", "large-v3-turbo"),
        whisper_model_directory=Path(environment["WHISPER_MODEL_DIRECTORY"]),
        # All interfaces: the phone reaches the PC over the home Wi-Fi. The token guards it.
        phone_host=environment.get("VOICE_PHONE_HOST", "0.0.0.0"),  # noqa: S104
        phone_port=int(environment.get("VOICE_PHONE_PORT", "8775")),
        phone_token=phone_token,
        microphones=microphones,
        avatar_directory=Path(environment.get("AVATAR_DIRECTORY") or DEFAULT_AVATAR_DIRECTORY),
        avatar_port=int(environment.get("AVATAR_PORT", "8776")),
        hotkey=hotkey,
        code_projects_root=Path(code_projects_root) if code_projects_root else None,
        projects_excluded=tuple(
            name.strip()
            for name in environment.get("PROJECTS_EXCLUDE", "").split(",")
            if name.strip()
        ),
        project_permission_mode=permission_mode,
        project_task_timeout_s=int(timeout_min) * 60.0,
        speaker=load_speaker_settings(environment),
    )
