from urllib.parse import urlparse

from minerva_agent.application.ports import UrlOpener
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import UrlOpenError


class OpenUrlAction:
    name = "open_url"

    def __init__(self, url_opener: UrlOpener) -> None:
        self._url_opener = url_opener

    def execute(self, command: Command) -> ActionResult:
        if not command.target:
            return ActionResult.failed("field 'target' is required for open_url")

        parsed_url = urlparse(command.target)
        if parsed_url.scheme != "https" or not parsed_url.netloc:
            return ActionResult.failed(f"url '{command.target}' must start with https://")

        try:
            self._url_opener.open(command.target)
        except UrlOpenError as error:
            return ActionResult.failed(f"could not open '{command.target}': {error}")

        return ActionResult.done(f"opened '{command.target}'")
