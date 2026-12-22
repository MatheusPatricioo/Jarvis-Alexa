from collections.abc import Callable
from datetime import datetime

from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command

Clock = Callable[[], datetime]

# Spelled out here so the answer never depends on the PC's locale.
WEEKDAYS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
            "sábado", "domingo")  # fmt: skip
MONTHS = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
          "setembro", "outubro", "novembro", "dezembro")  # fmt: skip


class TellTimeAction:
    """Answers the time (target "time") or today's date (target "date")."""

    name = "tell_time"

    def __init__(self, clock: Clock = datetime.now) -> None:
        self._clock = clock

    def execute(self, command: Command) -> ActionResult:
        now = self._clock()
        if command.target == "date":
            return ActionResult.reply(
                f"Hoje é {WEEKDAYS[now.weekday()]}, {now.day} de {MONTHS[now.month - 1]} "
                f"de {now.year}."
            )
        if command.target in (None, "time"):
            hours = "É 1 hora" if now.hour == 1 else f"São {now.hour} horas"
            return ActionResult.reply(f"{hours} e {now.minute} minutos.")
        return ActionResult.failed(f"não sei responder '{command.target}' sobre o relógio")
