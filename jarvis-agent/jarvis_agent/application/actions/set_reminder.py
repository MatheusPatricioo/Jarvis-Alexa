import threading
from collections.abc import Callable

from jarvis_agent.domain.action_result import ActionResult
from jarvis_agent.domain.command import Command

MAX_SECONDS = 24 * 3600

Starter = Callable[[float, Callable[[], None]], None]


def _start_timer(seconds: float, then: Callable[[], None]) -> None:
    # shortcut: kept in memory, so closing Jarvis drops pending reminders; persist them to a
    # file if he starts setting reminders for the next day.
    timer = threading.Timer(seconds, then)
    timer.daemon = True
    timer.start()


def parse_reminder(target: str) -> tuple[int, str] | None:
    """ "<seconds>:<what to remind>" (what may be empty: a plain timer)."""
    seconds, _, what = target.partition(":")
    if not seconds.strip().isdigit() or not 0 < int(seconds) <= MAX_SECONDS:
        return None
    return int(seconds), what.strip()


def spoken_duration(seconds: int) -> str:
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    parts = [
        f"{value} {word if value == 1 else word + 's'}"
        for value, word in ((hours, "hora"), (minutes, "minuto"), (seconds, "segundo"))
        if value
    ]
    return " e ".join(parts)


class SetReminderAction:
    """A timer, or a reminder said out loud when it runs out ("me lembra de tirar a pizza
    daqui a 10 minutos"). target: "<seconds>:<what>"."""

    name = "set_reminder"

    def __init__(self, notify: Callable[[str], None], start: Starter = _start_timer) -> None:
        self._notify = notify
        self._start = start

    def execute(self, command: Command) -> ActionResult:
        parsed = parse_reminder(command.target or "")
        if parsed is None:
            return ActionResult.failed("não entendi o tempo do lembrete: até 24 horas")
        seconds, what = parsed
        duration = spoken_duration(seconds)
        message = f"Lembrete: {what}." if what else f"O timer de {duration} acabou."
        self._start(seconds, lambda: self._notify(message))
        return ActionResult.reply(f"Combinado, te aviso em {duration}.")
