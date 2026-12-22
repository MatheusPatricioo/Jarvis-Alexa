"""Remember, recall and forget what the owner says ("lembra que a senha do wifi fica na
geladeira", "o que você lembra sobre o wifi?", "esquece o do wifi"). Only his own words are
saved, and nothing here is sent to a cloud model."""

from minerva_agent.application.confirmation_gate import ConfirmationGate, Risk
from minerva_agent.application.ports import MemoryStore
from minerva_agent.domain.action_result import ActionResult
from minerva_agent.domain.command import Command
from minerva_agent.domain.phrase import normalize_phrase

ALL = "*"
MAX_FACT_CHARS = 300
# Words that say nothing about which memory is meant.
FILLER = frozenset({"o", "a", "os", "as", "de", "do", "da", "dos", "das", "que", "sobre", "e"})


def _matching(facts: list[str], about: str) -> list[str]:
    words = [word for word in normalize_phrase(about).split() if word not in FILLER]
    if not words:
        return []
    return [fact for fact in facts if all(word in normalize_phrase(fact) for word in words)]


class RememberAction:
    name = "remember"

    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def execute(self, command: Command) -> ActionResult:
        fact = (command.target or "").strip()
        if not fact:
            return ActionResult.failed("diga o que é pra lembrar")
        if len(fact) > MAX_FACT_CHARS:
            return ActionResult.failed("é muita coisa de uma vez: diga em partes")
        self._store.add(fact)
        return ActionResult.reply("Guardado.")


class RecallAction:
    """target: what about, or empty for everything."""

    name = "recall"

    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    def execute(self, command: Command) -> ActionResult:
        facts = self._store.facts()
        about = (command.target or "").strip()
        found = _matching(facts, about) if about else facts
        if not found:
            return ActionResult.reply(
                f"Não lembro de nada sobre {about}."
                if about
                else "Você não me pediu pra lembrar nada."
            )
        return ActionResult.reply("; ".join(found) + ".")


class ForgetAction:
    """target: words of the memory to forget, or "*" for all (asks first)."""

    name = "forget"

    def __init__(self, store: MemoryStore, gate: ConfirmationGate) -> None:
        self._store = store
        self._gate = gate

    def execute(self, command: Command) -> ActionResult:
        facts = self._store.facts()
        about = (command.target or "").strip()
        if about == ALL:
            if not facts:
                return ActionResult.reply("Não tenho nada guardado.")
            if not self._gate.allows(Risk.DESTRUCTIVE, f"esquecer as {len(facts)} lembranças?"):
                return ActionResult.failed("não esqueci nada")
            self._store.replace([])
            return ActionResult.reply("Esqueci tudo.")
        found = _matching(facts, about)
        if not found:
            return ActionResult.failed(f"não achei nada sobre {about}")
        if not self._gate.allows(Risk.DESTRUCTIVE, f"esquecer {'; '.join(found)}?"):
            return ActionResult.failed("não esqueci nada")
        self._store.replace([fact for fact in facts if fact not in found])
        return ActionResult.reply(f"Esqueci: {'; '.join(found)}.")
