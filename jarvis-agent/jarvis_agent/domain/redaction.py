"""Hides secrets before text leaves the PC (Claude, the free cloud) or reaches the action log.

Adapted from Open Ultron's ultron_safety.redact (Apache-2.0, see third_party/open-ultron).
shortcut: pattern based, so an unusual secret format can slip through; the values of this
PC's own secret environment variables are always hidden.
"""

import os
import re
from collections.abc import Mapping

HIDDEN = "[oculto]"

_PATTERNS = [
    re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)", re.DOTALL
    ),
    re.compile(r"\b(?:sk|rk|pk)-[A-Za-z0-9_-]{16,}"),  # OpenAI / OpenRouter / Stripe style
    re.compile(r"\bnvapi-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),  # Google / Gemini
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"),  # Telegram bot token
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),  # JWT
]
# "senha: abc", "PIN é 4821", "api key = abc..."
_LABELLED = re.compile(
    r"(?i)\b(senha|password|passcode|pwd|pin|cvv|cvc|secret|segredo|token|chave|api[ _-]?key"
    r"|access[ _-]?token)(\s*(?:is|é|e|:|=|-)\s*)(\S+)"
)
# "seu código de verificação é 482913", "OTP 5521"
_OTP = re.compile(
    r"(?i)\b(otp|c[oó]digo|code|verifica\w*|verification|seguran\w*|login|confirma\w*)\b"
    r"([^.\n\d]{0,40}?)\b(\d{4,8})\b"
)
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
_SECRET_NAMES = ("KEY", "TOKEN", "PASSWORD", "SECRET")


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for char in reversed(digits):
        digit = int(char)
        if alt:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total, alt = total + digit, not alt
    return total % 10 == 0


def redact(text: str, environment: Mapping[str, str] | None = None) -> str:
    if not text:
        return text
    environment = os.environ if environment is None else environment
    secrets = {
        value
        for name, value in environment.items()
        if any(word in name.upper() for word in _SECRET_NAMES) and len(value.strip()) >= 8
    }
    for value in sorted(secrets, key=len, reverse=True):
        text = text.replace(value, HIDDEN)
    for pattern in _PATTERNS:
        text = pattern.sub(HIDDEN, text)
    text = _LABELLED.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)
    text = _OTP.sub(lambda m: f"{m.group(1)}{m.group(2)}{HIDDEN}", text)

    def card(found: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", found.group(0))
        return HIDDEN if 13 <= len(digits) <= 19 and _luhn(digits) else found.group(0)

    return _CARD.sub(card, text)
