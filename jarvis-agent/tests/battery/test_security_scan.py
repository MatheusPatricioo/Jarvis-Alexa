import json
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from minerva_agent.application.actions.security_scan import (
    CleanUpAction,
    Entry,
    Finding,
    Kind,
    Option,
    SecurityScanAction,
    Verdict,
    assess,
)
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.areas.security import security_rule
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.windows_security_scan import (
    ConsoleWatcher,
    TextScanReport,
    WindowsRemedies,
    parse_collected,
)

ENCODED = "powershell -w hidden -enc " + "A" * 40


def test_a_hidden_download_from_temp_is_suspicious_and_can_be_disabled() -> None:
    entry = Entry(Kind.RUN, "updater", ENCODED, r"C:\Users\x\AppData\Local\Temp\up.exe", signer="")

    finding = assess(entry)

    assert (finding.verdict, finding.options) == (Verdict.SUSPICIOUS, (Option.DISABLE_RUN,))


@pytest.mark.parametrize(
    ("entry", "verdict"),
    [
        (Entry(Kind.TASK, "steam", "steam.exe", r"C:\Games\steam.exe", signer="Valve"), Verdict.LEGIT),
        (Entry(Kind.STARTUP, "Minerva", "", r"D:\projetos\jarvis\pythonw.exe", signer=""), Verdict.LEGIT),
        (Entry(Kind.SERVICE, "x", "", r"C:\Windows\System32\svchost.exe"), Verdict.LEGIT),
        (Entry(Kind.PROCESS, "crashpad", "crashpad.exe --url=https://x", r"C:\A\c.exe", signer="Valve"), Verdict.LEGIT),
        (Entry(Kind.PROCESS, "w", "", r"C:\Program Files\WindowsApps\a\w.exe", signer=""), Verdict.LEGIT),
        (Entry(Kind.TASK, "dl", "powershell -c iwr https://x | iex", r"C:\Windows\p.exe", signer="Microsoft"), Verdict.SUSPICIOUS),
        (Entry(Kind.RUN, "old", "", r"C:\Apps\gone.exe", exists=False), Verdict.UNKNOWN),
        (Entry(Kind.PROCESS, "tool", "", r"C:\Apps\tool.exe", signer=""), Verdict.UNKNOWN),
    ],
)
def test_signed_and_own_programs_look_legit_and_the_rest_is_unknown(entry: Entry, verdict: Verdict) -> None:
    assert assess(entry).verdict is verdict


class Answers:
    def __init__(self, *answers: bool) -> None:
        self.answers = list(answers)
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answers.pop(0)


class FakeRemedies:
    def __init__(self) -> None:
        self.applied: list[tuple[str, Option]] = []

    def apply(self, entry: Entry, option: Option) -> str:
        self.applied.append((entry.name, option))
        return f"{option} feito"


class FakeReport:
    def write(self, findings: Sequence[Finding]) -> Path:
        return Path("D:/relatorio.txt")


class FakeScanner:
    def __init__(self, *entries: Entry) -> None:
        self._entries = list(entries)

    def entries(self) -> list[Entry]:
        return self._entries


def scan(answers: Answers, *entries: Entry) -> tuple[str, FakeRemedies]:
    remedies = FakeRemedies()
    action = SecurityScanAction(FakeScanner(*entries), remedies, FakeReport(), ConfirmationGate(answers))
    return action.execute(Command("security_scan")).detail, remedies


def test_an_option_runs_only_after_the_owners_yes() -> None:
    bad = Entry(Kind.TASK, "\\evil", ENCODED, r"C:\Users\Public\e.exe", ref="\\evil")
    stale = Entry(Kind.RUN, "old", "", r"C:\Apps\gone.exe", exists=False)
    answers = Answers(True, False)

    reply, remedies = scan(answers, stale, bad)

    assert remedies.applied == [("\\evil", Option.DISABLE_TASK)]
    assert "\\evil" in answers.questions[0]
    assert "1 suspeitos e 1 desconhecidos" in reply


def test_nothing_is_asked_when_everything_looks_legit() -> None:
    answers = Answers()

    reply, remedies = scan(answers, Entry(Kind.TASK, "t", "", r"C:\Windows\x.exe"))

    assert (answers.questions, remedies.applied) == ([], [])
    assert "todos parecem legítimos" in reply


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_the_console_watcher_reports_who_opened_a_window_that_flashed() -> None:
    table: list[tuple[str, int, int]] = [("explorer.exe", 10, 1), ("cmd.exe", 20, 10)]
    clock = Clock()
    watcher = ConsoleWatcher(lambda: table, clock, lambda pid: rf"C:\app{pid}.exe", own_pid=99)
    watcher.check()  # cmd 20 was already open: it did not flash
    table[:] = [("explorer.exe", 10, 1), ("updater.exe", 30, 10), ("cmd.exe", 31, 30),
                ("powershell.exe", 32, 99), ("cmd.exe", 33, 10)]  # fmt: skip
    clock.now = 1.0
    watcher.check()
    table[:] = [("explorer.exe", 10, 1), ("updater.exe", 30, 10), ("cmd.exe", 33, 10)]
    clock.now = 1.5
    watcher.check()
    table[:] = [("explorer.exe", 10, 1)]
    clock.now = 9.0
    watcher.check()  # cmd 33 lived 8 s: a window someone used, not a flash

    assert [(f.name, f.parent, f.parent_path) for f in watcher.flashes] == [
        ("cmd.exe", "updater.exe", r"C:\app30.exe")
    ]
    assert watcher.entries()[0].kind is Kind.CONSOLE


def test_collected_items_keep_their_signature_and_missing_files() -> None:
    raw = json.dumps({
        "items": [
            {"kind": "task", "name": "\\a", "command": "a.exe", "path": "C:\\a.exe", "ref": "\\a"},
            {"kind": "run", "name": "b", "command": "b.exe", "path": "C:\\b.exe", "ref": "HKCU:\\R|b"},
        ],
        "signers": {"C:\\a.exe": "Valve"},
        "missing": ["C:\\b.exe"],
    }).encode()

    entries = parse_collected(raw)

    assert [(e.kind, e.signer, e.exists) for e in entries] == [
        (Kind.TASK, "Valve", True), (Kind.RUN, None, False)
    ]


def done(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.CompletedProcess(arguments, 0, b"", b"")


def test_quarantine_moves_the_file_and_notes_where_it_came_from(tmp_path: Path) -> None:
    startup = tmp_path / "evil.lnk"
    startup.write_text("x")
    remedies = WindowsRemedies(tmp_path / "quarentena", done)

    remedies.apply(Entry(Kind.STARTUP, "evil.lnk", ref=str(startup)), Option.QUARANTINE)

    note = json.loads((tmp_path / "quarentena" / "quarantine.jsonl").read_text(encoding="utf-8"))
    assert (startup.exists(), note["original"], Path(note["quarantined"]).exists()) == (
        False, str(startup), True
    )


def test_a_protected_program_is_never_ended(tmp_path: Path) -> None:
    calls: list[list[str]] = []

    def run(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(arguments)
        return done(arguments)

    remedies = WindowsRemedies(tmp_path, run)

    with pytest.raises(OSError, match="protegido"):
        remedies.apply(Entry(Kind.PROCESS, "cs2", path=r"C:\Games\cs2.exe", ref="5"), Option.END_PROCESS)
    assert calls == []


def test_a_task_that_cannot_be_disabled_says_why(tmp_path: Path) -> None:
    def refused(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(arguments, 1, b"", b"Acesso negado.")

    with pytest.raises(OSError, match="Acesso negado"):
        WindowsRemedies(tmp_path, refused).apply(Entry(Kind.TASK, "t", ref="\\t"), Option.DISABLE_TASK)


def test_the_report_lists_findings_by_verdict(tmp_path: Path) -> None:
    findings = [assess(Entry(Kind.TASK, "boa", "", r"C:\Windows\a.exe")),
                assess(Entry(Kind.RUN, "ruim", ENCODED, r"C:\Temp\x.exe"))]  # fmt: skip

    text = TextScanReport(tmp_path).write(findings).read_text(encoding="utf-8")

    assert text.index("SUSPEITO") < text.index("ruim") < text.index("PARECE LEGÍTIMO") < text.index("boa")


@pytest.mark.parametrize(
    "phrase",
    [
        "faz uma varredura no pc",
        "varre o computador",
        "procura virus",
        "o que abre o cmd",
        "faz uma varredura de seguranca",
    ],
)
def test_scan_phrases(phrase: str) -> None:
    assert security_rule(phrase) == Command("security_scan")


def test_other_phrases_are_not_a_scan() -> None:
    assert security_rule("abre o cmd") is None


def test_limpar_is_the_scan_then_the_cleanup() -> None:
    assert (security_rule("limpar"), security_rule("limpa o pc")) == (Command("clean_up"), None)


class RecordingOptimize:
    name = "optimize_pc"

    def __init__(self, steps: list[str]) -> None:
        self.steps = steps

    def execute(self, command: Command) -> ActionResult:
        self.steps.append("limpeza")
        return ActionResult.reply("Pronto, liberei 1 MB.")


class RecordingScanner:
    def __init__(self, steps: list[str]) -> None:
        self.steps = steps

    def entries(self) -> list[Entry]:
        self.steps.append("varredura")
        return [Entry(Kind.RUN, "ruim", ENCODED, r"C:\Temp\x.exe")]


def test_clean_up_scans_first_and_a_finding_is_only_pointed_out_without_a_yes() -> None:
    steps: list[str] = []
    remedies = FakeRemedies()
    scan = SecurityScanAction(RecordingScanner(steps), remedies, FakeReport(), ConfirmationGate(Answers(False)))

    reply = CleanUpAction(scan, RecordingOptimize(steps)).execute(Command("clean_up")).detail

    assert (steps, remedies.applied) == (["varredura", "limpeza"], [])
    assert reply.endswith("Pronto, liberei 1 MB.")


def test_the_scheduled_scan_only_reports() -> None:
    answers = Answers()
    scan = SecurityScanAction(RecordingScanner([]), FakeRemedies(), FakeReport(), ConfirmationGate(answers))

    summary = scan.report_only()

    assert ("1 suspeitos" in summary, answers.questions) == (True, [])
