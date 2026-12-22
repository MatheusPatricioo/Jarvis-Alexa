from minerva_agent.application.confirmation_gate import ConfirmationGate, Risk
from minerva_agent.application.ports import AppCatalog, AppCloser
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import AppCloseError


class CloseAppAction:
    """Closes an allowlisted app: politely (like its X button), or killed when `force`.

    Both are DESTRUCTIVE, so the owner is always asked first (his rule: closing apps and
    ending processes never happens without his "sim"); a kill also warns of lost work.
    """

    def __init__(
        self,
        app_catalog: AppCatalog,
        app_closer: AppCloser,
        gate: ConfirmationGate,
        force: bool = False,
    ) -> None:
        self.name = "force_close_app" if force else "close_app"
        self._app_catalog = app_catalog
        self._app_closer = app_closer
        self._gate = gate
        self._force = force

    def execute(self, command: Command) -> ActionResult:
        app = command.target or ""
        executable_path = self._app_catalog.find_executable(app) if app else None
        if executable_path is None:
            return ActionResult.failed(f"fechar '{app}': não é um programa da minha lista")

        if self._force:
            question = f"Forçar o fechamento do {app}? O que não foi salvo se perde. Confirma?"
        else:
            question = f"Fechar o {app}? Confirma?"
        if not self._gate.allows(Risk.DESTRUCTIVE, question):
            return ActionResult.reply(f"Tudo bem, não fechei o {app}.")

        try:
            self._app_closer.close(executable_path, self._force)
        except AppCloseError as error:
            return ActionResult.failed(f"fechar o {app}: {error}")

        return ActionResult.done(f"fechei o {app}")
