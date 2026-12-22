"""A light "AI butler" color on any voice: a short echo (a few quiet repeats, like a small
hall) and a metallic touch (very short comb delays, which ring like a metal tube, plus a
slow, shallow ring modulation). Plain numpy on the finished sentence: a few milliseconds,
and the words stay clear because the dry voice always leads.

.env: TTS_EFFECT=on|off, TTS_EFFECT_ECHO and TTS_EFFECT_METAL from 0 (none) to 1 (strong).
"""

import numpy as np

from minerva_agent.application.ports import TextToSpeech
from minerva_agent.domain.speech import SpokenAudio

# (delay in seconds, gain at full strength): early reflections of a small hall.
ECHO_TAPS = ((0.045, 0.35), (0.090, 0.22), (0.150, 0.12), (0.230, 0.06))
# Comb delays of 1-4 ms resonate at 250-900 Hz and harmonics: the "metal tube" sound.
METAL_TAPS = ((0.0011, 0.30), (0.0023, 0.22), (0.0037, 0.15))
RING_HZ = 55.0
RING_DEPTH = 0.25


def color(samples: np.ndarray, rate: int, echo: float, metal: float) -> np.ndarray:
    """float samples in, float samples out (longer by the echo tail), same peak level."""
    peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    if peak == 0.0:
        return samples
    out = samples.copy()
    if metal > 0:
        for delay_s, gain in METAL_TAPS:
            shift = int(delay_s * rate)
            out[shift:] += metal * gain * samples[: len(samples) - shift]
        t = np.arange(len(out)) / rate
        out *= 1.0 - metal * RING_DEPTH * (1.0 - np.cos(2 * np.pi * RING_HZ * t)) / 2
    if echo > 0:
        tail = int(ECHO_TAPS[-1][0] * rate)
        wet = np.concatenate([out, np.zeros(tail, dtype=out.dtype)])
        for delay_s, gain in ECHO_TAPS:
            shift = int(delay_s * rate)
            wet[shift : shift + len(out)] += echo * gain * out
        out = wet
    return out * (peak / float(np.max(np.abs(out))))


class VoiceEffect:
    """Wraps any TextToSpeech (VoiceStudio, Piper, the Windows voice)."""

    def __init__(self, speech: TextToSpeech, echo: float, metal: float) -> None:
        self._speech = speech
        self._echo = echo
        self._metal = metal

    def synthesize(self, text: str) -> SpokenAudio:
        audio = self._speech.synthesize(text)
        samples = np.frombuffer(audio.pcm, dtype="<i2").astype(np.float32)
        colored = color(samples, audio.sample_rate, self._echo, self._metal)
        pcm = np.clip(colored, -32768, 32767).astype("<i2").tobytes()
        return SpokenAudio(pcm, audio.sample_rate)
