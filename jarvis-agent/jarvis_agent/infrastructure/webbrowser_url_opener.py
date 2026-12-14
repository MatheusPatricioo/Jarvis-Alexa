import webbrowser

from jarvis_agent.domain.errors import UrlOpenError


class WebbrowserUrlOpener:
    """Opens the URL in the default browser."""

    def open(self, url: str) -> None:
        if not webbrowser.open(url):
            raise UrlOpenError("no browser accepted the URL")
