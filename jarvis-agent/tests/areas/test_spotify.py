import unittest
from collections.abc import Sequence

from jarvis_agent.areas.spotify import (
    AppFirstUrlOpener,
    PlayOnSpotifyAction,
    app_uri,
    spotify_installed,
    spotify_rule,
)
from jarvis_agent.domain.command import Command
from jarvis_agent.infrastructure.windows_focus import FocusFirstAppLauncher, _same_program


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
