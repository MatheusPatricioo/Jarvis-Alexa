"""What Pilot never does without asking (pay, delete, send, install) and never does at all
(type a password). Send/install idea: Open Ultron desktop_control (Apache-2.0)."""

import re

from minerva_agent.domain.phrase import normalize_phrase
from minerva_agent.domain.pilot import PilotStep, PilotStepKind, Screen, ScreenControl

PAYMENT_WORDS = (
    r"pagar|pagamento|pague|comprar|compra|checkout|finalizar pedido|fechar pedido|assinar"
    r"|assinatura|cartao|credito|debito|pix|boleto|cvv|pay|payment|buy|purchase|order"
    r"|subscribe|card"
)
LOGIN_WORDS = r"senha|password|passcode|pin|token|codigo de verificacao|2fa"
DELETION_WORDS = (
    r"excluir|exclua|apagar|apague|deletar|delete|remover|remova|remove|lixeira|trash"
    r"|esvaziar|empty|desinstalar|uninstall|formatar|format|limpar tudo|erase"
)
OUTBOUND_WORDS = (
    r"enviar|envie|envia|mandar|mande|manda|send|publicar|publique|postar|poste|post"
    r"|compartilhar|share|responder a todos|reply all|instalar|instale|install|executar|run"
)
RISKY_WORDS = re.compile(
    rf"\b(?:{PAYMENT_WORDS}|{LOGIN_WORDS}|{DELETION_WORDS}|{OUTBOUND_WORDS})\b"
)
CARD_NUMBER = re.compile(r"(?:\d[ -]?){13,19}")
DELETE_KEYS = {"delete", "del", "shift+delete", "shift+del", "ctrl+shift+delete"}
# Closing a window can lose unsaved work.
CLOSE_KEYS = {"alt+f4", "ctrl+w", "ctrl+shift+w", "ctrl+q"}
PASSWORD_REFUSAL = "o piloto nunca digita senha: essa parte é com você"  # noqa: S105 - a reply, not a password


def _is_risky_text(text: str) -> bool:
    return bool(RISKY_WORDS.search(normalize_phrase(text)))


def _describe(control: ScreenControl | None) -> str:
    return f"'{control.name}'" if control and control.name else "um campo sem nome"


def refusal(step: PilotStep, screen: Screen) -> str | None:
    """Why a step must never run, or None: typing into a password field, which Windows
    itself flags."""
    control = screen.control(step.control)
    if step.kind is PilotStepKind.TYPE and control is not None and control.is_password:
        return PASSWORD_REFUSAL
    return None


def confirmation_question(step: PilotStep, screen: Screen) -> str | None:
    """The yes/no question for the user when a step is risky, or None when it is not.

    A step naming a control that is not on the screen is risky too: Pilot cannot tell
    what it would hit.
    """
    control = screen.control(step.control)
    if step.kind is PilotStepKind.CLICK:
        if control is None or _is_risky_text(control.name):
            return f"O piloto quer clicar em {_describe(control)}. Pode?"
    elif step.kind is PilotStepKind.TYPE:
        if (
            control is None
            or control.is_password
            or _is_risky_text(control.name)
            or CARD_NUMBER.search(step.text)
        ):
            return f"O piloto quer digitar em {_describe(control)}. Pode?"
    elif step.kind is PilotStepKind.PRESS and step.text.lower().replace(" ", "") in DELETE_KEYS:
        return f"O piloto quer apertar {step.text}, que apaga. Pode?"
    elif step.kind is PilotStepKind.PRESS and step.text.lower().replace(" ", "") in CLOSE_KEYS:
        return f"O piloto quer apertar {step.text}, que fecha a janela. Pode?"
    return None
