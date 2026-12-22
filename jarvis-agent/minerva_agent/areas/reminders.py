"""Reminders and timers: "me lembra de tirar a pizza daqui a 10 minutos", "timer de 5 minutos",
"quais são meus lembretes", "cancela o lembrete da pizza".

Built by the voice channel, which knows how to speak when the time runs out.
"""

import re

from minerva_agent.application.actions.set_reminder import (
    ALL,
    CancelReminderAction,
    ListRemindersAction,
    SetReminderAction,
    parse_reminder,
)
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.application.ports import ReminderStore
from minerva_agent.areas import ActionArea
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.model_action_planner import PlannerAction

# Whisper writes small numbers as words ("cinco minutos"); "meia hora" is half an hour.
NUMBER_WORDS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6,
    "sete": 7, "oito": 8, "nove": 9, "dez": 10, "quinze": 15, "vinte": 20, "trinta": 30,
    "quarenta": 40, "cinquenta": 50, "meia": 0.5,
}  # fmt: skip
UNIT_SECONDS = {"segundo": 1, "minuto": 60, "hora": 3600}
AMOUNT = rf"(?P<n>\d+|{'|'.join(NUMBER_WORDS)}) (?P<unit>segundo|minuto|hora)s?"
IN = r"(?:daqui a|daqui|em|dentro de)"
REMIND = r"(?:me )?(?:lembra|lembre|lembrar|avisa|avise)(?: me)?(?: de| que| pra| para)?"
# Phrases come in normalized: lower case, no accents, no punctuation.
REMIND_AFTER = re.compile(rf"^{REMIND} (?P<what>.+?) {IN} {AMOUNT}$")
REMIND_BEFORE = re.compile(rf"^{IN} {AMOUNT} {REMIND} (?P<what>.+)$")
TIMER = re.compile(
    r"^(?:(?:coloca|poe|bota|liga|marca|cria|faz|inicia|programa) )?(?:um )?"
    # No "alarme": "alarme para 7 horas" means at 7 o'clock, not in 7 hours.
    rf"(?:timer|temporizador|cronometro) (?:de|para|pra|com|em) {AMOUNT}$"
)

LIST = re.compile(
    r"^(?:(?:quais|que) (?:sao )?(?:os )?(?:meus )?lembretes(?: eu tenho)?"
    r"|(?:lista|listar|mostra|fala) (?:os )?(?:meus )?lembretes"
    r"|tenho (?:algum )?lembretes?)$"
)
CANCEL_VERB = r"(?:cancela|cancelar|cancele|apaga|apagar|apague|remove|remover|tira|tirar)"
CANCEL_ALL = re.compile(rf"^{CANCEL_VERB} (?:todos )?(?:os )?(?:meus )?lembretes$")
CANCEL = re.compile(
    rf"^{CANCEL_VERB} o lembrete (?:de |da |do |dos |das |pra |para )?(?P<what>.+)$"
)


def reminder_rule(phrase: str) -> Command | None:
    if LIST.match(phrase):
        return Command("list_reminders")
    if CANCEL_ALL.match(phrase):
        return Command("cancel_reminder", target=ALL)
    if cancel := CANCEL.match(phrase):
        return Command("cancel_reminder", target=cancel["what"])
    found = REMIND_AFTER.match(phrase) or REMIND_BEFORE.match(phrase) or TIMER.match(phrase)
    if not found:
        return None
    amount = found["n"]
    number = float(amount) if amount.isdigit() else NUMBER_WORDS[amount]
    seconds = round(number * UNIT_SECONDS[found["unit"]])
    what = found.groupdict().get("what") or ""
    return Command("set_reminder", target=f"{seconds}:{what}")


PLANNER_ACTION = PlannerAction(
    "set_reminder",
    "set a timer, or remind the user of something after some time (at most 24 hours). "
    'target is "<seconds>:<what to remind, in Portuguese, or empty for a plain timer>", '
    'e.g. "600:tirar a pizza do forno"',
    lambda target: parse_reminder(target) is not None,
)


def reminders_area(store: ReminderStore, gate: ConfirmationGate) -> ActionArea:
    return ActionArea(
        actions=(
            SetReminderAction(store),
            ListRemindersAction(store),
            CancelReminderAction(store, gate),
        ),
        phrase_rules=(reminder_rule,),
        planner_actions=(PLANNER_ACTION,),
    )
