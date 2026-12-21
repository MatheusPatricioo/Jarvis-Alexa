import os
import sys
import threading
from dataclasses import dataclass
from typing import cast

from anthropic import Anthropic
from dotenv import load_dotenv

from jarvis_agent.application.actions.pilot import PilotAction
from jarvis_agent.application.manual_activation import ManualActivation
from jarvis_agent.application.ports import AvatarDisplay
from jarvis_agent.application.process_utterance import ProcessUtteranceUseCase
from jarvis_agent.application.voice_loop import VoiceLoop
from jarvis_agent.composition import build_action_registry, configure_logging
from jarvis_agent.domain.action import Action
from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.infrastructure.avatar_server import AvatarServer
from jarvis_agent.infrastructure.claude_action_planner import ClaudeMessages
from jarvis_agent.infrastructure.claude_pilot_planner import ClaudePilotPlanner
from jarvis_agent.infrastructure.faster_whisper_transcriber import FasterWhisperTranscriber
from jarvis_agent.infrastructure.held_avatar_state import HeldAvatarState
from jarvis_agent.infrastructure.logging_outcome_listener import LoggingOutcomeListener
from jarvis_agent.infrastructure.merged_audio_sources import ClipStream, merge_audio_sources
from jarvis_agent.infrastructure.message_box_confirmer import MessageBoxConfirmer
from jarvis_agent.infrastructure.microphone_audio_source import MicrophoneAudioSource
from jarvis_agent.infrastructure.phone_audio_source import PhoneAudioSource
from jarvis_agent.infrastructure.portuguese_command_matcher import PortugueseCommandMatcher
from jarvis_agent.infrastructure.speech_segmenter import SpeechSegmenter
from jarvis_agent.infrastructure.uia_desktop import UiaDesktop
from jarvis_agent.infrastructure.user_stop_switch import UserStopSwitch
from jarvis_agent.infrastructure.voice_config import VoiceConfig, load_voice_config
from jarvis_agent.infrastructure.windows_hotkey import GlobalHotkey


def build_audio_streams(config: VoiceConfig, avatar: AvatarDisplay) -> list[ClipStream]:
    """The phone (if paired) and every PC microphone, each named for the logs."""

    def segmenter() -> SpeechSegmenter:
        return SpeechSegmenter(
            on_speech_start=lambda: avatar.show(AvatarState.LISTENING),
            on_speech_dropped=lambda: avatar.show(AvatarState.IDLE),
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


def build_pilot_actions(config: VoiceConfig) -> list[Action]:
    """Pilot drives the mouse, so it is voice only (the owner is at the PC to stop it),
    Windows only, and needs Claude to read the screen."""
    if sys.platform != "win32" or not config.anthropic_api_key:
        return []
    client = Anthropic(api_key=config.anthropic_api_key)
    desktop = UiaDesktop()
    planner = ClaudePilotPlanner(cast(ClaudeMessages, client.messages), config.claude_strong_model)
    return [PilotAction(desktop, desktop, planner, UserStopSwitch(), MessageBoxConfirmer())]


@dataclass(frozen=True)
class VoiceChannel:
    voice_loop: VoiceLoop
    avatar_server: AvatarServer
    hotkey: GlobalHotkey | None

    def start_background(self) -> None:
        """The avatar page and the activation hotkey; neither blocks."""
        self.avatar_server.start()
        if self.hotkey:
            self.hotkey.start()

    def listen(self) -> None:
        """Blocks while Jarvis listens."""
        self.voice_loop.run()


def build_voice_channel(config: VoiceConfig) -> VoiceChannel:
    """Phone and PC mics -> Whisper -> actions, with the avatar page showing each step and
    the hotkey as a stand-in for the wake word. Nothing runs until it is started.
    """
    avatar = HeldAvatarState()
    server = AvatarServer(avatar.current, config.avatar_directory, port=config.avatar_port)
    manual_activation = ManualActivation()

    action_registry, app_catalog, routine_names = build_action_registry(
        config, build_pilot_actions(config)
    )
    process_utterance = ProcessUtteranceUseCase(
        wake_word=config.wake_word,
        matcher=PortugueseCommandMatcher(app_catalog.app_names(), routine_names),
        action_registry=action_registry,
        listeners=[LoggingOutcomeListener()],
        avatar=avatar,
        manual_activation=manual_activation,
    )
    transcriber = FasterWhisperTranscriber(config.whisper_model, config.whisper_model_directory)
    clips = merge_audio_sources(build_audio_streams(config, avatar))

    def on_hotkey() -> None:
        manual_activation.arm()
        avatar.show(AvatarState.LISTENING)
        # shortcut: a timer per press; nothing said in time sends the avatar back to idle.
        timer = threading.Timer(manual_activation.window_s, idle_if_unused)
        timer.daemon = True
        timer.start()

    def idle_if_unused() -> None:
        if manual_activation.take_expired():
            avatar.show(AvatarState.IDLE)

    hotkey = GlobalHotkey(config.hotkey, on_hotkey) if config.hotkey else None
    return VoiceChannel(VoiceLoop(clips, transcriber, process_utterance, avatar), server, hotkey)


def main() -> None:
    """Composition root of the voice channel in a console window."""
    load_dotenv()
    config = load_voice_config(os.environ)
    configure_logging(config.log_directory, "jarvis-voice.log")
    channel = build_voice_channel(config)
    channel.start_background()
    channel.listen()


if __name__ == "__main__":
    main()
