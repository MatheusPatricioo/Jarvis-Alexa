"""Weather from Open-Meteo (free, no key), through urllib only."""

import http.client
import json
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode

from minerva_agent.domain.errors import WeatherUnavailableError
from minerva_agent.domain.weather import DayForecast, Forecast

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

Fetch = Callable[[str, float], bytes]


def get_https(url: str, timeout_s: float) -> bytes:
    if not url.startswith("https://"):
        raise ValueError(f"only https URLs are fetched: {url!r}")
    with urllib.request.urlopen(url, timeout=timeout_s) as response:  # noqa: S310 - https checked
        body: bytes = response.read()
        return body


def parse_forecast(place: str, data: dict[str, Any]) -> Forecast:
    """The Open-Meteo forecast JSON (current + 1 or 2 daily entries) as a Forecast."""
    current, daily = data["current"], data["daily"]

    def day(index: int) -> DayForecast:
        rain = daily["precipitation_probability_max"][index]
        return DayForecast(
            code=int(daily["weather_code"][index]),
            low_c=float(daily["temperature_2m_min"][index]),
            high_c=float(daily["temperature_2m_max"][index]),
            rain_chance=None if rain is None else int(rain),
        )

    return Forecast(
        place=place,
        now_c=float(current["temperature_2m"]),
        now_code=int(current["weather_code"]),
        today=day(0),
        tomorrow=day(1) if len(daily["weather_code"]) > 1 else None,
    )


class OpenMeteoWeather:
    def __init__(self, fetch: Fetch = get_https, timeout_s: float = 8.0) -> None:
        self._fetch = fetch
        self._timeout_s = timeout_s

    def forecast(self, city: str) -> Forecast:
        try:
            found = self._get(GEOCODING_URL, {"name": city, "count": 1, "language": "pt"})
            if not found.get("results"):
                raise WeatherUnavailableError(f"não encontrei a cidade '{city}'")
            place = found["results"][0]
            data = self._get(
                FORECAST_URL,
                {
                    "latitude": place["latitude"],
                    "longitude": place["longitude"],
                    "current": "temperature_2m,weather_code",
                    "daily": "weather_code,temperature_2m_min,temperature_2m_max,"
                    "precipitation_probability_max",
                    "timezone": "auto",
                    "forecast_days": 2,
                },
            )
            return parse_forecast(place["name"], data)
        except (OSError, http.client.HTTPException) as error:
            raise WeatherUnavailableError(
                "sem conexão com o serviço de previsão do tempo"
            ) from error
        except (ValueError, KeyError, TypeError, IndexError) as error:
            raise WeatherUnavailableError("resposta inesperada do serviço de previsão") from error

    def _get(self, url: str, query: dict[str, object]) -> dict[str, Any]:
        data: dict[str, Any] = json.loads(self._fetch(f"{url}?{urlencode(query)}", self._timeout_s))
        return data
