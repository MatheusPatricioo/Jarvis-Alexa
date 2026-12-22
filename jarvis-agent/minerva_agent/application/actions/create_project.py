import re

from minerva_agent.application.ports import ProjectWorkspace
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import ProjectAlreadyExistsError

# Letters, digits, "-" and "_" only: no path separators, no "..", no drive letters.
VALID_PROJECT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


class CreateProjectAction:
    name = "create_project"

    def __init__(self, project_workspace: ProjectWorkspace) -> None:
        self._project_workspace = project_workspace

    def execute(self, command: Command) -> ActionResult:
        if not command.target:
            return ActionResult.failed("field 'target' is required for create_project")

        if not VALID_PROJECT_NAME.fullmatch(command.target):
            return ActionResult.failed(f"project name '{command.target}' is not allowed")

        try:
            project_path = self._project_workspace.create(command.target)
        except ProjectAlreadyExistsError:
            return ActionResult.failed(f"project '{command.target}' already exists")

        return ActionResult.done(f"created project at '{project_path}'")
