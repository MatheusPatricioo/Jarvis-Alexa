from collections.abc import Callable, Sequence
from pathlib import Path

from minerva_agent.application.ports import AppLauncher, Confirmer, ProgramCatalog
from minerva_agent.domain.action_result import STATUS_DONE, ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import AppLaunchError
from minerva_agent.domain.phrase import normalize_phrase
from minerva_agent.domain.project_names import has_task, matching_projects

MAX_PROJECTS_ASKED = 3
FolderArguments = Callable[[str, Path], list[str]]
"""How a program opens a folder: [folder] for most, Godot wants --editor --path <dir>."""
CommandRunner = Callable[[Command], ActionResult]


class OpenAppContextAction:
    """ "abre o vs code no projeto minerva", "abre o godot porque eu quero testar uma coisa na
    capivara": opens the app on the project folder (asking which one when several match)
    and hands whatever else was asked to the project agent, which keeps its own
    "confirma?" before admin rights or deleting.
    """

    name = "open_app_context"

    def __init__(
        self,
        catalog: ProgramCatalog,
        launcher: AppLauncher,
        projects_root: Path,
        project_names: Sequence[str],
        confirmer: Confirmer,
        folder_arguments: FolderArguments,
        run: CommandRunner,
    ) -> None:
        self._catalog = catalog
        self._launcher = launcher
        self._projects_root = projects_root
        self._project_names = list(project_names)
        self._confirmer = confirmer
        self._folder_arguments = folder_arguments
        self._run = run

    def execute(self, command: Command) -> ActionResult:
        app, rest = command.target or "", (command.text or "").strip()
        executable = self._catalog.find_executable(app) if app else None
        if executable is None:
            return ActionResult.failed(f"app '{app}' is not in the allowlist")

        candidates = matching_projects(normalize_phrase(rest), self._project_names)
        if not candidates:
            return ActionResult.failed(f"não achei o projeto em '{rest}'")
        project = self._choose(candidates)
        if project is None:
            return ActionResult.reply(f"Tudo bem, não abri o {app}.")

        # A Store app has no .exe to hand a folder to: it just opens.
        program = self._catalog.find_program(app)
        try:
            if program:
                folder = self._projects_root / project
                self._launcher.launch(program, self._folder_arguments(program, folder))
            else:
                self._launcher.launch(executable)
        except AppLaunchError as error:
            return ActionResult.failed(f"could not open '{app}': {error}")

        opened = f"abri o {app} no {project}"
        if not has_task(rest, project):
            return ActionResult.done(opened)
        result = self._run(Command("project_task", target=project, text=rest))
        if result.status != STATUS_DONE:
            return ActionResult.failed(f"{opened}, mas o resto não deu: {result.detail}")
        return ActionResult(STATUS_DONE, f"{opened}; {result.detail}", result.shown)

    def _choose(self, candidates: list[str]) -> str | None:
        if len(candidates) == 1:
            return candidates[0]
        for name in candidates[:MAX_PROJECTS_ASKED]:
            if self._confirmer.confirm(f"É o projeto {name}?"):
                return name
        return None
