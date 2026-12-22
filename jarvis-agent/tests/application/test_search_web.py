import unittest

from minerva_agent.application.actions.search_web import (
    EditSearchAction,
    SearchHistory,
    SearchWebAction,
)
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.windows_browser_tab import title_shows, typing_inputs
from tests.battery.test_web_weather import FakeBrowserTab
from tests.fakes import RecordingUrlOpener

YOUTUBE = "https://www.youtube.com/results?search_query="


class EditSearchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.history = SearchHistory()
        self.urls = RecordingUrlOpener()
        search = SearchWebAction("search_youtube", YOUTUBE, self.urls, self.history, " - YouTube")
        search.execute(Command("search_youtube", target="cfg no cs2 em 2026"))

    def edit(self, tab: FakeBrowserTab, target: str = "cfg no cs2 em 2025") -> str:
        result = EditSearchAction(self.history, tab, self.urls).execute(
            Command("edit_search", target=target)
        )
        return result.detail

    def test_the_tab_in_front_is_reused(self) -> None:
        tab = FakeBrowserTab()

        detail = self.edit(tab)

        self.assertEqual([("cfg no cs2 em 2026 - YouTube", YOUTUBE + "cfg+no+cs2+em+2025")], tab.navigated)
        self.assertEqual(1, len(self.urls.opened_urls))
        self.assertIn("mesma aba", detail)

    def test_a_closed_tab_gets_the_edited_search_in_a_new_one(self) -> None:
        detail = self.edit(FakeBrowserTab(in_front=False))

        self.assertEqual(YOUTUBE + "cfg+no+cs2+em+2025", self.urls.opened_urls[-1])
        self.assertIn("aba nova", detail)

    def test_edits_chain_on_the_latest_search(self) -> None:
        tab = FakeBrowserTab()
        self.edit(tab)
        self.edit(tab, "cfg no cs2 em 2024")

        self.assertEqual("cfg no cs2 em 2025 - YouTube", tab.navigated[-1][0])

    def test_nothing_to_edit_says_so(self) -> None:
        result = EditSearchAction(SearchHistory(), FakeBrowserTab(), self.urls).execute(
            Command("edit_search", target="x")
        )
        self.assertEqual("failed", result.status)


class BrowserTitleTest(unittest.TestCase):
    def test_title_must_start_with_the_page_title(self) -> None:
        self.assertTrue(title_shows("CFG no CS2 em 2026 - YouTube - Google Chrome", "cfg no cs2 em 2026 - YouTube"))
        self.assertFalse(title_shows("cfg no cs2 em 2026 x - YouTube - Google Chrome", "cfg no cs2 em 2026 - YouTube"))
        self.assertFalse(title_shows("YouTube - Google Chrome", "cfg - YouTube"))
        self.assertTrue(title_shows("(145) cfg no cs2 em 2026 - YouTube - Google Chrome", "cfg no cs2 em 2026 - YouTube"))

    def test_typing_sends_a_press_and_release_per_character(self) -> None:
        self.assertEqual(2 * len("https://a.b/ç"), len(typing_inputs("https://a.b/ç")))
