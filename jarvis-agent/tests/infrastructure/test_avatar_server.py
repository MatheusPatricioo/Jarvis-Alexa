import base64
import json
import os
import socket
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from minerva_agent.application.avatar_hub import AvatarHub
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.infrastructure.avatar_server import AvatarServer
from minerva_agent.infrastructure.json_preset_store import JsonPresetStore
from minerva_agent.infrastructure.websocket import read_frame


class RecordingWindow:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.screens: list[Mapping[str, object]] = []

    def show(self) -> None:
        self.calls.append("show")

    def hide(self) -> None:
        self.calls.append("hide")

    def open_studio(self) -> None:
        self.calls.append("studio")

    def apply(self, screen: Mapping[str, object]) -> None:
        self.screens.append(screen)


class AvatarServerTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        assets = self.folder / "art"
        assets.mkdir()
        (assets / "idle.png").write_bytes(b"png-bytes")
        (assets / "speaking.webm").write_bytes(b"webm-bytes")
        self.hub = AvatarHub(clock=lambda: 0.0)
        self.window = RecordingWindow()
        self.server = AvatarServer(
            self.hub,
            JsonPresetStore(self.folder / "presets.json"),
            assets,
            self.folder / "exports",
            window=self.window,
            monitors=lambda: [{"number": 2, "width": 1920, "height": 1080, "primary": False}],
            port=0,
        )
        self.server.start()
        self.addCleanup(self.server.close)
        self.origin = self.server.url.rstrip("/")

    def request(
        self, path: str, method: str = "GET", body: object = None, headers: dict[str, str] | None = None
    ) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode()
        all_headers = {"Content-Type": "application/json", **(headers or {})}
        request = urllib.request.Request(self.origin + path, data, all_headers, method=method)  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
                raw = response.read()
                is_json = response.headers["Content-Type"] == "application/json"
                return response.status, json.loads(raw) if is_json else raw
        except urllib.error.HTTPError as error:
            return error.code, {}

    def change(self, path: str, method: str = "POST", body: object = None) -> tuple[int, Any]:
        return self.request(path, method, body, {"X-Minerva-Avatar": "1", "Origin": self.origin})

    def test_serves_the_display_the_studio_and_their_scripts(self) -> None:
        for path, text in (("/", b"Minerva Avatar"), ("/studio", b"Avatar Studio"), ("/static/renderer.js", b"OrbRenderer")):
            with self.subTest(path):
                status, body = self.request(path)
                self.assertEqual(200, status)
                self.assertIn(text, body)

    def test_refuses_paths_outside_the_web_folder(self) -> None:
        for path in ("/static/../avatar_server.py", "/static/%2e%2e%2fx.js", "/static/x.py", "/assets/notes", "/admin"):
            with self.subTest(path):
                self.assertEqual(404, self.request(path)[0])

    def test_owner_drawings_are_listed_for_the_custom_family(self) -> None:
        _status, manifest = self.request("/avatar.json")
        assert isinstance(manifest, dict)
        self.assertEqual("video", manifest["speaking"]["kind"])
        self.assertIsNone(manifest["listening"])
        self.assertEqual(b"png-bytes", self.request("/assets/idle")[1])

    def test_changes_need_the_avatar_header_and_this_origin(self) -> None:
        body = {"preset": {"name": "x"}}
        self.assertEqual(403, self.request("/api/presets", "POST", body)[0])
        self.assertEqual(403, self.request("/api/presets", "POST", body, {"X-Minerva-Avatar": "1", "Origin": "http://evil.example"})[0])
        self.assertEqual(201, self.change("/api/presets", body=body)[0])

    def test_a_foreign_host_name_is_refused(self) -> None:
        connection = socket.create_connection(("127.0.0.1", self.server.port), timeout=5)
        with connection:
            connection.sendall(b"GET /api/presets HTTP/1.1\r\nHost: evil.example\r\n\r\n")
            self.assertIn(b" 403 ", connection.recv(200))

    def test_preset_round_trip_and_activation_moves_the_window(self) -> None:
        _, created = self.change("/api/presets", body={"preset": {"name": "Meu", "screen": {"mode": "focus"}}})
        preset_id = created["preset"]["id"]

        self.assertEqual(200, self.change("/api/active", body={"id": preset_id})[0])
        _, listing = self.request("/api/presets")

        self.assertEqual(preset_id, listing["active"])
        self.assertEqual("focus", self.window.screens[-1]["mode"])

    def test_choosing_a_preset_hands_the_form_back_to_it(self) -> None:
        self.hub.set_form(1)

        self.server.activate("builtin:jarvis-ascended")

        self.assertEqual(0, self.hub.current().form_level)

    def test_the_studio_saves_with_the_id_url_encoded(self) -> None:
        _, created = self.change("/api/presets", body={"preset": {"name": "Meu"}})
        preset = created["preset"]
        path = "/api/presets/" + urllib.parse.quote(preset["id"], safe="")

        status, saved = self.change(path, "PUT", {"preset": {**preset, "colors": {"primary": "#ff2040"}}})

        self.assertEqual(200, status)
        self.assertEqual("#ff2040", saved["preset"]["colors"]["primary"])
        self.assertEqual(200, self.change(path, "DELETE")[0])

    def test_invalid_presets_get_a_portuguese_reason(self) -> None:
        status, _ = self.change("/api/presets", body={"preset": {"name": "x", "family": "virus"}})
        self.assertEqual(400, status)
        self.assertEqual(400, self.change("/api/presets/builtin:ultron", "PUT", {"preset": {"name": "x"}})[0])

    def test_window_commands_and_export(self) -> None:
        self.change("/api/window", body={"command": "hide"})
        self.change("/api/window", body={"command": "studio"})
        self.assertEqual(400, self.change("/api/window", body={"command": "format c:"})[0])
        _, exported = self.change("/api/export", body={"id": "builtin:ultron"})

        self.assertEqual(["hide", "studio"], self.window.calls)
        path = Path(str(exported["path"]))
        self.assertEqual("Ultron", json.loads(path.read_text(encoding="utf-8"))["name"])
        self.assertNotIn("id", json.loads(path.read_text(encoding="utf-8")))

    def test_websocket_pushes_the_preset_then_every_frame(self) -> None:
        key = base64.b64encode(os.urandom(16)).decode()
        connection = socket.create_connection(("127.0.0.1", self.server.port), timeout=5)
        self.addCleanup(connection.close)
        host = self.origin.removeprefix("http://")
        connection.sendall(
            f"GET /ws HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: {self.origin}\r\n\r\n".encode()
        )
        stream = connection.makefile("rb")
        status = stream.readline()
        while stream.readline() not in (b"\r\n", b""):
            pass
        # Browsers refuse the upgrade unless it is answered as HTTP/1.1.
        self.assertTrue(status.startswith(b"HTTP/1.1 101"), status)

        messages = [json.loads(read_frame(stream)[1]) for _ in range(2)]
        self.assertEqual({"preset", "frame"}, {message["type"] for message in messages})

        self.hub.show(AvatarState.THINKING)
        frame = json.loads(read_frame(stream)[1])
        self.assertEqual("thinking", frame["state"])

    def test_websocket_from_another_origin_is_refused(self) -> None:
        connection = socket.create_connection(("127.0.0.1", self.server.port), timeout=5)
        with connection:
            host = self.origin.removeprefix("http://")
            connection.sendall(
                f"GET /ws HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: abc\r\nOrigin: http://evil.example\r\n\r\n".encode()
            )
            self.assertIn(b" 400 ", connection.recv(200))
