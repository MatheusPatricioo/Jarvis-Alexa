"""Minerva updates itself from this repository's GitHub releases.

The running app downloads and checks a newer release in the background and unpacks it next
to the current one. The launcher tries it on the next start and keeps the previous version
when the new one does not start.
"""

import hashlib
import logging
from collections.abc import Callable
from datetime import datetime

from jarvis_agent.application.ports import (
    Downloader,
    Installer,
    ReleaseSource,
    VersionPointer,
    VersionStarter,
)
from jarvis_agent.domain.errors import UpdateError
from jarvis_agent.domain.update import Version, check_due, parse_checksum, should_install

logger = logging.getLogger(__name__)


class CheckForUpdate:
    def __init__(
        self,
        installed: Version,
        source: ReleaseSource,
        downloader: Downloader,
        installer: Installer,
        clock: Callable[[], datetime],
    ) -> None:
        self._installed = installed
        self._source = source
        self._downloader = downloader
        self._installer = installer
        self._clock = clock

    def run(self) -> Version | None:
        """The version unpacked for the next start, or None. Never raises UpdateError:
        no internet or a bad package leaves the current version running."""
        now = self._clock()
        if not check_due(self._installer.last_check(), now):
            logger.info("update: checked less than a day ago")
            return None
        # Recorded first: a failing check also waits a day, so GitHub is never hammered.
        self._installer.record_check(now)
        try:
            return self._install_newer()
        except UpdateError as error:
            logger.warning("update skipped, %s stays: %s", self._installed, error)
            return None

    def _install_newer(self) -> Version | None:
        release = self._source.latest()
        if not should_install(self._installed, release.version, self._installer.rejected()):
            logger.info("update: %s is up to date (latest %s)", self._installed, release.version)
            return None
        try:
            expected = parse_checksum(self._downloader.fetch(release.checksum_url).decode())
        except (UnicodeDecodeError, ValueError) as error:
            raise UpdateError(f"bad checksum file: {error}") from error
        package = self._downloader.fetch(release.package_url)
        if hashlib.sha256(package).hexdigest() != expected:
            raise UpdateError(f"SHA-256 of {release.version} does not match its .sha256 file")
        self._installer.install(release.version, package)
        logger.info("update: %s downloaded, it starts next time", release.version)
        return release.version


class LaunchVersion:
    """Starts the current version, or tries the pending one first and rolls back if it fails."""

    def __init__(self, pointer: VersionPointer, starter: VersionStarter) -> None:
        self._pointer = pointer
        self._starter = starter

    def run(self) -> Version:
        """The version left running."""
        current = self._pointer.current()
        pending = self._pointer.pending()
        if pending is None:
            self._starter.start(current, trial=False)
            return current
        if self._starter.start(pending, trial=True):
            self._pointer.confirm(pending)
            logger.info("updated from %s to %s", current, pending)
            return pending
        self._pointer.reject(pending)
        logger.error("%s did not start: rolled back to %s", pending, current)
        self._starter.start(current, trial=False)
        return current
