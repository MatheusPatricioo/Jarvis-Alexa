"""Temporary files, caches and the recycle bin on Windows, with the standard library only.

Only files older than a day are deleted (a program may still be writing a newer one), and
only bin items thrown away over a day ago; files in use are skipped, and links/junctions are
never followed, so nothing outside these folders can be reached.
"""

import os
import shutil
import stat
import string
import struct
import time
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

from minerva_agent.application.actions.optimize_pc import CleanupSize

MIN_AGE_S = 24 * 3600
# Seconds between 1601-01-01 (FILETIME) and 1970-01-01 (Unix time).
FILETIME_TO_UNIX_S = 11_644_473_600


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


def default_recycle_bins() -> list[Path]:
    """Each drive's recycle bin folders this user can open (his own SID's folder)."""
    bins: list[Path] = []
    for letter in string.ascii_uppercase:
        root = Path(f"{letter}:\\$Recycle.Bin")
        try:
            bins.extend(folder for folder in root.iterdir() if folder.is_dir())
        except OSError:
            continue
    return bins


def deleted_at(info: bytes) -> float | None:
    """When an item went to the bin, from its $I file: version, size, then a FILETIME."""
    if len(info) < 24:
        return None
    _, _, filetime = struct.unpack_from("<qqq", info)
    return filetime / 10_000_000 - FILETIME_TO_UNIX_S if filetime > 0 else None


def _old_recycled(bin_folder: Path, now: float) -> Iterator[tuple[Path, Path, int]]:
    """($I file, $R item, size) of what went to the bin over a day ago."""
    try:
        infos = [path for path in bin_folder.iterdir() if path.name.startswith("$I")]
    except OSError:
        return
    for info in infos:
        try:
            header = info.read_bytes()[:24]
        except OSError:
            continue
        when = deleted_at(header)
        if when is None or now - when < MIN_AGE_S:
            continue
        size = struct.unpack_from("<q", header, 8)[0]
        yield info, info.with_name("$R" + info.name[2:]), max(size, 0)


def _remove_item(path: Path) -> None:
    """A recycled file, or a recycled folder with all inside it; links are not followed."""
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


class WindowsPcCleaner:
    def __init__(
        self, folders: Sequence[Path] | None = None, recycle_bins: Sequence[Path] | None = None
    ) -> None:
        self._folders = list(folders) if folders is not None else default_folders()
        self._bins = list(recycle_bins) if recycle_bins is not None else default_recycle_bins()

    def measure(self) -> CleanupSize:
        now = time.time()
        temporary = sum(size for folder in self._folders for _, size in _old_files(folder, now))
        recycled = [size for folder in self._bins for _, _, size in _old_recycled(folder, now)]
        return CleanupSize(temporary, sum(recycled), len(recycled))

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
        # Only what went to the bin over a day ago: something thrown away today can still
        # be taken back.
        for folder in self._bins:
            for info, item, size in list(_old_recycled(folder, now)):
                try:
                    _remove_item(item)
                    info.unlink()
                except OSError:
                    continue
                freed += size
        return freed
