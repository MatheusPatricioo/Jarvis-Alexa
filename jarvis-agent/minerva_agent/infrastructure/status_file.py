"""The per-project status file: local only, short, rewritten by the agent after each task."""

from pathlib import Path

from minerva_agent.domain.phrase import normalize_phrase

STATUS_FILE = ".minerva-status.md"
FINISHED_MARK = "status concluido"


class StatusFile:
    def keep_out_of_git(self, project_directory: Path) -> None:
        """Adds the file to the project's .gitignore (git projects only, once)."""
        if not (project_directory / ".git").exists():
            return
        gitignore = project_directory / ".gitignore"
        text = gitignore.read_text(encoding="utf-8") if gitignore.is_file() else ""
        if STATUS_FILE in (line.strip().lstrip("/") for line in text.splitlines()):
            return
        separator = "" if not text or text.endswith("\n") else "\n"
        gitignore.write_text(
            f"{text}{separator}# Minerva: local notes, never pushed\n{STATUS_FILE}\n",
            encoding="utf-8",
        )

    def read(self, project_directory: Path) -> str:
        path = project_directory / STATUS_FILE
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""

    def is_finished(self, project_directory: Path) -> bool:
        lines = self.read(project_directory).strip().splitlines()
        return bool(lines) and normalize_phrase(lines[0]) == FINISHED_MARK

    def delete(self, project_directory: Path) -> None:
        (project_directory / STATUS_FILE).unlink(missing_ok=True)
