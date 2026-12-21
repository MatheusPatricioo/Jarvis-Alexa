import re
from collections.abc import Iterable

from jarvis_agent.domain.command import Command
from jarvis_agent.domain.phrase import normalize_phrase

OPEN_VERBS = r"(?:abre|abra|abrir|abri|inicia|iniciar|executa|executar|liga|ligar)"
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


def _key(name: str) -> str:
    """How a spoken name is compared with a configured one: "VS Code" and "vscode" match."""
    return normalize_phrase(name.replace("_", " ")).replace(" ", "")


class PortugueseCommandMatcher:
    """Recognises the simple, everyday phrases in Brazilian Portuguese without any model.

    "abre o chrome", "abre o site youtube.com", "bloqueia o pc" and "rotina arrived home"
    run at once; "piloto <pedido>" hands the request to Pilot mode. Only an exact app, domain or routine name counts: a guess goes to Claude.
    Phrases come in already normalized (normalize_phrase) and without the wake word.
    """

    def __init__(self, app_names: Iterable[str], routine_names: Iterable[str]) -> None:
        self._apps = {_key(name): name for name in app_names}
        self._routines = {_key(name): name for name in routine_names}

    def match(self, phrase: str) -> Command | None:
        if pilot := PILOT_PATTERN.match(normalize_phrase(phrase)):
            return Command("pilot", text=pilot["task"])
        phrase = normalize_phrase(phrase.replace(" ponto ", "."))
        if LOCK_PATTERN.match(phrase):
            return Command("lock_computer")
        if routine := ROUTINE_PATTERN.match(phrase):
            return self._routine(routine["name"])
        if opened := OPEN_PATTERN.match(phrase):
            return self._open(opened["name"])
        return None

    def _routine(self, spoken_name: str) -> Command | None:
        name = self._routines.get(_key(spoken_name))
        return Command(name) if name else None

    def _open(self, spoken_name: str) -> Command | None:
        if site := SITE_PATTERN.match(spoken_name):
            spoken_name = site["site"]
        elif app := self._apps.get(_key(spoken_name)):
            return Command("open_app", target=app)

        domain = spoken_name.replace(" ", "")
        if DOMAIN_PATTERN.match(domain):
            return Command("open_url", target=f"https://{domain}")
        return None
