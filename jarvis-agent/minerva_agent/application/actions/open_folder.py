from minerva_agent.application.ports import FolderOpener
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.errors import UrlOpenError
from minerva_agent.domain.known_folders import KNOWN_FOLDERS, known_folder


class OpenFolderAction:
    """Opens one of the user's folders (Downloads, Documents...) in the file explorer."""

    name = "open_folder"

    def __init__(self, folder_opener: FolderOpener) -> None:
        self._folder_opener = folder_opener

    def execute(self, command: Command) -> ActionResult:
        spoken = command.target or ""
        folder = spoken if spoken in KNOWN_FOLDERS else known_folder(spoken)
        if folder is None:
            return ActionResult.failed(f"abrir a pasta '{spoken}': não é uma pasta que eu conheço")

        try:
            path = self._folder_opener.open(folder)
        except UrlOpenError as error:
            return ActionResult.failed(f"abrir a pasta {folder}: {error}")

        return ActionResult.done(f"abri a pasta {path}")
