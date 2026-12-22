"""Spotify: "abre o Spotify e coloca Avenged Sevenfold", "toca Nightwish no Spotify".

The installed app opens on the search; only without the app does the web player open. A
Spotify web link the AI asks for (open.spotify.com) opens in the app too.
"""

import re
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from jarvis_agent.application.ports import UrlOpener
from jarvis_agent.areas import ActionArea
from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command
from jarvis_agent.domain.errors import UrlOpenError
from jarvis_agent.infrastructure.installed_apps import build_app_catalog
from jarvis_agent.infrastructure.model_action_planner import PlannerAction
from jarvis_agent.infrastructure.webbrowser_url_opener import AppUriOpener, WebbrowserUrlOpener

APP_SCHEMES = frozenset({"spotify"})
WEB_HOST = "open.spotify.com"
PLAY = r"(?:coloca|coloque|colocar|toca|toque|tocar|poe|ponha|bota|bote|pesquisa|procura|busca)"
WHAT = r"(?:(?:a |as )?musicas? (?:do |da |de )?|(?:o |a |os |as )?(?:album |playlist )?(?:do |da |de )?)?"
# Phrases come in normalized (no accents or punctuation) and without "pra mim, por favor".
OPEN_AND_PLAY = re.compile(rf"^(?:abre|abra|abrir) (?:o )?spotify e {PLAY} {WHAT}(?P<query>.+)$")
PLAY_ON = re.compile(rf"^{PLAY} {WHAT}(?P<query>.+?) no spotify$")


def spotify_rule(phrase: str) -> Command | None:
    found = OPEN_AND_PLAY.match(phrase) or PLAY_ON.match(phrase)
    return Command("play_on_spotify", target=found["query"]) if found else None


def app_uri(url: str) -> str | None:
    """open.spotify.com/search/x -> spotify:search:x (the app's own link), else None."""
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.hostname != WEB_HOST or not parts:
        return None
    return "spotify:" + ":".join(quote(unquote(part)) for part in parts)


def spotify_installed(app_names: Callable[[], Iterable[str]]) -> Callable[[], bool]:
    return lambda: any(name.lower() == "spotify" for name in app_names())


class AppFirstUrlOpener:
    """A Spotify web link opens in the installed app; any other link in the browser."""

    def __init__(
        self, installed: Callable[[], bool], app_opener: UrlOpener, web: UrlOpener
    ) -> None:
        self._installed = installed
        self._app_opener = app_opener
        self._web = web

    def open(self, url: str) -> None:
        uri = app_uri(url)
        if uri and self._installed():
            self._app_opener.open(uri)
            return
        self._web.open(url)


class PlayOnSpotifyAction:
    """target: what to look for. shortcut: opens the search, the owner presses play; playing
    by itself needs the paid Web API."""

    name = "play_on_spotify"

    def __init__(
        self, installed: Callable[[], bool], app_opener: UrlOpener, web: UrlOpener
    ) -> None:
        self._installed = installed
        self._app_opener = app_opener
        self._web = web

    def execute(self, command: Command) -> ActionResult:
        query = (command.target or "").strip()
        if not query:
            return ActionResult.failed("diga o que tocar no Spotify")
        try:
            if self._installed():
                self._app_opener.open(f"spotify:search:{quote(query)}")
                return ActionResult.reply(f"Abri o Spotify na busca por {query}.")
            self._web.open(f"https://{WEB_HOST}/search/{quote(query)}")
        except UrlOpenError as error:
            return ActionResult.failed(f"não consegui abrir o Spotify: {error}")
        return ActionResult.reply(f"Sem o app instalado, abri o Spotify na web: {query}.")


PLANNER_ACTION = PlannerAction(
    "play_on_spotify",
    "play or look for a song, artist, album or playlist on Spotify (opens the app). target "
    "is what to look for",
)


def spotify_area(
    installed: Callable[[], bool], app_opener: UrlOpener, web: UrlOpener
) -> ActionArea:
    return ActionArea(
        actions=(PlayOnSpotifyAction(installed, app_opener, web),),
        phrase_rules=(spotify_rule,),
        planner_actions=(PLANNER_ACTION,),
    )


def build_spotify_area(environment: Mapping[str, str]) -> ActionArea:
    catalog = build_app_catalog(Path(environment["APPS_FILE"]))
    return spotify_area(
        spotify_installed(catalog.app_names), AppUriOpener(APP_SCHEMES), WebbrowserUrlOpener()
    )
