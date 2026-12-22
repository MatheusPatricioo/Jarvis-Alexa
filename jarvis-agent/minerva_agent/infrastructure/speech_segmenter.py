from collections.abc import Callable, Iterable, Iterator

import numpy as np

from minerva_agent.domain.audio_clip import SAMPLE_RATE, AudioClip

FRAME_MS = 30
FRAME_BYTES = SAMPLE_RATE * FRAME_MS // 1000 * 2
PRE_ROLL_MS = 300


class SpeechSegmenter:
    """Cuts a continuous PCM stream into clips of speech, using loudness only.

    A clip starts on the first loud frame and ends after `silence_ms` of quiet. Clips
    shorter than `min_speech_ms` (a cough, a click) are dropped; clips are cut at
    `max_clip_s` so a TV left on cannot grow one clip forever.
    `on_speech_start` runs on the first loud frame of a clip and `on_speech_dropped` when
    that clip turns out too short to keep, so the avatar can show it is listening;
    `on_level` gets the loudness of every frame inside a clip (and 0 when it ends), so the
    avatar can move with the voice and not with every noise in the room.
    While a clip is still open, `on_partial` gets its last `partial_window_ms` every
    `partial_every_ms`; it answers True when that is the owner talking over Minerva (who is
    then cut off at once), and the clip is trimmed to start there: the part before was
    Minerva's own voice. The clip still ends at the owner's closing silence.
    shortcut: a loudness threshold, not a VAD model; move to Silero VAD if the room is noisy.
    """

    def __init__(
        self,
        threshold: float = 500.0,
        silence_ms: int = 700,
        min_speech_ms: int = 300,
        max_clip_s: int = 15,
        pre_roll_ms: int = PRE_ROLL_MS,
        on_speech_start: Callable[[], None] = lambda: None,
        on_speech_dropped: Callable[[], None] = lambda: None,
        on_level: Callable[[float], None] = lambda rms: None,
        on_partial: Callable[[AudioClip], bool] = lambda clip: False,
        partial_every_ms: int = 1000,
        partial_window_ms: int = 2000,
    ) -> None:
        self._on_partial = on_partial
        self._partial_every = partial_every_ms // FRAME_MS
        self._partial_window = partial_window_ms // FRAME_MS
        self._threshold = threshold
        self._silence_frames = silence_ms // FRAME_MS
        self._min_speech_frames = min_speech_ms // FRAME_MS
        self._max_frames = max_clip_s * 1000 // FRAME_MS
        # Keeps the quiet start of the first word; always at least the loud frame itself.
        self._pre_roll_frames = max(pre_roll_ms // FRAME_MS, 1)
        self._on_speech_start = on_speech_start
        self._on_speech_dropped = on_speech_dropped
        self._on_level = on_level

    def clips(self, chunks: Iterable[bytes], source: str) -> Iterator[AudioClip]:
        pre_roll: list[bytes] = []
        speech: list[bytes] = []
        loud_frames = quiet_run = 0
        for frame in self._frames(chunks):
            rms = self._rms(frame)
            loud = rms >= self._threshold
            if not speech:
                pre_roll = [*pre_roll, frame][-self._pre_roll_frames :]
                if loud:
                    speech, pre_roll, loud_frames, quiet_run = [*pre_roll], [], 1, 0
                    self._on_speech_start()
                continue

            speech.append(frame)
            self._on_level(rms)
            if len(speech) % self._partial_every == 0:
                window = speech[-self._partial_window :]
                if self._on_partial(AudioClip(b"".join(window), source)):
                    speech = window
            loud_frames += loud
            quiet_run = 0 if loud else quiet_run + 1
            if quiet_run >= self._silence_frames or len(speech) >= self._max_frames:
                if loud_frames >= self._min_speech_frames:
                    yield AudioClip(b"".join(speech), source)
                else:
                    self._on_speech_dropped()
                speech, loud_frames, quiet_run = [], 0, 0
                self._on_level(0.0)

    @staticmethod
    def _frames(chunks: Iterable[bytes]) -> Iterator[bytes]:
        """Regroups chunks of any size into whole 30 ms frames."""
        buffer = b""
        for chunk in chunks:
            buffer += chunk
            while len(buffer) >= FRAME_BYTES:
                yield buffer[:FRAME_BYTES]
                buffer = buffer[FRAME_BYTES:]

    @staticmethod
    def _rms(frame: bytes) -> float:
        samples = np.frombuffer(frame, dtype="<i2").astype(np.float32)
        return float(np.sqrt(np.mean(samples * samples)))
