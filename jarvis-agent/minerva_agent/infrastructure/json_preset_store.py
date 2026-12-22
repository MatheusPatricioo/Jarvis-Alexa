"""The owner's avatar presets and which one is on screen, in one JSON file on drive D.

Built-in presets live in code and are never written; the owner's own presets (copies,
imports) are validated before they are stored. Writes go to a temporary file first and
then replace the old one, so a crash never leaves half a file.
"""

import json
import logging
import os
import re
import threading
import uuid
from pathlib import Path

from minerva_agent.domain.avatar_preset import (
    BUILTIN_PRESETS,
    DEFAULT_PRESET_ID,
    PresetError,
    validate_preset,
)
from minerva_agent.domain.phrase import normalize_phrase

logger = logging.getLogger(__name__)

MAX_PRESETS = 100


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalize_phrase(name)).strip("-")[:24] or "preset"


class JsonPresetStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._presets: list[dict[str, object]] = []
        self._active = DEFAULT_PRESET_ID
        self._load()

    def all(self) -> list[dict[str, object]]:
        with self._lock:
            return [*BUILTIN_PRESETS, *self._presets]

    def get(self, preset_id: str) -> dict[str, object] | None:
        return next((preset for preset in self.all() if preset["id"] == preset_id), None)

    def active(self) -> dict[str, object]:
        return self.get(self._active) or BUILTIN_PRESETS[0]

    def active_id(self) -> str:
        return str(self.active()["id"])

    def find_by_name(self, spoken: str) -> dict[str, object] | None:
        """A preset whose name matches what was said, accents and case ignored."""
        wanted = _slug(spoken)
        presets = self.all()
        exact = next((preset for preset in presets if _slug(str(preset["name"])) == wanted), None)
        if exact or not wanted:
            return exact
        return next((preset for preset in presets if wanted in _slug(str(preset["name"]))), None)

    def create(self, data: object) -> dict[str, object]:
        preset = validate_preset(data)
        with self._lock:
            if len(self._presets) >= MAX_PRESETS:
                raise PresetError(f"limite de {MAX_PRESETS} presets; apague algum antes")
            stored = {"id": f"user:{_slug(str(preset['name']))}-{uuid.uuid4().hex[:6]}", **preset}
            self._presets.append(stored)
            self._save()
        return stored

    def update(self, preset_id: str, data: object) -> dict[str, object]:
        preset = validate_preset(data)
        with self._lock:
            index = self._index(preset_id)
            stored = {"id": preset_id, **preset}
            self._presets[index] = stored
            self._save()
        return stored

    def delete(self, preset_id: str) -> None:
        with self._lock:
            del self._presets[self._index(preset_id)]
            if self._active == preset_id:
                self._active = DEFAULT_PRESET_ID
            self._save()

    def set_active(self, preset_id: str) -> dict[str, object]:
        preset = self.get(preset_id)
        if preset is None:
            raise PresetError("esse preset não existe mais")
        with self._lock:
            self._active = preset_id
            self._save()
        return preset

    def _index(self, preset_id: str) -> int:
        if preset_id.startswith("builtin:"):
            raise PresetError("presets de fábrica não mudam: duplique para editar")
        for index, preset in enumerate(self._presets):
            if preset["id"] == preset_id:
                return index
        raise PresetError("esse preset não existe mais")

    def _load(self) -> None:
        if not self._path.is_file():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            presets = []
            for item in data.get("presets", [])[:MAX_PRESETS]:
                preset_id = item.get("id")
                if isinstance(preset_id, str) and preset_id.startswith("user:"):
                    presets.append({"id": preset_id, **validate_preset(item)})
            self._presets = presets
            self._active = str(data.get("active") or DEFAULT_PRESET_ID)
        except (OSError, ValueError, AttributeError) as error:
            # Keep the broken file for the owner and start clean rather than not opening.
            backup = self._path.with_suffix(".bad.json")
            logger.warning("avatar presets unreadable (%s); kept as %s", error, backup)
            self._path.replace(backup)

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        body = {"active": self._active, "presets": self._presets}
        temporary.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, self._path)
