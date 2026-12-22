"""The avatar's local web server (127.0.0.1 only): the display page, the Avatar Studio,
the presets API and a WebSocket that pushes every change of the live picture.

Only this PC can reach it, and only pages served by it may change anything: requests that
change state need the X-Minerva-Avatar header (a site in the browser cannot send it without
a preflight this server never answers), the Host header must be this server (no DNS
rebinding) and a WebSocket's Origin must be this server too.
"""

import json
import logging
import re
import threading
import urllib.parse
from collections.abc import Callable, Mapping
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Protocol

from minerva_agent.application.avatar_hub import AvatarHub
from minerva_agent.domain.avatar_preset import PresetError
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.infrastructure.json_preset_store import JsonPresetStore
from minerva_agent.infrastructure.websocket import (
    OP_CLOSE,
    WebSocketClosed,
    accept_key,
    encode_frame,
    read_frame,
)

logger = logging.getLogger(__name__)

WEB_DIRECTORY = Path(__file__).with_name("avatar_web")
STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
}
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
MAX_BODY = 256 * 1024
MAX_SOCKETS = 8
KEEPALIVE_S = 15.0
WAIT_S = 0.2
CHANGE_HEADER = "X-Minerva-Avatar"
_STATIC_NAME = re.compile(r"^[a-z0-9_-]+\.(?:js|css|svg)$")


class AvatarWindowControl(Protocol):
    def show(self) -> None: ...

    def hide(self) -> None: ...

    def open_studio(self) -> None: ...

    def apply(self, screen: Mapping[str, object]) -> None:
        """Mode (cinema or focus), monitor and always-on-top from the active preset."""
        ...


class NoWindow:
    """Without a desktop (the console channel, tests): window commands do nothing."""

    def show(self) -> None:
        pass

    def hide(self) -> None:
        pass

    def open_studio(self) -> None:
        pass

    def apply(self, screen: Mapping[str, object]) -> None:
        pass


def find_asset(directory: Path, state: AvatarState) -> Path | None:
    """The owner's drawing for a state: any supported image or video named after it."""
    matches = sorted(
        path
        for path in directory.glob(f"{state.value}.*")
        if path.is_file() and path.suffix.lower() in MEDIA_TYPES
    )
    return matches[0] if matches else None


def avatar_manifest(directory: Path) -> dict[str, dict[str, str] | None]:
    """For each state, where the page loads the owner's drawing and whether it is a video.

    The file's change time goes in the URL so a replaced drawing shows after a reload.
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
    def __init__(
        self,
        hub: AvatarHub,
        store: JsonPresetStore,
        assets_directory: Path,
        exports_directory: Path,
        window: AvatarWindowControl | None = None,
        monitors: Callable[[], list[dict[str, object]]] = list,
        host: str = "127.0.0.1",
        port: int = 8776,
    ) -> None:
        self.hub = hub
        self.store = store
        self.window: AvatarWindowControl = window or NoWindow()
        self._assets_directory = assets_directory
        self._exports_directory = exports_directory
        self._monitors = monitors
        self._preset_version = 0
        self._sockets = threading.BoundedSemaphore(MAX_SOCKETS)
        self._server = ThreadingHTTPServer((host, port), _handler(self))
        self._server.daemon_threads = True

    @property
    def url(self) -> str:
        host, port = self._server.server_address[:2]
        return f"http://{host!s}:{port}/"

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    @property
    def studio_url(self) -> str:
        return self.url + "studio"

    def start(self) -> None:
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        logger.info("avatar at %s", self.url)

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def activate(self, preset_id: str) -> dict[str, object]:
        """Puts a preset on screen: every page redraws, the window takes its layout, and a
        form asked for by voice gives way to the new preset's own."""
        preset = self.store.set_active(preset_id)
        self.hub.set_form(0)
        self.preset_changed()
        self.window.apply(_screen(preset))
        return preset

    def active_screen(self) -> Mapping[str, object]:
        return _screen(self.store.active())

    def preset_changed(self) -> None:
        self._preset_version += 1

    def preset_version(self) -> int:
        return self._preset_version

    def export(self, preset_id: str) -> Path:
        preset = self.store.get(preset_id)
        if preset is None:
            raise PresetError("esse preset não existe mais")
        name = re.sub(r"[^\w-]+", "-", str(preset["name"])).strip("-") or "preset"
        self._exports_directory.mkdir(parents=True, exist_ok=True)
        path = self._exports_directory / f"{name}.minerva-avatar.json"
        body = {key: value for key, value in preset.items() if key not in ("id", "builtin")}
        path.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def monitors(self) -> list[dict[str, object]]:
        try:
            return self._monitors()
        except OSError:
            logger.warning("could not list the monitors", exc_info=True)
            return []

    def asset(self, state: AvatarState) -> Path | None:
        return find_asset(self._assets_directory, state)

    def manifest(self) -> dict[str, dict[str, str] | None]:
        return avatar_manifest(self._assets_directory)

    def try_socket(self) -> bool:
        return self._sockets.acquire(blocking=False)

    def release_socket(self) -> None:
        self._sockets.release()


def _screen(preset: Mapping[str, object]) -> Mapping[str, object]:
    screen = preset.get("screen")
    return screen if isinstance(screen, Mapping) else {}


def _handler(app: AvatarServer) -> type[BaseHTTPRequestHandler]:
    class AvatarRequestHandler(BaseHTTPRequestHandler):
        server_version = "MinervaAvatar"
        # Browsers refuse a WebSocket upgrade answered as HTTP/1.0.
        protocol_version = "HTTP/1.1"

        # --- reading -------------------------------------------------------------
        def do_GET(self) -> None:
            if not self._trusted_host():
                return
            path = self.path.split("?", 1)[0]
            if path == "/":
                self._send_static("index.html")
            elif path == "/studio":
                self._send_static("studio.html")
            elif path.startswith("/static/") and _STATIC_NAME.match(path[8:]):
                self._send_static(path[8:])
            elif path == "/ws":
                self._websocket()
            elif path == "/api/presets":
                self._send_json({"presets": app.store.all(), "active": app.store.active_id()})
            elif path == "/api/monitors":
                self._send_json({"monitors": app.monitors()})
            elif path == "/avatar.json":
                self._send_json(app.manifest())
            elif path.startswith("/assets/") and path[8:] in AvatarState:
                self._send_asset(AvatarState(path[8:]))
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        # --- changing ------------------------------------------------------------
        def do_POST(self) -> None:
            self._change("POST")

        def do_PUT(self) -> None:
            self._change("PUT")

        def do_DELETE(self) -> None:
            self._change("DELETE")

        def _change(self, method: str) -> None:
            if not self._trusted_host():
                return
            if self.headers.get(CHANGE_HEADER) != "1" or not self._trusted_origin():
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            try:
                body = self._read_json()
                # The Studio sends ids URL-encoded ("user:x" arrives as "user%3Ax").
                path = urllib.parse.unquote(self.path.split("?", 1)[0])
                self._route_change(method, path, body)
            except PresetError as error:
                self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except (ValueError, TypeError, OSError) as error:
                logger.warning("avatar request failed: %s", error)
                self._send_json({"error": "pedido inválido"}, HTTPStatus.BAD_REQUEST)

        def _route_change(self, method: str, path: str, body: Mapping[str, object]) -> None:
            preset_path = re.fullmatch(r"/api/presets/([\w:.-]+)", path)
            if method == "POST" and path == "/api/presets":
                created = app.store.create(body.get("preset"))
                self._send_json({"preset": created}, HTTPStatus.CREATED)
            elif method == "PUT" and preset_path:
                updated = app.store.update(preset_path[1], body.get("preset"))
                if updated["id"] == app.store.active_id():
                    app.preset_changed()
                    app.window.apply(_screen(updated))
                self._send_json({"preset": updated})
            elif method == "DELETE" and preset_path:
                was_active = preset_path[1] == app.store.active_id()
                app.store.delete(preset_path[1])
                if was_active:
                    app.activate(app.store.active_id())
                self._send_json({"active": app.store.active_id()})
            elif method == "POST" and path == "/api/active":
                preset = app.activate(str(body.get("id", "")))
                self._send_json({"active": preset["id"]})
            elif method == "POST" and path == "/api/export":
                exported = app.export(str(body.get("id", "")))
                self._send_json({"path": str(exported)})
            elif method == "POST" and path == "/api/window":
                command = body.get("command")
                actions = {
                    "show": app.window.show,
                    "hide": app.window.hide,
                    "studio": app.window.open_studio,
                }
                if command not in actions:
                    raise ValueError(f"unknown window command {command!r}")
                actions[str(command)]()
                self._send_json({"ok": True})
            else:
                self.send_error(HTTPStatus.NOT_FOUND)

        # --- live picture --------------------------------------------------------
        def _websocket(self) -> None:
            key = self.headers.get("Sec-WebSocket-Key")
            upgrade = (self.headers.get("Upgrade") or "").lower()
            if upgrade != "websocket" or not key or not self._trusted_origin(required=True):
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            if not app.try_socket():
                self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
                return
            try:
                self.send_response(HTTPStatus.SWITCHING_PROTOCOLS)
                self.send_header("Upgrade", "websocket")
                self.send_header("Connection", "Upgrade")
                self.send_header("Sec-WebSocket-Accept", accept_key(key))
                self.end_headers()
                self.wfile.flush()
                self._push_until_closed()
            except (WebSocketClosed, OSError):
                pass
            finally:
                app.release_socket()
                self.close_connection = True

        def _push_until_closed(self) -> None:
            closed = threading.Event()
            threading.Thread(target=self._watch_close, args=(closed,), daemon=True).start()
            seen_frame, seen_preset, quiet = -1, -1, 0.0
            while not closed.is_set():
                if app.preset_version() != seen_preset:
                    seen_preset = app.preset_version()
                    self._push({"type": "preset", "preset": app.store.active()})
                version, frame = app.hub.wait_change(seen_frame, WAIT_S)
                if version != seen_frame or quiet >= KEEPALIVE_S:
                    seen_frame, quiet = version, 0.0
                    self._push(frame.to_json())
                else:
                    quiet += WAIT_S

        def _watch_close(self, closed: threading.Event) -> None:
            try:
                while read_frame(self.rfile)[0] != OP_CLOSE:
                    pass
            except (WebSocketClosed, OSError, ValueError):
                pass
            closed.set()

        def _push(self, message: object) -> None:
            self.wfile.write(encode_frame(json.dumps(message, ensure_ascii=False).encode()))
            self.wfile.flush()

        # --- helpers -------------------------------------------------------------
        def _own_hosts(self) -> set[str]:
            port = app.port
            return {f"127.0.0.1:{port}", f"localhost:{port}"}

        def _trusted_host(self) -> bool:
            if self.headers.get("Host") not in self._own_hosts():
                self.send_error(HTTPStatus.FORBIDDEN)
                return False
            return True

        def _trusted_origin(self, required: bool = False) -> bool:
            origin = self.headers.get("Origin")
            if origin is None:
                return not required
            return origin in {f"http://{host}" for host in self._own_hosts()}

        def _read_json(self) -> Mapping[str, object]:
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_BODY:
                raise ValueError("body too large")
            if not size:
                return {}
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise TypeError("body must be a JSON object")
            return data

        def _send_static(self, name: str) -> None:
            path = WEB_DIRECTORY / name
            if not path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._send(path.read_bytes(), STATIC_TYPES[path.suffix])

        def _send_asset(self, state: AvatarState) -> None:
            asset = app.asset(state)
            if asset is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._send(asset.read_bytes(), MEDIA_TYPES[asset.suffix.lower()])

        def _send_json(self, body: object, status: HTTPStatus = HTTPStatus.OK) -> None:
            self._send(json.dumps(body, ensure_ascii=False).encode(), "application/json", status)

        def _send(self, body: bytes, content_type: str, status: HTTPStatus = HTTPStatus.OK) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            """Every page load and request would flood the log; failures are logged above."""

    return AvatarRequestHandler
