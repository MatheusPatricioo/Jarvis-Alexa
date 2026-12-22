import logging
import threading
import time
from collections.abc import Callable

from minerva_agent.application.confirmation_gate import ConfirmationGate, Risk
from minerva_agent.application.ports import ReminderStore
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.phrase import normalize_phrase

MAX_SECONDS = 24 * 3600
# A timer of 30 s must not ring 15 s late.
CHECK_EVERY_S = 1.0
ALL = "*"

logger = logging.getLogger(__name__)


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
    daqui a 10 minutos"). target: "<seconds>:<what>". Kept on disk: closing Minerva loses none."""

    name = "set_reminder"

    def __init__(self, store: ReminderStore, clock: Callable[[], float] = time.time) -> None:
        self._store = store
        self._clock = clock

    def execute(self, command: Command) -> ActionResult:
        parsed = parse_reminder(command.target or "")
        if parsed is None:
            return ActionResult.failed("não entendi o tempo do lembrete: até 24 horas")
        seconds, what = parsed
        duration = spoken_duration(seconds)
        message = f"Lembrete: {what}." if what else f"O timer de {duration} acabou."
        self._store.add(self._clock() + seconds, what, message)
        return ActionResult.reply(f"Combinado, te aviso em {duration}.")


class ListRemindersAction:
    name = "list_reminders"

    def __init__(self, store: ReminderStore, clock: Callable[[], float] = time.time) -> None:
        self._store = store
        self._clock = clock

    def execute(self, command: Command) -> ActionResult:
        pending = self._store.pending()
        if not pending:
            return ActionResult.reply("Você não tem lembretes.")
        now = self._clock()
        said = [
            f"{reminder.what or 'timer'} em {spoken_duration(max(1, round(reminder.due - now)))}"
            for reminder in pending
        ]
        return ActionResult.reply(f"Você tem {len(said)}: " + "; ".join(said) + ".")


class CancelReminderAction:
    """target: words of the reminder to cancel, or "*" for all (asks first)."""

    name = "cancel_reminder"

    def __init__(self, store: ReminderStore, gate: ConfirmationGate) -> None:
        self._store = store
        self._gate = gate

    def execute(self, command: Command) -> ActionResult:
        wanted = (command.target or "").strip()
        pending = self._store.pending()
        if wanted == ALL:
            if not pending:
                return ActionResult.reply("Você não tem lembretes.")
            if not self._gate.allows(
                Risk.DESTRUCTIVE, f"cancelar todos os {len(pending)} lembretes?"
            ):
                return ActionResult.failed("não cancelei os lembretes")
            self._store.cancel([reminder.id for reminder in pending])
            return ActionResult.reply("Cancelei todos os lembretes.")
        words = normalize_phrase(wanted).split()
        matches = [
            reminder
            for reminder in pending
            if words and all(word in normalize_phrase(reminder.what) for word in words)
        ]
        if not matches:
            return ActionResult.failed(f"não achei lembrete de {wanted}")
        if not self._gate.allows(Risk.DESTRUCTIVE, f"cancelar o lembrete de {matches[0].what}?"):
            return ActionResult.failed("não cancelei o lembrete")
        self._store.cancel([reminder.id for reminder in matches])
        return ActionResult.reply(f"Cancelei o lembrete de {matches[0].what}.")


class ReminderClock:
    """Says each reminder when it is due; at start, those that came due while Minerva was
    closed are said at once."""

    def __init__(
        self,
        store: ReminderStore,
        notify: Callable[[str], None],
        clock: Callable[[], float] = time.time,
        every_s: float = CHECK_EVERY_S,
    ) -> None:
        self._store = store
        self._notify = notify
        self._clock = clock
        self._every_s = every_s

    def fire_due(self) -> None:
        for message in self._store.take_due(self._clock()):
            self._notify(message)

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="reminders").start()

    def _run(self) -> None:
        while True:
            try:
                self.fire_due()
            except Exception:  # the clock must keep running whatever one check hits
                logger.exception("reminder check failed")
            time.sleep(self._every_s)
