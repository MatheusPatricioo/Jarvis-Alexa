from urllib.parse import quote_plus

from jarvis_agent.application.ports import UrlOpener
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.errors import UrlOpenError


class SearchWebAction:
    """Opens the browser at a search page (Google, YouTube...) for the spoken text."""

    def __init__(self, name: str, search_url: str, url_opener: UrlOpener) -> None:
        """`search_url` ends where the URL-encoded query goes, e.g. ".../search?q=" ."""
        self.name = name
        self._search_url = search_url
        self._url_opener = url_opener

    def execute(self, command: Command) -> ActionResult:
        query = (command.target or "").strip()
        if not query:
            return ActionResult.failed("não entendi o que pesquisar")
        url = self._search_url + quote_plus(query)
        try:
            self._url_opener.open(url)
        except UrlOpenError as error:
            return ActionResult.failed(f"não consegui abrir o navegador: {error}")
        return ActionResult.done(f"opened '{url}'")
