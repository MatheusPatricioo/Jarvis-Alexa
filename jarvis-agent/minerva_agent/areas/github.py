"""GitHub: "procura um repositório de jogo de Tetris no GitHub", then "instala o primeiro".

Only the AI planner chooses these (it turns the request into search words). The install asks
first and only downloads the code.
.env: GITHUB_INSTALL_ROOT is where repositories go (default D:/projetos; drive C is refused).
"""

from collections.abc import Mapping
from pathlib import Path

from minerva_agent.application.actions.github import (
    FoundRepos,
    InstallGitHubAction,
    RepoCloner,
    RepoSearch,
    Screen,
    SearchGitHubAction,
)
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.areas import ActionArea
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.github_repos import GitCloner, GitHubSearch
from minerva_agent.infrastructure.model_action_planner import PlannerAction

DEFAULT_INSTALL_ROOT = "D:/projetos"

PLANNER_ACTIONS = (
    PlannerAction("search_github", "search repositories on GitHub (read only). target is a few "
                  "English search words for the subject (asked for \"jogo de tetris\", target "
                  "is \"tetris game\")"),
    PlannerAction("install_github", "install (download) one of the GitHub repositories Minerva "
                  "just found; the owner is asked first. target is which one as said: \"1\", "
                  "\"segundo\", a name, or \"\" for the first", needs_target=False),
)  # fmt: skip


def github_area(
    environment: Mapping[str, str],
    gate: ConfirmationGate,
    screen: Screen,
    search: RepoSearch | None = None,
    cloner: RepoCloner | None = None,
) -> ActionArea:
    """Raises ConfigError when GITHUB_INSTALL_ROOT is on drive C or not a full path."""
    found = FoundRepos()
    root = Path(environment.get("GITHUB_INSTALL_ROOT", DEFAULT_INSTALL_ROOT))
    if root.drive.upper() == "C:" or not root.is_absolute():
        raise ConfigError(f"GITHUB_INSTALL_ROOT must be a full path outside drive C: {root}")
    return ActionArea(
        actions=(
            SearchGitHubAction(search or GitHubSearch(), found),
            InstallGitHubAction(found, cloner or GitCloner(), gate, screen, root),
        ),
        planner_actions=PLANNER_ACTIONS,
    )
