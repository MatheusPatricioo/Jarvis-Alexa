"""Spotify: "abre o Spotify e toca Nightmare do Avenged Sevenfold", "toca Nightwish no
Spotify".

A named song plays itself: Spotify's own search (with the free app keys from
Chave-spotify.cmd), or else a free web search, finds its own Spotify page (the song and the
artist must match what was asked, never just the first result), the app opens on it, and
Spotify's window title ("Artist - Song") says whether it is playing. Without a match the
app opens on its search. Only without the app does the web player open. A Spotify web link
the AI asks for (open.spotify.com) opens in the app too.
"""

import re
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from minerva_agent.application.ports import UrlOpener
from minerva_agent.areas import ActionArea
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import UrlOpenError
from minerva_agent.domain.phrase import normalize_phrase
from minerva_agent.infrastructure.bing_search import BingSearch
from minerva_agent.infrastructure.cloud_model import CloudKeys
from minerva_agent.infrastructure.duckduckgo_search import DuckDuckGoSearch
from minerva_agent.infrastructure.installed_apps import build_app_catalog
from minerva_agent.infrastructure.model_action_planner import PlannerAction
from minerva_agent.infrastructure.spotify_catalog import SpotifyCatalog
from minerva_agent.infrastructure.web_links import Links, first_found
from minerva_agent.infrastructure.webbrowser_url_opener import AppUriOpener, WebbrowserUrlOpener
from minerva_agent.infrastructure.windows_focus import window_title

APP_SCHEMES = frozenset({"spotify"})
WEB_HOST = "open.spotify.com"
PLAY = r"(?:coloca|coloque|colocar|toca|toque|tocar|poe|ponha|bota|bote|pesquisa|procura|busca)"
WHAT = r"(?:(?:a |as )?musicas? (?:do |da |de )?|(?:o |a |os |as )?(?:album |playlist )?(?:do |da |de )?)?"
# Phrases come in normalized (no accents or punctuation) and without "pra mim, por favor".
OPEN_AND_PLAY = re.compile(rf"^(?:abre|abra|abrir) (?:o )?spotify e {PLAY} {WHAT}(?P<query>.+)$")
PLAY_ON = re.compile(rf"^{PLAY} {WHAT}(?P<query>.+?) no spotify$")
# "nightmare do avenged sevenfold": the last "do/da/de" splits song from artist.
SONG_BY = re.compile(r"^(?P<song>.+) (?:do|da|dos|das|de) (?P<artist>.+)$")
# A search result's title: "Nightmare - song and lyrics by Avenged Sevenfold | Spotify".
TRACK_TITLE = re.compile(r"^(?P<song>.+?) - (?:song|musica)(?: and lyrics| e letra)? (?:by|de) (?P<artist>.+)$")
TRACK_ADDRESS = re.compile(r"^https://open\.spotify\.com/(?:intl-[a-z-]+/)?track/(?P<id>[A-Za-z0-9]{22})")
# "playlist do", "as músicas da", "um som do": what kind of thing, not who.
KIND = re.compile(
    r"^(?:(?:uma?|o|a|os|as) )?(?:playlist|album|musicas?|som|sons|banda|cantora?|artista)"
    r"(?: (?:do|da|de|dos|das))? "
)
TITLE_END = re.compile(r"\s*(?:\||-)\s*spotify\s*$|\s*\.\.\.\s*$", re.IGNORECASE)
# Spotify takes a moment to start a song and show it in its title.
PLAY_WAIT_S = 6.0
PLAY_POLL_S = 0.25



@dataclass(frozen=True)
class Track:
    id: str
    song: str
    artist: str


def _words(text: str) -> list[str]:
    return normalize_phrase(text).split()


def track_pages(search: Links) -> Links:
    """A web search kept to Spotify's song pages."""
    return lambda query: search(f"site:open.spotify.com/track {query}")


def find_track(query: str, links: Links) -> Track | None:
    """The Spotify song that is exactly what was asked: its name equals the song asked
    and its artists include the artist asked. None when no result is that song."""
    asks = [(found["song"], found["artist"]) for found in [SONG_BY.match(query)] if found]
    asks.append((query, ""))
    for song, artist in asks:
        for address, title in links(f"{song} {artist}".strip()):
            track = TRACK_ADDRESS.match(address)
            named = TRACK_TITLE.match(TITLE_END.sub("", title))
            if not (track and named):
                continue
            same_song = _words(named["song"]) == _words(song)
            by_artist = set(_words(artist)) <= set(_words(named["artist"]))
            if same_song and by_artist:
                return Track(track["id"], named["song"], named["artist"])
    return None


def find_artist_track(query: str, links: Links) -> Track | None:
    """A song by the artist asked ("playlist do avenged sevenfold", "avenged sevenfold"):
    only a page or search opens otherwise, and that never starts playing."""
    artist = _words(KIND.sub("", normalize_phrase(query)))
    if not artist:
        return None
    for address, title in links(" ".join(artist)):
        track = TRACK_ADDRESS.match(address)
        named = TRACK_TITLE.match(TITLE_END.sub("", title))
        if track and named and set(artist) <= set(_words(named["artist"])):
            return Track(track["id"], named["song"], named["artist"])
    return None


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
    """target: what to play. A song found exactly plays in the app; for an artist or a
    playlist of one, a song by that artist plays; otherwise the app opens on the search."""

    name = "play_on_spotify"

    def __init__(
        self,
        installed: Callable[[], bool],
        app_opener: UrlOpener,
        web: UrlOpener,
        links: Links | None = None,
        now_playing: Callable[[], str] = lambda: "",
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._installed = installed
        self._app_opener = app_opener
        self._web = web
        self._links = links
        self._now_playing = now_playing
        self._sleep = sleep

    def execute(self, command: Command) -> ActionResult:
        query = (command.target or "").strip()
        if not query:
            return ActionResult.failed("diga o que tocar no Spotify")
        track = None
        if self._links:
            track = find_track(query, self._links) or find_artist_track(query, self._links)
        try:
            if track is not None:
                return self._play(track)
            if self._installed():
                self._app_opener.open(f"spotify:search:{quote(query)}")
                return ActionResult.reply(f"Abri o Spotify na busca por {query}.")
            self._web.open(f"https://{WEB_HOST}/search/{quote(query)}")
        except UrlOpenError as error:
            return ActionResult.failed(f"não consegui abrir o Spotify: {error}")
        return ActionResult.reply(f"Sem o app instalado, abri o Spotify na web: {query}.")

    def _play(self, track: Track) -> ActionResult:
        name = f"{track.song}, de {track.artist}"
        if not self._installed():
            self._web.open(f"https://{WEB_HOST}/track/{track.id}")
            return ActionResult.reply(f"Abri {name} no Spotify da web.")
        self._app_opener.open(f"spotify:track:{track.id}")
        waited = 0.0
        while waited < PLAY_WAIT_S:
            if set(_words(track.song)) <= set(_words(self._now_playing())):
                return ActionResult.reply(f"Tocando {name}.")
            self._sleep(PLAY_POLL_S)
            waited += PLAY_POLL_S
        return ActionResult.reply(f"Abri {name} no Spotify. Se não começou, é só dar play.")


PLANNER_ACTION = PlannerAction(
    "play_on_spotify",
    "play or look for a song, artist, album or playlist on Spotify (opens the app). target "
    "is what to look for",
)


def spotify_area(
    installed: Callable[[], bool],
    app_opener: UrlOpener,
    web: UrlOpener,
    links: Links | None = None,
    now_playing: Callable[[], str] = lambda: "",
) -> ActionArea:
    return ActionArea(
        actions=(PlayOnSpotifyAction(installed, app_opener, web, links, now_playing),),
        phrase_rules=(spotify_rule,),
        planner_actions=(PLANNER_ACTION,),
    )


def keys_file(environment: Mapping[str, str]) -> Path:
    """The same keys file on D as the free cloud keys (Chave-spotify.cmd writes it)."""
    return Path(environment.get("CLOUD_KEYS_FILE") or Path(environment["APPS_FILE"]).with_name("cloud-keys.json"))


def build_spotify_area(environment: Mapping[str, str]) -> ActionArea:
    catalog = build_app_catalog(Path(environment["APPS_FILE"]))
    return spotify_area(
        spotify_installed(catalog.app_names),
        AppUriOpener(APP_SCHEMES),
        WebbrowserUrlOpener(),
        first_found(
            SpotifyCatalog(CloudKeys(keys_file(environment))).links,
            track_pages(DuckDuckGoSearch().links),
            track_pages(BingSearch().links),
        ),
        lambda: window_title("spotify.exe"),
    )
