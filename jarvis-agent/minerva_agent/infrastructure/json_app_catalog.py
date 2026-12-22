import json
from pathlib import Path

from minerva_agent.infrastructure.config import ConfigError


class JsonAppCatalog:
    """Reads apps.json: app name -> executable path."""

    def __init__(self, app_paths: dict[str, str]) -> None:
        self._app_paths = app_paths

    @classmethod
    def from_file(cls, apps_file: Path) -> "JsonAppCatalog":
        try:
            app_paths = json.loads(apps_file.read_text(encoding="utf-8"))
        except FileNotFoundError as error:
            raise ConfigError(f"apps file not found: {apps_file}") from error
        except json.JSONDecodeError as error:
            raise ConfigError(f"apps file is not valid JSON: {apps_file}") from error

        if not isinstance(app_paths, dict):
            raise ConfigError("apps file must map app names to executable paths")
        return cls(app_paths)

    def app_names(self) -> list[str]:
        return sorted(self._app_paths)

    def find_executable(self, app_name: str) -> str | None:
        return self._app_paths.get(app_name)

    def find_program(self, app_name: str) -> str | None:
        return self._app_paths.get(app_name)
