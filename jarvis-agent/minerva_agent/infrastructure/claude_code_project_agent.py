"""Claude Code (`claude -p`) working inside one project folder, with its tools."""

from pathlib import Path

from minerva_agent.infrastructure.claude_code_model import ClaudeCodeModel
from minerva_agent.infrastructure.status_file import STATUS_FILE

STATUS_RULES = f"""This task was sent by voice through Minerva, the owner's assistant.
- Before you start, read {STATUS_FILE} in the project root if it exists: it says where the
  work stopped and the next step.
- When you finish, OVERWRITE {STATUS_FILE} (never append): at most 20 lines, in Brazilian
  Portuguese, only where the work stopped and the next step. If the project is finished
  and nothing is left, make the first line exactly: STATUS: CONCLUÍDO
- {STATUS_FILE} is local only: never commit or push it.
- README.md keeps only a short summary of the main topics being implemented; details go
  in {STATUS_FILE}.
- End your reply with one or two sentences in Brazilian Portuguese saying what you did,
  addressing the owner as "senhor"."""


class ClaudeCodeProjectAgent:
    def __init__(self, claude_code: ClaudeCodeModel, executable: str, permission_mode: str) -> None:
        self._claude_code = claude_code
        self._executable = executable
        self._permission_mode = permission_mode

    def run(self, project_directory: Path, task: str) -> str:
        command = [
            self._executable,
            "-p",
            "--output-format",
            "text",
            "--append-system-prompt",
            STATUS_RULES,
            "--permission-mode",
            self._permission_mode,
        ]
        return self._claude_code.run_command(command, task, cwd=project_directory)
