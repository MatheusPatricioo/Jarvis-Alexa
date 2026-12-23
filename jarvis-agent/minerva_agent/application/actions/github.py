"""'Procura um repositório de jogo de Tetris no GitHub' and then 'instala o primeiro'.

The search only reads. The install asks first, naming the repository and the one command it
runs (git clone), and goes through the guardrails. It only downloads the code into the
install folder (drive D, never C): no install script of the repository runs, Minerva only
says which ones it found, for the owner to read.
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from minerva_agent.application.confirmation_gate import ConfirmationGate, Risk
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import (
    GitHubUnavailableError,
    GuardrailBlockedError,
    PlannerUnavailableError,
)
from minerva_agent.domain.github_repo import Repo
from minerva_agent.domain.phrase import normalize_phrase

RESULTS = 3
DESCRIPTION_CHARS = 100
# File at the top of a repository -> what installing it would need (never run by Minerva).
NEEDS = {
    "requirements.txt": "pip install -r requirements.txt",
    "pyproject.toml": "pip install .",
    "setup.py": "pip install .",
    "package.json": "npm install",
    "Cargo.toml": "cargo build",
    "go.mod": "go build",
    "CMakeLists.txt": "cmake",
    "Makefile": "make",
    "pom.xml": "mvn package",
    "build.gradle": "gradle build",
    "Gemfile": "bundle install",
}
INSTALL_SCRIPT = re.compile(r"^(install|setup|build|bootstrap)[^.]*\.(sh|ps1|bat|cmd|py)$", re.IGNORECASE)
ORDINALS = {"1": 0, "um": 0, "primeiro": 0, "2": 1, "dois": 1, "segundo": 1, "3": 2, "tres": 2, "terceiro": 2}


class RepoSearch(Protocol):
    def search(self, query: str, limit: int) -> list[Repo]:
        """Raises GitHubUnavailableError."""
        ...


class RepoCloner(Protocol):
    def clone(self, repo: Repo, folder: Path) -> list[str]:
        """Raises GitHubUnavailableError."""
        ...


Screen = Callable[[str], None]
"""The guardrails on a text: raises GuardrailBlockedError or PlannerUnavailableError."""


class FoundRepos:
    """The results of the last search, for 'instala o primeiro'."""

    def __init__(self) -> None:
        self.repos: list[Repo] = []


def spoken_license(repo: Repo) -> str:
    return f"licença {repo.license}" if repo.license else "sem licença declarada"


class SearchGitHubAction:
    name = "search_github"

    def __init__(self, search: RepoSearch, found: FoundRepos) -> None:
        self._search = search
        self._found = found

    def execute(self, command: Command) -> ActionResult:
        query = (command.target or "").strip()
        if not query:
            return ActionResult.reply("O que eu procuro no GitHub?")
        try:
            repos = self._search.search(query, RESULTS)
        except GitHubUnavailableError as error:
            return ActionResult.failed(f"procurar no GitHub: {error}")
        self._found.repos = repos
        if not repos:
            return ActionResult.reply(f"Não achei nenhum repositório no GitHub para {query}.")
        listed = " ".join(f"{number}: {self._line(repo)}" for number, repo in enumerate(repos, 1))
        return ActionResult.reply(f"Encontrei no GitHub. {listed} Quer que eu instale algum?")

    @staticmethod
    def _line(repo: Repo) -> str:
        about = repo.description[:DESCRIPTION_CHARS].rstrip()
        if len(repo.description) > DESCRIPTION_CHARS:
            about += "..."
        return f"{repo.full_name}, {repo.stars} estrelas, {spoken_license(repo)}. {about or 'Sem descrição.'}"


def pick(repos: list[Repo], target: str) -> Repo | None:
    """'' or 'o tal' -> the first; a number or ordinal -> that one; else the one named."""
    words = normalize_phrase(target).split()
    for word in words:
        if word in ORDINALS:
            index = ORDINALS[word]
            return repos[index] if index < len(repos) else None
    named = "".join(words)
    if not named or named in {"otal", "esse", "essa", "ele", "isso", "oprimeiro", "esseai"}:
        return repos[0]
    for repo in repos:
        if named in normalize_phrase(repo.full_name).replace(" ", ""):
            return repo
    return None


def install_notes(files: list[str]) -> str:
    needs = [f"{NEEDS[name]} ({name})" for name in files if name in NEEDS]
    scripts = [name for name in files if INSTALL_SCRIPT.match(name)]
    notes = f"Para usar, precisaria de: {'; '.join(needs)}." if needs else "Não achei arquivo de instalação."
    if scripts:
        notes += f" Scripts de instalação do projeto: {', '.join(scripts)}. Leia antes; não rodei nenhum."
    return notes


class InstallGitHubAction:
    name = "install_github"

    def __init__(
        self, found: FoundRepos, cloner: RepoCloner, gate: ConfirmationGate, screen: Screen, root: Path
    ) -> None:
        self._found = found
        self._cloner = cloner
        self._gate = gate
        self._screen = screen
        self._root = root

    def execute(self, command: Command) -> ActionResult:
        if not self._found.repos:
            return ActionResult.reply("Primeiro me peça para procurar o repositório no GitHub.")
        repo = pick(self._found.repos, command.target or "")
        if repo is None:
            names = ", ".join(r.full_name for r in self._found.repos)
            return ActionResult.reply(f"Qual deles? Achei {names}.")
        try:
            self._screen(f"Instalar o repositório {repo.full_name}: {repo.description}")
        except GuardrailBlockedError as blocked:
            return ActionResult.blocked(blocked.reply)
        except PlannerUnavailableError:
            # Llama Guard is down (or the GPU is freed for a game): fail closed.
            return ActionResult.reply("Não consigo rodar os filtros de segurança agora; não instalo sem eles.")
        folder = self._root / repo.folder_name()
        if folder.exists():
            return ActionResult.reply(f"Já existe a pasta {folder}; não mexi nela.")
        question = (
            f"Instalo {repo.full_name}, {repo.stars} estrelas, {spoken_license(repo)}? "
            f"Vou rodar só git clone de {repo.html_url} para {folder}; nenhum script do projeto vai rodar."
        )
        if not self._gate.allows(Risk.INSTALL, question):
            return ActionResult.reply(f"Certo, não instalei {repo.full_name}.")
        try:
            files = self._cloner.clone(repo, folder)
        except GitHubUnavailableError as error:
            return ActionResult.failed(f"instalar {repo.full_name}: {error}")
        return ActionResult.reply(f"Baixei {repo.full_name} em {folder}. Não rodei nada. {install_notes(files)}")
