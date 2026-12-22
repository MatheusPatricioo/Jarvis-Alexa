import ctypes
import os
import uuid
from collections.abc import Callable

from minerva_agent.domain.errors import UrlOpenError

# Windows' own ids: the real place even when the user moved the folder (e.g. to OneDrive or D:).
KNOWN_FOLDER_IDS = {
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
    "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
}


def known_folder_path(folder: str) -> str:
    """The folder's path for this user. Raises OSError when Windows has none."""
    folder_id = ctypes.create_string_buffer(uuid.UUID(KNOWN_FOLDER_IDS[folder]).bytes_le, 16)
    path = ctypes.c_wchar_p()
    result = ctypes.windll.shell32.SHGetKnownFolderPath(folder_id, 0, None, ctypes.byref(path))
    try:
        if result != 0 or not path.value:
            raise OSError(f"o Windows não achou a pasta (erro {result & 0xFFFFFFFF:#x})")
        return path.value
    finally:
        ctypes.windll.ole32.CoTaskMemFree(path)


class WindowsFolderOpener:
    """Opens a known folder in Explorer."""

    def __init__(
        self,
        resolve: Callable[[str], str] = known_folder_path,
        # A lambda: os.startfile exists only on Windows, and tests import this on Linux.
        start: Callable[[str], object] = lambda path: os.startfile(path),  # noqa: S606 - a known folder's path
    ) -> None:
        self._resolve = resolve
        self._start = start

    def open(self, folder: str) -> str:
        try:
            path = self._resolve(folder)
            self._start(path)
        except OSError as error:
            raise UrlOpenError(str(error)) from error
        return path
