"""'Otimizar o PC': deletes temporary files and caches and what is in the recycle bin,
all of it only once over a day old.

It deletes, so it always goes through the ConfirmationGate as DESTRUCTIVE (the owner's
rule: before deleting anything, "confirma?" and a spoken "sim" in his voice). The size is
measured first, so the question says how much goes away.
"""

from dataclasses import dataclass
from typing import Protocol

from minerva_agent.application.confirmation_gate import ConfirmationGate, Risk
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command


@dataclass(frozen=True)
class CleanupSize:
    temporary_bytes: int
    recycle_bin_bytes: int
    recycle_bin_items: int

    @property
    def total_bytes(self) -> int:
        return self.temporary_bytes + self.recycle_bin_bytes


class PcCleaner(Protocol):
    def measure(self) -> CleanupSize: ...

    def clean(self) -> int:
        """Deletes what `measure` counted (files in use are skipped); returns bytes freed."""
        ...


def spoken_size(size_bytes: int) -> str:
    """'1,4 GB' / '230 MB': the way the owner says sizes."""
    gigabytes = size_bytes / 1024**3
    if gigabytes >= 1:
        return f"{gigabytes:.1f} GB".replace(".", ",")
    return f"{round(size_bytes / 1024**2)} MB"


class OptimizePcAction:
    name = "optimize_pc"

    def __init__(self, cleaner: PcCleaner, gate: ConfirmationGate) -> None:
        self._cleaner = cleaner
        self._gate = gate

    def execute(self, command: Command) -> ActionResult:
        try:
            size = self._cleaner.measure()
        except OSError as error:
            return ActionResult.failed(f"medir os arquivos temporários: {error}")
        if size.total_bytes == 0 and size.recycle_bin_items == 0:
            return ActionResult.reply("O PC já está limpo: nada de temporário nem na lixeira.")

        question = (
            f"Vou apagar {spoken_size(size.temporary_bytes)} de arquivos temporários e cache "
            f"e o que está na lixeira há mais de um dia ({size.recycle_bin_items} itens, "
            f"{spoken_size(size.recycle_bin_bytes)}). Confirma?"
        )
        if not self._gate.allows(Risk.DESTRUCTIVE, question):
            return ActionResult.reply("Tudo bem, não apaguei nada.")

        try:
            freed = self._cleaner.clean()
        except OSError as error:
            return ActionResult.failed(f"limpar o PC: {error}")
        return ActionResult.reply(f"Pronto, liberei {spoken_size(freed)}.")
