"""Minerva's voice: a Piper pt-BR model run by sherpa-onnx on the CPU (the GPU stays free for
games and the local AI). The model folder holds <name>.onnx, tokens.txt and espeak-ng-data,
as published in sherpa-onnx's tts-models release (e.g. vits-piper-pt_BR-faber-medium)."""

import threading
from pathlib import Path
from typing import Any

import numpy as np

from minerva_agent.domain.errors import SpeechError
from minerva_agent.domain.speech import SpokenAudio

PCM_MAX = 32767


def pcm16(samples: Any) -> bytes:
    """Float samples (-1..1) as 16-bit PCM, clipped."""
    array = np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0)
    return (array * PCM_MAX).astype("<i2").tobytes()


class PiperTextToSpeech:
    def __init__(self, model_directory: Path, speed: float = 1.0, threads: int = 2) -> None:
        models = sorted(model_directory.glob("*.onnx"))
        tokens = model_directory / "tokens.txt"
        data = model_directory / "espeak-ng-data"
        if len(models) != 1 or not tokens.is_file() or not data.is_dir():
            raise SpeechError(
                f"{model_directory}: expected one .onnx, tokens.txt and espeak-ng-data"
            )
        import sherpa_onnx  # heavy: loaded only when the voice is on

        config = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                    model=str(models[0]), tokens=str(tokens), data_dir=str(data)
                ),
                provider="cpu",
                num_threads=threads,
            )
        )
        self._tts = sherpa_onnx.OfflineTts(config)
        self._speed = speed
        # The engine is not documented as thread-safe; one phrase at a time.
        self._lock = threading.Lock()

    def warm_up(self) -> None:
        """The first phrase is several times slower; say one to nobody at start."""
        self.synthesize("ok")

    def synthesize(self, text: str) -> SpokenAudio:
        try:
            with self._lock:
                audio = self._tts.generate(text, sid=0, speed=self._speed)
        except Exception as error:  # the native engine raises plain RuntimeErrors
            raise SpeechError(str(error)) from error
        if not len(audio.samples):
            raise SpeechError(f"the voice made no sound for {text!r}")
        return SpokenAudio(pcm16(audio.samples), int(audio.sample_rate))
