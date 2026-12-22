import logging
import threading
from collections.abc import Callable
from pathlib import Path

from minerva_agent.application.ports import Confirmer, Notifier, ProjectAgent, ProjectStatus
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import PlannerUnavailableError

logger = logging.getLogger(__name__)

MAX_NOTICE_CHARS = 250


def run_in_thread(work: Callable[[], None]) -> None:
    threading.Thread(target=work, daemon=True, name="minerva-project-task").start()


class ProjectTaskAction:
    """Hands a spoken task to the project agent inside that project's folder.

    The work can take minutes, so it runs in the background and the owner is notified at
    the end. One task at a time. When the agent marks the project finished, the status
    file is deleted only after the owner says yes.
    """

    name = "project_task"

    def __init__(
        self,
        projects_root: Path,
        agent: ProjectAgent,
        status: ProjectStatus,
        confirmer: Confirmer,
        notifier: Notifier,
        run_in_background: Callable[[Callable[[], None]], None] = run_in_thread,
    ) -> None:
        self._projects_root = projects_root.resolve()
        self._agent = agent
        self._status = status
        self._confirmer = confirmer
        self._notifier = notifier
        self._run_in_background = run_in_background
        self._busy = threading.Lock()

    def execute(self, command: Command) -> ActionResult:
        project, task = command.target, (command.text or "").strip()
        if not project or not task:
            return ActionResult.failed("field 'target' (project) and 'text' (task) are required")
        directory = (self._projects_root / project).resolve()
        if directory.parent != self._projects_root or not directory.is_dir():
            return ActionResult.failed(f"não achei o projeto {project}")
        if not self._busy.acquire(blocking=False):
            return ActionResult.failed("já estou trabalhando num projeto, espera ele terminar")
        self._run_in_background(lambda: self._work(project, directory, task))
        return ActionResult.done(f"comecei no projeto {project}, aviso quando terminar")

    def _work(self, project: str, directory: Path, task: str) -> None:
        try:
            self._status.keep_out_of_git(directory)
            reply = self._agent.run(directory, task)
            # The agent is asked to end with a one or two sentence summary: notify that.
            summary = reply.strip().split("\n\n")[-1][:MAX_NOTICE_CHARS]
            self._notifier.notify(f"Projeto {project}: {summary}")
            if self._status.is_finished(directory) and self._confirmer.confirm(
                f"O projeto {project} terminou. Apago o arquivo de status dele?"
            ):
                self._status.delete(directory)
        except PlannerUnavailableError:
            logger.warning("project task failed in %s", project, exc_info=True)
            self._notifier.notify(f"Projeto {project}: não consegui terminar, veja o log")
        except Exception:
            logger.exception("project task crashed in %s", project)
            self._notifier.notify(f"Projeto {project}: deu erro, veja o log")
        finally:
            self._busy.release()
