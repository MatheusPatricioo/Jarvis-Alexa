"""What the owner asked Minerva to remember, in a JSON file on drive D (never in git).
Idea from Open Ultron's memory tools (Apache-2.0, see third_party/open-ultron)."""

import json
import logging
import threading
from pathlib import Path

logger = logging.getLogger(__name__)


class JsonMemoryStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()

    def facts(self) -> list[str]:
        with self._lock:
            return self._read()

    def add(self, fact: str) -> None:
        with self._lock:
            self._write([*self._read(), fact])

    def replace(self, facts: list[str]) -> None:
        with self._lock:
            self._write(facts)

    def _read(self) -> list[str]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            # A broken file is kept as it is: writing over it would lose every memory.
            logger.exception("could not read %s", self._path)
            raise
        return [str(fact) for fact in data] if isinstance(data, list) else []

    def _write(self, facts: list[str]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
        temporary.replace(self._path)
