from collections.abc import Callable

from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command

REPLIES = {"play_pause": "Feito.", "next": "Próxima.", "previous": "Voltei a anterior."}


class MediaControlAction:
    """Play/pause, next and previous for whatever is playing (Spotify, YouTube...).

    target: play_pause, next or previous. `press` sends the keyboard's media key and
    raises OSError when Windows refuses.
    """

    name = "media_control"

    def __init__(self, press: Callable[[str], None]) -> None:
        self._press = press

    def execute(self, command: Command) -> ActionResult:
        target = (command.target or "").strip()
        if target not in REPLIES:
            return ActionResult.failed(f"não sei o comando de mídia '{target}'")
        try:
            self._press(target)
        except OSError as error:
            return ActionResult.failed(f"o Windows não deixou usar a tecla de mídia ({error})")
        return ActionResult.reply(REPLIES[target])
