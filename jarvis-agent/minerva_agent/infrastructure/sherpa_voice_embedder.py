"""Speaker embeddings with sherpa-onnx (k2-fsa) on the CPU: about 60 ms for 3 s of speech,
so the GPU stays free for Whisper and games."""

import threading
from pathlib import Path
from typing import Any

import numpy as np

from minerva_agent.domain.audio_clip import SAMPLE_RATE, AudioClip
from minerva_agent.domain.errors import SpeakerCheckError

INT16_SCALE = 32768.0


class SherpaVoiceEmbedder:
    def __init__(self, model_path: Path, threads: int = 2) -> None:
        self._model_path = model_path
        self._threads = threads
        self._extractor: Any = None
        self._lock = threading.Lock()  # phone and PC mics may check voices at the same time

    @property
    def model(self) -> str:
        return self._model_path.name

    def embed(self, clip: AudioClip) -> list[float]:
        samples = np.frombuffer(clip.pcm, dtype="<i2").astype(np.float32) / INT16_SCALE
        with self._lock:
            extractor = self._load()
            stream = extractor.create_stream()
            stream.accept_waveform(SAMPLE_RATE, samples)
            stream.input_finished()
            if not extractor.is_ready(stream):
                raise SpeakerCheckError(f"clip from {clip.source} is too short to check the voice")
            return [float(value) for value in extractor.compute(stream)]

    def _load(self) -> Any:
        if self._extractor is None:
            import sherpa_onnx  # loaded on first use: the tests and CI never need it

            if not self._model_path.is_file():
                raise SpeakerCheckError(f"speaker model not found: {self._model_path}")
            config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(self._model_path), num_threads=self._threads, provider="cpu"
            )
            self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)
        return self._extractor
