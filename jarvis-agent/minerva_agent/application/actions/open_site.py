"""Opens a site the owner names ("abre o site hugging face"): the official address is the
search result whose domain is exactly that name (huggingface.co), never any other site.
Without such a result, the search itself opens and Minerva says so."""

import re
from collections.abc import Callable
from urllib.parse import quote_plus, urlparse

from minerva_agent.application.ports import UrlOpener
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import UrlOpenError

# Endings a brand's own site uses; a spoken domain must end in one of them too.
SITE_ENDINGS = (
    "com", "com.br", "br", "co", "org", "org.br", "net", "io", "ai", "dev", "app", "gov.br",
    "edu", "me", "tv", "gg", "info", "co.uk", "de", "fr", "es", "pt",
)
DOMAIN = re.compile(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:" + "|".join(re.escape(e) for e in SITE_ENDINGS) + r")$")
Links = Callable[[str], list[tuple[str, str]]]
GOOGLE_SEARCH = "https://www.google.com/search?q="


def spoken_domain(name: str) -> str | None:
    """ "huggingface.co", "hugging face ponto co", "google.com.br" -> the domain; else None."""
    candidate = re.sub(r"\s*\bponto\b\s*", ".", name).replace(" ", "")
    candidate = candidate.removeprefix("https://").removeprefix("www.")
    return candidate if DOMAIN.match(candidate) else None


def official_host(name: str, address: str) -> str | None:
    """The result's host when its domain is the name itself plus a site ending."""
    host = (urlparse(address).hostname or "").removeprefix("www.")
    brand = re.sub(r"[^a-z0-9]", "", name)
    for ending in SITE_ENDINGS:
        if brand and host == f"{brand}.{ending}":
            return host
    return None


class OpenSiteAction:
    name = "open_site"

    def __init__(self, links: Links, url_opener: UrlOpener) -> None:
        self._links = links
        self._url_opener = url_opener

    def execute(self, command: Command) -> ActionResult:
        name = (command.target or "").strip().lower()
        if not name:
            return ActionResult.failed("diga o nome do site")
        host = spoken_domain(name) or next(
            (found for address, _ in self._links(name) if (found := official_host(name, address))),
            None,
        )
        url = f"https://{host}" if host else GOOGLE_SEARCH + quote_plus(name)
        try:
            self._url_opener.open(url)
        except UrlOpenError as error:
            return ActionResult.failed(f"não consegui abrir {url}: {error}")
        if host:
            return ActionResult.reply(f"Abri {host}.")
        return ActionResult.reply(f"Não achei o site oficial de {name} com certeza; abri a pesquisa.")
