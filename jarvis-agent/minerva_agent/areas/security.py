"""Security: "faz uma varredura no PC", "procura vírus", "o que abre o CMD?". Minerva looks
at what starts and runs on its own and asks, finding by finding, what to do.
"Minerva, limpar" does the scan first and then 'otimizar o PC'.
"""

import re

from minerva_agent.application.actions.optimize_pc import OptimizePcAction, PcCleaner
from minerva_agent.application.actions.security_scan import CleanUpAction, SecurityScanAction
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.areas import ActionArea
from minerva_agent.domain.command import Command
from minerva_agent.infrastructure.model_action_planner import PlannerAction

# Phrases come in normalized: lower case, no accents, no punctuation.
SCAN = re.compile(
    r"^(?:faz|faca|fazer|roda|rode|rodar) (?:uma )?(?:varredura|verificacao|analise|scan)"
    r"(?: (?:de seguranca|completa))?(?: (?:no|do|o) (?:pc|computador))?$"
    r"|^(?:varre|varrer|escaneia|escanear|verifica|verificar|analisa|analisar) (?:o )?(?:pc|computador)$"
    r"|^(?:procura|procurar|procure|tem|ve se tem) (?:algum )?(?:virus|malware|coisa suspeita)"
    r"(?: no (?:pc|computador))?$"
    r"|^(?:o que|quem|oque) (?:esta abrindo|abre|ta abrindo) (?:o |a )?(?:cmd|prompt|janela preta|console)$"
)
# The bare word: "limpa o PC" (with what to clean) stays the plain 'otimizar o PC'.
CLEAN_UP = re.compile(r"^(?:limpar|limpa|limpe|faz a limpeza|faz uma limpeza|faca a limpeza)$")


def security_rule(phrase: str) -> Command | None:
    if CLEAN_UP.match(phrase):
        return Command("clean_up")
    return Command("security_scan") if SCAN.match(phrase) else None


PLANNER_ACTIONS = (
    PlannerAction("security_scan", "scan the PC like an antivirus (startup items, scheduled "
                  "tasks, running programs, console windows that flash) and offer what to do "
                  "about each finding; the owner is asked first. target is \"\"",
                  needs_target=False),
)  # fmt: skip


def security_area(
    scan: SecurityScanAction, cleaner: PcCleaner, gate: ConfirmationGate
) -> ActionArea:
    return ActionArea(
        actions=(scan, CleanUpAction(scan, OptimizePcAction(cleaner, gate))),
        phrase_rules=(security_rule,),
        planner_actions=PLANNER_ACTIONS,
    )
