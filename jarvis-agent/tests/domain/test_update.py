import tomllib
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from jarvis_agent import __version__
from jarvis_agent.domain.update import (
    Version,
    check_asset_url,
    check_download_url,
    check_due,
    parse_checksum,
    parse_version,
    should_install,
    update_notice,
)

ASSET = "https://github.com/MatheusPatricioo/minerva/releases/download/v0.2.0/minerva-v0.2.0.zip"
NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)


class VersionTest(unittest.TestCase):
    def test_reads_tags_with_or_without_v(self) -> None:
        self.assertEqual(Version(1, 2, 3), parse_version("v1.2.3"))
        self.assertEqual(Version(1, 2, 3), parse_version("1.2.3"))

    def test_compares_numbers_not_text(self) -> None:
        self.assertGreater(parse_version("v0.10.0"), parse_version("v0.9.9"))
        self.assertGreater(parse_version("v1.0.0"), parse_version("v0.99.99"))

    def test_prints_as_a_tag(self) -> None:
        self.assertEqual("v0.2.0", str(Version(0, 2, 0)))

    def test_refuses_anything_else(self) -> None:
        for text in ("", "v1.2", "v1.2.3-beta", "latest", "v1.2.3.4"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_version(text)

    def test_code_version_matches_pyproject(self) -> None:
        pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
        project = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]

        self.assertEqual(__version__, project["version"])


class DecisionTest(unittest.TestCase):
    def test_first_check_is_due(self) -> None:
        self.assertTrue(check_due(None, NOW))

    def test_skips_a_check_less_than_a_day_old(self) -> None:
        self.assertFalse(check_due(NOW - timedelta(hours=23, minutes=59), NOW))

    def test_checks_again_after_a_day(self) -> None:
        self.assertTrue(check_due(NOW - timedelta(hours=24), NOW))

    def test_installs_only_a_newer_version(self) -> None:
        installed = Version(0, 2, 0)

        self.assertTrue(should_install(installed, Version(0, 3, 0), frozenset()))
        self.assertFalse(should_install(installed, Version(0, 2, 0), frozenset()))
        self.assertFalse(should_install(installed, Version(0, 1, 9), frozenset()))

    def test_never_installs_a_version_that_failed_here(self) -> None:
        latest = Version(0, 3, 0)

        self.assertFalse(should_install(Version(0, 2, 0), latest, frozenset({latest})))

    def test_notice_is_short_and_in_portuguese(self) -> None:
        self.assertEqual("Minerva atualizada para v0.3.0", update_notice(Version(0, 3, 0)))


class UrlPolicyTest(unittest.TestCase):
    def test_accepts_an_asset_of_this_release(self) -> None:
        check_asset_url(ASSET, Version(0, 2, 0))

    def test_refuses_urls_off_this_release(self) -> None:
        refused = {
            "plain http": ASSET.replace("https://", "http://"),
            "other repo": ASSET.replace("/minerva/", "/other/"),
            "other owner": ASSET.replace("MatheusPatricioo", "someone"),
            "other host": ASSET.replace("github.com", "github.com.evil.example"),
            "user info": ASSET.replace("github.com", "github.com@evil.example"),
            "other port": ASSET.replace("github.com", "github.com:8443"),
            "other release": ASSET.replace("/v0.2.0/", "/v9.9.9/"),
            "query": ASSET + "?x=1",
        }
        for case, url in refused.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                check_asset_url(url, Version(0, 2, 0))

    def test_redirects_may_only_reach_github_storage(self) -> None:
        check_download_url("https://objects.githubusercontent.com/a/b")
        check_download_url("https://release-assets.githubusercontent.com/a/b")
        for url in ("http://objects.githubusercontent.com/a", "https://evil.example/a"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                check_download_url(url)


class ChecksumTest(unittest.TestCase):
    def test_reads_a_sha256sum_line(self) -> None:
        digest = "ab" * 32

        self.assertEqual(digest, parse_checksum(f"{digest.upper()}  minerva-v0.2.0.zip\n"))

    def test_refuses_a_file_without_a_digest(self) -> None:
        with self.assertRaises(ValueError):
            parse_checksum("not found")
