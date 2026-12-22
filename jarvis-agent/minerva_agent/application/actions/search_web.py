import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import quote_plus

from minerva_agent.application.ports import BrowserTab, UrlOpener
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import UrlOpenError


@dataclass(frozen=True)
class OpenSearch:
    """A search Minerva opened: where, what, and the tab title the site gives it."""

    search_url: str
    title_suffix: str
    query: str

    @property
    def page_title(self) -> str:
        return f"{self.query}{self.title_suffix}"


class SearchHistory:
    """The last search Minerva opened, so "edit that search" knows which tab to change."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._last: OpenSearch | None = None
        self._at = 0.0

    @property
    def last(self) -> OpenSearch | None:
        return self._last

    @last.setter
    def last(self, search: OpenSearch | None) -> None:
        self._last, self._at = search, self._clock()

    def recent(self, within_s: float) -> OpenSearch | None:
        return self._last if self._last and self._clock() - self._at <= within_s else None


class SearchWebAction:
    """Opens the browser at a search page (Google, YouTube...) for the spoken text.

    A new search gets its own tab, so the one before stays open.
    """

    def __init__(
        self,
        name: str,
        search_url: str,
        url_opener: UrlOpener,
        history: SearchHistory | None = None,
        title_suffix: str = "",
    ) -> None:
        """`search_url` ends where the URL-encoded query goes, e.g. ".../search?q=" ;
        `title_suffix` is what the site puts after the query in the tab title."""
        self.name = name
        self._search_url = search_url
        self._url_opener = url_opener
        self._history = history or SearchHistory()
        self._title_suffix = title_suffix

    def execute(self, command: Command) -> ActionResult:
        query = (command.target or "").strip()
        if not query:
            return ActionResult.failed("não entendi o que pesquisar")
        url = self._search_url + quote_plus(query)
        try:
            self._url_opener.open(url)
        except UrlOpenError as error:
            return ActionResult.failed(f"não consegui abrir o navegador: {error}")
        self._history.last = OpenSearch(self._search_url, self._title_suffix, query)
        return ActionResult.done(f"opened '{url}'")


class EditSearchAction:
    """Changes the search Minerva opened last, in the same tab when it is still in front;
    otherwise opens the edited search in a new tab, so the order is never lost."""

    name = "edit_search"

    def __init__(self, history: SearchHistory, tab: BrowserTab, url_opener: UrlOpener) -> None:
        self._history = history
        self._tab = tab
        self._url_opener = url_opener

    def execute(self, command: Command) -> ActionResult:
        query = (command.target or "").strip()
        last = self._history.last
        if last is None:
            return ActionResult.failed("não abri nenhuma pesquisa ainda para editar")
        if not query:
            return ActionResult.failed("não entendi como mudar a pesquisa")
        url = last.search_url + quote_plus(query)
        same_tab = self._tab.navigate(last.page_title, url)
        if not same_tab:
            try:
                self._url_opener.open(url)
            except UrlOpenError as error:
                return ActionResult.failed(f"não consegui abrir o navegador: {error}")
        self._history.last = OpenSearch(last.search_url, last.title_suffix, query)
        where = "na mesma aba" if same_tab else "numa aba nova"
        return ActionResult.done(f"pesquisa trocada para '{query}' {where} ({url})")
