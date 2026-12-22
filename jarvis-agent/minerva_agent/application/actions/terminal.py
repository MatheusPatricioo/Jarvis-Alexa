"""Open a visible terminal, or run a spoken command in one, through the confirmation gate."""

import re
from typing import Protocol

from minerva_agent.application.confirmation_gate import ConfirmationGate, Risk
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.phrase import normalize_phrase

# Matched on the normalized command, so "Remove-Item" is "remove item".
DESTRUCTIVE_WORDS = re.compile(
    r"\b(?:del|erase|rm|rmdir|rd|ri|remove|delete|clear (?:content|disk|recyclebin)|"
    r"format|shutdown|stop|restart|reg|diskpart|initialize disk|cipher|taskkill|kill|"
    r"uninstall|bcdedit|vssadmin|wmic|move|mv|ren|rename|set executionpolicy|"
    r"set content|out file|iex|invoke expression|"
    r"apaga|apagar|deleta|deletar|formata|formatar|desliga|desligar)\b"
)


def command_risks(command: str, elevated: bool) -> list[Risk]:
    """Every risk the command carries; it runs only if the gate allows all of them."""
    risks = [Risk.SENSITIVE]
    # ">" overwrites a file; the words list cannot see it after normalizing.
    if ">" in command or DESTRUCTIVE_WORDS.search(normalize_phrase(command.replace("-", " "))):
        risks.append(Risk.DESTRUCTIVE)
    if elevated:
        risks.append(Risk.ELEVATED)
    return risks


class Terminal(Protocol):
    """A terminal window the owner can see. Both raise OSError when it cannot start."""

    def open(self, elevated: bool) -> None:
        """Elevated starts the Windows UAC prompt; the owner answers it, never Minerva."""

    def run(self, command: str, elevated: bool) -> None:
        """Runs `command` and keeps the window open."""


QUESTIONS = {
    Risk.SENSITIVE: "Rodo '{command}' no terminal. Confirma?",
    Risk.DESTRUCTIVE: "O comando '{command}' pode apagar ou desligar algo. Confirma?",
    Risk.ELEVATED: "Vou pedir direitos de administrador para '{command}'. Confirma?",
}


class OpenTerminalAction:
    def __init__(self, terminal: Terminal, gate: ConfirmationGate, elevated: bool) -> None:
        self.name = "open_admin_terminal" if elevated else "open_terminal"
        self._terminal, self._gate, self._elevated = terminal, gate, elevated

    def execute(self, command: Command) -> ActionResult:
        if self._elevated and not self._gate.allows(
            Risk.ELEVATED, "Vou abrir um terminal como administrador. Confirma?"
        ):
            return ActionResult.failed("não abri o terminal de administrador: não foi confirmado")
        try:
            self._terminal.open(self._elevated)
        except OSError as error:
            return ActionResult.failed(f"não consegui abrir o terminal ({error})")
        return ActionResult.reply("Terminal aberto.")


class RunInTerminalAction:
    """target is the command as spoken."""

    def __init__(self, terminal: Terminal, gate: ConfirmationGate, elevated: bool) -> None:
        self.name = "run_in_admin_terminal" if elevated else "run_in_terminal"
        self._terminal, self._gate, self._elevated = terminal, gate, elevated

    def execute(self, command: Command) -> ActionResult:
        text = (command.target or "").strip()
        if not text:
            return ActionResult.failed("qual comando? Diga 'roda o comando ... no terminal'")
        for risk in command_risks(text, self._elevated):
            if not self._gate.allows(risk, QUESTIONS[risk].format(command=text)):
                return ActionResult.failed(f"não rodei '{text}': não foi confirmado")
        try:
            self._terminal.run(text, self._elevated)
        except OSError as error:
            return ActionResult.failed(f"não consegui abrir o terminal para '{text}' ({error})")
        return ActionResult.reply(f"Rodando '{text}' no terminal.")
