"""The security scan on Windows: what starts on its own and what runs, read by one hidden
PowerShell run (scheduled tasks, Run keys, Startup folders, automatic services, running
programs, each with its digital signature), plus the console windows ConsoleWatcher saw
flash open and shut. The options it can run are all reversible; the report goes to drive D.
"""

import base64
import ctypes
import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from minerva_agent.application.actions.security_scan import (
    Entry,
    Finding,
    Kind,
    Option,
    Verdict,
)
from minerva_agent.infrastructure.game_watcher import process_table
from minerva_agent.infrastructure.windows_game_boost import PROTECTED

logger = logging.getLogger(__name__)

POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
SCHTASKS = r"C:\Windows\System32\schtasks.exe"
TASKKILL = r"C:\Windows\System32\taskkill.exe"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DISABLED_RUN_KEY = r"Software\Minerva\DisabledAutoruns"
QUARANTINE_LOG = "quarantine.jsonl"

# Prints {"items": [...], "signers": {path: signer or ""}, "missing": [paths]} as JSON.
_COLLECT = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$items = New-Object System.Collections.ArrayList
function Resolve-Exe([string]$exe) {
  $exe = [Environment]::ExpandEnvironmentVariables($exe.Trim().Trim('"'))
  if (-not $exe) { return '' }
  if (-not [IO.Path]::IsPathRooted($exe)) {
    $found = Get-Command $exe -CommandType Application | Select-Object -First 1
    if ($found) { return $found.Source }
  }
  return $exe
}
function Get-ExeOf([string]$command) {
  $c = [Environment]::ExpandEnvironmentVariables($command.Trim())
  if ($c -match '^"([^"]+)"') { return Resolve-Exe $Matches[1] }
  if ($c -match '^(.+?\.(exe|cmd|bat|com|vbs|js|ps1|dll))(\s|,|$)') { return Resolve-Exe $Matches[1] }
  return Resolve-Exe (($c -split '\s')[0])
}
function Add-Item($kind, $name, $command, $path, $ref) {
  [void]$items.Add([pscustomobject]@{kind=$kind; name=$name; command=$command; path=$path; ref=$ref})
}
Get-ScheduledTask | Where-Object State -ne 'Disabled' | ForEach-Object {
  $t = $_
  foreach ($a in $t.Actions) {
    if ($a.Execute) { Add-Item 'task' ($t.TaskPath + $t.TaskName) "$($a.Execute) $($a.Arguments)" (Resolve-Exe $a.Execute) ($t.TaskPath + $t.TaskName) }
  }
}
$runKeys = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run', 'HKCU:\Software\Microsoft\Windows\CurrentVersion\RunOnce',
  'HKLM:\Software\Microsoft\Windows\CurrentVersion\Run', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\RunOnce',
  'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run'
foreach ($key in $runKeys) {
  $values = Get-ItemProperty -Path $key
  if ($values) {
    foreach ($p in $values.PSObject.Properties) {
      if ($p.Name -notin 'PSPath', 'PSParentPath', 'PSChildName', 'PSDrive', 'PSProvider') {
        Add-Item 'run' $p.Name "$($p.Value)" (Get-ExeOf "$($p.Value)") "$key|$($p.Name)"
      }
    }
  }
}
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in [Environment]::GetFolderPath('Startup'), [Environment]::GetFolderPath('CommonStartup')) {
  Get-ChildItem -LiteralPath $folder -File | Where-Object Name -ne 'desktop.ini' | ForEach-Object {
    $target = $_.FullName; $command = $_.FullName
    if ($_.Extension -eq '.lnk') { $link = $shell.CreateShortcut($_.FullName); $target = $link.TargetPath; $command = "$($link.TargetPath) $($link.Arguments)" }
    Add-Item 'startup' $_.Name $command $target $_.FullName
  }
}
Get-CimInstance Win32_Service | Where-Object StartMode -eq 'Auto' | ForEach-Object {
  Add-Item 'service' $_.Name "$($_.PathName)" (Get-ExeOf "$($_.PathName)") $_.Name
}
Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ProcessId -ne $PID } |
  Group-Object ExecutablePath | ForEach-Object {
    $first = $_.Group[0]
    Add-Item 'process' $first.Name "$($first.CommandLine)" $_.Name (($_.Group | ForEach-Object ProcessId) -join ',')
  }
$signers = @{}; $missing = @()
foreach ($path in ($items | ForEach-Object path | Where-Object { $_ } | Sort-Object -Unique)) {
  if (Test-Path -LiteralPath $path -PathType Leaf) {
    $s = Get-AuthenticodeSignature -LiteralPath $path
    $signers[$path] = if ($s.Status -eq 'Valid') { $s.SignerCertificate.GetNameInfo('SimpleName', $false) } else { '' }
  } else { $missing += $path }
}
[pscustomobject]@{items = @($items); signers = $signers; missing = @($missing)} | ConvertTo-Json -Depth 4 -Compress
"""

KINDS = {"task": Kind.TASK, "run": Kind.RUN, "startup": Kind.STARTUP, "service": Kind.SERVICE,
         "process": Kind.PROCESS}  # fmt: skip

Runner = Callable[[list[str]], subprocess.CompletedProcess[bytes]]


def _run(arguments: list[str]) -> subprocess.CompletedProcess[bytes]:
    # Fixed Windows tools only; hidden, so the scan itself never flashes a window.
    return subprocess.run(  # noqa: S603
        arguments, capture_output=True, check=False, timeout=300, creationflags=NO_WINDOW
    )


def parse_collected(raw: bytes) -> list[Entry]:
    data = json.loads(raw.decode("utf-8-sig"))
    signers: dict[str, str] = data.get("signers") or {}
    missing = set(data.get("missing") or [])
    entries = []
    for item in data.get("items") or []:
        path = str(item.get("path") or "")
        entries.append(
            Entry(
                kind=KINDS[item["kind"]],
                name=str(item.get("name") or ""),
                command=str(item.get("command") or ""),
                path=path,
                signer=signers.get(path),
                ref=str(item.get("ref") or ""),
                exists=path not in missing,
            )
        )
    return entries


@dataclass(frozen=True)
class ConsoleFlash:
    name: str
    parent: str
    parent_path: str
    at: datetime
    lived_s: float


def _image_path(pid: int) -> str:
    if sys.platform != "win32":
        return ""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        size = ctypes.c_uint(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        ok = kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
        return buffer.value if ok else ""
    finally:
        kernel32.CloseHandle(handle)


class ConsoleWatcher:
    """Notices console programs (cmd, PowerShell, script hosts) that open and close within
    a few seconds, and who opened them: the window that flashes and is gone."""

    PROGRAMS = frozenset({"cmd.exe", "powershell.exe", "pwsh.exe", "wscript.exe", "cscript.exe",
                          "mshta.exe"})  # fmt: skip
    SHORT_S = 5.0
    CHECK_EVERY_S = 0.25

    def __init__(
        self,
        table: Callable[[], list[tuple[str, int, int]]] = process_table,
        clock: Callable[[], float] = time.monotonic,
        image_path: Callable[[int], str] = _image_path,
        own_pid: int = os.getpid(),
    ) -> None:
        self._table = table
        self._clock = clock
        self._image_path = image_path
        self._own_pid = own_pid
        self._open: dict[int, tuple[str, str, str, float]] = {}
        self._seen_first = False
        self.flashes: deque[ConsoleFlash] = deque(maxlen=100)

    def check(self) -> None:
        now = self._clock()
        table = self._table()
        names = {pid: name for name, pid, _ in table}
        alive = set()
        for name, pid, parent in table:
            if name not in self.PROGRAMS or parent == self._own_pid:
                continue
            alive.add(pid)
            if pid not in self._open:
                # What was already open at the first look did not just open.
                started = now if self._seen_first else float("-inf")
                self._open[pid] = (name, names.get(parent, "?"), self._image_path(parent), started)
        self._seen_first = True
        for pid in [pid for pid in self._open if pid not in alive]:
            name, opener, opener_path, started = self._open.pop(pid)
            lived = now - started
            if lived < self.SHORT_S:
                self.flashes.append(ConsoleFlash(name, opener, opener_path, datetime.now(), lived))
                logger.info("console flash: %s opened by %s (%s), %.1f s", name, opener, opener_path, lived)

    def entries(self) -> list[Entry]:
        """One entry per program and parent, with how many times and the last time."""
        grouped: dict[tuple[str, str, str], list[ConsoleFlash]] = {}
        for flash in self.flashes:
            grouped.setdefault((flash.name, flash.parent, flash.parent_path), []).append(flash)
        return [
            Entry(
                kind=Kind.CONSOLE,
                name=f"{name} aberto por {parent} ({len(seen)}x, a última às {seen[-1].at:%H:%M})",
                path=parent_path,
            )
            for (name, parent, parent_path), seen in grouped.items()
        ]

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="console-watcher").start()

    def _run(self) -> None:
        while True:
            try:
                self.check()
            except OSError:
                logger.warning("console watcher check failed", exc_info=True)
            time.sleep(self.CHECK_EVERY_S)


class WindowsSecurityScanner:
    def __init__(self, consoles: ConsoleWatcher, runner: Runner = _run) -> None:
        self._consoles = consoles
        self._runner = runner

    def entries(self) -> list[Entry]:
        script = base64.b64encode(_COLLECT.encode("utf-16-le")).decode("ascii")
        result = self._runner(
            [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-EncodedCommand", script]
        )  # fmt: skip
        if result.returncode != 0:
            raise OSError(f"o PowerShell da varredura falhou (código {result.returncode})")
        try:
            entries = parse_collected(result.stdout)
        except (ValueError, KeyError) as error:
            raise OSError(f"não entendi a resposta da varredura: {error}") from error
        return [*entries, *self._consoles.entries()]


class WindowsRemedies:
    """Every option can be undone: schtasks /Enable, the Run value back from Minerva's key,
    the file back from quarantine (quarantine.jsonl says where it came from)."""

    def __init__(self, quarantine: Path, runner: Runner = _run) -> None:
        self._quarantine = quarantine
        self._runner = runner

    def apply(self, entry: Entry, option: Option) -> str:
        if option is Option.DISABLE_TASK:
            self._tool([SCHTASKS, "/Change", "/TN", entry.ref, "/DISABLE"])
            return f"Desativei a tarefa {entry.name} (dá pra reativar no Agendador de Tarefas)."
        if option is Option.DISABLE_RUN:
            _move_run_value(entry.ref)
            return f"Tirei {entry.name} da inicialização (guardado na chave da Minerva)."
        if option is Option.QUARANTINE:
            moved = self._to_quarantine(Path(entry.ref if entry.kind is Kind.STARTUP else entry.path))
            return f"{entry.name} está em quarentena em {moved}."
        if option is Option.END_PROCESS:
            if Path(entry.path).name.lower() in PROTECTED:
                raise OSError("esse programa é protegido, não encerro")
            for pid in entry.ref.split(","):
                self._tool([TASKKILL, "/PID", pid.strip(), "/F"])
            moved = self._to_quarantine(Path(entry.path))
            return f"Encerrei {entry.name} e pus o arquivo em quarentena em {moved}."
        raise OSError(f"opção desconhecida: {option}")

    def _tool(self, arguments: list[str]) -> None:
        result = self._runner(arguments)
        if result.returncode != 0:
            message = result.stderr.decode("oem", errors="replace").strip() or "pode precisar de administrador"
            raise OSError(message)

    def _to_quarantine(self, path: Path) -> Path:
        system_root = Path(os.environ.get("SystemRoot", r"C:\Windows")).resolve()
        if path.resolve().is_relative_to(system_root):
            raise OSError("é um arquivo do Windows, não ponho em quarentena")
        if path.name.lower() in PROTECTED:
            raise OSError("esse programa é protegido")
        self._quarantine.mkdir(parents=True, exist_ok=True)
        target = self._quarantine / f"{datetime.now():%Y%m%d-%H%M%S}-{path.name}"
        shutil.move(path, target)
        note = {"original": str(path), "quarantined": str(target), "at": datetime.now().isoformat()}
        with (self._quarantine / QUARANTINE_LOG).open("a", encoding="utf-8") as log:
            log.write(json.dumps(note, ensure_ascii=False) + "\n")
        return target


def _move_run_value(ref: str) -> None:
    """ref is "HKCU:\\Software\\...\\Run|value name"; the value is copied to Minerva's key
    first, then removed, so nothing is lost if the removal fails."""
    import winreg  # Windows only: imported here so the module loads anywhere.

    hives = {"HKCU:": winreg.HKEY_CURRENT_USER, "HKLM:": winreg.HKEY_LOCAL_MACHINE}
    location, _, value_name = ref.partition("|")
    hive_name, _, subkey = location.partition("\\")
    hive = hives.get(hive_name.upper())
    if hive is None or not value_name:
        raise OSError(f"não sei onde fica {ref}")
    with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        data, kind = winreg.QueryValueEx(key, value_name)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, DISABLED_RUN_KEY) as backup:
            winreg.SetValueEx(backup, f"{location}|{value_name}", 0, kind, data)
        winreg.DeleteValue(key, value_name)


class TextScanReport:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def write(self, findings: Sequence[Finding]) -> Path:
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"varredura-{datetime.now():%Y%m%d-%H%M}.txt"
        lines = [f"Varredura da Minerva, {datetime.now():%d/%m/%Y %H:%M}", ""]
        for verdict in (Verdict.SUSPICIOUS, Verdict.UNKNOWN, Verdict.LEGIT):
            group = [f for f in findings if f.verdict is verdict]
            lines.append(f"== {verdict.upper()} ({len(group)})")
            for finding in group:
                entry = finding.entry
                lines.append(f"- [{entry.kind}] {entry.name}: {'; '.join(finding.reasons)}")
                if verdict is not Verdict.LEGIT:
                    lines.append(f"    comando: {entry.command or '-'}")
                    lines.append(f"    arquivo: {entry.path or '-'}")
                    options = ", ".join(finding.options) or "só mostrar"
                    lines.append(f"    opções: {options}")
            lines.append("")
        lines.append("Desfazer: tarefas voltam com schtasks /Change /TN <nome> /ENABLE; entradas da")
        lines.append(rf"inicialização ficam em HKCU\{DISABLED_RUN_KEY}; arquivos em quarentena ficam")
        lines.append(f"em {self._folder / 'quarentena'} ({QUARANTINE_LOG} diz de onde vieram).")
        path.write_text("\n".join(lines), encoding="utf-8")
        return path
