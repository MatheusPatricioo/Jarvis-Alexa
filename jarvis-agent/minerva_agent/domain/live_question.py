"""Which phrases ask about the world as it is now, so a web search helps the answer.
Adapted to Portuguese from Open Ultron's _LIVE_Q and _PERSONAL (Apache-2.0)."""

import re

from minerva_agent.domain.phrase import normalize_phrase

LIVE = re.compile(
    r"\b(?:hoje|agora|ontem|amanha|atual|atualmente|ultim[ao]s?|recente|noticias?|placar"
    r"|resultado|ganhou|venceu|perdeu|preco|custa|cotacao|dolar|euro|bitcoin|eleicao"
    r"|campeonato|rodada|lancamento|lancou|esta semana|este mes|este ano|quem e o|quem e a)\b"
)
# About the owner or his PC: answered here, never searched for on the web.
PERSONAL = re.compile(
    r"\b(?:eu|meu|minha|meus|minhas|me|mim|comigo|voce|seu|sua|lembr\w*|email|e mail"
    r"|computador|pc|tela|arquivo|pasta|app|abre|abrir|fecha|fechar|horas)\b"
)


def is_personal(text: str) -> bool:
    """Talks about the owner or his PC: such text never leaves this PC."""
    return bool(PERSONAL.search(normalize_phrase(text)))


def is_live_question(phrase: str) -> bool:
    text = normalize_phrase(phrase)
    return len(text.split()) >= 2 and bool(LIVE.search(text)) and not PERSONAL.search(text)
