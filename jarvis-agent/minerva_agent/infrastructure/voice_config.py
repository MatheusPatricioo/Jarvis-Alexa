from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from minerva_agent.infrastructure.config import (
    DEFAULT_PROJECTS_ROOT,
    AiSettings,
    ConfigError,
    load_ai_settings,
)
from minerva_agent.infrastructure.voicestudio_tts import DEFAULT_URL, check_local_url
from minerva_agent.infrastructure.windows_hotkey import parse_hotkey

MIN_PHONE_TOKEN_LENGTH = 16
DEFAULT_HOTKEY = "ctrl+alt+j"
# Claude Code permission modes; bypassPermissions is left out on purpose for spoken tasks.
PROJECT_PERMISSION_MODES = ("default", "acceptEdits", "plan", "auto", "dontAsk")
# The placeholder drawings shipped with the agent; AVATAR_DIRECTORY points to your own.
DEFAULT_AVATAR_DIRECTORY = Path(__file__).resolve().parents[2] / "avatar"
# The avatar's own data, next to the agent on drive D (all git-ignored).
AGENT_DIRECTORY = Path(__file__).resolve().parents[2]
DEFAULT_AVATAR_MONITOR = "2"
# Ends a phrase 300 ms sooner than the old 700. A pause after "Minerva," that ends the clip
# still works: the wake word alone keeps Minerva listening for the next clip.
DEFAULT_SILENCE_MS = "400"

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


TTS_ENGINES = ("piper", "sapi", "voicestudio")
# Long answers stay on screen; the voice reads the first sentences.
DEFAULT_TTS_MAX_CHARS = "400"
# Echo of the speakers in the room after Minerva stops; not measured, a safe margin.
DEFAULT_TTS_ECHO_TAIL_MS = "400"


@dataclass(frozen=True)
class TtsSettings:
    enabled: bool
    engine: str
    """piper (TTS_MODEL_DIR, better voice), sapi (a Windows voice, nothing to download) or
    voicestudio (a local VoiceStudio app; Piper, or else the Windows voice, when it fails)."""
    model_directory: Path | None
    voice_name: str
    speed: float
    volume: float
    max_chars: int
    echo_tail_ms: int
    voicestudio_url: str = DEFAULT_URL
    voicestudio_voice: str = "default"
    voicestudio_model: str = "omnivoice"
    effect_echo: float = 0.0
    """0 to 1: the short echo of the voice effect (0 with TTS_EFFECT=off)."""
    effect_metal: float = 0.0


def _number(
    environment: Mapping[str, str], name: str, default: str, low: float, high: float
) -> float:
    raw = environment.get(name) or default
    try:
        value = float(raw)
    except ValueError:
        value = low - 1
    if not low <= value <= high:
        raise ConfigError(f"{name} must be a number from {low:g} to {high:g}, not {raw!r}")
    return value


def load_tts_settings(environment: Mapping[str, str]) -> TtsSettings:
    """TTS=on|off (on); TTS_ENGINE=piper|sapi|voicestudio (piper when TTS_MODEL_DIR is set)."""
    enabled = (environment.get("TTS") or "on").strip().lower()
    if enabled not in ("on", "off"):
        raise ConfigError("TTS must be on or off")
    model = environment.get("TTS_MODEL_DIR") or None
    engine = (environment.get("TTS_ENGINE") or ("piper" if model else "sapi")).strip().lower()
    if engine not in TTS_ENGINES:
        raise ConfigError(f"TTS_ENGINE takes {', '.join(TTS_ENGINES)}")
    if enabled == "on" and engine == "piper" and model is None:
        raise ConfigError("TTS_ENGINE=piper needs TTS_MODEL_DIR (the Piper voice folder)")
    try:
        voicestudio_url = check_local_url(environment.get("TTS_VOICESTUDIO_URL") or DEFAULT_URL)
    except ValueError as error:
        raise ConfigError(f"TTS_VOICESTUDIO_URL: {error}") from error
    effect = (environment.get("TTS_EFFECT") or "off").strip().lower()
    if effect not in ("on", "off"):
        raise ConfigError("TTS_EFFECT must be on or off")
    effect_on = effect == "on"
    return TtsSettings(
        enabled=enabled == "on",
        engine=engine,
        model_directory=Path(model) if model else None,
        voice_name=environment.get("TTS_VOICE") or "Maria",
        speed=_number(environment, "TTS_SPEED", "1.0", 0.5, 2.0),
        volume=_number(environment, "TTS_VOLUME", "1.0", 0.0, 1.0),
        max_chars=int(_number(environment, "TTS_MAX_CHARS", DEFAULT_TTS_MAX_CHARS, 40, 4000)),
        echo_tail_ms=int(
            _number(environment, "TTS_ECHO_TAIL_MS", DEFAULT_TTS_ECHO_TAIL_MS, 0, 3000)
        ),
        voicestudio_url=voicestudio_url,
        voicestudio_voice=environment.get("TTS_VOICESTUDIO_VOICE") or "default",
        voicestudio_model=environment.get("TTS_VOICESTUDIO_MODEL") or "omnivoice",
        effect_echo=_number(environment, "TTS_EFFECT_ECHO", "0.3", 0.0, 1.0) if effect_on else 0.0,
        effect_metal=_number(environment, "TTS_EFFECT_METAL", "0.3", 0.0, 1.0) if effect_on else 0.0,
    )


@dataclass(frozen=True)
class VoiceConfig:
    apps_file: Path
    routines_file: Path
    log_directory: Path
    projects_root: Path
    ai: AiSettings
    wake_word: str
    silence_ms: int
    """Quiet that ends a phrase; less is faster, too little cuts a pause mid-command."""
    whisper_model: str
    whisper_model_directory: Path
    phone_host: str
    phone_port: int
    phone_token: str | None
    microphones: list[str]
    """PC microphones by sounddevice name or index; "default" is the Windows default."""
    avatar_directory: Path
    avatar_port: int
    avatar_monitor: int
    """Monitor number for the avatar (Windows' Settings > Display); the primary if absent."""
    avatar_presets_file: Path
    avatar_browser_profile: Path
    avatar_exports_directory: Path
    hotkey: str | None
    code_projects_root: Path | None
    """Folder whose subfolders are the projects Minerva follows up; None turns it off."""
    projects_excluded: tuple[str, ...]
    project_permission_mode: str
    project_task_timeout_s: float
    speaker: SpeakerSettings
    tts: TtsSettings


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
    avatar_monitor = environment.get("AVATAR_MONITOR") or DEFAULT_AVATAR_MONITOR
    if not avatar_monitor.isdigit() or not 1 <= int(avatar_monitor) <= 9:
        raise ConfigError("AVATAR_MONITOR must be a monitor number from 1 to 9")
    silence_ms = environment.get("VOICE_SILENCE_MS") or DEFAULT_SILENCE_MS
    if not silence_ms.isdigit() or not 200 <= int(silence_ms) <= 2000:
        raise ConfigError("VOICE_SILENCE_MS must be from 200 to 2000 milliseconds")

    return VoiceConfig(
        apps_file=Path(environment["APPS_FILE"]),
        routines_file=Path(environment["ROUTINES_FILE"]),
        log_directory=Path(environment["LOG_DIRECTORY"]),
        projects_root=Path(environment.get("PROJECTS_ROOT", DEFAULT_PROJECTS_ROOT)),
        ai=load_ai_settings(environment),
        wake_word=environment.get("VOICE_WAKE_WORD", "minerva"),
        silence_ms=int(silence_ms),
        whisper_model=environment.get("WHISPER_MODEL", "large-v3-turbo"),
        whisper_model_directory=Path(environment["WHISPER_MODEL_DIRECTORY"]),
        # All interfaces: the phone reaches the PC over the home Wi-Fi. The token guards it.
        phone_host=environment.get("VOICE_PHONE_HOST", "0.0.0.0"),  # noqa: S104
        phone_port=int(environment.get("VOICE_PHONE_PORT", "8775")),
        phone_token=phone_token,
        microphones=microphones,
        avatar_directory=Path(environment.get("AVATAR_DIRECTORY") or DEFAULT_AVATAR_DIRECTORY),
        avatar_port=int(environment.get("AVATAR_PORT", "8776")),
        avatar_monitor=int(avatar_monitor),
        avatar_presets_file=Path(
            environment.get("AVATAR_PRESETS_FILE") or AGENT_DIRECTORY / "avatar-presets.json"
        ),
        avatar_browser_profile=Path(
            environment.get("AVATAR_BROWSER_PROFILE") or AGENT_DIRECTORY / ".avatar-browser"
        ),
        avatar_exports_directory=Path(
            environment.get("AVATAR_EXPORTS_DIRECTORY") or AGENT_DIRECTORY / "avatar-exports"
        ),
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
        tts=load_tts_settings(environment),
    )
