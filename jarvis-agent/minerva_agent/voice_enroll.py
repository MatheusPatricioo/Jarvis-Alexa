"""Enrolls the owner's voice (the voiceprint Minerva compares every command with).

    python -m minerva_agent.voice_enroll          record the sentences and save the voiceprint
    python -m minerva_agent.voice_enroll --test   speak (or play a video) and see the score

Or double-click Cadastrar-voz.cmd.
"""

import argparse
import os
import sys

from dotenv import load_dotenv

from minerva_agent.application.speaker_gate import SpeakerGate
from minerva_agent.application.voice_enrollment import enroll
from minerva_agent.domain.audio_clip import SAMPLE_RATE, AudioClip
from minerva_agent.domain.errors import SpeakerCheckError
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.json_voiceprint_store import JsonVoiceprintStore
from minerva_agent.infrastructure.sherpa_voice_embedder import SherpaVoiceEmbedder
from minerva_agent.infrastructure.voice_config import load_speaker_settings

SAMPLE_SECONDS = 5
TEST_SECONDS = 3
SENTENCES = (
    "Minerva, abre o Chrome e coloca uma música calma.",
    "Hoje eu quero terminar o projeto antes do almoço.",
    "Minerva, em que etapa está o projeto da capivara?",
    "O tempo amanhã vai ficar nublado com chance de chuva.",
    "Minerva, bloqueia o computador que eu já volto.",
    "Um, dois, três, quatro, cinco, seis, sete, oito, nove, dez.",
)


def record(seconds: float, device: str | int | None) -> AudioClip:
    import sounddevice  # needs PortAudio: only imported when recording

    frames = sounddevice.rec(
        int(seconds * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="int16", device=device
    )
    sounddevice.wait()
    return AudioClip(frames.tobytes(), "enroll")


def microphone() -> str | int | None:
    """The first of VOICE_MICROPHONES: the one Minerva listens with."""
    first = os.environ.get("VOICE_MICROPHONES", "default").split(",")[0].strip()
    if first in ("", "default"):
        return None
    return int(first) if first.isdigit() else first


def run_enrollment(embedder: SherpaVoiceEmbedder, store: JsonVoiceprintStore) -> None:
    print("Cadastro da voz. Fale no seu tom normal, no lugar onde você costuma ficar.")
    print(f"Serão {len(SENTENCES)} frases, {SAMPLE_SECONDS} s cada.\n")
    samples = []
    for number, sentence in enumerate(SENTENCES, start=1):
        input(f"[{number}/{len(SENTENCES)}] Aperte Enter e leia: {sentence}")
        samples.append(record(SAMPLE_SECONDS, microphone()))
        print("   gravado.")
    enrollment = enroll(samples, embedder)
    store.save(enrollment.voiceprint, len(samples))
    print(f"\nVoz cadastrada em {store.path}.")
    print(f"Concordância entre as gravações (a menor): {enrollment.lowest_agreement:.2f}.")
    print("Se ficou bem baixa, repita o cadastro num lugar mais silencioso.")


def run_test(gate: SpeakerGate, threshold: float) -> None:
    print(f"Teste da voz (limite {threshold:.2f}). Enter grava {TEST_SECONDS} s; q e Enter sai.")
    while input("> ").strip().lower() != "q":
        try:
            score = gate.score(record(TEST_SECONDS, microphone()))
        except SpeakerCheckError as error:
            print(f"   não deu para medir: {error}")
            continue
        verdict = "ACEITA (é você)" if score >= threshold else "RECUSA (outra voz)"
        print(f"   semelhança {score:.2f}: {verdict}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cadastra ou testa a voz do dono da Minerva.")
    parser.add_argument("--test", action="store_true", help="mede a semelhança sem salvar")
    options = parser.parse_args()
    load_dotenv()
    try:
        settings = load_speaker_settings(os.environ)
    except ConfigError as error:
        sys.exit(f"Confira o .env: {error}")
    if settings.model_path is None:
        sys.exit("Ponha SPEAKER_MODEL no .env (veja o .env.example) e rode de novo.")
    embedder = SherpaVoiceEmbedder(settings.model_path)
    store = JsonVoiceprintStore(settings.voiceprint_file)
    if not options.test:
        run_enrollment(embedder, store)
        return
    voiceprint = store.load()
    if voiceprint is None:
        sys.exit("Nenhuma voz cadastrada ainda: rode sem --test primeiro.")
    run_test(SpeakerGate(embedder, voiceprint, settings.threshold), settings.threshold)


if __name__ == "__main__":
    main()
