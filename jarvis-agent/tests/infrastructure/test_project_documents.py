import shutil
import tempfile
import unittest
from pathlib import Path

from minerva_agent.infrastructure.project_documents import ProjectDocuments, list_projects
from minerva_agent.infrastructure.status_file import STATUS_FILE, StatusFile


class StatusFileTest(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
        self.addCleanup(shutil.rmtree, self.project)
        self.status = StatusFile()

    def test_adds_itself_to_gitignore_once_in_git_projects(self) -> None:
        (self.project / ".git").mkdir()
        (self.project / ".gitignore").write_text(".venv/", encoding="utf-8")

        self.status.keep_out_of_git(self.project)
        self.status.keep_out_of_git(self.project)

        lines = (self.project / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertEqual(".venv/", lines[0])
        self.assertEqual(1, lines.count(STATUS_FILE))

    def test_leaves_folders_without_git_alone(self) -> None:
        self.status.keep_out_of_git(self.project)

        self.assertFalse((self.project / ".gitignore").exists())

    def test_finished_only_with_the_mark_on_the_first_line(self) -> None:
        path = self.project / STATUS_FILE
        self.assertFalse(self.status.is_finished(self.project))
        path.write_text("Parei no login.\nSTATUS: CONCLUÍDO", encoding="utf-8")
        self.assertFalse(self.status.is_finished(self.project))
        path.write_text("Status: concluido\nTudo entregue.", encoding="utf-8")
        self.assertTrue(self.status.is_finished(self.project))

        self.status.delete(self.project)

        self.assertFalse(path.exists())
        self.assertEqual("", self.status.read(self.project))


class ProjectDocumentsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(dir=Path(__file__).parent))
        self.addCleanup(shutil.rmtree, self.root)
        for name, readme, status in (
            (
                "jarvis",
                "# Jarvis\n\nAvatar na tela.\n\nModo piloto mexe no mouse.",
                "Parei no piloto.",
            ),
            ("loja", "# Loja\n\nCarrinho de compras.", ""),
        ):
            (self.root / name).mkdir()
            (self.root / name / "README.md").write_text(readme, encoding="utf-8")
            if status:
                (self.root / name / STATUS_FILE).write_text(status, encoding="utf-8")
        (self.root / "_uv").mkdir()
        self.documents = ProjectDocuments(self.root, list_projects(self.root, []), StatusFile())

    def test_lists_projects_without_helper_folders(self) -> None:
        self.assertEqual(["jarvis", "loja"], list_projects(self.root, []))
        self.assertEqual(["jarvis"], list_projects(self.root, ["loja"]))

    def test_named_project_brings_its_status_first(self) -> None:
        passages = self.documents.search("como esta o modo piloto", "jarvis")

        self.assertEqual("[jarvis status]\nParei no piloto.", passages[0])
        self.assertIn("Modo piloto mexe no mouse.", passages[1])

    def test_without_a_project_searches_every_one(self) -> None:
        passages = self.documents.search("qual projeto tem carrinho de compras", None)

        self.assertEqual(["[loja README]\nCarrinho de compras."], passages)
