"""Memory: "lembra que a chave reserva fica na gaveta", "o que você lembra sobre a chave?",
"esquece o da chave", "esquece tudo". Kept in a file on drive D, never sent to a cloud model.
"""

import re

from minerva_agent.application.actions.memory import ALL, ForgetAction, RecallAction, RememberAction
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.application.ports import MemoryStore
from minerva_agent.areas import ActionArea
from minerva_agent.domain.command import Command

# Phrases come in normalized (no accents): the fact is saved that way.
# shortcut: a saved fact loses its accents; keep the spoken phrase if Piper misreads one.
# "me lembra que..." with a time is a reminder: the reminders area is tried first.
REMEMBER = re.compile(
    r"^(?:lembra|lembre|lembrar|guarda|guarde|anota|anote|grava|grave|memoriza|memorize)"
    r"(?: ai| isso)? (?:que|isso) (?P<fact>.+)$"
)
# Not "o que você sabe sobre X": that is a question for the AI.
RECALL = re.compile(
    r"^(?:o que|oque) (?:voce )?(?:lembra|guardou|anotou|sabe sobre mim)"
    r"(?: (?:sobre|de|do|da) (?P<about>.+?))?$"
)
FORGET = re.compile(
    r"^(?:esquece|esqueca|esquecer) (?:o |a |os |as )?(?:que |de |do |da |sobre )?(?P<about>.+)$"
)
EVERYTHING = frozenset({"tudo", "tudo que voce sabe", "tudo que voce lembra"})


def memory_rule(phrase: str) -> Command | None:
    if remember := REMEMBER.match(phrase):
        return Command("remember", target=remember["fact"])
    if recall := RECALL.match(phrase):
        return Command("recall", target=recall["about"] or "")
    if forget := FORGET.match(phrase):
        about = forget["about"]
        return Command("forget", target=ALL if about in EVERYTHING else about)
    return None


def memory_area(store: MemoryStore, gate: ConfirmationGate) -> ActionArea:
    # No planner action: the AI never decides to save or forget; only these phrases do.
    return ActionArea(
        actions=(RememberAction(store), RecallAction(store), ForgetAction(store, gate)),
        phrase_rules=(memory_rule,),
    )
