import re
from collections.abc import Callable, Iterable, Sequence

from jarvis_agent.domain.command import Command
from jarvis_agent.domain.phrase import normalize_phrase

OPEN_VERBS = r"(?:abre|abra|abrir|abri|inicia|inicie|iniciar|executa|execute|executar|liga|ligar)"
POLITENESS = re.compile(
    r"^(?:(?:voce |tu )?(?:pode|poderia|podia|consegue|conseguiria) |por favor )+"
    r"|\b(?:pra mim|para mim|por favor)\b"
)
ARTICLE = r"(?:o |a |os |as |um |uma )?"
OPEN_PATTERN = re.compile(rf"^{OPEN_VERBS} {ARTICLE}(?P<name>.+)$")
SITE_PATTERN = re.compile(r"^(?:site |pagina )(?:do |da |de )?(?P<site>.+)$")
DOMAIN_PATTERN = re.compile(r"^(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}$")
LOCK_PATTERN = re.compile(
    r"^(?:bloqueia|bloquear|bloqueie|trava|travar|trave) "
    rf"{ARTICLE}(?:pc|computador|tela|maquina)$"
)
PILOT_PATTERN = re.compile(r"^(?:modo piloto|piloto|pilota|pilote) (?P<task>.+)$")
ROUTINE_PATTERN = re.compile(rf"^(?:{OPEN_VERBS} |roda |rodar )?(?:a )?rotina (?P<name>.+)$")
PROJECT_WORD = re.compile(r"\bprojetos?\b")
QUESTION_START = re.compile(
    r"^(?:como|qual|quais|o que|oque|onde|em que|quanto|quando|quem|por que|porque|"
    r"tem|falta|me diz|me fala|me conta)\b"
)
MIN_PROJECT_WORD_LENGTH = 4

PhraseRule = Callable[[str], Command | None]
"""Recognises one kind of phrase (already normalized) or returns None."""


def app_key(name: str) -> str:
    """How a spoken name is compared with a configured one: "VS Code" and "vscode" match."""
    return normalize_phrase(name.replace("_", " ")).replace(" ", "")


class PortugueseCommandMatcher:
    """Recognises the simple, everyday phrases in Brazilian Portuguese without any model.

    "abre o chrome", "abre o site youtube.com", "bloqueia o pc" and "rotina arrived home"
    run at once; "piloto <pedido>" hands the request to Pilot mode; a phrase about one of the
    project folders goes to the project actions. Only an exact name counts: a guess goes to
    the model.
    Phrases come in already normalized (normalize_phrase) and without the wake word.
    """

    def __init__(
        self,
        app_names: Iterable[str],
        routine_names: Iterable[str],
        project_names: Iterable[str] = (),
        rules: Sequence[PhraseRule] = (),
    ) -> None:
        """`rules` come from each area (folders, weather, system...) and are tried first,
        in order, before the built-in open/lock/routine phrases."""
        self._rules = list(rules)
        self._apps = {app_key(name): name for name in app_names}
        self._routines = {app_key(name): name for name in routine_names}
        # shortcut: project folders are read at start; a new one needs a Jarvis restart.
        self._projects = list(project_names)

    def match(self, phrase: str) -> Command | None:
        if pilot := PILOT_PATTERN.match(normalize_phrase(phrase)):
            return Command("pilot", text=pilot["task"])
        if project_command := self._project(normalize_phrase(phrase)):
            return project_command
        phrase = normalize_phrase(phrase.replace(" ponto ", "."))
        # "pode abrir o chrome pra mim" is the same order as "abre o chrome".
        phrase = " ".join(POLITENESS.sub(" ", phrase).split())
        for rule in self._rules:
            if command := rule(phrase):
                return command
        if LOCK_PATTERN.match(phrase):
            return Command("lock_computer")
        if routine := ROUTINE_PATTERN.match(phrase):
            return self._routine(routine["name"])
        if opened := OPEN_PATTERN.match(phrase):
            return self._open(opened["name"])
        return None

    def _project(self, phrase: str) -> Command | None:
        """A phrase about projects: a question (answered locally) or a task for one project.

        A task must name exactly one known project folder; otherwise it goes on to the
        other matchers and the model (e.g. "cria um projeto chamado api").
        """
        if not PROJECT_WORD.search(phrase):
            return None
        project = self._named_project(phrase)
        if QUESTION_START.match(phrase):
            return Command("project_question", target=project, text=phrase)
        return Command("project_task", target=project, text=phrase) if project else None

    def _named_project(self, phrase: str) -> str | None:
        padded = f" {phrase} "
        spoken = {
            name: normalize_phrase(name.replace("-", " ").replace("_", " "))
            for name in self._projects
        }
        full = [name for name, words in spoken.items() if f" {words} " in padded]
        if len(full) == 1:
            return full[0]
        # "capivara" for capivara-lora-training-pipeline: a word only one project has.
        owners: dict[str, set[str]] = {}
        for name, words in spoken.items():
            for word in words.split():
                owners.setdefault(word, set()).add(name)
        partial = {
            next(iter(names))
            for word, names in owners.items()
            if len(names) == 1 and len(word) >= MIN_PROJECT_WORD_LENGTH and f" {word} " in padded
        }
        return partial.pop() if len(partial) == 1 else None

    def _routine(self, spoken_name: str) -> Command | None:
        name = self._routines.get(app_key(spoken_name))
        return Command(name) if name else None

    def _open(self, spoken_name: str) -> Command | None:
        if site := SITE_PATTERN.match(spoken_name):
            spoken_name = site["site"]
        elif app := self._apps.get(app_key(spoken_name)):
            return Command("open_app", target=app)

        domain = spoken_name.replace(" ", "")
        if DOMAIN_PATTERN.match(domain):
            return Command("open_url", target=f"https://{domain}")
        return None
