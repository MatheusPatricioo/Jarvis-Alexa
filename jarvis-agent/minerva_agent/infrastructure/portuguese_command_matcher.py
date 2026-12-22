import re
from collections.abc import Callable, Iterable, Sequence

from minerva_agent.domain.app_names import LiveSpokenIndex
from minerva_agent.domain.command import Command
from minerva_agent.domain.phrase import normalize_phrase
from minerva_agent.domain.project_names import matching_projects

OPEN_VERBS = r"(?:abre|abra|abrir|abri|inicia|inicie|iniciar|executa|execute|executar|liga|ligar)"
POLITENESS = re.compile(
    r"^(?:(?:voce |tu )?(?:pode|poderia|podia|consegue|conseguiria) |por favor )+"
    r"|\b(?:pra mim|para mim|por favor)\b"
)
# "agora eu quero que voce abra o youtube" is the order "abra o youtube".
PREAMBLE = re.compile(
    r"^(?:agora |entao |e |ai |dai )?"
    r"(?:(?:eu )?(?:quero|queria|preciso|gostaria) (?:que )?(?:voce |tu )?)?"
)
# "faca uma pesquisa sobre x" is "pesquisa sobre x".
SEARCH_REQUEST = re.compile(r"\b(?:faca|faz|fazer|faco) (?:uma |a )?(?:pesquisa|busca)\b")
# Whisper hears "abre" as "abriu" or "abro"; nobody tells Minerva what he already opened.
MISHEARD_OPEN = re.compile(r"^(?:abriu|abro) ")


def plain_request(phrase: str) -> str:
    """The order itself, without politeness or "agora eu quero que voce" before it."""
    phrase = " ".join(POLITENESS.sub(" ", phrase).split())
    phrase = SEARCH_REQUEST.sub("pesquisa", PREAMBLE.sub("", phrase, count=1))
    phrase = MISHEARD_OPEN.sub("abre ", phrase)
    return phrase.strip()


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
# "abre o godot NA capivara": where the app opens; "pesquisa capivara" is not a place.
OPEN_PROJECT = re.compile(rf"^{OPEN_VERBS} (?:o |meu )?projeto (?P<name>.+)$")
ON_PROJECT = re.compile(r"\b(?:no|na|em|pro|pra|projeto|pasta) (?P<place>.+)$")
QUESTION_START = re.compile(
    r"^(?:como|qual|quais|o que|oque|onde|em que|quanto|quando|quem|por que|porque|"
    r"tem|falta|me diz|me fala|me conta)\b"
)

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
        app_names: Iterable[str] | Callable[[], Iterable[str]],
        routine_names: Iterable[str],
        project_names: Iterable[str] = (),
        rules: Sequence[PhraseRule] = (),
        editor: str | None = None,
    ) -> None:
        """`rules` come from each area (folders, weather, system...) and are tried first,
        in order, before the built-in open/lock/routine phrases. `app_names` may be a
        function, for a list that changes. `editor` is the app that "abre o projeto X"
        and "abre o editor no projeto X" open the project in."""
        self._rules = list(rules)
        # "cs" for Counter-Strike 2, "faceit" for FACEIT: every way to say an app.
        self._apps = LiveSpokenIndex(app_names, {"editor": editor} if editor else None)
        self._editor = editor
        self._routines = {app_key(name): name for name in routine_names}
        # shortcut: project folders are read at start; a new one needs a Minerva restart.
        self._projects = list(project_names)

    def match(self, phrase: str) -> Command | None:
        if pilot := PILOT_PATTERN.match(normalize_phrase(phrase)):
            return Command("pilot", text=pilot["task"])
        if app_in_project := self._open_in_project(phrase) or self._open_project(phrase):
            return app_in_project
        if project_command := self._project(normalize_phrase(phrase)):
            return project_command
        phrase = normalize_phrase(phrase.replace(" ponto ", "."))
        # "pode abrir o chrome pra mim" is the same order as "abre o chrome".
        phrase = plain_request(phrase)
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
        projects = matching_projects(phrase, self._projects)
        return projects[0] if len(projects) == 1 else None

    def _open_in_project(self, phrase: str) -> Command | None:
        """ "abre o godot na capivara ...": an app opened on a project wins over the project
        and area phrases."""
        phrase = plain_request(normalize_phrase(phrase))
        opened = OPEN_PATTERN.match(phrase)
        command = self._app_with_rest(opened["name"]) if opened else None
        place = ON_PROJECT.search(command.text or "") if command else None
        if command and place and matching_projects(place["place"], self._projects):
            return command
        return None

    def _open_project(self, phrase: str) -> Command | None:
        """ "abre o projeto minerva": the project in the owner's editor (PhpStorm)."""
        found = OPEN_PROJECT.match(plain_request(normalize_phrase(phrase)))
        if not self._editor or not found or not matching_projects(found["name"], self._projects):
            return None
        return Command("open_app_context", target=self._editor, text=f"no projeto {found['name']}")

    def _app_with_rest(self, spoken: str) -> Command | None:
        """The longest app name the phrase starts with; the rest is what to do with it."""
        words = spoken.split()
        for size in range(len(words), 0, -1):
            if app := self._apps.find(" ".join(words[:size])):
                rest = " ".join(words[size:])
                if rest:
                    return Command("open_app_context", target=app, text=rest)
                return Command("open_app", target=app)
        return None

    def _routine(self, spoken_name: str) -> Command | None:
        name = self._routines.get(app_key(spoken_name))
        return Command(name) if name else None

    def _open(self, spoken_name: str) -> Command | None:
        if site := SITE_PATTERN.match(spoken_name):
            spoken_name = site["site"]
        elif (app_command := self._app_with_rest(spoken_name)) and not app_command.text:
            # "abre o chrome e depois ..." goes to the AI whole, which plans every step.
            return app_command

        domain = spoken_name.replace(" ", "")
        if DOMAIN_PATTERN.match(domain):
            return Command("open_url", target=f"https://{domain}")
        return None
