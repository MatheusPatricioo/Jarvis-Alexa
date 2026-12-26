import hashlib
import io
import tempfile
import unittest
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from jarvis_agent.application.auto_update import CheckForUpdate, LaunchVersion
from jarvis_agent.domain.errors import UpdateError
from jarvis_agent.domain.update import Release, Version
from jarvis_agent.infrastructure.version_folders import VersionFolders

INSTALLED = Version(0, 1, 0)
LATEST = Version(0, 2, 0)
BASE = "https://github.com/MatheusPatricioo/minerva/releases/download/v0.2.0/"
RELEASE = Release(LATEST, BASE + "minerva-v0.2.0.zip", BASE + "minerva-v0.2.0.zip.sha256")
NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)


def make_package(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


PACKAGE = make_package({"jarvis_agent/__init__.py": '__version__ = "0.2.0"\n'})


def checksum_of(package: bytes) -> bytes:
    return f"{hashlib.sha256(package).hexdigest()}  minerva-v0.2.0.zip\n".encode()


class FakeReleases:
    """ReleaseSource and Downloader with no network: the files of RELEASE by URL."""

    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files
        self.calls = 0

    def latest(self) -> Release:
        self.calls += 1
        return RELEASE

    def fetch(self, url: str) -> bytes:
        return self.files[url]


class OfflineReleases(FakeReleases):
    def __init__(self) -> None:
        super().__init__({})

    def latest(self) -> Release:
        raise UpdateError("could not fetch: no internet")


class FakeStarter:
    def __init__(self, starts: dict[Version, bool]) -> None:
        self.starts = starts
        self.started: list[tuple[Version, bool]] = []

    def start(self, version: Version, trial: bool) -> bool:
        self.started.append((version, trial))
        return self.starts.get(version, True)


class InstallFolderTestCase(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(dir=Path(__file__).parent)  # on D, never C
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.folders = VersionFolders(self.root)
        self.folders.folder(INSTALLED).mkdir(parents=True)
        (self.root / "current.txt").write_text("v0.1.0")


class CheckForUpdateTest(InstallFolderTestCase):
    def check(self, releases: FakeReleases) -> Version | None:
        return CheckForUpdate(INSTALLED, releases, releases, self.folders, lambda: NOW).run()

    def good_release(self) -> FakeReleases:
        return FakeReleases(
            {RELEASE.package_url: PACKAGE, RELEASE.checksum_url: checksum_of(PACKAGE)}
        )

    def test_checked_package_is_unpacked_as_pending(self) -> None:
        self.assertEqual(LATEST, self.check(self.good_release()))

        self.assertEqual(LATEST, self.folders.pending())
        self.assertTrue((self.folders.folder(LATEST) / "jarvis_agent/__init__.py").is_file())
        self.assertEqual(INSTALLED, self.folders.current())

    def test_skips_github_when_checked_less_than_a_day_ago(self) -> None:
        self.folders.record_check(NOW - timedelta(hours=2))
        releases = self.good_release()

        self.assertIsNone(self.check(releases))
        self.assertEqual(0, releases.calls)

    def test_records_the_check_time(self) -> None:
        self.check(self.good_release())

        self.assertEqual(NOW, self.folders.last_check())

    def test_sha256_mismatch_refuses_the_update(self) -> None:
        other = checksum_of(b"something else")
        releases = FakeReleases({RELEASE.package_url: PACKAGE, RELEASE.checksum_url: other})

        self.assertIsNone(self.check(releases))
        self.assertIsNone(self.folders.pending())
        self.assertFalse(self.folders.folder(LATEST).exists())
        self.assertEqual(INSTALLED, self.folders.current())

    def test_no_internet_keeps_the_current_version_without_raising(self) -> None:
        releases = OfflineReleases()

        self.assertIsNone(self.check(releases))
        self.assertIsNone(self.folders.pending())
        self.assertEqual(INSTALLED, self.folders.current())

    def test_same_version_is_not_downloaded_again(self) -> None:
        releases = FakeReleases({})  # any fetch would raise KeyError

        result = CheckForUpdate(LATEST, releases, releases, self.folders, lambda: NOW).run()

        self.assertIsNone(result)

    def test_zip_slip_package_is_refused(self) -> None:
        evil = make_package({"../outside.py": "print('owned')"})
        releases = FakeReleases(
            {RELEASE.package_url: evil, RELEASE.checksum_url: checksum_of(evil)}
        )

        self.assertIsNone(self.check(releases))
        self.assertFalse((self.root / "versions/outside.py").exists())
        self.assertFalse((self.root / "outside.py").exists())
        self.assertIsNone(self.folders.pending())


class LaunchVersionTest(InstallFolderTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.folders.install(LATEST, PACKAGE)

    def test_without_update_starts_the_current_version(self) -> None:
        (self.root / "pending.txt").unlink()
        starter = FakeStarter({})

        self.assertEqual(INSTALLED, LaunchVersion(self.folders, starter).run())
        self.assertEqual([(INSTALLED, False)], starter.started)

    def test_new_version_that_starts_becomes_current_and_keeps_the_previous(self) -> None:
        starter = FakeStarter({LATEST: True})

        self.assertEqual(LATEST, LaunchVersion(self.folders, starter).run())

        self.assertEqual([(LATEST, True)], starter.started)
        self.assertEqual(LATEST, self.folders.current())
        self.assertIsNone(self.folders.pending())
        self.assertTrue(self.folders.folder(INSTALLED).is_dir())

    def test_new_version_that_does_not_start_rolls_back(self) -> None:
        starter = FakeStarter({LATEST: False})

        self.assertEqual(INSTALLED, LaunchVersion(self.folders, starter).run())

        self.assertEqual([(LATEST, True), (INSTALLED, False)], starter.started)
        self.assertEqual(INSTALLED, self.folders.current())
        self.assertIsNone(self.folders.pending())
        self.assertEqual(frozenset({LATEST}), self.folders.rejected())

    def test_only_the_current_and_previous_versions_stay_on_disk(self) -> None:
        LaunchVersion(self.folders, FakeStarter({})).run()
        newest = Version(0, 3, 0)
        self.folders.install(newest, PACKAGE)

        LaunchVersion(self.folders, FakeStarter({})).run()

        self.assertEqual(
            ["v0.2.0", "v0.3.0"], sorted(path.name for path in (self.root / "versions").iterdir())
        )
