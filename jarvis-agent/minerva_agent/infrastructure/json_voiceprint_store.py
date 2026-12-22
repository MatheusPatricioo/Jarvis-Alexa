"""The voiceprint on disk. It is biometric data: git-ignored, never logged, only on this PC."""

import json
from pathlib import Path

from minerva_agent.domain.voiceprint import Voiceprint


class JsonVoiceprintStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> Voiceprint | None:
        """None when no voice was enrolled yet; ValueError when the file is damaged."""
        if not self._path.is_file():
            return None
        data = json.loads(self._path.read_text(encoding="utf-8"))
        embedding, model = data.get("embedding"), data.get("model")
        if not isinstance(embedding, list) or not embedding or not isinstance(model, str):
            raise ValueError(f"{self._path} is not a voiceprint: enroll the voice again")
        return Voiceprint(tuple(float(value) for value in embedding), model)

    def save(self, voiceprint: Voiceprint, samples: int) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        data = {"model": voiceprint.model, "samples": samples, "embedding": voiceprint.embedding}
        self._path.write_text(json.dumps(data), encoding="utf-8")
