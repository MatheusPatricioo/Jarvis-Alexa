from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations

from minerva_agent.application.ports import VoiceEmbedder
from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.domain.voiceprint import Voiceprint, cosine_similarity

MIN_SAMPLES = 3


@dataclass(frozen=True)
class Enrollment:
    voiceprint: Voiceprint
    lowest_agreement: float
    """The least similar pair of samples: low means one recording was noisy or not you."""


def enroll(samples: Sequence[AudioClip], embedder: VoiceEmbedder) -> Enrollment:
    """Averages the owner's recordings into one voiceprint.

    Raises SpeakerCheckError when a recording cannot be embedded, ValueError when there
    are too few.
    """
    if len(samples) < MIN_SAMPLES:
        raise ValueError(f"record at least {MIN_SAMPLES} samples")
    embeddings = [embedder.embed(sample) for sample in samples]
    lowest = min(cosine_similarity(a, b) for a, b in combinations(embeddings, 2))
    return Enrollment(Voiceprint.average(embeddings, embedder.model), lowest)
