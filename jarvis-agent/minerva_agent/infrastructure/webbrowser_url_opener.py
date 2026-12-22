import os
import webbrowser

from minerva_agent.domain.errors import UrlOpenError


class WebbrowserUrlOpener:
    """Opens the URL in the default browser."""

    def open(self, url: str) -> None:
        if not webbrowser.open(url):
            raise UrlOpenError("no browser accepted the URL")


class AppUriOpener:
    """Hands an app link (spotify:search:x) to the app registered for it, never to a
    browser. Only the schemes given are accepted."""

    def __init__(self, schemes: frozenset[str]) -> None:
        self._schemes = schemes

    def open(self, url: str) -> None:
        if url.split(":", 1)[0].lower() not in self._schemes:
            raise UrlOpenError(f"not an app link: {url!r}")
        try:
            os.startfile(url)  # noqa: S606 - scheme checked above
        except OSError as error:
            raise UrlOpenError(str(error)) from error
