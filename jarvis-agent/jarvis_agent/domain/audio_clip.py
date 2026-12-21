from dataclasses import dataclass

SAMPLE_RATE = 16_000
"""Every audio source delivers 16 kHz mono, 16-bit little-endian PCM: what Whisper expects."""


@dataclass(frozen=True)
class AudioClip:
    """One stretch of speech, cut from a microphone stream between two silences."""

    pcm: bytes
    source: str
    """Where it was heard, such as "phone" or "pc-mic": one name per room microphone."""
