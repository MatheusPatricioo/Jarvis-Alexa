from __future__ import annotations

from xml.sax.saxutils import escape


def to_ssml(text: str, voice_name: str) -> str:
    """Wraps the reply in a Polly pt-BR voice, so Jarvis does not sound like Alexa."""
    return f'<speak><voice name="{escape(voice_name)}">{escape(text)}</voice></speak>'
