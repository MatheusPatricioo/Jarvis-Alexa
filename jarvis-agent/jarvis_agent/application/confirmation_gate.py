"""One place that decides whether a risky step may run: allow, ask the owner, or refuse.

How to ask is the Confirmer port (by voice: "confirma?" and a spoken "sim" in the owner's
voice); how much risk needs a question is configuration (CONFIRM_SENSITIVE,
CONFIRM_DESTRUCTIVE, CONFIRM_ELEVATED). The owner's decision: ask before admin rights (UAC)
and before deleting anything.
"""

import logging
from collections.abc import Mapping
from enum import StrEnum

from jarvis_agent.application.ports import Confirmer

logger = logging.getLogger(__name__)


class Risk(StrEnum):
    SAFE = "safe"
    SENSITIVE = "sensitive"
    """Changes a setting or permission, or runs a command the owner asked for."""
    DESTRUCTIVE = "destructive"
    """Deletes, closes without saving, uninstalls, formats."""
    ELEVATED = "elevated"
    """Needs administrator rights (UAC)."""


class Policy(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


DEFAULT_POLICIES: Mapping[Risk, Policy] = {
    Risk.SAFE: Policy.ALLOW,
    Risk.SENSITIVE: Policy.ALLOW,
    Risk.DESTRUCTIVE: Policy.ASK,
    Risk.ELEVATED: Policy.ASK,
}


class ConfirmationGate:
    def __init__(self, confirmer: Confirmer, policies: Mapping[Risk, Policy] = DEFAULT_POLICIES):
        self._confirmer = confirmer
        self._policies = {**DEFAULT_POLICIES, **policies}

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
    return policies
