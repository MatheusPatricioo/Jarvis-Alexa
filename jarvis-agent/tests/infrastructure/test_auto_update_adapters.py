import functools
import json
import tempfile
import unittest
import urllib.request
from collections.abc import Callable
from email.message import Message
from pathlib import Path
from typing import Any, cast

from jarvis_agent.domain.errors import UpdateError
from jarvis_agent.domain.update import Version
from jarvis_agent.infrastructure.config import ConfigError, load_install_root
from jarvis_agent.infrastructure.github_releases import (
    GitHubReleases,
    _CheckedRedirects,
    fetch_download,
)
from jarvis_agent.infrastructure.version_folders import check_entry
from jarvis_agent.infrastructure.version_process import (
    HEALTH_FILE,
    SubprocessVersionStarter,
    report_started,
)

BASE = "https://github.com/MatheusPatricioo/minerva/releases/download/v0.2.0/"


def release_json(base: str = BASE, tag: str = "v0.2.0") -> bytes:
    assets = [
        {"name": f"minerva-{tag}.zip", "browser_download_url": f"{base}minerva-{tag}.zip"},
        {
            "name": f"minerva-{tag}.zip.sha256",
            "browser_download_url": f"{base}minerva-{tag}.zip.sha256",
        },
    ]
    return json.dumps({"tag_name": tag, "assets": assets}).encode()


def no_download(url: str) -> bytes:
    raise AssertionError(f"no download expected: {url}")


class GitHubReleasesTest(unittest.TestCase):
    def test_reads_the_latest_release_and_its_assets(self) -> None:
        release = GitHubReleases(release_json, no_download).latest()

        self.assertEqual(Version(0, 2, 0), release.version)
        self.assertEqual(BASE + "minerva-v0.2.0.zip", release.package_url)
        self.assertEqual(BASE + "minerva-v0.2.0.zip.sha256", release.checksum_url)

    def test_refuses_assets_from_another_repo_host_or_plain_http(self) -> None:
        for base in (
            BASE.replace("/minerva/", "/other/"),
            BASE.replace("github.com", "evil.example"),
            BASE.replace("https://", "http://"),
        ):
            with self.subTest(base=base), self.assertRaises(UpdateError):
                GitHubReleases(functools.partial(release_json, base), no_download).latest()

    def test_refuses_a_release_without_its_checksum(self) -> None:
        def without_checksum() -> bytes:
            data = json.loads(release_json())
            data["assets"] = data["assets"][:1]
            return json.dumps(data).encode()

        with self.assertRaisesRegex(UpdateError, "sha256"):
            GitHubReleases(without_checksum, no_download).latest()

    def test_refuses_a_bad_tag(self) -> None:
        with self.assertRaises(UpdateError):
            GitHubReleases(lambda: release_json(tag="latest"), no_download).latest()

    def test_download_refuses_a_url_off_github_before_any_network(self) -> None:
        for url in ("http://github.com/a", "https://evil.example/a", "file:///etc/passwd"):
            with self.subTest(url=url), self.assertRaises(UpdateError):
                fetch_download(url)

    def test_redirect_off_github_storage_is_refused(self) -> None:
        request = urllib.request.Request(BASE + "minerva-v0.2.0.zip")  # noqa: S310 - never sent
        headers = cast(Any, Message())

        with self.assertRaises(UpdateError):
            _CheckedRedirects().redirect_request(
                request, cast(Any, None), 302, "Found", headers, "https://evil.example/x.zip"
            )


class ZipEntryTest(unittest.TestCase):
    def test_accepts_relative_entries(self) -> None:
        check_entry("jarvis_agent/domain/update.py")
        check_entry("avatar/")

    def test_refuses_entries_that_leave_the_folder(self) -> None:
        for name in (
            "../x.py",
            "a/../../x.py",
            "/etc/x",
            "C:/x.py",
            "C:x.py",
            "\\x.py",
            "a\\..\\..\\x",
        ):
            with self.subTest(name=name), self.assertRaises(UpdateError):
                check_entry(name)


class InstallRootTest(unittest.TestCase):
    def test_none_without_the_setting(self) -> None:
        self.assertIsNone(load_install_root({}))

    def test_reads_a_folder_on_drive_d(self) -> None:
        self.assertEqual(
            Path("D:/Minerva"), load_install_root({"MINERVA_INSTALL_ROOT": "D:/Minerva"})
        )

    def test_refuses_drive_c_and_relative_paths(self) -> None:
        for raw in ("C:\\Minerva", "c:/Minerva", "Minerva"):
            with self.subTest(raw=raw), self.assertRaisesRegex(ConfigError, "outside drive C"):
                load_install_root({"MINERVA_INSTALL_ROOT": raw})


class FakeProcess:
    def __init__(self, exit_after_polls: int | None = None) -> None:
        self.exit_after_polls = exit_after_polls
        self.polls = 0
        self.killed = False

    def poll(self) -> int | None:
        self.polls += 1
        return 1 if self.polls == self.exit_after_polls else None

    def kill(self) -> None:
        self.killed = True


class FakeNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, message: str) -> None:
        self.messages.append(message)


class StarterTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(dir=Path(__file__).parent)  # on D, never C
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.time = 0.0
        self.launched: list[tuple[list[str], Path, dict[str, str]]] = []

    def starter(
        self, process: FakeProcess, on_sleep: Callable[[], object] = lambda: None
    ) -> SubprocessVersionStarter:
        def popen(arguments: list[str], cwd: Path, env: dict[str, str]) -> FakeProcess:
            self.launched.append((arguments, cwd, env))
            return process

        def sleep(seconds: float) -> None:
            self.time += seconds
            on_sleep()

        return SubprocessVersionStarter(
            self.root,
            {"VOICEPRINT_FILE": "D:/own/voiceprint.json"},
            python="pythonw.exe",
            popen=popen,
            sleep=sleep,
            clock=lambda: self.time,
            timeout_s=10.0,
        )

    def test_trial_succeeds_once_the_app_writes_its_marker(self) -> None:
        def write_marker() -> None:
            (self.root / HEALTH_FILE).write_text("ok")

        healthy = self.starter(FakeProcess(), write_marker).start(Version(0, 2, 0), trial=True)

        self.assertTrue(healthy)
        arguments, cwd, env = self.launched[0]
        self.assertEqual(["pythonw.exe", "-m", "jarvis_agent.desktop_main"], arguments)
        self.assertEqual(self.root / "versions" / "v0.2.0", cwd)
        self.assertEqual(str(cwd), env["PYTHONPATH"])
        self.assertEqual("v0.2.0", env["MINERVA_UPDATED_TO"])

    def test_trial_fails_when_the_app_closes_first(self) -> None:
        self.assertFalse(
            self.starter(FakeProcess(exit_after_polls=2)).start(Version(0, 2, 0), True)
        )

    def test_trial_fails_and_kills_an_app_that_never_reports(self) -> None:
        process = FakeProcess()

        self.assertFalse(self.starter(process).start(Version(0, 2, 0), trial=True))
        self.assertTrue(process.killed)

    def test_data_stays_in_the_install_folder_unless_env_says_otherwise(self) -> None:
        self.starter(FakeProcess()).start(Version(0, 1, 0), trial=False)

        env = self.launched[0][2]
        self.assertEqual(str(self.root / "avatar-presets.json"), env["AVATAR_PRESETS_FILE"])
        self.assertEqual("D:/own/voiceprint.json", env["VOICEPRINT_FILE"])
        self.assertNotIn("MINERVA_HEALTH_FILE", env)

    def test_started_app_writes_the_marker_and_says_it_was_updated(self) -> None:
        notifier = FakeNotifier()
        marker = self.root / HEALTH_FILE

        report_started(
            {"MINERVA_HEALTH_FILE": str(marker), "MINERVA_UPDATED_TO": "v0.2.0"}, notifier
        )

        self.assertTrue(marker.is_file())
        self.assertEqual(["Minerva atualizada para v0.2.0"], notifier.messages)

    def test_normal_start_says_nothing(self) -> None:
        notifier = FakeNotifier()

        report_started({}, notifier)

        self.assertEqual([], notifier.messages)
