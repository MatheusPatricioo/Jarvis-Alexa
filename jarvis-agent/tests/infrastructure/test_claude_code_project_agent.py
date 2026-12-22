import unittest
from pathlib import Path

from minerva_agent.infrastructure.claude_code_model import ClaudeCodeModel
from minerva_agent.infrastructure.claude_code_project_agent import ClaudeCodeProjectAgent
from minerva_agent.infrastructure.status_file import STATUS_FILE
from tests.infrastructure.test_claude_code_model import FakeRun


class ClaudeCodeProjectAgentTest(unittest.TestCase):
    def test_runs_in_the_project_folder_with_the_status_rules(self) -> None:
        run = FakeRun(stdout="Rodei os testes.")
        agent = ClaudeCodeProjectAgent(ClaudeCodeModel("claude", run=run), "claude", "acceptEdits")

        reply = agent.run(Path("D:/projetos/loja"), "roda os testes")

        self.assertEqual("Rodei os testes.", reply)
        command, options = run.calls[0]
        self.assertEqual(Path("D:/projetos/loja"), options["cwd"])
        self.assertEqual("roda os testes", options["input"])
        self.assertEqual("acceptEdits", command[command.index("--permission-mode") + 1])
        rules = command[command.index("--append-system-prompt") + 1]
        self.assertIn(f"OVERWRITE {STATUS_FILE}", rules)
        self.assertIn("never commit or push it", rules)
        self.assertNotIn("--tools", command)
