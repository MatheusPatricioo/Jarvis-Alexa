from minerva_agent.application.ports import AppCatalog, AppLauncher
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import AppLaunchError


class OpenAppAction:
    name = "open_app"

    def __init__(self, app_catalog: AppCatalog, app_launcher: AppLauncher) -> None:
        self._app_catalog = app_catalog
        self._app_launcher = app_launcher

    def execute(self, command: Command) -> ActionResult:
        if not command.target:
            return ActionResult.failed("field 'target' is required for open_app")

        executable_path = self._app_catalog.find_executable(command.target)
        if executable_path is None:
            return ActionResult.failed(f"app '{command.target}' is not in the allowlist")

        try:
            self._app_launcher.launch(executable_path)
        except AppLaunchError as error:
            return ActionResult.failed(f"could not open '{command.target}': {error}")

        return ActionResult.done(f"opened '{command.target}'")
