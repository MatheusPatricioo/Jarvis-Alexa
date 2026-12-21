import json
import logging
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

from jarvis_agent.domain.avatar_state import AvatarState

logger = logging.getLogger(__name__)

IMAGE_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".apng": "image/apng",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
VIDEO_TYPES = {".webm": "video/webm", ".mp4": "video/mp4"}
MEDIA_TYPES = IMAGE_TYPES | VIDEO_TYPES


def find_asset(directory: Path, state: AvatarState) -> Path | None:
    """The file drawn for a state: any supported image or video named after it (idle.png)."""
    matches = sorted(
        path
        for path in directory.glob(f"{state.value}.*")
        if path.is_file() and path.suffix.lower() in MEDIA_TYPES
    )
    return matches[0] if matches else None


def avatar_manifest(directory: Path) -> dict[str, dict[str, str] | None]:
    """For each state, where the page loads its file and whether it is an image or a video.

    The file's change time goes in the URL so a replaced drawing shows after a page reload.
    """
    manifest: dict[str, dict[str, str] | None] = {}
    for state in AvatarState:
        asset = find_asset(directory, state)
        manifest[state.value] = (
            {
                "url": f"/assets/{state.value}?v={asset.stat().st_mtime_ns}",
                "kind": "video" if asset.suffix.lower() in VIDEO_TYPES else "image",
            }
            if asset
            else None
        )
    return manifest


class AvatarServer:
    """Serves the avatar page and its state on this PC only (127.0.0.1).

    The page asks for the state a few times a second; the drawings come from
    `assets_directory`, one file per state, so the look changes without touching code.
    """

    def __init__(
        self,
        current_state: Callable[[], AvatarState],
        assets_directory: Path,
        host: str = "127.0.0.1",
        port: int = 8766,
    ) -> None:
        page = resources.files("jarvis_agent.infrastructure").joinpath("avatar_page.html")
        handler = _handler(current_state, assets_directory, page.read_bytes())
        self._server = ThreadingHTTPServer((host, port), handler)
        self._server.daemon_threads = True

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host!s}:{port}/"

    def start(self) -> None:
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        logger.info("avatar at %s", self.url)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def _handler(
    current_state: Callable[[], AvatarState], assets_directory: Path, page: bytes
) -> type[BaseHTTPRequestHandler]:
    class AvatarRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = self.path.split("?", 1)[0]
            if path == "/":
                self._send(page, "text/html; charset=utf-8")
            elif path == "/state":
                self._send_json({"state": current_state().value})
            elif path == "/avatar.json":
                self._send_json(avatar_manifest(assets_directory))
            elif path.startswith("/assets/") and path[8:] in AvatarState:
                self._send_asset(AvatarState(path[8:]))
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        def _send_asset(self, state: AvatarState) -> None:
            asset = find_asset(assets_directory, state)
            if asset is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._send(asset.read_bytes(), MEDIA_TYPES[asset.suffix.lower()])

        def _send_json(self, body: object) -> None:
            self._send(json.dumps(body).encode(), "application/json")

        def _send(self, body: bytes, content_type: str) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            """The page polls several times a second; keep that out of the log."""

    return AvatarRequestHandler
