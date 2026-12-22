"""Minerva's voice from a local VoiceStudio (https://github.com/debpalash/VoiceStudio).

VoiceStudio runs as its own app; Minerva only calls its OpenAI-compatible endpoint
POST /v1/audio/speech on this PC, so none of its code (AGPL-3.0) is copied here.
"pcm" replies are raw 24 kHz 16-bit little-endian mono, the format the player takes.
"""

import http.client
import json
from urllib.parse import urlsplit

from minerva_agent.domain.errors import SpeechError
from minerva_agent.domain.speech import SpokenAudio
from minerva_agent.infrastructure.ollama_model import Send, post_json

SAMPLE_RATE = 24000
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
DEFAULT_URL = "http://127.0.0.1:3900"
# A reply is a sentence or two; past this the GPU is busy and the fallback voice speaks.
DEFAULT_TIMEOUT_S = 8.0


def check_local_url(url: str) -> str:
    """Only a VoiceStudio on this PC: what Minerva says never leaves the machine."""
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname not in LOCAL_HOSTS:
        raise ValueError(f"VoiceStudio must run on this PC (http://127.0.0.1:port), not {url!r}")
    return url.rstrip("/")


class VoiceStudioTextToSpeech:
    def __init__(
        self,
        url: str,
        voice: str,
        model: str,
        speed: float = 1.0,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        send: Send = post_json,
    ) -> None:
        self._speech_url = check_local_url(url) + "/v1/audio/speech"
        self._voice = voice
        self._model = model
        self._speed = speed
        self._timeout_s = timeout_s
        self._send = send

    def synthesize(self, text: str) -> SpokenAudio:
        body = json.dumps(
            {
                "model": self._model,
                "input": text,
                "voice": self._voice,
                "response_format": "pcm",
                "speed": self._speed,
                "language": "pt",
            }
        ).encode("utf-8")
        try:
            pcm = self._send(self._speech_url, body, self._timeout_s)
        except (OSError, http.client.HTTPException) as error:
            raise SpeechError(f"VoiceStudio did not answer: {error}") from error
        if len(pcm) < 2:
            raise SpeechError(f"VoiceStudio made no sound for {text!r}")
        return SpokenAudio(pcm[: len(pcm) // 2 * 2], SAMPLE_RATE)
