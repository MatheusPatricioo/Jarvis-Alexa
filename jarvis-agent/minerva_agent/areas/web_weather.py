"""Web and weather: the forecast (Open-Meteo), web/YouTube searches and well-known sites.

.env: WEATHER_CITY is the city used when none is spoken.
"""

import re
from collections.abc import Callable, Mapping

from minerva_agent.application.actions.open_site import Links, OpenSiteAction, spoken_domain
from minerva_agent.application.actions.search_web import (
    EditSearchAction,
    SearchHistory,
    SearchWebAction,
)
from minerva_agent.application.actions.weather import WeatherAction
from minerva_agent.application.ports import BrowserTab, UrlOpener, WeatherSource
from minerva_agent.areas import ActionArea
from minerva_agent.domain.command import Command
from minerva_agent.domain.search_edit import edit_query
from minerva_agent.infrastructure.bing_search import BingSearch
from minerva_agent.infrastructure.duckduckgo_search import DuckDuckGoSearch
from minerva_agent.infrastructure.model_action_planner import PlannerAction
from minerva_agent.infrastructure.open_meteo_weather import OpenMeteoWeather
from minerva_agent.infrastructure.portuguese_command_matcher import OPEN_VERBS
from minerva_agent.infrastructure.web_links import first_found
from minerva_agent.infrastructure.webbrowser_url_opener import WebbrowserUrlOpener
from minerva_agent.infrastructure.windows_browser_tab import WindowsBrowserTab

GOOGLE_SEARCH = "https://www.google.com/search?q="
YOUTUBE_SEARCH = "https://www.youtube.com/results?search_query="

# Spoken name (no spaces) -> site. Only sites, never installed apps: these rules run first.
KNOWN_SITES = {
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "email": "https://mail.google.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "googledrive": "https://drive.google.com",
    "drive": "https://drive.google.com",
    "googlemaps": "https://www.google.com/maps",
    "maps": "https://www.google.com/maps",
    "whatsapp": "https://web.whatsapp.com",
    "whatsappweb": "https://web.whatsapp.com",
    "netflix": "https://www.netflix.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "linkedin": "https://www.linkedin.com",
    "chatgpt": "https://chatgpt.com",
}

SITE_PATTERN = re.compile(
    rf"^(?:{OPEN_VERBS}|entra|entre|entrar|acessa|acesse|acessar|vai|va) "
    r"(?:no |na |o |a |em )?(?P<site>site |pagina )?(?:do |da |de )?(?P<name>.+)$"
)
WEATHER_PATTERN = re.compile(
    r"\b(?:previsao|(?:o|do) tempo|clima|temperatura|chover|chovendo|chove)\b"
)
# Greedy prefix: the last "em/no/para..." names the city ("previsao para hoje em curitiba").
CITY_PATTERN = re.compile(
    r".*\b(?:em|no|na|para|pra) (?P<city>[a-z][a-z .'-]*?)"
    r"(?: (?:hoje|amanha|agora|de manha|a tarde|a noite|de noite))*$"
)
NOT_A_CITY = {
    "hoje",
    "amanha",
    "agora",
    "depois de amanha",
    "momento",
    "fim de semana",
    "o fim de semana",
    "semana que vem",
    "proxima semana",
    "minha cidade",
}
# A spoken edit refers to a search opened this recently.
EDIT_WINDOW_S = 300.0
FULL_QUERY = (
    "target is the whole subject the user asked for, every word kept "
    '(asked for "cfg do cs2", target is "cfg do cs2", never just "cfg")'
)
SEARCH_PLACE = r"(?:(?:no|na) (?:google|internet|web|youtube))"
SEARCH_PATTERN = re.compile(
    r"^(?P<verb>pesquisa|pesquise|pesquisar|procura|procure|procurar|busca|busque|buscar)"
    rf"(?: (?P<before>{SEARCH_PLACE}))?(?: (?:por|sobre|de))? (?P<query>.+?)"
    rf"(?: (?P<after>{SEARCH_PLACE}))?$"
)
OPEN_YOUTUBE_FIRST = re.compile(
    r"^(?:abre|abra|abrir|entra|entre) (?:o |no )?youtube (?:e |e ai |e la |pra |para )?"
    r"(?P<search>(?:pesquisa|pesquise|procura|procure|busca|busque) .+)$"
)

VIDEO_VERBS = (
    "abre|abra|abrir|coloca|coloque|colocar|bota|bote|poe|ponha|toca|toque|mostra|mostre|"
    "pesquisa|pesquise|pesquisar|procura|procure|busca|busque|acha|ache|quero|queria"
)
VIDEO_PATTERN = re.compile(
    rf"^(?:.*?\b(?:{VIDEO_VERBS})\b.*?\s)?(?:um |uns |o |os |algum |alguns )?videos? (?:(?:no|do) youtube )?"
    r"(?:de|do|da|dos|das|sobre|com) (?P<query>.+?)(?: (?:no|do|pelo) youtube)?$"
)


def weather_phrase(phrase: str) -> Command | None:
    if not WEATHER_PATTERN.search(phrase):
        return None
    city = found["city"] if (found := CITY_PATTERN.match(phrase)) else None
    return Command("weather", target=None if city in NOT_A_CITY else city)


def search_phrase(phrase: str) -> Command | None:
    # "abre o youtube e pesquisa x" is one order: the search on YouTube.
    if opened := OPEN_YOUTUBE_FIRST.match(phrase):
        phrase = f"{opened['search']} no youtube"
    found = SEARCH_PATTERN.match(phrase)
    if not found:
        return None
    place = found["before"] or found["after"] or ""
    # "procura"/"busca" alone could mean a file on the PC; only "pesquisa" means the web.
    if not place and not found["verb"].startswith("pesquis"):
        return None
    action = "search_youtube" if place.endswith("youtube") else "search_web"
    return Command(action, target=found["query"])


def video_phrase(phrase: str) -> Command | None:
    """ "abre um video de cfg do cs2", "no youtube quero um video sobre skins": a YouTube
    search with everything after "video de/sobre", never just its first word."""
    found = VIDEO_PATTERN.match(phrase)
    return Command("search_youtube", target=found["query"]) if found else None


def search_edit_rule(history: SearchHistory) -> Callable[[str], Command | None]:
    """Simple edits of the search just opened ("muda pra 2025", "tira skins"), no AI."""

    def rule(phrase: str) -> Command | None:
        last = history.recent(EDIT_WINDOW_S)
        new = edit_query(last.query, phrase) if last else None
        return Command("edit_search", target=new) if new else None

    return rule


def site_phrase(phrase: str) -> Command | None:
    """A known site or, after the word "site", any name ("abre o site hugging face"), whose
    official address is looked up. Spoken domains ("abre huggingface.co") are the command
    matcher's, which runs first."""
    found = SITE_PATTERN.match(phrase)
    if not found:
        return None
    if url := KNOWN_SITES.get(found["name"].replace(" ", "")):
        return Command("open_url", target=url)
    if found["site"] and not spoken_domain(found["name"]):
        return Command("open_site", target=found["name"])
    return None


def web_weather_area(
    environment: Mapping[str, str],
    weather: WeatherSource | None = None,
    url_opener: UrlOpener | None = None,
    browser_tab: BrowserTab | None = None,
    site_links: Links | None = None,
) -> ActionArea:
    urls = url_opener or WebbrowserUrlOpener()
    searches = SearchHistory()
    links = site_links or first_found(DuckDuckGoSearch().links, BingSearch().links)
    return ActionArea(
        actions=(
            OpenSiteAction(links, urls),
            WeatherAction(weather or OpenMeteoWeather(), environment.get("WEATHER_CITY", "")),
            SearchWebAction("search_web", GOOGLE_SEARCH, urls, searches, " - Pesquisa Google"),
            SearchWebAction("search_youtube", YOUTUBE_SEARCH, urls, searches, " - YouTube"),
            EditSearchAction(searches, browser_tab or WindowsBrowserTab(), urls),
        ),
        phrase_rules=(
            search_phrase,
            video_phrase,
            site_phrase,
            weather_phrase,
            search_edit_rule(searches),
        ),
        planner_actions=(
            PlannerAction(
                "weather",
                'tell the weather forecast. target is the city only if the user named one, else ""',
                needs_target=False,
            ),
            PlannerAction(
                "open_site",
                "open a website by its name or domain in the browser (its official site). "
                'target is the name or domain as said ("hugging face", "huggingface.co")',
            ),
            PlannerAction("search_web", f"search the web on Google in a new tab. {FULL_QUERY}"),
            PlannerAction("search_youtube", f"search videos on YouTube in a new tab. {FULL_QUERY}"),
            PlannerAction(
                "edit_search",
                "change the search Minerva opened last, in the same tab: when the user adjusts "
                "or corrects it (another year, language, word). target is the whole new search",
            ),
        ),
    )
