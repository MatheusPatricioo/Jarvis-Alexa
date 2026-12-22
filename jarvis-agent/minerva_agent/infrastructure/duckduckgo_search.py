"""Free web search (DuckDuckGo's light page, no key, stdlib only), so the local model can
answer "quem ganhou o jogo ontem" with today's facts. Idea from Open Ultron, which looks
the web up before a live question (Apache-2.0, see third_party/open-ultron)."""

import html
import logging
import re
import urllib.parse
import urllib.request
from collections.abc import Callable

from minerva_agent.domain.redaction import redact

logger = logging.getLogger(__name__)

SEARCH_URL = "https://lite.duckduckgo.com/lite/"
# A plain browser name: the light page answers it (the html page shows bots a challenge).
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
TIMEOUT_S = 5.0
MAX_QUERY_CHARS = 200
SNIPPET = re.compile(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", re.DOTALL)
TAG = re.compile(r"<[^>]+>")
RESULT_LINK = re.compile(
    r"<a[^>]+href=['\"]([^'\"]+)['\"][^>]*class=['\"]result-link['\"][^>]*>(.*?)</a>", re.DOTALL
)

Fetch = Callable[[str, bytes, float], bytes]


def post_form(url: str, body: bytes, timeout_s: float) -> bytes:
    request = urllib.request.Request(  # noqa: S310 - fixed https URL
        url, data=body, headers={"User-Agent": USER_AGENT}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=timeout_s) as response:  # noqa: S310
        body_read: bytes = response.read()
        return body_read


class DuckDuckGoSearch:
    def __init__(self, fetch: Fetch = post_form, region: str = "br-pt") -> None:
        self._fetch = fetch
        self._region = region

    def snippets(self, query: str, limit: int = 4) -> list[str]:
        """The first result texts; [] when the search fails (the model answers without)."""
        page = self._page(query)
        found = (html.unescape(TAG.sub("", raw)).strip() for raw in SNIPPET.findall(page))
        return [text for text in found if text][:limit]

    def links(self, query: str, limit: int = 10) -> list[tuple[str, str]]:
        """The first results as (address, title); [] when the search fails."""
        results = []
        for href, title in RESULT_LINK.findall(self._page(query))[:limit]:
            address = html.unescape(href)
            # Some answers wrap the address in DuckDuckGo's redirect: ...?uddg=<address>
            query_string = urllib.parse.urlparse(address).query
            wrapped = urllib.parse.parse_qs(query_string).get("uddg")
            text = html.unescape(TAG.sub("", title)).strip()
            results.append((wrapped[0] if wrapped else address, text))
        return results

    def _page(self, query: str) -> str:
        """The light results page, or "" when the search fails."""
        query = redact(query)[:MAX_QUERY_CHARS]
        body = urllib.parse.urlencode({"q": query, "kl": self._region}).encode()
        try:
            return self._fetch(SEARCH_URL, body, TIMEOUT_S).decode("utf-8", "replace")
        except OSError:
            logger.warning("web search failed for %r", query, exc_info=True)
            return ""
