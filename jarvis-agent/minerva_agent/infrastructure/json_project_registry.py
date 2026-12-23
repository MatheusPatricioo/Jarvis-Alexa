import json
import re
from pathlib import Path, PureWindowsPath
from typing import Any

from minerva_agent.domain.registered_project import RegisteredProject
from minerva_agent.infrastructure.config import ConfigError

_ID = re.compile(r"[a-z0-9][a-z0-9-]*")
_KNOWN_KEYS = frozenset(
    {"id", "name", "path", "open_with", "aliases", "repository", "cluster", "agents", "tools"}
)


class JsonProjectRegistry:
    """Reads projects.json: the projects the graph shows and the folders that may be opened.
    It is validated data, never code; a bad entry stops the load instead of being skipped."""

    def __init__(self, projects: list[RegisteredProject]) -> None:
        self._projects = projects

    @classmethod
    def from_file(cls, projects_file: Path) -> "JsonProjectRegistry":
        try:
            raw = json.loads(projects_file.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise ConfigError(f"projects file not found: {projects_file}") from error
        except json.JSONDecodeError as error:
            raise ConfigError(f"projects file is not valid JSON: {projects_file}") from error

        if not isinstance(raw, list):
            raise ConfigError("projects file must be a list of projects")
        projects = [parse_project(index, entry) for index, entry in enumerate(raw)]
        ids = [project.id for project in projects]
        repeated = sorted({project_id for project_id in ids if ids.count(project_id) > 1})
        if repeated:
            raise ConfigError(f"project ids must be unique: {', '.join(repeated)}")
        return cls(projects)

    def projects(self) -> list[RegisteredProject]:
        return list(self._projects)


def parse_project(index: int, raw: Any) -> RegisteredProject:
    if not isinstance(raw, dict):
        raise ConfigError(f"project #{index} must be an object")
    label = f"project '{raw.get('id', index)}'"
    unknown = sorted(set(raw) - _KNOWN_KEYS)
    if unknown:
        raise ConfigError(f"{label} has unknown fields: {', '.join(unknown)}")

    project_id = raw.get("id")
    if not isinstance(project_id, str) or not _ID.fullmatch(project_id):
        raise ConfigError(f"{label} needs an 'id' of lowercase letters, digits and dashes")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ConfigError(f"{label} needs a text 'name'")
    path = raw.get("path")
    # Windows rules on purpose: the folders live on this PC, while CI may run on Linux.
    if not isinstance(path, str) or not PureWindowsPath(path).is_absolute():
        raise ConfigError(f"{label} needs an absolute 'path'")
    repository = _optional_text(label, raw, "repository")
    if repository is not None and not repository.startswith("https://"):
        raise ConfigError(f"{label} 'repository' must start with https://")

    open_with = _text_list(label, raw, "open_with")
    if not open_with:
        raise ConfigError(f"{label} needs at least one app in 'open_with'")
    return RegisteredProject(
        id=project_id,
        name=name,
        path=Path(path),
        open_with=open_with,
        aliases=_text_list(label, raw, "aliases"),
        repository=repository,
        cluster=_optional_text(label, raw, "cluster"),
        agents=_text_list(label, raw, "agents"),
        tools=_text_list(label, raw, "tools"),
    )


def _optional_text(label: str, raw: dict[str, Any], key: str) -> str | None:
    value = raw.get(key)
    if value is not None and not isinstance(value, str):
        raise ConfigError(f"{label} '{key}' must be text")
    return value


def _text_list(label: str, raw: dict[str, Any], key: str) -> tuple[str, ...]:
    value = raw.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ConfigError(f"{label} '{key}' must be a list of text")
    return tuple(value)
