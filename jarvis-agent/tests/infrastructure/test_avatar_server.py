import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from jarvis_agent.domain.avatar_state import AvatarState
from jarvis_agent.infrastructure.avatar_server import AvatarServer


class AvatarServerTest(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.assets = Path(temporary.name)
        (self.assets / "idle.png").write_bytes(b"png-bytes")
        (self.assets / "speaking.webm").write_bytes(b"webm-bytes")
        (self.assets / "notes.txt").write_text("not a drawing")
        self.state = AvatarState.THINKING
        server = AvatarServer(lambda: self.state, self.assets, port=0)
        server.start()
        self.addCleanup(server.close)
        self.url = server.url

    def get(self, path: str) -> tuple[bytes, str]:
        with urllib.request.urlopen(self.url + path, timeout=5) as response:  # noqa: S310
            return response.read(), response.headers["Content-Type"]

    def status_of(self, path: str) -> int:
        with self.assertRaises(urllib.error.HTTPError) as raised:
            self.get(path)
        return raised.exception.code

    def test_serves_the_page_and_the_current_state(self) -> None:
        page, content_type = self.get("")
        self.assertIn(b"/avatar.json", page)
        self.assertTrue(content_type.startswith("text/html"))
        self.assertEqual({"state": "thinking"}, json.loads(self.get("state")[0]))

    def test_lists_each_state_drawing_from_the_folder(self) -> None:
        manifest = json.loads(self.get("avatar.json")[0])

        self.assertEqual("image", manifest["idle"]["kind"])
        self.assertEqual("video", manifest["speaking"]["kind"])
        self.assertIsNone(manifest["listening"])
        self.assertEqual((b"png-bytes", "image/png"), self.get("assets/idle"))

    def test_refuses_anything_outside_the_known_states(self) -> None:
        self.assertEqual(404, self.status_of("assets/listening"))
        self.assertEqual(404, self.status_of("assets/notes"))
        self.assertEqual(404, self.status_of("assets/..%2F..%2Fsecret"))
        self.assertEqual(404, self.status_of("admin"))
