"""The install folder: one folder per version and small text files that point at them.

    <root>/versions/v0.2.0/   one unpacked release each (the current one and the previous)
    <root>/current.txt        the version that last started fine (Minerva.cmd reads it)
    <root>/pending.txt        a version unpacked but not started yet
    <root>/rejected.txt       versions that did not start here, one per line
    <root>/last-check.txt     when GitHub was last asked (ISO date and time)

Every pointer file is replaced in one step (os.replace), so a crash never leaves half of one.
"""

import io
import os
import shutil
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath

from jarvis_agent.domain.errors import UpdateError
from jarvis_agent.domain.update import Version, parse_version

CURRENT_FILE = "current.txt"
PENDING_FILE = "pending.txt"
REJECTED_FILE = "rejected.txt"
LAST_CHECK_FILE = "last-check.txt"
VERSIONS_DIRECTORY = "versions"


def check_entry(name: str) -> None:
    """Raises UpdateError for an archive entry that would land outside its folder (zip-slip)."""
    windows = PureWindowsPath(name)
    if PurePosixPath(name).is_absolute() or windows.drive or windows.root or ".." in windows.parts:
        raise UpdateError(f"refused archive entry: {name!r}")


def _write_atomically(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


class VersionFolders:
    """Installer for the in-app updater and VersionPointer for the launcher."""

    def __init__(self, root: Path) -> None:
        self._root = root
        self._versions = root / VERSIONS_DIRECTORY

    def folder(self, version: Version) -> Path:
        return self._versions / str(version)

    def _read(self, name: str) -> str | None:
        try:
            return (self._root / name).read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            return None

    def install(self, version: Version, package: bytes) -> None:
        try:
            with zipfile.ZipFile(io.BytesIO(package)) as archive:
                for name in archive.namelist():
                    check_entry(name)
                staging = self._versions / f".staging-{version}"
                shutil.rmtree(staging, ignore_errors=True)
                archive.extractall(staging)
            target = self.folder(version)
            shutil.rmtree(target, ignore_errors=True)
            os.replace(staging, target)
            _write_atomically(self._root / PENDING_FILE, str(version))
        except (OSError, zipfile.BadZipFile) as error:
            raise UpdateError(f"could not unpack {version}: {error}") from error

    def rejected(self) -> frozenset[Version]:
        versions: set[Version] = set()
        for line in (self._read(REJECTED_FILE) or "").splitlines():
            try:
                versions.add(parse_version(line))
            except ValueError:
                continue
        return frozenset(versions)

    def last_check(self) -> datetime | None:
        try:
            return datetime.fromisoformat(self._read(LAST_CHECK_FILE) or "")
        except ValueError:
            return None

    def record_check(self, when: datetime) -> None:
        _write_atomically(self._root / LAST_CHECK_FILE, when.isoformat())

    def current(self) -> Version:
        return parse_version(self._read(CURRENT_FILE) or "")

    def pending(self) -> Version | None:
        raw = self._read(PENDING_FILE)
        try:
            pending = parse_version(raw or "")
        except ValueError:
            return None
        return pending if self.folder(pending).is_dir() else None

    def _clear_pending(self, version: Version) -> None:
        # The new version may already have downloaded a newer one: that one stays pending.
        if self.pending() == version:
            (self._root / PENDING_FILE).unlink(missing_ok=True)

    def confirm(self, version: Version) -> None:
        previous = self.current()
        _write_atomically(self._root / CURRENT_FILE, str(version))
        self._clear_pending(version)
        pending = self.pending()
        keep = {self.folder(version), self.folder(previous)}
        keep |= {self.folder(pending)} if pending else set()
        for folder in self._versions.iterdir():
            if folder.is_dir() and folder not in keep and not folder.name.startswith("."):
                shutil.rmtree(folder, ignore_errors=True)

    def reject(self, version: Version) -> None:
        rejected = sorted(self.rejected() | {version})
        _write_atomically(self._root / REJECTED_FILE, "\n".join(map(str, rejected)) + "\n")
        self._clear_pending(version)
        shutil.rmtree(self.folder(version), ignore_errors=True)
