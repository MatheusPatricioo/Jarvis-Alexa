"""Web and weather battery: forecast, web/YouTube searches and well-known sites."""

import json
import unittest

from minerva_agent.areas.avatar import avatar_area
from minerva_agent.areas.web_weather import web_weather_area
from minerva_agent.domain.errors import WeatherUnavailableError
from minerva_agent.domain.weather import DayForecast, Forecast
from minerva_agent.infrastructure.open_meteo_weather import OpenMeteoWeather, parse_forecast
from tests.battery.harness import VoicePath, assert_not_silent, build_voice_path
from tests.battery.test_avatar import FakeAvatarControl
from tests.fakes import RecordingUrlOpener

# Recorded from the live Open-Meteo API on 2026-12-21 (Curitiba coordinates).
RECORDED_FORECAST = """{"latitude":-25.413006,"longitude":-49.241608,
"generationtime_ms":0.6378889083862305,"utc_offset_seconds":-10800,
"timezone":"America/Sao_Paulo","timezone_abbreviation":"GMT-3","elevation":922.0,
"current_units":{"time":"iso8601","interval":"seconds","temperature_2m":"°C",
"weather_code":"wmo code"},"current":{"time":"2026-12-21T04:00","interval":900,
"temperature_2m":18.6,"weather_code":2},"daily_units":{"time":"iso8601",
"weather_code":"wmo code","temperature_2m_min":"°C","temperature_2m_max":"°C",
"precipitation_probability_max":"%"},"daily":{"time":["2026-12-21","2026-12-22"],
"weather_code":[53,95],"temperature_2m_min":[18.2,20.0],"temperature_2m_max":[29.5,30.4],
"precipitation_probability_max":[87,51]}}"""
# Recorded the same day, trimmed to the fields the adapter reads plus a few.
RECORDED_GEOCODING = """{"results":[{"id":3464975,"name":"Curitiba","latitude":-25.42778,
"longitude":-49.27306,"country":"Brasil","admin1":"Paraná"}]}"""

FAKE_DAY = DayForecast(code=0, low_c=10, high_c=20, rain_chance=0)


class FakeWeather:
    def __init__(self, error: str | None = None) -> None:
        self.cities: list[str] = []
        self._error = error

    def forecast(self, city: str) -> Forecast:
        self.cities.append(city)
        if self._error:
            raise WeatherUnavailableError(self._error)
        return Forecast(city, 15, 0, FAKE_DAY, FAKE_DAY)


class FakeBrowserTab:
    def __init__(self, in_front: bool = True) -> None:
        self.navigated: list[tuple[str, str]] = []
        self._in_front = in_front

    def navigate(self, page_title: str, url: str) -> bool:
        if self._in_front:
            self.navigated.append((page_title, url))
        return self._in_front


class WebWeatherBatteryTest(unittest.TestCase):
    def build(self, city: str = "Curitiba", weather: FakeWeather | None = None) -> VoicePath:
        self.weather = weather or FakeWeather()
        self.urls = RecordingUrlOpener()
        self.site_searches: list[str] = []

        def site_links(query: str) -> list[tuple[str, str]]:
            self.site_searches.append(query)
            return [
                ("https://huggingface.co.example-mirror.net/", "Hugging Face mirror"),
                ("https://www.huggingface.co/", "Hugging Face – The AI community"),
            ]

        area = web_weather_area({"WEATHER_CITY": city}, self.weather, self.urls, site_links=site_links)
        return build_voice_path(areas=[area])

    def test_a_spoken_domain_opens_directly_without_search_or_ai(self) -> None:
        path = self.build()
        for phrase, url in (
            ("abre o site huggingface.co", "https://huggingface.co"),
            ("abre google.com.br", "https://google.com.br"),
            ("abre o site hugging face ponto co", "https://huggingface.co"),
        ):
            with self.subTest(phrase=phrase):
                path.urls.opened_urls.clear()
                path.say(phrase)

                self.assertEqual([url], path.urls.opened_urls)
                self.assertEqual([], self.site_searches)
                self.assertFalse(path.asked_ai)

    def test_a_site_name_opens_only_its_official_domain(self) -> None:
        path = self.build()

        path.say("abre o site Hugging Face")

        self.assertEqual(["https://huggingface.co"], self.urls.opened_urls)
        self.assertFalse(path.asked_ai)

    def test_no_official_domain_opens_the_search_instead(self) -> None:
        path = self.build()

        outcome = path.say("abre o site da padaria do zé")

        self.assertEqual(["https://www.google.com/search?q=padaria+do+ze"], self.urls.opened_urls)
        assert outcome is not None
        self.assertIn("abri a pesquisa", outcome.result.detail)

    def test_a_file_name_is_not_a_site(self) -> None:
        path = self.build()

        path.say("abre relatorio.pdf")

        self.assertNotIn("https://relatorio.pdf", self.urls.opened_urls)

    def test_weather_phrases_use_the_configured_city_without_ai(self) -> None:
        path = self.build()
        for phrase in (
            "me informe a previsão do tempo",
            "como está o tempo",
            "vai chover amanhã?",
            "qual a temperatura agora",
            "como vai estar o clima hoje",
            "tá chovendo?",
            "previsão do tempo para amanhã",
            "como está o tempo no momento",
            "vai chover na minha cidade no fim de semana",
        ):
            with self.subTest(phrase=phrase):
                self.weather.cities.clear()
                outcome = path.say(phrase)

                assert outcome is not None
                self.assertEqual("done", outcome.result.status)
                self.assertTrue(outcome.result.shown)
                self.assertEqual(["Curitiba"], self.weather.cities)
                self.assertFalse(path.asked_ai)

    def test_spoken_city_overrides_the_configured_one(self) -> None:
        path = self.build()
        for phrase, city in (
            ("previsão do tempo em Curitiba", "curitiba"),
            ("como está o tempo em São Paulo", "sao paulo"),
            ("vai chover amanhã em Porto Alegre", "porto alegre"),
            ("qual a temperatura no Rio de Janeiro agora", "rio de janeiro"),
            ("previsão para hoje em Belo Horizonte", "belo horizonte"),
        ):
            with self.subTest(phrase=phrase):
                self.weather.cities.clear()
                path.say(phrase)

                self.assertEqual([city], self.weather.cities)

    def test_report_reaches_the_owner(self) -> None:
        path = self.build()

        path.say("como está o tempo")

        self.assertTrue(path.notices.messages[0].startswith("Agora em Curitiba: 15°C"))

    def test_no_city_configured_says_so_and_invents_nothing(self) -> None:
        path = self.build(city="")

        outcome = path.say("me informe a previsão do tempo")

        assert_not_silent(outcome, path.notices)
        self.assertIn("WEATHER_CITY=Sua cidade", path.notices.messages[0])
        self.assertEqual([], self.weather.cities)

    def test_network_down_is_shown(self) -> None:
        path = self.build(weather=FakeWeather("sem conexão"))

        outcome = path.say("vai chover amanhã?")

        assert_not_silent(outcome, path.notices)
        self.assertIn("sem conexão", path.notices.messages[0])

    def test_search_phrases_open_google_without_ai(self) -> None:
        path = self.build()
        for phrase, url in (
            ("pesquisa receita de bolo", "https://www.google.com/search?q=receita+de+bolo"),
            ("pesquisa no google preço do dólar", "https://www.google.com/search?q=preco+do+dolar"),
            (
                "procura na internet clima em Lisboa",
                "https://www.google.com/search?q=clima+em+lisboa",
            ),
            ("pesquise sobre buracos negros", "https://www.google.com/search?q=buracos+negros"),
            ("busca python & rust na internet", "https://www.google.com/search?q=python+rust"),
        ):
            with self.subTest(phrase=phrase):
                self.urls.opened_urls.clear()
                path.say(phrase)

                self.assertEqual([url], self.urls.opened_urls)
                self.assertFalse(path.asked_ai)

    def test_search_on_youtube(self) -> None:
        path = self.build()
        for phrase in ("busca lo-fi no youtube", "pesquisa no youtube lo-fi"):
            with self.subTest(phrase=phrase):
                self.urls.opened_urls.clear()
                path.say(phrase)

                self.assertEqual(
                    ["https://www.youtube.com/results?search_query=lo+fi"], self.urls.opened_urls
                )

    def test_youtube_then_a_search_stays_on_youtube_without_ai(self) -> None:
        path = self.build()
        kpop = "https://www.youtube.com/results?search_query=k+pop"

        path.say("agora eu quero que você abra o YouTube")
        # The follow-up needs no "Minerva" and lands on the site just opened.
        path.use_case.execute("Agora faça uma pesquisa sobre K-pop.", "pc-mic-1")
        path.say("abre o YouTube e pesquisa sobre K-pop")

        self.assertEqual(["https://www.youtube.com"], path.urls.opened_urls)
        self.assertEqual([kpop, kpop], self.urls.opened_urls)
        self.assertFalse(path.asked_ai)

    def test_video_requests_search_youtube_with_the_whole_subject_without_ai(self) -> None:
        path = self.build()
        for phrase, query in (
            ("abre um vídeo de cachorro", "cachorro"),
            ("abre um vídeo de CFG do CS2", "cfg+do+cs2"),
            ("no YouTube eu quero que você pesquise um vídeo sobre CFG do CS2", "cfg+do+cs2"),
            ("dentro do YouTube eu quero um vídeo sobre skins de faca", "skins+de+faca"),
            ("coloca uns vídeos de lo-fi no youtube", "lo+fi"),
        ):
            with self.subTest(phrase=phrase):
                self.urls.opened_urls.clear()
                path.say(phrase)

                self.assertFalse(path.asked_ai)
                self.assertEqual(
                    [f"https://www.youtube.com/results?search_query={query}"], self.urls.opened_urls
                )

    def test_the_videos_folder_is_not_a_video_search(self) -> None:
        path = self.build()

        path.say("abre a pasta vídeos")

        self.assertEqual([], self.urls.opened_urls)

    def test_editing_the_open_search_reuses_its_tab_and_a_new_one_opens_a_tab(self) -> None:
        tab = FakeBrowserTab()
        self.urls = RecordingUrlOpener()
        path = build_voice_path(areas=[web_weather_area({}, FakeWeather(), self.urls, tab)])
        first = "https://www.youtube.com/results?search_query=cfg+no+cs2+em+2026"
        edited = "https://www.youtube.com/results?search_query=cfg+no+cs2+em+2025"

        path.say("abre um vídeo no YouTube sobre CFG no CS2 em 2026")
        # Said without "Minerva", right after: an adjustment of the search just opened.
        path.model.prompts.clear()
        outcome = path.use_case.execute(
            "agora edita essa mesma pesquisa para trocar para 2025", "pc-mic-1"
        )

        self.assertEqual([first], self.urls.opened_urls)
        self.assertIsNotNone(outcome)
        self.assertFalse(path.asked_ai)
        self.assertEqual([("cfg no cs2 em 2026 - YouTube", edited)], tab.navigated)

        path.say("nova pesquisa sobre skins", '{"action": "search_youtube", "target": "skins"}')
        self.assertEqual(2, len(self.urls.opened_urls))

    def test_simple_edits_of_the_open_search_never_ask_the_ai(self) -> None:
        tab = FakeBrowserTab()
        self.urls = RecordingUrlOpener()
        path = build_voice_path(areas=[web_weather_area({}, FakeWeather(), self.urls, tab)])
        path.say("abre um vídeo no YouTube sobre CFG no CS2 em 2026")
        before = "cfg no cs2 em 2026"
        for phrase, query in (
            ("troca cfg por config", "config no cs2 em 2026"),
            ("Minerva, adiciona pro players", "config no cs2 em 2026 pro players"),
            ("coloca também sensibilidade", "config no cs2 em 2026 pro players sensibilidade"),
            ("Minerva, tira sensibilidade", "config no cs2 em 2026 pro players"),
            ("muda pra 2024", "config no cs2 em 2024 pro players"),
        ):
            with self.subTest(phrase):
                path.model.prompts.clear()
                tab.navigated.clear()

                self.assertIsNotNone(path.use_case.execute(phrase, "pc-mic-1"))

                self.assertFalse(path.asked_ai)
                url = "https://www.youtube.com/results?search_query=" + query.replace(" ", "+")
                self.assertEqual([(f"{before} - YouTube", url)], tab.navigated)
                before = query
        self.assertEqual(1, len(self.urls.opened_urls))

    def test_other_areas_phrases_right_after_a_search_are_not_edits(self) -> None:
        tab, avatar = FakeBrowserTab(), FakeAvatarControl()
        self.urls = RecordingUrlOpener()
        # Same order as voice_main: the avatar's rules come after the web ones.
        path = build_voice_path(
            areas=[web_weather_area({}, FakeWeather(), self.urls, tab), avatar_area(avatar)]
        )
        path.say("abre um vídeo no YouTube sobre CFG no CS2 em 2026")
        for phrase in (
            "troca o avatar pro ultron",
            "troca o avatar pro 2",
            "coloca o volume em 75%",
            "volume em 30",
            "muda o volume pra 30",
            "abre a pasta downloads",
            "abre o chrome",
            "adiciona um lembrete pra amanhã",
        ):
            with self.subTest(phrase):
                path.say(phrase)

                self.assertEqual([], tab.navigated)
        self.assertEqual(["preset:ultron", "preset:2"], avatar.calls)

    def test_an_edit_the_rule_does_not_know_still_reaches_the_ai(self) -> None:
        tab = FakeBrowserTab()
        self.urls = RecordingUrlOpener()
        path = build_voice_path(areas=[web_weather_area({}, FakeWeather(), self.urls, tab)])
        path.say("abre um vídeo no YouTube sobre CFG no CS2 em 2026")
        path.model.prompts.clear()
        path.model.reply = '{"action": "edit_search", "target": "cs2 config 2026"}'

        path.use_case.execute("agora em inglês", "pc-mic-1")

        self.assertTrue(path.asked_ai)
        self.assertIn("use edit_search", str(path.model.prompts[-1]))
        self.assertEqual(
            [
                (
                    "cfg no cs2 em 2026 - YouTube",
                    "https://www.youtube.com/results?search_query=cs2+config+2026",
                )
            ],
            tab.navigated,
        )

    def test_procura_without_web_place_is_not_a_web_search(self) -> None:
        path = self.build()

        path.say("procura o relatório")

        self.assertEqual([], self.urls.opened_urls)

    def test_known_sites_open_without_ai(self) -> None:
        path = self.build()
        for phrase, url in (
            ("abre o youtube", "https://www.youtube.com"),
            ("abre o gmail", "https://mail.google.com"),
            ("entra no github", "https://github.com"),
            ("acessa o site do Google Drive", "https://drive.google.com"),
            ("abre o WhatsApp", "https://web.whatsapp.com"),
        ):
            with self.subTest(phrase=phrase):
                path.urls.opened_urls.clear()
                path.say(phrase)

                self.assertEqual([url], path.urls.opened_urls)
                self.assertFalse(path.asked_ai)

    def test_apps_and_spoken_domains_still_work(self) -> None:
        path = self.build()

        path.say("abre o Chrome")
        path.say("abre o site youtube ponto com")

        self.assertEqual(["C:/chrome.exe"], path.launcher.launched_paths)
        self.assertEqual(["https://youtube.com"], path.urls.opened_urls)

    def test_ai_can_choose_weather_and_searches(self) -> None:
        path = self.build()

        path.say("será que preciso de guarda-chuva", '{"action": "weather", "target": ""}')
        path.say("quero ver vídeos de gatos", '{"action": "search_youtube", "target": "gatos"}')
        path.say("quem ganhou a copa de 2002", '{"action": "search_web", "target": "copa 2002"}')

        self.assertEqual(["Curitiba"], self.weather.cities)
        self.assertEqual(
            [
                "https://www.youtube.com/results?search_query=gatos",
                "https://www.google.com/search?q=copa+2002",
            ],
            self.urls.opened_urls,
        )


class OpenMeteoParserTest(unittest.TestCase):
    def test_parses_the_recorded_response(self) -> None:
        forecast = parse_forecast("Curitiba", json.loads(RECORDED_FORECAST))

        self.assertEqual(
            "Agora em Curitiba: 19°C, parcialmente nublado. "
            "Hoje: garoa, de 18 a 30°C, 87% de chance de chuva. "
            "Amanhã: trovoada, de 20 a 30°C, 51% de chance de chuva.",
            forecast.report(),
        )

    def test_missing_rain_chance_is_left_out(self) -> None:
        data = json.loads(RECORDED_FORECAST)
        data["daily"]["precipitation_probability_max"] = [None, None]

        self.assertIsNone(parse_forecast("X", data).today.rain_chance)

    def test_geocodes_then_fetches_the_forecast(self) -> None:
        urls: list[str] = []

        def fetch(url: str, timeout_s: float) -> bytes:
            urls.append(url)
            body = RECORDED_GEOCODING if "geocoding" in url else RECORDED_FORECAST
            return body.encode()

        forecast = OpenMeteoWeather(fetch).forecast("curitiba")

        self.assertEqual("Curitiba", forecast.place)
        self.assertIn("name=curitiba&count=1&language=pt", urls[0])
        self.assertTrue(urls[1].startswith("https://api.open-meteo.com/v1/forecast?latitude=-25"))

    def test_unknown_city_and_network_errors_become_weather_unavailable(self) -> None:
        def no_results(url: str, timeout_s: float) -> bytes:
            return b'{"generationtime_ms": 0.1}'

        def offline(url: str, timeout_s: float) -> bytes:
            raise OSError("network unreachable")

        with self.assertRaisesRegex(WeatherUnavailableError, "não encontrei a cidade"):
            OpenMeteoWeather(no_results).forecast("xyzzy")
        with self.assertRaisesRegex(WeatherUnavailableError, "sem conexão"):
            OpenMeteoWeather(offline).forecast("curitiba")
