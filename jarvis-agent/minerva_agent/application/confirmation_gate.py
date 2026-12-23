"""One place that decides whether a risky step may run: allow, ask the owner, or refuse.

How to ask is the Confirmer port (by voice: "confirma?" and a spoken "sim" in the owner's
voice); how much risk needs a question is configuration (CONFIRM_SENSITIVE,
CONFIRM_DESTRUCTIVE, CONFIRM_ELEVATED). The owner's decision: ask before admin rights (UAC)
and before anything destructive (deleting, closing apps, ending processes), always: those two
can be turned to deny, never to allow.
"""

import logging
from collections.abc import Mapping
from enum import StrEnum

from minerva_agent.application.ports import Confirmer

logger = logging.getLogger(__name__)


class Risk(StrEnum):
    SAFE = "safe"
    SENSITIVE = "sensitive"
    """Changes a setting or permission, or runs a command the owner asked for."""
    DESTRUCTIVE = "destructive"
    """Deletes, closes an app or ends a process, uninstalls, formats, shuts down."""
    ELEVATED = "elevated"
    """Needs administrator rights (UAC)."""
    OUTBOUND = "outbound"
    """Opens a site the owner did not name: text injected in a page must not make Minerva
    send data to an address it chose (idea from Open Ultron's pc_control, Apache-2.0)."""
    INSTALL = "install"
    """Downloads someone else's code onto the PC (a GitHub repository)."""


class Policy(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


ALWAYS_ASKED = frozenset({Risk.DESTRUCTIVE, Risk.ELEVATED, Risk.OUTBOUND, Risk.INSTALL})
"""Never run without the owner's spoken yes: the gate refuses ALLOW for them."""

DEFAULT_POLICIES: Mapping[Risk, Policy] = {
    Risk.SAFE: Policy.ALLOW,
    Risk.SENSITIVE: Policy.ALLOW,
    Risk.DESTRUCTIVE: Policy.ASK,
    Risk.ELEVATED: Policy.ASK,
    Risk.OUTBOUND: Policy.ASK,
    Risk.INSTALL: Policy.ASK,
}


class ConfirmationGate:
    def __init__(self, confirmer: Confirmer, policies: Mapping[Risk, Policy] = DEFAULT_POLICIES):
        self._confirmer = confirmer
        self._policies = {**DEFAULT_POLICIES, **policies}
        for risk in ALWAYS_ASKED:
            if self._policies[risk] is Policy.ALLOW:
                raise ValueError(f"{risk} steps always need the owner's yes; use ask or deny")

    def allows(self, risk: Risk, question: str) -> bool:
        """True when the step may run. `question` is in Portuguese, for the owner."""
        policy = self._policies[risk]
        if policy is Policy.ALLOW:
            return True
        if policy is Policy.DENY:
            logger.info("refused (%s steps are off): %s", risk, question)
            return False
        return self._confirmer.confirm(question)


def load_policies(environment: Mapping[str, str]) -> dict[Risk, Policy]:
    """CONFIRM_<RISK>=allow|ask|deny; raises ValueError on anything else."""
    policies = dict(DEFAULT_POLICIES)
    for risk in (Risk.SENSITIVE, Risk.DESTRUCTIVE, Risk.ELEVATED):
        raw = environment.get(f"CONFIRM_{risk.upper()}")
        if raw:
            policies[risk] = Policy(raw.strip().lower())
            if risk in ALWAYS_ASKED and policies[risk] is Policy.ALLOW:
                raise ValueError(f"CONFIRM_{risk.upper()} cannot be allow")
    return policies
