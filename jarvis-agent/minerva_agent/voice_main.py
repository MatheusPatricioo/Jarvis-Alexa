import logging
import os
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv

from minerva_agent.application.action_registry import ActionRegistry
from minerva_agent.application.actions.github import Screen
from minerva_agent.application.actions.open_app_context import OpenAppContextAction
from minerva_agent.application.actions.pilot import PilotAction
from minerva_agent.application.actions.project_question import ProjectQuestionAction
from minerva_agent.application.actions.project_task import ProjectTaskAction
from minerva_agent.application.actions.security_scan import SecurityScanAction
from minerva_agent.application.actions.set_reminder import ReminderClock
from minerva_agent.application.avatar_hub import AvatarHub
from minerva_agent.application.barge_in import BargeIn
from minerva_agent.application.confirmation_gate import (
    ConfirmationGate,
    Policy,
    Risk,
    load_policies,
)
from minerva_agent.application.conversation import Conversation
from minerva_agent.application.echo_guard import EchoGuard
from minerva_agent.application.fallback_speech import FallbackSpeech
from minerva_agent.application.guardrails import GuardedModel
from minerva_agent.application.manual_activation import ManualActivation
from minerva_agent.application.notifying_outcome_listener import NotifyingOutcomeListener
from minerva_agent.application.ports import Notifier, SpeechToText, TextToSpeech
from minerva_agent.application.process_utterance import ProcessUtteranceUseCase, says_minerva
from minerva_agent.application.speaker_gate import SpeakerGate
from minerva_agent.application.spoken_done_listener import SpokenDoneListener
from minerva_agent.application.voice_confirmer import VoiceConfirmer
from minerva_agent.application.voice_loop import VoiceLoop
from minerva_agent.application.voice_output import VoiceOutput
from minerva_agent.areas import build_areas
from minerva_agent.areas.avatar import avatar_area
from minerva_agent.areas.github import github_area
from minerva_agent.areas.memory import memory_area
from minerva_agent.areas.reminders import reminders_area
from minerva_agent.areas.security import security_area
from minerva_agent.areas.session import session_area
from minerva_agent.composition import (
    build_action_registry,
    build_model_router,
    configure_logging,
    guarded_local,
    start_local_model,
)
from minerva_agent.domain.action import Action
from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.errors import SpeechError
from minerva_agent.infrastructure.avatar_remote import AvatarRemote
from minerva_agent.infrastructure.avatar_server import AvatarServer
from minerva_agent.infrastructure.claude_code_model import ClaudeCodeModel
from minerva_agent.infrastructure.claude_code_project_agent import ClaudeCodeProjectAgent
from minerva_agent.infrastructure.config import AiSettings, ConfigError
from minerva_agent.infrastructure.faster_whisper_transcriber import FasterWhisperTranscriber
from minerva_agent.infrastructure.folder_arguments import folder_arguments
from minerva_agent.infrastructure.game_watcher import (
    DEFAULT_GAME_PROCESSES,
    GameWatcher,
    game_detector,
    process_ids,
    running_process_names,
)
from minerva_agent.infrastructure.guardrails_setup import guard
from minerva_agent.infrastructure.installed_apps import build_app_catalog
from minerva_agent.infrastructure.json_memory_store import JsonMemoryStore
from minerva_agent.infrastructure.json_preset_store import JsonPresetStore
from minerva_agent.infrastructure.json_voiceprint_store import JsonVoiceprintStore
from minerva_agent.infrastructure.logging_notifier import LoggingNotifier
from minerva_agent.infrastructure.logging_outcome_listener import LoggingOutcomeListener
from minerva_agent.infrastructure.merged_audio_sources import ClipStream, merge_audio_sources
from minerva_agent.infrastructure.message_box_confirmer import MessageBoxConfirmer
from minerva_agent.infrastructure.microphone_audio_source import MicrophoneAudioSource
from minerva_agent.infrastructure.model_pilot_planner import ModelPilotPlanner
from minerva_agent.infrastructure.ollama_model import GPU_RELEASED, OllamaModel
from minerva_agent.infrastructure.phone_audio_source import PhoneAudioSource
from minerva_agent.infrastructure.piper_tts import PiperTextToSpeech
from minerva_agent.infrastructure.portuguese_command_matcher import PortugueseCommandMatcher
from minerva_agent.infrastructure.project_documents import ProjectDocuments, list_projects
from minerva_agent.infrastructure.sapi_tts import SapiTextToSpeech, sapi_rate
from minerva_agent.infrastructure.sherpa_voice_embedder import SherpaVoiceEmbedder
from minerva_agent.infrastructure.sounddevice_player import SoundDevicePlayer
from minerva_agent.infrastructure.speech_segmenter import PRE_ROLL_MS, SpeechSegmenter
from minerva_agent.infrastructure.sqlite_reminders import SqliteReminders
from minerva_agent.infrastructure.status_file import StatusFile
from minerva_agent.infrastructure.subprocess_app_launcher import SubprocessAppLauncher
from minerva_agent.infrastructure.uia_desktop import UiaDesktop
from minerva_agent.infrastructure.user_stop_switch import UserStopSwitch
from minerva_agent.infrastructure.voice_config import (
    SpeakerSettings,
    TtsSettings,
    VoiceConfig,
    load_voice_config,
)
from minerva_agent.infrastructure.voice_effect import VoiceEffect
from minerva_agent.infrastructure.voicestudio_tts import VoiceStudioTextToSpeech
from minerva_agent.infrastructure.wake_gated_transcriber import WakeGatedTranscriber
from minerva_agent.infrastructure.weekly_cleanup import WEEKLY_CLEANUP_FILE, WeeklyCleanup
from minerva_agent.infrastructure.windows_game_boost import GAME, GameBoost
from minerva_agent.infrastructure.windows_hotkey import GlobalHotkey
from minerva_agent.infrastructure.windows_monitors import list_monitors
from minerva_agent.infrastructure.windows_pc_cleaner import WindowsPcCleaner
from minerva_agent.infrastructure.windows_security_scan import (
    ConsoleWatcher,
    TextScanReport,
    WindowsRemedies,
    WindowsSecurityScanner,
)
from minerva_agent.infrastructure.windows_session import watch_session_lock

logger = logging.getLogger(__name__)
# After Minerva answers (the window opens when his voice ends), the reply needs no "Minerva":
# long enough to think of the next question in a conversation.
CONVERSATION_WINDOW_S = 20.0


def voice_level(rms: float) -> float:
    """Microphone loudness (int16 RMS) as 0..1 for the avatar; quiet speech still moves it."""
    return float(min(max(rms - 300.0, 0.0) / 3000.0, 1.0) ** 0.6)


def build_audio_streams(
    config: VoiceConfig,
    avatar: AvatarHub,
    guard: EchoGuard,
    interrupt: Callable[[AudioClip], bool] = lambda clip: False,
) -> list[ClipStream]:
    """The phone (if paired) and every PC microphone, each named for the logs. While Minerva
    speaks the mics hear him, so they do not move the orb then (his voice does); `interrupt`
    sees the speech still being recorded, to cut him off when the owner talks over him."""

    def listening() -> None:
        if not guard.speaking:
            avatar.show(AvatarState.LISTENING)

    def dropped() -> None:
        if not guard.speaking:
            avatar.show(AvatarState.IDLE)

    def heard_level(rms: float) -> None:
        if not guard.speaking:
            avatar.level(voice_level(rms))

    def segmenter() -> SpeechSegmenter:
        return SpeechSegmenter(
            silence_ms=config.silence_ms,
            on_speech_start=listening,
            on_speech_dropped=dropped,
            on_level=heard_level,
            on_partial=interrupt,
        )

    streams: list[ClipStream] = []
    if config.phone_token:
        phone = PhoneAudioSource(
            config.phone_host, config.phone_port, config.phone_token, segmenter()
        )
        streams.append(phone.clips)
    for index, device in enumerate(config.microphones):
        selected: str | int | None = None if device == "default" else device
        if isinstance(selected, str) and selected.isdigit():
            selected = int(selected)
        microphone = MicrophoneAudioSource(selected, segmenter(), f"pc-mic-{index + 1}")
        streams.append(microphone.clips)
    return streams


def guardrails_screen(ai: AiSettings) -> Screen:
    """The guardrails' filters for text that is not a model's (a repository to install).
    With the guardrails turned off in guardrails.toml, nothing is filtered."""
    guarded = guard(OllamaModel(ai.ollama_url, ai.local_model), ai.guardrails_file, ai.ollama_url, ai.guardrails_log)[0]
    return guarded.screen if isinstance(guarded, GuardedModel) else lambda text: None


def watch_games(ai: AiSettings, planner_system: str, avatar: AvatarHub, data: Path) -> None:
    """The local model stays loaded and warm, except while a game runs: then it lets the
    GPU go and Claude answers until the game closes (idea from Open Ultron, Apache-2.0).
    While cs2.exe runs, the owner's rule also tunes the PC for it (GameBoost)."""
    local = OllamaModel(ai.ollama_url, ai.local_model)
    # The guardrails' classifier is a model on the GPU too: it leaves and comes back with it.
    classifier = guard(local, ai.guardrails_file, ai.ollama_url, ai.guardrails_log)[1]

    def game_opened() -> None:
        GPU_RELEASED.set()
        avatar.set_game_mode(True)
        local.unload()
        if classifier:
            classifier.unload()

    def game_closed() -> None:
        GPU_RELEASED.clear()
        avatar.set_game_mode(False)
        # Game mode closes Ollama during a match: it is started again first.
        start_local_model(ai)
        local.warm(planner_system)
        if classifier:
            classifier.warm()

    games = os.environ.get("GAME_PROCESSES", "")
    names = [name.strip() for name in games.split(",") if name.strip()]
    detector = game_detector(names or DEFAULT_GAME_PROCESSES)
    GameWatcher(game_opened, game_closed, detector).start()
    if sys.platform == "win32":
        boost = GameBoost(data / GAME_BOOST_FILE, running_process_names, lambda: process_ids(GAME))
        # Only cs2.exe itself: a full-screen video is not a match.
        GameWatcher(
            boost.start, boost.stop, lambda: GAME in running_process_names(), while_gaming=boost.keep
        ).start()


def build_pilot_actions(config: VoiceConfig) -> list[Action]:
    """Pilot drives the mouse, so it is voice only (the owner is at the PC to stop it)
    and Windows only."""
    if sys.platform != "win32":
        return []
    desktop = UiaDesktop()
    # The screen's text never goes to the free cloud: Pilot uses the local model and Claude.
    planner = ModelPilotPlanner(build_model_router(replace(config.ai, cloud_keys_file=None)))
    return [PilotAction(desktop, desktop, planner, UserStopSwitch(), MessageBoxConfirmer())]


def build_voice_output(
    settings: TtsSettings, notifier: Notifier, guard: EchoGuard, avatar: AvatarHub
) -> Notifier:
    """Minerva speaks every notice (TTS=on), on the CPU so game mode keeps the GPU."""
    if not settings.enabled:
        return notifier
    speech: TextToSpeech = SapiTextToSpeech(settings.voice_name, sapi_rate(settings.speed))
    if settings.engine in ("piper", "voicestudio") and settings.model_directory is not None:
        try:
            piper = PiperTextToSpeech(settings.model_directory, settings.speed)
        except SpeechError:
            # A moved voice folder must not keep Minerva from opening: the Windows voice speaks.
            logger.warning("Piper voice unusable, using the Windows voice", exc_info=True)
        else:
            # Loading the voice takes a second or two; the first reply must not wait for it.
            threading.Thread(target=piper.warm_up, daemon=True).start()
            speech = piper
    if settings.engine == "voicestudio":
        # VoiceStudio runs as its own app; when it is closed or slow, Piper (or SAPI) speaks.
        studio = VoiceStudioTextToSpeech(
            settings.voicestudio_url,
            settings.voicestudio_voice,
            settings.voicestudio_model,
            settings.speed,
        )
        speech = FallbackSpeech(studio, speech)
    if settings.effect_echo or settings.effect_metal:
        speech = VoiceEffect(speech, settings.effect_echo, settings.effect_metal)
    player = SoundDevicePlayer(settings.volume)
    return VoiceOutput(notifier, speech, player, guard, avatar, settings.max_chars)


def build_project_actions(
    config: VoiceConfig, notifier: Notifier
) -> tuple[list[Action], list[str]]:
    """Follow-up of the projects in CODE_PROJECTS_ROOT: tasks go to Claude Code inside the
    project folder; questions are answered by the local model from the project notes."""
    root = config.code_projects_root
    if root is None:
        return [], []
    projects = list_projects(root, config.projects_excluded)
    status = StatusFile()
    ai = config.ai
    claude_code = ClaudeCodeModel(
        ai.claude_code_executable, ai.claude_code_model, timeout_s=config.project_task_timeout_s
    )
    agent = ClaudeCodeProjectAgent(
        claude_code, ai.claude_code_executable, config.project_permission_mode
    )
    actions: list[Action] = [
        ProjectTaskAction(root, agent, status, MessageBoxConfirmer("Minerva projetos"), notifier),
        ProjectQuestionAction(
            ProjectDocuments(root, projects, status),
            guarded_local(ai, ai.local_model),
            notifier,
        ),
    ]
    return actions, projects


MEMORY_FILE = "memories.json"
REMINDERS_FILE = "reminders.db"
# The power plan to put back after a match, kept across a Minerva restart.
GAME_BOOST_FILE = "game-boost.json"
# Scan reports and the quarantine, next to apps.json on drive D.
SCAN_FOLDER = "varredura"

# Names Whisper mangles in Portuguese ("tubo", "Spotif"); a hint, not a filter.
WHISPER_HOTWORDS = "YouTube Spotify Google Chrome"

ENROLL_HINT = "cadastre a sua voz: Cadastrar-voz.cmd (ou python -m minerva_agent.voice_enroll)"


def build_speaker_gate(settings: SpeakerSettings) -> SpeakerGate | None:
    """Only the owner's voice gives commands, when SPEAKER_MODEL is set."""
    if settings.model_path is None:
        return None
    try:
        voiceprint = JsonVoiceprintStore(settings.voiceprint_file).load()
    except ValueError as error:
        raise ConfigError(f"{error}; {ENROLL_HINT}") from error
    if voiceprint is None:
        raise ConfigError(
            f"SPEAKER_MODEL está ligado mas nenhuma voz foi cadastrada; {ENROLL_HINT}"
        )
    try:
        return SpeakerGate(SherpaVoiceEmbedder(settings.model_path), voiceprint, settings.threshold)
    except ValueError as error:
        raise ConfigError(f"{error}; {ENROLL_HINT}") from error


def confirm_timeout_s(environment: Mapping[str, str]) -> float:
    """CONFIRM_TIMEOUT_S: how long a "confirma?" waits for the spoken answer (default 10)."""
    raw = environment.get("CONFIRM_TIMEOUT_S", "").strip() or "10"
    try:
        seconds = float(raw)
    except ValueError:
        seconds = 0.0
    if not 0 < seconds <= 120:
        raise ConfigError(f"CONFIRM_TIMEOUT_S deve ser um número de 1 a 120 segundos, não {raw!r}")
    return seconds


def confirm_policies(environment: Mapping[str, str]) -> dict[Risk, Policy]:
    try:
        return load_policies(environment)
    except ValueError as error:
        raise ConfigError(f"CONFIRM_*: use allow, ask ou deny ({error})") from error


@dataclass(frozen=True)
class VoiceChannel:
    voice_loop: VoiceLoop
    avatar_server: AvatarServer
    hotkey: GlobalHotkey | None
    muted: threading.Event
    """Set: every clip is dropped (the tray's "Microfone mudo")."""

    def start_background(self) -> None:
        """The avatar page, the lock watcher and the activation hotkey; none blocks."""
        self.avatar_server.start()
        watch_session_lock(self.avatar_server.hub.set_locked)
        if self.hotkey:
            self.hotkey.start()

    def listen(self) -> None:
        """Blocks while Minerva listens."""
        self.voice_loop.run()


def warm_up(model: FasterWhisperTranscriber, loaded: Callable[[], None]) -> None:
    started = time.monotonic()
    try:
        model.warm_up()
    finally:
        # A failed load is retried on the first clip; the gray must not stay forever.
        logger.info("%s ready in %.1fs", threading.current_thread().name, time.monotonic() - started)
        loaded()


def build_voice_channel(
    config: VoiceConfig,
    notifier: Notifier | None = None,
    quit_app: Callable[[], None] | None = None,
    muted: threading.Event | None = None,
) -> VoiceChannel:
    """Phone and PC mics -> Whisper -> actions, with the avatar page showing each step and
    the hotkey as a stand-in for the wake word. Nothing runs until it is started.
    """
    avatar = AvatarHub()
    server = AvatarServer(
        avatar,
        JsonPresetStore(config.avatar_presets_file),
        config.avatar_directory,
        config.avatar_exports_directory,
        monitors=lambda: [monitor.to_json() for monitor in list_monitors()],
        port=config.avatar_port,
    )
    manual_activation = ManualActivation(CONVERSATION_WINDOW_S)
    conversation = Conversation()

    guard = EchoGuard(config.silence_ms / 1000, config.tts.echo_tail_ms / 1000, PRE_ROLL_MS / 1000)
    notifier = build_voice_output(config.tts, notifier or LoggingNotifier(), guard, avatar)
    transcriber = FasterWhisperTranscriber(
        config.whisper_model,
        config.whisper_model_directory,
        hotwords=f"{config.wake_word.title()} {WHISPER_HOTWORDS}",
    )
    speaker_gate = build_speaker_gate(config.speaker)
    light = FasterWhisperTranscriber(
        os.environ.get("WAKE_WHISPER_MODEL", "tiny"),
        config.whisper_model_directory,
        hotwords=config.wake_word.title(),
        on_cpu=True,
    )
    # Gray on screen until both Whisper models are in memory: she cannot hear before that.
    loaded = avatar.track_loading(2)
    for name, model in (("whisper-load", transcriber), ("whisper-wake-load", light)):
        threading.Thread(target=warm_up, args=(model, loaded), daemon=True, name=name).start()
    # The use case is built below; the wake check asks it whether "Minerva" is needed now.
    use_case: list[ProcessUtteranceUseCase] = []
    heard: SpeechToText = transcriber
    if os.environ.get("WAKE_GATE", "on") != "off" and config.wake_word.lower() == "minerva":
        heard = WakeGatedTranscriber(
            light,
            transcriber,
            lambda: not use_case or use_case[0].takes_phrases_without_wake_word(),
            says_minerva,
        )
    keep_spoken = guard.keep
    interrupt_spoken: Callable[[AudioClip], bool] = lambda clip: False
    if isinstance(notifier, VoiceOutput):
        barge_in = BargeIn(guard, light, notifier, says_minerva, speaker_gate)
        keep_spoken, interrupt_spoken = barge_in.keep, barge_in.interrupt
    muted = muted or threading.Event()

    def keep(clip: AudioClip) -> bool:
        return not muted.is_set() and keep_spoken(clip)

    def interrupt(clip: AudioClip) -> bool:
        return not muted.is_set() and interrupt_spoken(clip)

    clips = merge_audio_sources(build_audio_streams(config, avatar, guard, interrupt), keep)
    confirmer = VoiceConfirmer(
        clips, transcriber, notifier, speaker_gate, confirm_timeout_s(os.environ)
    )
    project_actions, project_names = build_project_actions(config, notifier)
    gate = ConfirmationGate(confirmer, confirm_policies(os.environ))
    # Memories and reminders sit next to apps.json, on drive D and out of git.
    data = config.apps_file.parent
    reminders = SqliteReminders(data / REMINDERS_FILE)
    ReminderClock(reminders, notifier.notify).start()
    # Watches from the start, so a scan can say who opened a console that flashed earlier.
    consoles = ConsoleWatcher()
    consoles.start()
    scans = data / SCAN_FOLDER
    scan = SecurityScanAction(
        WindowsSecurityScanner(consoles), WindowsRemedies(scans / "quarentena"), TextScanReport(scans), gate
    )
    areas = [
        *build_areas(os.environ, gate),
        avatar_area(AvatarRemote(server)),
        reminders_area(reminders, gate),
        memory_area(JsonMemoryStore(data / MEMORY_FILE), gate),
        security_area(scan, WindowsPcCleaner(), gate),
        github_area(os.environ, gate, guardrails_screen(config.ai)),
        *([session_area(quit_app)] if quit_app else []),
    ]
    # The registry is built with this action in it, so the action reaches it later.
    registry: list[ActionRegistry] = []
    open_in_context = OpenAppContextAction(
        build_app_catalog(config.apps_file),
        SubprocessAppLauncher(),
        config.code_projects_root or config.projects_root,
        project_names,
        confirmer,
        folder_arguments,
        lambda command: registry[0].execute(command),
    )
    action_registry, app_catalog, routine_names, planner_system = build_action_registry(
        config,
        [*build_pilot_actions(config), *project_actions, open_in_context],
        areas,
        conversation,
        gate,
    )
    registry.append(action_registry)
    watch_games(config.ai, planner_system, avatar, data)
    WeeklyCleanup(WindowsPcCleaner(), data / WEEKLY_CLEANUP_FILE, scan=scan.report_only).start()
    rules = [rule for area in areas for rule in area.phrase_rules]
    process_utterance = ProcessUtteranceUseCase(
        wake_word=config.wake_word,
        matcher=PortugueseCommandMatcher(
            # Live: apps installed while Minerva runs are known a few minutes later.
            app_catalog.app_names,
            routine_names,
            project_names,
            rules,
            editor=os.environ.get("EDITOR_APP", "phpstorm").strip() or None,
        ),
        action_registry=action_registry,
        # The avatar first: the spoken reply then pulses over the reply already on screen.
        listeners=[
            LoggingOutcomeListener(),
            avatar,
            NotifyingOutcomeListener(notifier),
            *([SpokenDoneListener(notifier.say)] if isinstance(notifier, VoiceOutput) else []),
        ],
        avatar=avatar,
        manual_activation=manual_activation,
        conversation=conversation,
    )

    def on_hotkey() -> None:
        manual_activation.arm()
        avatar.show(AvatarState.LISTENING)
        # Opening the window can wait for the browser; the hotkey thread must not.
        threading.Thread(target=server.window.show, daemon=True).start()
        # shortcut: a timer per press; nothing said in time sends the avatar back to idle.
        timer = threading.Timer(manual_activation.window_s, idle_if_unused)
        timer.daemon = True
        timer.start()

    def idle_if_unused() -> None:
        if manual_activation.take_expired():
            avatar.show(AvatarState.IDLE)

    hotkey = GlobalHotkey(config.hotkey, on_hotkey) if config.hotkey else None
    use_case.append(process_utterance)
    voice_loop = VoiceLoop(clips, heard, process_utterance, avatar, speaker_gate)
    return VoiceChannel(voice_loop, server, hotkey, muted)


def main() -> None:
    """Composition root of the voice channel in a console window."""
    load_dotenv()
    config = load_voice_config(os.environ)
    configure_logging(config.log_directory, "minerva-voice.log")
    start_local_model(config.ai)
    channel = build_voice_channel(config)
    channel.start_background()
    channel.listen()


if __name__ == "__main__":
    main()
