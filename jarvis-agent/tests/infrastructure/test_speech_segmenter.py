import unittest

import numpy as np

from minerva_agent.domain.audio_clip import SAMPLE_RATE, AudioClip
from minerva_agent.infrastructure.speech_segmenter import SpeechSegmenter


def silence(seconds: float) -> bytes:
    return np.zeros(int(SAMPLE_RATE * seconds), dtype="<i2").tobytes()


def tone(seconds: float, amplitude: int = 8000) -> bytes:
    t = np.arange(int(SAMPLE_RATE * seconds)) / SAMPLE_RATE
    return (amplitude * np.sin(2 * np.pi * 220 * t)).astype("<i2").tobytes()


def in_chunks(pcm: bytes, size: int = 1000) -> list[bytes]:
    """Odd chunk sizes, like a network stream."""
    return [pcm[i : i + size] for i in range(0, len(pcm), size)]


class SpeechSegmenterTest(unittest.TestCase):
    def test_cuts_one_clip_per_phrase_between_silences(self) -> None:
        stream = silence(1) + tone(1.0) + silence(1) + tone(0.8) + silence(1)

        clips = list(SpeechSegmenter().clips(in_chunks(stream), "phone"))

        self.assertEqual(2, len(clips))
        self.assertEqual({"phone"}, {clip.source for clip in clips})
        first_seconds = len(clips[0].pcm) / 2 / SAMPLE_RATE
        self.assertGreaterEqual(first_seconds, 1.0)  # the whole phrase, plus pre-roll
        self.assertLess(first_seconds, 2.2)

    def test_drops_clicks_shorter_than_a_word(self) -> None:
        stream = silence(1) + tone(0.1) + silence(1)

        self.assertEqual([], list(SpeechSegmenter().clips(in_chunks(stream), "phone")))

    def test_cuts_endless_noise_at_the_maximum_length(self) -> None:
        stream = tone(5)

        clips = list(SpeechSegmenter(max_clip_s=2).clips(in_chunks(stream), "phone"))

        self.assertEqual(2, len(clips))
        self.assertTrue(all(len(clip.pcm) / 2 / SAMPLE_RATE <= 2.0 for clip in clips))

    def test_reports_speech_start_and_dropped_clicks(self) -> None:
        events: list[str] = []
        segmenter = SpeechSegmenter(
            on_speech_start=lambda: events.append("start"),
            on_speech_dropped=lambda: events.append("dropped"),
        )
        stream = silence(1) + tone(0.1) + silence(1) + tone(1.0) + silence(1)

        clips = list(segmenter.clips(in_chunks(stream), "phone"))

        self.assertEqual(1, len(clips))
        self.assertEqual(["start", "dropped", "start"], events)

    def test_an_open_clip_is_checked_each_second_and_trimmed_when_cut(self) -> None:
        checked: list[float] = []

        def on_partial(clip: AudioClip) -> bool:
            checked.append(len(clip.pcm) / 2 / SAMPLE_RATE)
            return len(checked) == 3  # the owner is heard in the third check

        segmenter = SpeechSegmenter(on_partial=on_partial)
        stream = tone(6.0) + silence(1)  # Minerva's voice, then the owner, with no pause

        clips = list(segmenter.clips(in_chunks(stream), "pc-mic"))

        self.assertGreaterEqual(len(checked), 5)  # every second, not only at the end
        self.assertEqual(1, len(clips))
        # The clip starts at the cut window (2 s before the third second), not at 0 s.
        self.assertLess(len(clips[0].pcm) / 2 / SAMPLE_RATE, 6.0)
        self.assertGreater(len(clips[0].pcm) / 2 / SAMPLE_RATE, 4.0)
