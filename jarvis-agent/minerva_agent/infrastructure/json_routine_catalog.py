import json
from pathlib import Path
from typing import Any

from minerva_agent.domain.routine_step import RoutineStep
from minerva_agent.infrastructure.config import ConfigError


class JsonRoutineCatalog:
    """Reads routines.json: routine name -> list of {"action", "target"} steps."""

    def __init__(self, routines: dict[str, list[RoutineStep]]) -> None:
        self._routines = routines

    @classmethod
    def from_file(cls, routines_file: Path) -> "JsonRoutineCatalog":
        try:
            raw_routines = json.loads(routines_file.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise ConfigError(f"routines file not found: {routines_file}") from error
        except json.JSONDecodeError as error:
            raise ConfigError(f"routines file is not valid JSON: {routines_file}") from error

        if not isinstance(raw_routines, dict):
            raise ConfigError("routines file must map routine names to lists of steps")
        return cls({name: parse_steps(name, raw_steps) for name, raw_steps in raw_routines.items()})

    def routines(self) -> dict[str, list[RoutineStep]]:
        return dict(self._routines)


def parse_steps(routine_name: str, raw_steps: Any) -> list[RoutineStep]:
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ConfigError(f"routine '{routine_name}' must be a non-empty list of steps")
    return [parse_step(routine_name, raw_step) for raw_step in raw_steps]


def parse_step(routine_name: str, raw_step: Any) -> RoutineStep:
    action = raw_step.get("action") if isinstance(raw_step, dict) else None
    target = raw_step.get("target") if isinstance(raw_step, dict) else None
    if not isinstance(action, str) or not (target is None or isinstance(target, str)):
        raise ConfigError(
            f"each step of routine '{routine_name}' needs a text 'action' and an optional "
            "text 'target'"
        )
    return RoutineStep(action, target)
