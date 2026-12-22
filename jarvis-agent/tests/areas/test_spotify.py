import unittest
import urllib.request
from collections.abc import Sequence

from minerva_agent.areas.spotify import (
    AppFirstUrlOpener,
    PlayOnSpotifyAction,
    Track,
    app_uri,
    find_artist_track,
    find_track,
    spotify_installed,
    spotify_rule,
)
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.bing_search import BingSearch
from minerva_agent.infrastructure.duckduckgo_search import DuckDuckGoSearch
from minerva_agent.infrastructure.spotify_catalog import SpotifyCatalog
from minerva_agent.infrastructure.web_links import first_found
from minerva_agent.infrastructure.windows_focus import FocusFirstAppLauncher, _same_program


class RecordingOpener:
    def __init__(self) -> None:
        self.opened: list[str] = []

    def open(self, url: str) -> None:
        self.opened.append(url)


class RecordingLauncher:
    def __init__(self) -> None:
        self.launched: list[tuple[str, tuple[str, ...]]] = []

    def launch(self, executable_path: str, arguments: Sequence[str] = ()) -> None:
        self.launched.append((executable_path, tuple(arguments)))


class SpotifyRuleTest(unittest.TestCase):
    def test_open_and_play_is_one_instant_request(self) -> None:
        cases = {
            "abre o spotify e coloca avenged sevenfold": "avenged sevenfold",
            "abre o spotify e toca as musicas do nightwish": "nightwish",
            "toca nightwish no spotify": "nightwish",
        }
        for phrase, query in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(Command("play_on_spotify", target=query), spotify_rule(phrase))

    def test_other_phrases_are_left_alone(self) -> None:
        self.assertIsNone(spotify_rule("abre o spotify"))
        self.assertIsNone(spotify_rule("toca nightwish"))


class SpotifyAppFirstTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.web = RecordingOpener(), RecordingOpener()

    def test_installed_app_opens_the_search_never_the_web(self) -> None:
        action = PlayOnSpotifyAction(lambda: True, self.app, self.web)

        action.execute(Command("play_on_spotify", target="avenged sevenfold"))

        self.assertEqual(["spotify:search:avenged%20sevenfold"], self.app.opened)
        self.assertEqual([], self.web.opened)

    def test_without_the_app_the_web_player_opens(self) -> None:
        action = PlayOnSpotifyAction(lambda: False, self.app, self.web)

        action.execute(Command("play_on_spotify", target="nightwish"))

        self.assertEqual([], self.app.opened)
        self.assertEqual(["https://open.spotify.com/search/nightwish"], self.web.opened)

    def test_a_spotify_web_link_opens_in_the_app(self) -> None:
        opener = AppFirstUrlOpener(lambda: True, self.app, self.web)

        opener.open("https://open.spotify.com/search/linkin%20park")
        opener.open("https://www.youtube.com")

        self.assertEqual(["spotify:search:linkin%20park"], self.app.opened)
        self.assertEqual(["https://www.youtube.com"], self.web.opened)

    def test_app_uri_only_for_spotify_links(self) -> None:
        self.assertEqual("spotify:album:abc", app_uri("https://open.spotify.com/album/abc"))
        self.assertIsNone(app_uri("https://evil.com/open.spotify.com/x"))
        self.assertIsNone(app_uri("https://open.spotify.com/"))

    def test_installed_looks_at_the_catalog_names(self) -> None:
        self.assertTrue(spotify_installed(lambda: ["Chrome", "Spotify"])())
        self.assertFalse(spotify_installed(lambda: ["Spotify Web"])())


NIGHTMARE = "https://open.spotify.com/track/0CrPaz2NxNJBa12tnJ0Tia"
RESULTS = [
    ("https://www.letras.mus.br/avenged-sevenfold/nightmare/", "Nightmare - Avenged Sevenfold - LETRAS"),
    ("https://open.spotify.com/track/1111111111111111111111", "Nightmare - song and lyrics by Other Band | Spotify"),
    ("https://open.spotify.com/track/2222222222222222222222", "Nightmare (Live) - song by Avenged Sevenfold | Spotify"),
    (NIGHTMARE, "Nightmare - song and lyrics by Avenged Sevenfold | Spotify"),
]


class FindTrackTest(unittest.TestCase):
    def test_only_the_exact_song_by_that_artist(self) -> None:
        searched: list[str] = []

        def links(query: str) -> list[tuple[str, str]]:
            searched.append(query)
            return RESULTS

        track = find_track("nightmare do avenged sevenfold", links)

        self.assertEqual(Track("0CrPaz2NxNJBa12tnJ0Tia", "Nightmare", "Avenged Sevenfold"), track)
        self.assertEqual(["nightmare avenged sevenfold"], searched)

    def test_a_de_inside_the_song_name_still_finds_it(self) -> None:
        ipanema = ("https://open.spotify.com/track/3333333333333333333333", "Garota de Ipanema - song by Tom Jobim | Spotify")

        track = find_track("garota de ipanema", lambda query: [ipanema])

        self.assertEqual("Garota de Ipanema", track.song if track else None)

    def test_no_exact_song_is_none(self) -> None:
        self.assertIsNone(find_track("nightmare do metallica", lambda query: RESULTS))

    def test_the_second_search_answers_when_the_first_is_blocked(self) -> None:
        links = first_found(lambda query: [], lambda query: RESULTS)

        self.assertEqual(RESULTS, links("x"))


class PlayTrackTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.web = RecordingOpener(), RecordingOpener()

    def test_the_found_song_opens_in_the_app_and_is_confirmed_playing(self) -> None:
        titles = iter(["Spotify Premium", "Avenged Sevenfold - Nightmare"])
        action = PlayOnSpotifyAction(
            lambda: True, self.app, self.web, lambda query: RESULTS, lambda: next(titles), lambda s: None
        )

        result = action.execute(Command("play_on_spotify", target="nightmare do avenged sevenfold"))

        self.assertEqual(["spotify:track:0CrPaz2NxNJBa12tnJ0Tia"], self.app.opened)
        self.assertEqual("Tocando Nightmare, de Avenged Sevenfold.", result.detail)

    def test_not_playing_after_the_wait_says_so(self) -> None:
        action = PlayOnSpotifyAction(
            lambda: True, self.app, self.web, lambda query: RESULTS, lambda: "Spotify Premium", lambda s: None
        )

        result = action.execute(Command("play_on_spotify", target="nightmare do avenged sevenfold"))

        self.assertIn("é só dar play", result.detail)

    def test_an_artist_or_a_playlist_of_one_plays_a_song_by_that_artist(self) -> None:
        # Heard live: both opened only the search, which never starts playing.
        for target in ("playlist do avenged sevenfold", "Avenged Sevenfold"):
            with self.subTest(target=target):
                app = RecordingOpener()
                searched: list[str] = []

                def links(query: str, seen: list[str] = searched) -> list[tuple[str, str]]:
                    seen.append(query)
                    return RESULTS

                action = PlayOnSpotifyAction(lambda: True, app, self.web, links, lambda: "", lambda s: None)

                action.execute(Command("play_on_spotify", target=target))

                self.assertEqual(["spotify:track:2222222222222222222222"], app.opened)
                self.assertEqual("avenged sevenfold", searched[-1])

    def test_a_song_by_someone_else_is_not_a_song_by_that_artist(self) -> None:
        self.assertIsNone(find_artist_track("metallica", lambda query: RESULTS))

    def test_nothing_exact_falls_back_to_the_search(self) -> None:
        action = PlayOnSpotifyAction(lambda: True, self.app, self.web, lambda query: [])

        action.execute(Command("play_on_spotify", target="nightmare do avenged sevenfold"))

        self.assertEqual(["spotify:search:nightmare%20do%20avenged%20sevenfold"], self.app.opened)


class SearchPagesTest(unittest.TestCase):
    def test_duckduckgo_links_unwrap_the_redirect(self) -> None:
        page = (
            "<a rel='nofollow' href='//duckduckgo.com/l/?uddg=https%3A%2F%2Fopen.spotify.com%2Ftrack%2Fabc&amp;rut=1' "
            "class='result-link'>Nightmare - song by <b>Avenged</b> Sevenfold</a>"
        )
        search = DuckDuckGoSearch(fetch=lambda url, body, timeout: page.encode())

        self.assertEqual(
            [("https://open.spotify.com/track/abc", "Nightmare - song by Avenged Sevenfold")], search.links("q")
        )

    def test_bing_links_decode_the_click_address(self) -> None:
        href = "https://www.bing.com/ck/a?!&amp;&amp;p=x&amp;u=a1aHR0cHM6Ly9vcGVuLnNwb3RpZnkuY29tL3RyYWNrL2FiYw&amp;ntb=1"
        page = f'<h2 class="b"><a target="_blank" href="{href}" h="ID=1">Nightmare - song</a></h2>'
        search = BingSearch(fetch=lambda url, timeout: page.encode())

        self.assertEqual([("https://open.spotify.com/track/abc", "Nightmare - song")], search.links("q"))

    def test_a_failed_search_is_empty(self) -> None:
        def broken(*args: object) -> bytes:
            raise OSError("offline")

        self.assertEqual([], BingSearch(fetch=broken).links("q"))
        self.assertEqual([], DuckDuckGoSearch(fetch=broken).links("q"))


class Keys:
    def __init__(self, **values: str) -> None:
        self.values = values

    def get(self, name: str) -> str | None:
        return self.values.get(name)


class SpotifyCatalogTest(unittest.TestCase):
    def test_tracks_come_back_like_web_results_with_one_token(self) -> None:
        sent: list[str] = []

        def request(req: urllib.request.Request) -> object:
            sent.append(req.full_url)
            if req.full_url.startswith("https://accounts.spotify.com"):
                return {"access_token": "t", "expires_in": 3600}
            item = {"id": "0CrPaz2NxNJBa12tnJ0Tia", "name": "Nightmare", "artists": [{"name": "Avenged Sevenfold"}]}
            return {"tracks": {"items": [item]}}

        keys = Keys(SPOTIFY_CLIENT_ID="id", SPOTIFY_CLIENT_SECRET="secret")  # noqa: S106 - a fake key
        catalog = SpotifyCatalog(keys, request)  # type: ignore[arg-type]

        self.assertEqual([(NIGHTMARE, "Nightmare - song by Avenged Sevenfold")], catalog.links("nightmare"))
        catalog.links("numb")
        self.assertEqual(1, sum(url.startswith("https://accounts") for url in sent))

    def test_without_keys_nothing_is_sent(self) -> None:
        def request(req: urllib.request.Request) -> object:
            raise AssertionError("nothing may be sent without keys")

        self.assertEqual([], SpotifyCatalog(Keys(), request).links("x"))  # type: ignore[arg-type]


class FocusFirstTest(unittest.TestCase):
    def test_an_open_app_comes_forward_instead_of_a_second_copy(self) -> None:
        launcher = RecordingLauncher()
        focus_first = FocusFirstAppLauncher(launcher, lambda path: path == "open.exe")

        focus_first.launch("open.exe")
        focus_first.launch("closed.exe")
        focus_first.launch("open.exe", ["D:/projetos"])

        self.assertEqual([("closed.exe", ()), ("open.exe", ("D:/projetos",))], launcher.launched)

    def test_same_program_by_path_or_by_name(self) -> None:
        self.assertTrue(_same_program(r"C:\A\Chrome.exe", r"c:\a\chrome.exe"))
        self.assertTrue(_same_program(r"C:\A\chrome.exe", "chrome.exe"))
        self.assertFalse(_same_program(r"C:\B\chrome.exe", r"C:\A\chrome.exe"))
