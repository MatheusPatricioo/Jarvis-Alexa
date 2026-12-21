from jarvis_agent.application.confirmation_gate import ConfirmationGate, Risk
from jarvis_agent.application.ports import AppCatalog, AppCloser
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.errors import AppCloseError


class CloseAppAction:
    """Closes an allowlisted app: politely (like its X button), or killed when `force`.

    A polite close lets the app ask to save, so it is only SENSITIVE; a kill can lose
    unsaved work, so it is DESTRUCTIVE and the owner is asked first.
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
            risk, question = Risk.DESTRUCTIVE, f"Forçar o fechamento do {app}? "
            question += "O que não foi salvo se perde. Confirma?"
        else:
            risk, question = Risk.SENSITIVE, f"Fechar o {app}? Confirma?"
        if not self._gate.allows(risk, question):
            return ActionResult.reply(f"Tudo bem, não fechei o {app}.")

        try:
            self._app_closer.close(executable_path, self._force)
        except AppCloseError as error:
            return ActionResult.failed(f"fechar o {app}: {error}")

        return ActionResult.done(f"fechei o {app}")
