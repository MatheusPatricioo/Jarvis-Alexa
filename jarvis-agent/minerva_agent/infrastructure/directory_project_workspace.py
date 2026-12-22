from pathlib import Path

from minerva_agent.domain.errors import ProjectAlreadyExistsError


class DirectoryProjectWorkspace:
    """Creates project folders inside one fixed root folder."""

    def __init__(self, projects_root: Path) -> None:
        self._projects_root = projects_root

    def create(self, project_name: str) -> str:
        project_path = self._projects_root / project_name
        self._projects_root.mkdir(parents=True, exist_ok=True)
        try:
            project_path.mkdir()
        except FileExistsError as error:
            raise ProjectAlreadyExistsError(str(project_path)) from error
        return str(project_path)
