import subprocess
import unittest
from typing import Any

from minerva_agent.domain.errors import PlannerUnavailableError
from minerva_agent.infrastructure.claude_code_model import ClaudeCodeModel


class FakeRun:
    def __init__(self, returncode: int = 0, stdout: str = "", error: Exception | None = None):
        self.returncode = returncode
        self.stdout = stdout
        self.error = error
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(self, command: list[str], **options: Any) -> "subprocess.CompletedProcess[str]":
        self.calls.append((command, options))
        if self.error:
            raise self.error
        return subprocess.CompletedProcess(command, self.returncode, self.stdout, "boom")


class ClaudeCodeModelTest(unittest.TestCase):
    def test_runs_print_mode_without_tools_and_sends_the_prompt_on_stdin(self) -> None:
        run = FakeRun(stdout=' {"action": "none"} \n')
        model = ClaudeCodeModel("claude", model="sonnet", timeout_s=30, run=run)

        reply = model.complete("system text", 'abre o "Chrome"')

        self.assertEqual('{"action": "none"}', reply)
        command, options = run.calls[0]
        self.assertEqual(["claude", "-p"], command[:2])
        self.assertEqual("system text", command[command.index("--system-prompt") + 1])
        self.assertEqual("", command[command.index("--tools") + 1])
        self.assertEqual("sonnet", command[command.index("--model") + 1])
        self.assertIn("--strict-mcp-config", command)
        self.assertEqual('abre o "Chrome"', options["input"])
        self.assertEqual(30, options["timeout"])

    def test_with_web_it_may_only_search_and_read_pages(self) -> None:
        run = FakeRun(stdout="ok")
        ClaudeCodeModel("claude", run=run, web=True).complete("s", "previsão do tempo")

        command, _ = run.calls[0]
        self.assertEqual("WebSearch,WebFetch", command[command.index("--tools") + 1])
        self.assertEqual("WebSearch,WebFetch", command[command.index("--allowedTools") + 1])

    def test_leaves_the_model_to_the_cli_when_not_set(self) -> None:
        run = FakeRun(stdout="ok")

        ClaudeCodeModel("claude", run=run).complete("s", "p")

        self.assertNotIn("--model", run.calls[0][0])

    def test_error_exit_is_unavailable(self) -> None:
        model = ClaudeCodeModel("claude", run=FakeRun(returncode=1, stdout="not logged in"))

        with self.assertRaisesRegex(PlannerUnavailableError, "exit 1"):
            model.complete("s", "p")

    def test_missing_cli_or_timeout_is_unavailable(self) -> None:
        for error in (FileNotFoundError("claude"), subprocess.TimeoutExpired("claude", 1)):
            with self.subTest(error=error), self.assertRaises(PlannerUnavailableError):
                ClaudeCodeModel("claude", run=FakeRun(error=error)).complete("s", "p")
