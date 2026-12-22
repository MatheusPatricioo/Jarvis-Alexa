"""Claude through the Claude Code CLI already signed in on this PC (`claude -p`).

It uses the owner's subscription, so no API key. MCP servers and every tool are off, except,
with web, web search and page reading (read only: they change nothing on the PC), so a
question about the weather or the news gets a current answer. The model only answers with
text, and Minerva decides what runs.
"""

import subprocess
import sys
from collections.abc import Callable, Sequence
from typing import Any

from minerva_agent.domain.errors import PlannerUnavailableError
from minerva_agent.domain.redaction import redact

# No console window flashing up from the tray app.
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
MAX_ERROR_CHARS = 300
WEB_TOOLS = "WebSearch,WebFetch"

Run = Callable[..., "subprocess.CompletedProcess[str]"]


class ClaudeCodeModel:
    name = "claude_code"

    def __init__(
        self,
        executable: str,
        model: str | None = None,
        timeout_s: float = 180.0,
        run: Run = subprocess.run,
        web: bool = False,
    ) -> None:
        self._web = web
        self._executable = executable
        self._model = model
        self._timeout_s = timeout_s
        self._run = run

    def command(self, system: str) -> list[str]:
        command = [
            self._executable,
            "-p",
            "--output-format",
            "text",
            "--system-prompt",
            system,
            "--tools",
            WEB_TOOLS if self._web else "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
        ]
        if self._web:
            command += ["--allowedTools", WEB_TOOLS]
        if self._model:
            command += ["--model", self._model]
        return command

    def complete(self, system: str, prompt: str) -> str:
        # The prompt leaves the PC: secrets said out loud or read from a screen stay here.
        return self.run_command(self.command(redact(system)), redact(prompt))

    def run_command(self, command: Sequence[str], prompt: str, **options: Any) -> str:
        """The prompt goes on stdin, so its length and quotes never touch the command line."""
        try:
            result = self._run(
                list(command),
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self._timeout_s,
                check=False,
                creationflags=NO_WINDOW,
                **options,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise PlannerUnavailableError(f"claude code: {error}") from error
        reply = (result.stdout or "").strip()
        if result.returncode != 0 or not reply:
            detail = (result.stderr or result.stdout or "").strip()[-MAX_ERROR_CHARS:]
            raise PlannerUnavailableError(f"claude code exit {result.returncode}: {detail}")
        return reply
