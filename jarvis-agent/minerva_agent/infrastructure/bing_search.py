"""Bing's results page (no key, stdlib only): the second free search, for when DuckDuckGo
answers its light page with a captcha after many queries."""

import base64
import binascii
import html
import logging
import re
import urllib.parse
import urllib.request
from collections.abc import Callable

from minerva_agent.domain.redaction import redact
from minerva_agent.infrastructure.duckduckgo_search import (
    MAX_QUERY_CHARS,
    TAG,
    TIMEOUT_S,
    USER_AGENT,
)

logger = logging.getLogger(__name__)

SEARCH_URL = "https://www.bing.com/search?"
RESULT_LINK = re.compile(r"<h2[^>]*><a[^>]+href=\"([^\"]+)\"[^>]*>(.*?)</a>", re.DOTALL)

Fetch = Callable[[str, float], bytes]


def get_page(url: str, timeout_s: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - fixed https URL
    with urllib.request.urlopen(request, timeout=timeout_s) as response:  # noqa: S310
        body: bytes = response.read()
        return body


def real_address(href: str) -> str:
    """Bing wraps each result in bing.com/ck/a?...&u=a1<base64 of the address>."""
    wrapped = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("u", [""])[0]
    if not wrapped.startswith("a1"):
        return href
    encoded = wrapped[2:]
    try:
        return base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
    except (binascii.Error, UnicodeDecodeError):
        return href


class BingSearch:
    def __init__(self, fetch: Fetch = get_page) -> None:
        self._fetch = fetch

    def links(self, query: str, limit: int = 10) -> list[tuple[str, str]]:
        """The first results as (address, title); [] when the search fails."""
        query = redact(query)[:MAX_QUERY_CHARS]
        url = SEARCH_URL + urllib.parse.urlencode({"q": query})
        try:
            page = self._fetch(url, TIMEOUT_S).decode("utf-8", "replace")
        except OSError:
            logger.warning("bing search failed for %r", query, exc_info=True)
            return []
        return [
            (real_address(html.unescape(href)), html.unescape(TAG.sub("", title)).strip())
            for href, title in RESULT_LINK.findall(page)[:limit]
        ]
