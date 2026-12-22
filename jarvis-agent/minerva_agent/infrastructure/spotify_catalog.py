"""Spotify's own catalog search (official Web API, free app keys from
developer.spotify.com): the exact song, without depending on a web search that may block.
Only the song's name goes to Spotify; the keys stay in the keys file on drive D."""

import base64
import json
import logging
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from minerva_agent.domain.redaction import redact
from minerva_agent.infrastructure.cloud_model import CloudKeys

logger = logging.getLogger(__name__)

TOKEN_URL = "https://accounts.spotify.com/api/token"  # noqa: S105 - an address, not a key
SEARCH_URL = "https://api.spotify.com/v1/search?"
CLIENT_ID = "SPOTIFY_CLIENT_ID"
CLIENT_SECRET = "SPOTIFY_CLIENT_SECRET"  # noqa: S105 - the key's name, not a key
TIMEOUT_S = 5.0

Request = Callable[[urllib.request.Request], Any]


def send(request: urllib.request.Request) -> Any:
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310 - fixed https URLs
        return json.loads(response.read())


class SpotifyCatalog:
    def __init__(self, keys: CloudKeys, request: Request = send, clock: Callable[[], float] = time.monotonic) -> None:
        self._keys = keys
        self._request = request
        self._clock = clock
        self._token: tuple[str, float] | None = None

    def links(self, query: str, limit: int = 10) -> list[tuple[str, str]]:
        """Songs as (track page, "Song - song by Artist, Artist"), like a web result;
        [] without keys or when Spotify does not answer."""
        token = self._access_token()
        if token is None:
            return []
        address = SEARCH_URL + urllib.parse.urlencode(
            {"q": redact(query), "type": "track", "limit": limit}
        )
        try:
            found = self._request(urllib.request.Request(address, headers={"Authorization": f"Bearer {token}"}))  # noqa: S310
        except (OSError, ValueError):
            logger.warning("spotify search failed", exc_info=True)
            return []
        tracks = found.get("tracks", {}).get("items", []) if isinstance(found, dict) else []
        return [
            (
                f"https://open.spotify.com/track/{track['id']}",
                f"{track['name']} - song by {', '.join(artist['name'] for artist in track['artists'])}",
            )
            for track in tracks
            if track and track.get("id")
        ]

    def _access_token(self) -> str | None:
        if self._token and self._clock() < self._token[1]:
            return self._token[0]
        client_id, secret = self._keys.get(CLIENT_ID), self._keys.get(CLIENT_SECRET)
        if not (client_id and secret):
            return None
        basic = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
        request = urllib.request.Request(
            TOKEN_URL,
            data=b"grant_type=client_credentials",
            headers={"Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            answer = self._request(request)
            token, expires_s = str(answer["access_token"]), float(answer.get("expires_in", 3600))
        except (OSError, ValueError, KeyError, TypeError):
            logger.warning("spotify keys refused or Spotify unreachable")
            return None
        self._token = (token, self._clock() + expires_s - 60)
        return token
