"""Temporary files, caches and the recycle bin on Windows, with the standard library only.

Only files older than a day are deleted (a program may still be writing a newer one), files
in use are skipped, and links/junctions are never followed, so nothing outside these
folders can be reached.
"""

import ctypes
import os
import stat
import sys
import time
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from minerva_agent.application.actions.optimize_pc import CleanupSize

MIN_AGE_S = 24 * 3600
SHERB_NOCONFIRMATION, SHERB_NOPROGRESSUI, SHERB_NOSOUND = 0x1, 0x2, 0x4
S_OK = 0
E_UNEXPECTED_EMPTY = -2147418113  # SHEmptyRecycleBinW on an already empty bin


class _RecycleBinInfo(ctypes.Structure):
    _fields_ = (
        ("cbSize", ctypes.c_uint32),
        ("i64Size", ctypes.c_int64),
        ("i64NumItems", ctypes.c_int64),
    )


def default_folders(environment: Mapping[str, str] = os.environ) -> list[Path]:
    """The user's temp folder and Windows' internet cache; both are rebuilt on demand.

    Taken from LOCALAPPDATA, not TEMP: Minerva may run with TEMP pointed at a work folder.
    """
    local = environment.get("LOCALAPPDATA")
    if not local:
        return []
    folders = (Path(local) / "Temp", Path(local) / "Microsoft" / "Windows" / "INetCache")
    return [folder for folder in folders if folder.is_dir()]


def _is_link(entry: os.DirEntry[str]) -> bool:
    if entry.is_symlink():
        return True
    attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _old_files(folder: Path, now: float) -> Iterator[tuple[Path, int]]:
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return
    for entry in entries:
        try:
            if _is_link(entry):
                continue
            if entry.is_dir(follow_symlinks=False):
                yield from _old_files(Path(entry.path), now)
                continue
            info = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if now - info.st_mtime >= MIN_AGE_S:
            yield Path(entry.path), info.st_size


def _remove_empty_folders(folder: Path) -> None:
    for root, directories, _ in os.walk(folder, topdown=False, followlinks=False):
        for name in directories:
            path = Path(root) / name
            if path.is_symlink():
                continue
            try:
                path.rmdir()  # only succeeds when empty
            except OSError:
                pass


class WindowsPcCleaner:
    def __init__(self, folders: Sequence[Path] | None = None) -> None:
        self._folders = list(folders) if folders is not None else default_folders()

    def measure(self) -> CleanupSize:
        now = time.time()
        temporary = sum(size for folder in self._folders for _, size in _old_files(folder, now))
        bin_bytes, bin_items = self._recycle_bin()
        return CleanupSize(temporary, bin_bytes, bin_items)

    def clean(self) -> int:
        now = time.time()
        freed = 0
        for folder in self._folders:
            for path, size in list(_old_files(folder, now)):
                try:
                    path.unlink()
                except OSError:
                    continue  # in use or protected: leave it
                freed += size
            _remove_empty_folders(folder)
        bin_bytes, bin_items = self._recycle_bin()
        if bin_items:
            self._empty_recycle_bin()
            freed += bin_bytes
        return freed

    @staticmethod
    def _recycle_bin() -> tuple[int, int]:
        if sys.platform != "win32":
            return 0, 0
        info = _RecycleBinInfo(ctypes.sizeof(_RecycleBinInfo), 0, 0)
        result = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
        if result != S_OK:
            raise OSError(f"não consegui ler a lixeira (código {result})")
        return info.i64Size, info.i64NumItems

    @staticmethod
    def _empty_recycle_bin() -> None:
        if sys.platform != "win32":
            return
        flags = SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
        result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
        if result not in (S_OK, E_UNEXPECTED_EMPTY):
            raise OSError(f"não consegui esvaziar a lixeira (código {result})")
