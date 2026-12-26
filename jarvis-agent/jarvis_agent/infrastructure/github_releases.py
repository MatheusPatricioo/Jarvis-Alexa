"""The latest release of MatheusPatricioo/minerva and its files, through urllib over https.

The repository is public: no token. Only this repository's release assets are fetched,
and every redirect must stay on a GitHub download host.
"""

import json
import urllib.request
from collections.abc import Callable
from http.client import HTTPMessage
from typing import IO, Any

from jarvis_agent.domain.errors import UpdateError
from jarvis_agent.domain.update import (
    LATEST_RELEASE_URL,
    Release,
    check_asset_url,
    check_download_url,
    package_name,
    parse_version,
)

# Short: no internet must never hold Minerva up (this runs in the background anyway).
API_TIMEOUT_S = 5.0
DOWNLOAD_TIMEOUT_S = 30.0
# The package is under 1 MB; anything this big is not ours.
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "minerva-updater"}


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        try:
            check_download_url(newurl)
        except ValueError as error:
            raise UpdateError(str(error)) from error
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_CheckedRedirects())


def _get(url: str, timeout_s: float) -> bytes:
    """Only called with the pinned API URL or a checked download URL (both https)."""
    try:
        request = urllib.request.Request(url, headers=HEADERS)  # noqa: S310 - https checked
        with _OPENER.open(request, timeout=timeout_s) as response:
            body: bytes = response.read(MAX_DOWNLOAD_BYTES + 1)
    except (OSError, ValueError) as error:
        raise UpdateError(f"could not fetch {url}: {error}") from error
    if len(body) > MAX_DOWNLOAD_BYTES:
        raise UpdateError(f"{url} is bigger than {MAX_DOWNLOAD_BYTES} bytes")
    return body


def fetch_latest_release() -> bytes:
    return _get(LATEST_RELEASE_URL, API_TIMEOUT_S)


def fetch_download(url: str) -> bytes:
    """Raises UpdateError for a URL off the GitHub download hosts, a network failure or a
    file that is too big."""
    try:
        check_download_url(url)
    except ValueError as error:
        raise UpdateError(str(error)) from error
    return _get(url, DOWNLOAD_TIMEOUT_S)


def _asset_url(assets: list[dict[str, Any]], name: str) -> str:
    for asset in assets:
        if asset.get("name") == name:
            return str(asset["browser_download_url"])
    raise UpdateError(f"the release has no {name}")


class GitHubReleases:
    """ReleaseSource and Downloader for this repository's GitHub releases."""

    def __init__(
        self,
        fetch_latest: Callable[[], bytes] = fetch_latest_release,
        fetch: Callable[[str], bytes] = fetch_download,
    ) -> None:
        self._fetch_latest = fetch_latest
        self._fetch = fetch

    def latest(self) -> Release:
        try:
            data = json.loads(self._fetch_latest())
            version = parse_version(str(data["tag_name"]))
            name = package_name(version)
            package_url = _asset_url(data["assets"], name)
            checksum_url = _asset_url(data["assets"], f"{name}.sha256")
            check_asset_url(package_url, version)
            check_asset_url(checksum_url, version)
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise UpdateError(f"unexpected release: {error}") from error
        return Release(version, package_url, checksum_url)

    def fetch(self, url: str) -> bytes:
        return self._fetch(url)
