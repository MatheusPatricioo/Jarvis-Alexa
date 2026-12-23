"""'Faz uma varredura no PC': looks for what starts on its own and what runs, the way an
antivirus or anti-cheat would (scheduled tasks, Run keys, the Startup folder, services,
running programs, console windows that flash open and shut), and points out each finding.

Nothing is changed on its own: each suspicious finding is shown with its options, and an
option only runs after the owner's spoken yes (DESTRUCTIVE, always asked). Every option is
reversible: a task is disabled (not deleted), a Run entry is moved to Minerva's own key, a
file goes to quarantine on drive D with a note of where it came from.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from minerva_agent.application.confirmation_gate import ConfirmationGate, Risk
from minerva_agent.domain.action import Action
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command


class Kind(StrEnum):
    TASK = "tarefa agendada"
    RUN = "chave Run (inicia com o Windows)"
    STARTUP = "pasta Inicializar"
    SERVICE = "serviço"
    PROCESS = "programa rodando"
    CONSOLE = "janela de console rápida"


class Verdict(StrEnum):
    LEGIT = "parece legítimo"
    UNKNOWN = "desconhecido"
    SUSPICIOUS = "suspeito"


class Option(StrEnum):
    DISABLE_TASK = "desativar a tarefa"
    DISABLE_RUN = "tirar da inicialização"
    QUARANTINE = "pôr o arquivo em quarentena"
    END_PROCESS = "encerrar o programa e pôr o arquivo em quarentena"


OPTIONS: dict[Kind, tuple[Option, ...]] = {
    Kind.TASK: (Option.DISABLE_TASK,),
    Kind.RUN: (Option.DISABLE_RUN,),
    Kind.STARTUP: (Option.QUARANTINE,),
    Kind.PROCESS: (Option.END_PROCESS,),
    # A service needs admin rights, a console flash is a clue to its parent: shown only.
    Kind.SERVICE: (),
    Kind.CONSOLE: (),
}


@dataclass(frozen=True)
class Entry:
    """One thing that starts or runs, as the scanner saw it."""

    kind: Kind
    name: str
    command: str = ""
    path: str = ""
    """The program it runs; empty when unknown."""
    signer: str | None = None
    """Who signed the program (valid signature only): "" unsigned, None not checked."""
    ref: str = ""
    """What an option acts on: the task's full name, "hive\\key|value", a file, a pid."""
    exists: bool = True


@dataclass(frozen=True)
class Finding:
    entry: Entry
    verdict: Verdict
    reasons: tuple[str, ...] = ()
    options: tuple[Option, ...] = field(default=())

    def spoken(self) -> str:
        why = "; ".join(self.reasons)
        return f"{self.entry.kind}: {self.entry.name} ({self.verdict}{', ' + why if why else ''})"


# Things a download-and-run or hidden script does; legit autoruns rarely need them. A bare
# address is not one of them (browsers and crash reporters carry URLs): only a script host
# pointed at one is.
_RISKY_COMMAND = re.compile(
    r"(powershell|pwsh)\S*\s.*\s-(e|ec|enc|encodedcommand)\s+[a-z0-9+/=]{20,}"
    r"|frombase64string|downloadstring|downloadfile|invoke-webrequest|\biwr\b|\biex\b"
    r"|invoke-expression|bitsadmin|certutil\S*\s.*-urlcache|\bmshta\b|regsvr32\S*\s.*(/i:|scrobj)"
    r"|(powershell|pwsh|cmd|wscript|cscript)(\.exe)?\"?\s.*https?://",
    re.IGNORECASE,
)
_RISKY_FOLDER = re.compile(
    r"\\(temp|tmp|downloads)\\|\\users\\public\\|\\\$recycle\.bin\\|\\programdata\\[^\\]+\.exe$",
    re.IGNORECASE,
)
_TRUSTED_FOLDER = re.compile(r"^[a-z]:\\(windows|program files|program files \(x86\))\\", re.IGNORECASE)
_STORE_FOLDER = r"c:\program files\windowsapps" + "\\"
# What the owner and his agents made (Minerva, the PC scripts, PhoneBox guard, tools on D).
OURS = (r"d:\pc-scripts", r"d:\projetos", r"d:\tools", r"d:\apps")


def assess(entry: Entry) -> Finding:
    """Plain rules, no model: a risky command or folder is suspicious; a valid signature
    from a trusted folder, or one of the owner's own folders, looks legitimate."""
    path = entry.path.lower()
    reasons: list[str] = []
    if _RISKY_COMMAND.search(entry.command):
        reasons.append("o comando baixa ou esconde código")
    if _RISKY_FOLDER.search(path):
        reasons.append("roda de uma pasta temporária ou pública")
    if entry.path and not entry.exists:
        reasons.append("aponta pra um arquivo que não existe mais")
    if reasons:
        # Only a stale entry (its file is gone) is not suspicious by itself.
        verdict = Verdict.SUSPICIOUS if len(reasons) > 1 or entry.exists else Verdict.UNKNOWN
        if entry.signer:
            reasons.append(f"assinado por {entry.signer}")
        return Finding(entry, verdict, tuple(reasons), OPTIONS[entry.kind])
    if path.startswith(OURS):
        return Finding(entry, Verdict.LEGIT, ("criado por nós",))
    if entry.signer:
        return Finding(entry, Verdict.LEGIT, (f"assinado por {entry.signer}",))
    # Store apps are signed as a package, not file by file; only the Store writes there.
    if path.startswith(_STORE_FOLDER):
        return Finding(entry, Verdict.LEGIT, ("app da Microsoft Store",))
    if _TRUSTED_FOLDER.match(path) and entry.signer is None:
        return Finding(entry, Verdict.LEGIT, ("pasta do Windows ou de programas",))
    unsigned = "sem assinatura digital" if entry.signer == "" else "origem não conferida"
    return Finding(entry, Verdict.UNKNOWN, (unsigned,), OPTIONS[entry.kind])


class SecurityScanner(Protocol):
    def entries(self) -> list[Entry]: ...


class Remedies(Protocol):
    def apply(self, entry: Entry, option: Option) -> str:
        """Runs one reversible option; returns what happened, in Portuguese.
        Raises OSError when it could not (e.g. it needs admin rights)."""
        ...


class ScanReport(Protocol):
    def write(self, findings: Sequence[Finding]) -> Path: ...


# Findings asked about out loud; the rest are in the report.
MAX_QUESTIONS = 5


class SecurityScanAction:
    name = "security_scan"

    def __init__(
        self, scanner: SecurityScanner, remedies: Remedies, report: ScanReport, gate: ConfirmationGate
    ) -> None:
        self._scanner = scanner
        self._remedies = remedies
        self._report = report
        self._gate = gate

    def execute(self, command: Command) -> ActionResult:
        try:
            summary, flagged = self._scan()
        except OSError as error:
            return ActionResult.failed(f"varrer o PC: {error}")
        return ActionResult.reply(" ".join([summary, *map(self._offer, flagged[:MAX_QUESTIONS])]))

    def report_only(self) -> str:
        """The scan with nothing asked (the scheduled Thursday run): only the report.
        Raises OSError when the scan could not run."""
        return self._scan()[0]

    def _scan(self) -> tuple[str, list[Finding]]:
        findings = [assess(entry) for entry in self._scanner.entries()]
        report = self._report.write(findings)
        flagged = [f for f in findings if f.verdict is not Verdict.LEGIT]
        flagged.sort(key=lambda f: f.verdict is not Verdict.SUSPICIOUS)
        if not flagged:
            return f"Varri o PC: {len(findings)} itens, todos parecem legítimos. Relatório em {report}.", []
        suspicious = sum(f.verdict is Verdict.SUSPICIOUS for f in flagged)
        summary = (
            f"Varri o PC: {len(findings)} itens, {suspicious} suspeitos e "
            f"{len(flagged) - suspicious} desconhecidos. Relatório em {report}."
        )
        return summary, flagged

    def _offer(self, finding: Finding) -> str:
        """Asks about each option in turn; the first one he says yes to runs."""
        for option in finding.options:
            if not self._gate.allows(Risk.DESTRUCTIVE, f"{finding.spoken()}. Quer {option}?"):
                continue
            try:
                return self._remedies.apply(finding.entry, option)
            except OSError as error:
                return f"Não consegui {option} em {finding.entry.name}: {error}."
        return f"{finding.entry.name}: deixei como está."


class CleanUpAction:
    """'Minerva, limpar': first the scan (it only points out and asks, finding by finding),
    then 'otimizar o PC' (temporary files, caches, recycle bin, with its own "confirma?")."""

    name = "clean_up"

    def __init__(self, scan: SecurityScanAction, optimize: Action) -> None:
        self._scan = scan
        self._optimize = optimize

    def execute(self, command: Command) -> ActionResult:
        scanned = self._scan.execute(command)
        cleaned = self._optimize.execute(command)
        return ActionResult.reply(f"{scanned.detail} {cleaned.detail}")
