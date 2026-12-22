"""Session area: "Minerva, vai dormir" closes Minerva (the tray's "Sair", by voice).

Built by the voice channel, which knows how to quit the running app.
"""

import re
import threading
from collections.abc import Callable

from minerva_agent.areas import ActionArea
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command

SLEEP = re.compile(
    r"^(?:(?:vai|va|pode|hora de|ja pra|agora) )?"
    r"(?:dormir|durma|dorme|descansar|descansa|se desligar|se desliga|se encerrar|se encerra|"
    r"encerrar|encerra|sair)$"
)
GOODBYE = "Até mais."
# Long enough for the goodbye to be spoken before the app closes.
QUIT_DELAY_S = 2.5


def sleep_rule(phrase: str) -> Command | None:
    return Command("sleep") if SLEEP.match(phrase) else None


class SleepAction:
    name = "sleep"

    def __init__(self, quit_app: Callable[[], None], delay_s: float = QUIT_DELAY_S) -> None:
        self._quit_app = quit_app
        self._delay_s = delay_s

    def execute(self, command: Command) -> ActionResult:
        timer = threading.Timer(self._delay_s, self._quit_app)
        timer.daemon = True
        timer.start()
        return ActionResult.reply(GOODBYE)


def session_area(quit_app: Callable[[], None]) -> ActionArea:
    # Not a planner action: the AI never closes Minerva on its own.
    return ActionArea(actions=(SleepAction(quit_app),), phrase_rules=(sleep_rule,))
