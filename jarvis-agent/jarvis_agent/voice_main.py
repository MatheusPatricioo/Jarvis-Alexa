import os

from dotenv import load_dotenv

from jarvis_agent.application.ports import AvatarDisplay
from jarvis_agent.application.process_utterance import ProcessUtteranceUseCase
from jarvis_agent.application.voice_loop import VoiceLoop
from jarvis_agent.composition import build_action_registry, configure_logging
from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.infrastructure.avatar_server import AvatarServer
from jarvis_agent.infrastructure.faster_whisper_transcriber import FasterWhisperTranscriber
from jarvis_agent.infrastructure.held_avatar_state import HeldAvatarState
from jarvis_agent.infrastructure.logging_outcome_listener import LoggingOutcomeListener
from jarvis_agent.infrastructure.merged_audio_sources import ClipStream, merge_audio_sources
from jarvis_agent.infrastructure.microphone_audio_source import MicrophoneAudioSource
from jarvis_agent.infrastructure.phone_audio_source import PhoneAudioSource
from jarvis_agent.infrastructure.portuguese_command_matcher import PortugueseCommandMatcher
from jarvis_agent.infrastructure.speech_segmenter import SpeechSegmenter
from jarvis_agent.infrastructure.voice_config import VoiceConfig, load_voice_config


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


def build_voice_channel(config: VoiceConfig) -> tuple[VoiceLoop, AvatarServer]:
    """Phone and PC mics -> Whisper -> actions, with the avatar page showing each step.

    Nothing runs yet: start the server and run the loop (it blocks while it listens).
    """
    avatar = HeldAvatarState()
    server = AvatarServer(avatar.current, config.avatar_directory, port=config.avatar_port)

    action_registry, app_catalog, routine_names = build_action_registry(config)
    process_utterance = ProcessUtteranceUseCase(
        wake_word=config.wake_word,
        matcher=PortugueseCommandMatcher(app_catalog.app_names(), routine_names),
        action_registry=action_registry,
        listeners=[LoggingOutcomeListener()],
        avatar=avatar,
    )
    transcriber = FasterWhisperTranscriber(config.whisper_model, config.whisper_model_directory)
    clips = merge_audio_sources(build_audio_streams(config, avatar))
    return VoiceLoop(clips, transcriber, process_utterance, avatar), server


def main() -> None:
    """Composition root of the voice channel in a console window."""
    load_dotenv()
    config = load_voice_config(os.environ)
    configure_logging(config.log_directory, "jarvis-voice.log")
    voice_loop, avatar_server = build_voice_channel(config)
    avatar_server.start()
    voice_loop.run()


if __name__ == "__main__":
    main()
