"""Auto-update rules: release versions, when to check, what to install and what to trust."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

# Hard-pinned: Minerva only ever updates from this repository's releases.
OWNER = "MatheusPatricioo"
REPOSITORY = "minerva"
LATEST_RELEASE_URL = f"https://api.github.com/repos/{OWNER}/{REPOSITORY}/releases/latest"
# GitHub answers an asset link from github.com with a redirect to its file storage.
DOWNLOAD_HOSTS = frozenset(
    {"github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
)
CHECK_INTERVAL = timedelta(hours=24)

_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, order=True)
class Version:
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"v{self.major}.{self.minor}.{self.patch}"


def parse_version(text: str) -> Version:
    """vX.Y.Z or X.Y.Z; raises ValueError for anything else."""
    match = _VERSION.fullmatch(text.strip())
    if match is None:
        raise ValueError(f"not a vX.Y.Z version: {text!r}")
    major, minor, patch = (int(part) for part in match.groups())
    return Version(major, minor, patch)


@dataclass(frozen=True)
class Release:
    version: Version
    package_url: str
    checksum_url: str


def package_name(version: Version) -> str:
    return f"minerva-{version}.zip"


def check_due(last_check: datetime | None, now: datetime) -> bool:
    """At most one look at GitHub a day."""
    return last_check is None or now - last_check >= CHECK_INTERVAL


def should_install(installed: Version, latest: Version, rejected: frozenset[Version]) -> bool:
    """Only newer versions, and never one that already failed to start here."""
    return latest > installed and latest not in rejected


def update_notice(version: Version) -> str:
    return f"Minerva atualizada para {version}"


def check_download_url(url: str) -> None:
    """Raises ValueError unless the URL is https on a GitHub download host."""
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in DOWNLOAD_HOSTS or parts.port is not None:
        raise ValueError(f"refused download URL: {url!r}")


def check_asset_url(url: str, version: Version) -> None:
    """Raises ValueError unless the URL is an asset of this repository's release `version`."""
    check_download_url(url)
    parts = urlsplit(url)
    prefix = f"/{OWNER}/{REPOSITORY}/releases/download/{version}/"
    if parts.hostname != "github.com" or not parts.path.startswith(prefix) or parts.query:
        raise ValueError(f"not an asset of {OWNER}/{REPOSITORY} {version}: {url!r}")


def parse_checksum(text: str) -> str:
    """The hex digest from a `sha256sum` line ("<64 hex>  <file name>")."""
    digest = text.strip().split(" ", 1)[0].lower()
    if _SHA256.fullmatch(digest) is None:
        raise ValueError("the .sha256 file has no SHA-256 digest")
    return digest
