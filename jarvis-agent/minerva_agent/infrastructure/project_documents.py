"""What the project questions are answered from: each project's status file and README."""

from collections.abc import Sequence
from pathlib import Path

from minerva_agent.domain.text_search import rank_chunks
from minerva_agent.infrastructure.status_file import StatusFile

MAX_CHUNK_CHARS = 1200
MAX_PASSAGES = 4


def split_chunks(text: str) -> list[str]:
    """Paragraphs, cut to a size the local model's context takes several of."""
    paragraphs = [part.strip() for part in text.split("\n\n") if part.strip()]
    return [
        part[i : i + MAX_CHUNK_CHARS]
        for part in paragraphs
        for i in range(0, len(part), MAX_CHUNK_CHARS)
    ]


def list_projects(root: Path, excluded: Sequence[str]) -> list[str]:
    """Folder names under root, without hidden, "_" and excluded ones."""
    if not root.is_dir():
        return []
    return sorted(
        entry.name
        for entry in root.iterdir()
        if entry.is_dir() and not entry.name.startswith((".", "_")) and entry.name not in excluded
    )


class ProjectDocuments:
    """Files are read on every question: they are small and change after each task."""

    def __init__(self, root: Path, projects: Sequence[str], status: StatusFile) -> None:
        self._root = root
        self._projects = list(projects)
        self._status = status

    def search(self, question: str, project: str | None) -> list[str]:
        if project is not None:
            directory = self._root / project
            status = self._status.read(directory).strip()
            readme = rank_chunks(question, self._chunks(project, directory / "README.md"), 2)
            notes = [f"[{project} status]\n{status}"] if status else []
            return [*notes, *readme] or self._chunks(project, directory / "README.md")[:1]
        chunks: list[str] = []
        for name in self._projects:
            status = self._status.read(self._root / name).strip()
            if status:
                chunks.append(f"[{name} status]\n{status}")
            chunks.extend(self._chunks(name, self._root / name / "README.md"))
        return rank_chunks(question, chunks, MAX_PASSAGES)

    @staticmethod
    def _chunks(project: str, path: Path) -> list[str]:
        if not path.is_file():
            return []
        text = path.read_text(encoding="utf-8", errors="replace")
        return [f"[{project} README]\n{chunk}" for chunk in split_chunks(text)]
