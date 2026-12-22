from minerva_agent.application.ports import WeatherSource
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import WeatherUnavailableError

NO_CITY_REPLY = (
    "a cidade da previsão do tempo não está configurada: "
    "coloque WEATHER_CITY=Sua cidade no .env ou diga a cidade"
)


class WeatherAction:
    """The forecast for the spoken city, or for WEATHER_CITY when none was said."""

    name = "weather"

    def __init__(self, source: WeatherSource, default_city: str) -> None:
        self._source = source
        self._default_city = default_city.strip()

    def execute(self, command: Command) -> ActionResult:
        city = (command.target or "").strip() or self._default_city
        if not city:
            return ActionResult.failed(NO_CITY_REPLY)
        try:
            return ActionResult.reply(self._source.forecast(city).report())
        except WeatherUnavailableError as error:
            return ActionResult.failed(f"não consegui a previsão do tempo: {error}")
