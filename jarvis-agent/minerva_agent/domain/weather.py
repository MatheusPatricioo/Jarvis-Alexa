"""A short weather report in Portuguese, from WMO weather codes (what Open-Meteo returns)."""

from dataclasses import dataclass

# WMO 4677 codes as Open-Meteo documents them.
WEATHER_CODES = {
    0: "céu limpo",
    1: "quase sem nuvens",
    2: "parcialmente nublado",
    3: "nublado",
    45: "neblina",
    48: "neblina com geada",
    51: "garoa fraca",
    53: "garoa",
    55: "garoa forte",
    56: "garoa congelante",
    57: "garoa congelante forte",
    61: "chuva fraca",
    63: "chuva",
    65: "chuva forte",
    66: "chuva congelante",
    67: "chuva congelante forte",
    71: "neve fraca",
    73: "neve",
    75: "neve forte",
    77: "grãos de neve",
    80: "pancadas de chuva fracas",
    81: "pancadas de chuva",
    82: "pancadas de chuva fortes",
    85: "pancadas de neve",
    86: "pancadas de neve fortes",
    95: "trovoada",
    96: "trovoada com granizo",
    99: "trovoada com granizo forte",
}


def describe(code: int) -> str:
    return WEATHER_CODES.get(code, "tempo indefinido")


@dataclass(frozen=True)
class DayForecast:
    code: int
    low_c: float
    high_c: float
    rain_chance: int | None


@dataclass(frozen=True)
class Forecast:
    place: str
    now_c: float
    now_code: int
    today: DayForecast
    tomorrow: DayForecast | None

    def report(self) -> str:
        parts = [
            f"Agora em {self.place}: {self.now_c:.0f}°C, {describe(self.now_code)}.",
            f"Hoje: {_day(self.today)}.",
        ]
        if self.tomorrow:
            parts.append(f"Amanhã: {_day(self.tomorrow)}.")
        return " ".join(parts)


def _day(day: DayForecast) -> str:
    text = f"{describe(day.code)}, de {day.low_c:.0f} a {day.high_c:.0f}°C"
    if day.rain_chance is not None:
        text += f", {day.rain_chance}% de chance de chuva"
    return text
