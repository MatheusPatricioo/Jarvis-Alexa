import tempfile
import unittest
from pathlib import Path
from typing import Any

from minerva_agent.infrastructure.ollama_server import OllamaServer


class OllamaServerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.folder))
        self.launched: list[tuple[list[str], dict[str, Any]]] = []

    def launch(self, command: list[str], **options: Any) -> None:
        self.launched.append((command, options))

    def test_does_nothing_when_already_running(self) -> None:
        server = OllamaServer(
            Path("ollama.exe"), self.folder, "http://h:1", lambda _: True, self.launch
        )

        server.ensure_running()

        self.assertEqual([], self.launched)

    def test_starts_serve_with_every_folder_under_the_data_directory(self) -> None:
        server = OllamaServer(
            Path("D:/ollama/bin/ollama.exe"),
            self.folder,
            "http://127.0.0.1:11434/",
            lambda _: False,
            self.launch,
        )

        server.ensure_running()

        command, options = self.launched[0]
        self.assertEqual([str(Path("D:/ollama/bin/ollama.exe")), "serve"], command)
        env = options["env"]
        self.assertEqual(str(self.folder / "models"), env["OLLAMA_MODELS"])
        self.assertEqual(str(self.folder / "home"), env["USERPROFILE"])
        self.assertEqual(str(self.folder / "tmp"), env["TEMP"])
        self.assertEqual("127.0.0.1:11434", env["OLLAMA_HOST"])
        self.assertTrue((self.folder / "models").is_dir())

    def test_a_failed_start_does_not_raise(self) -> None:
        def broken_launch(*_: object, **__: object) -> None:
            raise FileNotFoundError("ollama.exe")

        OllamaServer(
            Path("x"), self.folder, "http://h:1", lambda _: False, broken_launch
        ).ensure_running()
