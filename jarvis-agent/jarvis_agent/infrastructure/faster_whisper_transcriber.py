import logging
import os
import site
import sys
import threading
from pathlib import Path
from typing import Any

import numpy as np

from jarvis_agent.domain.audio_clip import AudioClip
from jarvis_agent.domain.errors import TranscriptionError

logger = logging.getLogger(__name__)


class FasterWhisperTranscriber:
    """Speech to text on the PC's GPU with faster-whisper (CTranslate2).

    float16 on CUDA; int8 on the CPU when the GPU cannot load the model. The model is
    downloaded once into `model_directory` (on drive D) and loaded on the first clip.
    """

    def __init__(
        self,
        model_size: str,
        model_directory: Path,
        language: str = "pt",
        hotwords: str | None = None,
        on_cpu: bool = False,
    ) -> None:
        """`on_cpu`: a small model for the wake check, leaving the GPU to games."""
        self._model_size = model_size
        self._on_cpu = on_cpu
        # The wake word is not Portuguese: without a hint Whisper writes "Já revisa", "Javis".
        self._hotwords = hotwords
        self._model_directory = model_directory
        self._language = language
        self._model: Any = None
        self._lock = threading.Lock()

    def transcribe(self, clip: AudioClip) -> str:
        samples = np.frombuffer(clip.pcm, dtype="<i2").astype(np.float32) / 32768.0
        try:
            segments, _ = self._loaded_model().transcribe(
                samples,
                language=self._language,
                beam_size=5,
                condition_on_previous_text=False,
                hotwords=self._hotwords,
                # Silence and noise cut out before decoding: fewer invented words.
                vad_filter=not self._on_cpu,
            )
            return " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as error:
            raise TranscriptionError(str(error)) from error

    def warm_up(self) -> None:
        """Loads the model now, so the first command does not wait seconds for it."""
        try:
            self._loaded_model()
        except Exception:
            logger.exception("could not load Whisper; the first clip will try again")

    def _loaded_model(self) -> Any:
        with self._lock:
            if self._model is None:
                self._model = self._load()
            return self._model

    def _load(self) -> Any:
        from faster_whisper import WhisperModel

        _add_nvidia_dll_directories()
        root = str(self._model_directory)
        if self._on_cpu:
            return WhisperModel(
                self._model_size,
                device="cpu",
                compute_type="int8",
                cpu_threads=2,
                download_root=root,
            )
        try:
            model = WhisperModel(
                self._model_size, device="cuda", compute_type="float16", download_root=root
            )
            # CUDA libraries load lazily: a missing cuBLAS/cuDNN only shows on the first encode.
            list(model.transcribe(np.zeros(16_000, dtype=np.float32), language=self._language)[0])
            return model
        except (RuntimeError, ValueError):
            logger.warning("GPU unavailable for Whisper, using the CPU", exc_info=True)
            return WhisperModel(
                self._model_size, device="cpu", compute_type="int8", download_root=root
            )


def _add_nvidia_dll_directories() -> None:
    """On Windows, makes the cuBLAS/cuDNN DLLs of the nvidia-* pip packages findable."""
    if sys.platform != "win32":
        return
    for site_packages in map(Path, site.getsitepackages()):
        for bin_directory in site_packages.glob("nvidia/*/bin"):
            os.add_dll_directory(str(bin_directory))
            os.environ["PATH"] = f"{bin_directory}{os.pathsep}{os.environ['PATH']}"
