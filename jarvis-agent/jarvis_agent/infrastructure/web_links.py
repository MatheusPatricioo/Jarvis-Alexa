"""Web results as (address, title), asked of several free searches in turn."""

from collections.abc import Callable

Links = Callable[[str], list[tuple[str, str]]]


def first_found(*searches: Links) -> Links:
    """Asks each search in turn until one answers (DuckDuckGo blocks after many queries)."""
    return lambda query: next((found for search in searches if (found := search(query))), [])
