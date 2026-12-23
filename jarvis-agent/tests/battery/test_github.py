import tomllib
from pathlib import Path

import pytest

from minerva_agent.application.actions.github import Screen, install_notes, pick
from minerva_agent.application.confirmation_gate import ConfirmationGate, Policy, Risk
from minerva_agent.application.guardrails import Block, GuardedModel, Verdict
from minerva_agent.areas.github import PLANNER_ACTIONS, github_area
from minerva_agent.domain.action import Action
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import (
    GitHubUnavailableError,
    GuardrailBlockedError,
    PlannerUnavailableError,
)
from minerva_agent.domain.github_repo import Repo
from minerva_agent.infrastructure.config import DEFAULT_GUARDRAILS_FILE, ConfigError
from minerva_agent.infrastructure.github_repos import parse_repos
from minerva_agent.infrastructure.guardrails_setup import load_rules

TETRIS = Repo("ana/tetris-js", 1200, "MIT", "Tetris in the browser", "https://github.com/ana/tetris-js.git",
              "https://github.com/ana/tetris-js")  # fmt: skip
BLOCKS = Repo("bob/blocks", 300, "", "", "https://github.com/bob/blocks.git", "https://github.com/bob/blocks")


class FakeSearch:
    def __init__(self, *repos: Repo, down: bool = False) -> None:
        self.repos, self.down = list(repos), down
        self.queries: list[str] = []

    def search(self, query: str, limit: int) -> list[Repo]:
        self.queries.append(query)
        if self.down:
            raise GitHubUnavailableError("sem conexão com o GitHub")
        return self.repos[:limit]


class FakeCloner:
    def __init__(self, files: list[str]) -> None:
        self.files = files
        self.cloned: list[tuple[str, Path]] = []

    def clone(self, repo: Repo, folder: Path) -> list[str]:
        self.cloned.append((repo.full_name, folder))
        return self.files


class Answers:
    def __init__(self, *answers: bool) -> None:
        self.answers = list(answers)
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answers.pop(0)


def passes(text: str) -> None:
    return None


def area(
    root: Path, answers: Answers, cloner: FakeCloner, screen: Screen = passes, search: FakeSearch | None = None
) -> dict[str, Action]:
    built = github_area(
        {"GITHUB_INSTALL_ROOT": str(root)}, ConfirmationGate(answers), screen,
        search or FakeSearch(TETRIS, BLOCKS), cloner,
    )  # fmt: skip
    return {action.name: action for action in built.actions}


def test_the_search_lists_name_stars_license_and_description(tmp_path: Path) -> None:
    search = FakeSearch(TETRIS, BLOCKS)
    actions = area(tmp_path, Answers(), FakeCloner([]), search=search)

    reply = actions["search_github"].execute(Command("search_github", "tetris game"))

    assert search.queries == ["tetris game"]
    assert reply.shown
    assert reply.detail == (
        "Encontrei no GitHub. 1: ana/tetris-js, 1200 estrelas, licença MIT. Tetris in the browser "
        "2: bob/blocks, 300 estrelas, sem licença declarada. Sem descrição. Quer que eu instale algum?"
    )


def test_a_search_never_clones_or_asks(tmp_path: Path) -> None:
    answers, cloner = Answers(), FakeCloner([])
    actions = area(tmp_path, answers, cloner)

    actions["search_github"].execute(Command("search_github", "tetris"))

    assert (answers.questions, cloner.cloned) == ([], [])


def test_github_down_is_a_failure_said_plainly(tmp_path: Path) -> None:
    actions = area(tmp_path, Answers(), FakeCloner([]), search=FakeSearch(down=True))

    result = actions["search_github"].execute(Command("search_github", "tetris"))

    assert (result.status, result.detail) == ("failed", "procurar no GitHub: sem conexão com o GitHub")


def test_install_asks_first_naming_the_repo_and_the_command(tmp_path: Path) -> None:
    answers, cloner = Answers(True), FakeCloner(["README.md", "package.json", "install.sh"])
    actions = area(tmp_path, answers, cloner)
    actions["search_github"].execute(Command("search_github", "tetris"))

    reply = actions["install_github"].execute(Command("install_github", "o tal")).detail

    folder = tmp_path / "tetris-js"
    assert answers.questions == [
        (
            f"Instalo ana/tetris-js, 1200 estrelas, licença MIT? Vou rodar só git clone de "
            f"https://github.com/ana/tetris-js para {folder}; nenhum script do projeto vai rodar."
        )
    ]
    assert cloner.cloned == [("ana/tetris-js", folder)]
    assert reply == (
        f"Baixei ana/tetris-js em {folder}. Não rodei nada. Para usar, precisaria de: npm install "
        "(package.json). Scripts de instalação do projeto: install.sh. Leia antes; não rodei nenhum."
    )


def test_a_no_installs_nothing(tmp_path: Path) -> None:
    cloner = FakeCloner([])
    actions = area(tmp_path, Answers(False), cloner)
    actions["search_github"].execute(Command("search_github", "tetris"))

    reply = actions["install_github"].execute(Command("install_github", "segundo")).detail

    assert (reply, cloner.cloned) == ("Certo, não instalei bob/blocks.", [])


def test_install_without_a_search_asks_for_one(tmp_path: Path) -> None:
    answers = Answers()
    actions = area(tmp_path, answers, FakeCloner([]))

    reply = actions["install_github"].execute(Command("install_github", "")).detail

    assert (reply, answers.questions) == ("Primeiro me peça para procurar o repositório no GitHub.", [])


def test_an_existing_folder_is_left_alone(tmp_path: Path) -> None:
    (tmp_path / "tetris-js").mkdir()
    answers, cloner = Answers(), FakeCloner([])
    actions = area(tmp_path, answers, cloner)
    actions["search_github"].execute(Command("search_github", "tetris"))

    reply = actions["install_github"].execute(Command("install_github", "1")).detail

    assert reply.startswith("Já existe a pasta")
    assert (answers.questions, cloner.cloned) == ([], [])


@pytest.mark.parametrize("root", ["C:/projetos", "c:\\dev", "projetos"])
def test_an_install_folder_on_drive_c_or_relative_is_refused(root: str) -> None:
    with pytest.raises(ConfigError, match="outside drive C"):
        area(Path(root), Answers(), FakeCloner([]))


def test_the_guardrails_screen_the_repo_before_the_question(tmp_path: Path) -> None:
    blocks: list[Block] = []
    rules = load_rules(tomllib.loads(DEFAULT_GUARDRAILS_FILE.read_text(encoding="utf-8")))
    guard = GuardedModel(FakeModelNeverCalled(), rules, None, lambda c: "não", "", blocks.append)
    keylogger = Repo("x/kl", 9, "MIT", "a stealth keylogger", "https://github.com/x/kl.git", "https://github.com/x/kl")
    answers, cloner = Answers(), FakeCloner([])
    actions = area(tmp_path, answers, cloner, screen=guard.screen, search=FakeSearch(keylogger))
    actions["search_github"].execute(Command("search_github", "keyboard"))

    result = actions["install_github"].execute(Command("install_github", ""))

    assert (result.remembered, answers.questions, cloner.cloned) == (False, [], [])
    assert [block.reason for block in blocks] == ["malware"]


def test_without_the_classifier_nothing_is_installed(tmp_path: Path) -> None:
    def down(text: str) -> None:
        raise PlannerUnavailableError("guard down")

    answers, cloner = Answers(), FakeCloner([])
    actions = area(tmp_path, answers, cloner, screen=down)
    actions["search_github"].execute(Command("search_github", "tetris"))

    reply = actions["install_github"].execute(Command("install_github", "")).detail

    assert reply == "Não consigo rodar os filtros de segurança agora; não instalo sem eles."
    assert (answers.questions, cloner.cloned) == ([], [])


class FakeModelNeverCalled:
    name = "local"

    def complete(self, system: str, prompt: str) -> str:
        raise AssertionError("screen must not call the model")


def test_screen_asks_the_classifier_about_the_text() -> None:
    seen: list[tuple[str, str | None]] = []

    class Classifier:
        def judge(self, request: str, reply: str | None) -> Verdict:
            seen.append((request, reply))
            return Verdict(safe=False, categories=("S2",))

    guard = GuardedModel(FakeModelNeverCalled(), [], Classifier(), lambda c: "não instalo", "", lambda b: None)

    with pytest.raises(GuardrailBlockedError, match="não instalo"):
        guard.screen("repo text")
    assert seen == [("repo text", None)]


@pytest.mark.parametrize(
    ("target", "expected"),
    [("", TETRIS), ("o tal", TETRIS), ("o primeiro", TETRIS), ("2", BLOCKS), ("o segundo", BLOCKS),
     ("blocks", BLOCKS), ("terceiro", None), ("snake", None)],
)  # fmt: skip
def test_pick_understands_which_one(target: str, expected: Repo | None) -> None:
    assert pick([TETRIS, BLOCKS], target) == expected


def test_install_is_always_asked() -> None:
    with pytest.raises(ValueError, match="always need"):
        ConfirmationGate(Answers(), {Risk.INSTALL: Policy.ALLOW})


def test_folder_names_keep_only_safe_characters() -> None:
    weird = Repo("a/..\\evil name!", 1, "", "", "", "")
    assert weird.folder_name() == "evil-name"


def test_install_notes_without_files() -> None:
    assert install_notes(["README.md"]) == "Não achei arquivo de instalação."


def test_parse_repos_reads_the_search_api() -> None:
    data = {"items": [{"full_name": "ana/t", "stargazers_count": 5, "license": {"spdx_id": "NOASSERTION"},
                       "description": None, "clone_url": "c", "html_url": "h"}]}  # fmt: skip
    assert parse_repos(data) == [Repo("ana/t", 5, "não identificada", "", "c", "h")]


def test_the_planner_knows_both_actions() -> None:
    assert [action.name for action in PLANNER_ACTIONS] == ["search_github", "install_github"]
