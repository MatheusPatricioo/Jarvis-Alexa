"""A fallback voice with nothing to download: a Windows SAPI voice (Microsoft Maria is pt-BR
and ships with Windows' Portuguese language pack). Flatter than Piper, also on the CPU."""

import importlib
import math
from typing import Any

from minerva_agent.domain.errors import SpeechError
from minerva_agent.domain.speech import SpokenAudio

SAFT_22KHZ_16BIT_MONO = 22
SAMPLE_RATE = 22_050
SPEAK_DEFAULT = 0
# SAPI rates go from -10 to 10; 10 is about three times the normal pace.
RATE_STEPS_PER_TRIPLE = 10


def sapi_rate(speed: float) -> int:
    """A speed factor (1.0 normal, 2.0 twice as fast) as a SAPI rate."""
    rate = round(RATE_STEPS_PER_TRIPLE * math.log(speed) / math.log(3))
    return min(max(rate, -10), 10)


class SapiTextToSpeech:
    def __init__(self, voice_name: str = "Maria", rate: int = 0) -> None:
        self._voice_name = voice_name.lower()
        self._rate = rate

    def synthesize(self, text: str) -> SpokenAudio:
        # COM objects belong to the thread that made them; speech comes from several threads.
        # Untyped, and installed only on Windows: loaded as Any so mypy agrees on every OS.
        comtypes: Any = importlib.import_module("comtypes")
        importlib.import_module("comtypes.client")

        comtypes.CoInitialize()
        try:
            voice: Any = comtypes.client.CreateObject("SAPI.SpVoice")
            for token in voice.GetVoices():
                if self._voice_name in str(token.GetDescription()).lower():
                    voice.Voice = token
                    break
            else:
                raise SpeechError(f"no Windows voice named like {self._voice_name!r}")
            stream: Any = comtypes.client.CreateObject("SAPI.SpMemoryStream")
            audio_format: Any = comtypes.client.CreateObject("SAPI.SpAudioFormat")
            audio_format.Type = SAFT_22KHZ_16BIT_MONO
            stream.Format = audio_format
            voice.AudioOutputStream = stream
            voice.Rate = self._rate
            voice.Speak(text, SPEAK_DEFAULT)
            pcm = bytes(stream.GetData())
        except (OSError, comtypes.COMError) as error:
            raise SpeechError(str(error)) from error
        finally:
            comtypes.CoUninitialize()
        return SpokenAudio(pcm, SAMPLE_RATE)
