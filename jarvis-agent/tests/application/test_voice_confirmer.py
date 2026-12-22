import unittest

from minerva_agent.application.speaker_gate import SpeakerGate
from minerva_agent.application.voice_confirmer import VoiceConfirmer, is_spoken_yes
from minerva_agent.domain.audio_clip import AudioClip
from minerva_agent.domain.voiceprint import Voiceprint
from minerva_agent.infrastructure.merged_audio_sources import MergedClips
from tests.application.test_speaker_gate import OWNER, VIDEO, FakeEmbedder
from tests.battery.harness import RecordingNotifier


class QueuedClips:
    """Clips already waiting (`pending`) and clips said after the question (`answers`)."""

    def __init__(self, answers: list[AudioClip], pending: int = 0) -> None:
        self.pending = pending
        self.answers = answers
        self.timeouts: list[float] = []

    def drop_pending(self) -> int:
        dropped, self.pending = self.pending, 0
        return dropped

    def next_clip(self, timeout_s: float) -> AudioClip | None:
        self.timeouts.append(timeout_s)
        return self.answers.pop(0) if self.answers else None


class TextByClip:
    def __init__(self, texts: dict[bytes, str]) -> None:
        self._texts = texts

    def transcribe(self, clip: AudioClip) -> str:
        return self._texts[clip.pcm]


SAYS_YES = TextByClip({b"owner": "Sim.", b"video": "sim", b"noise": ""})


class VoiceConfirmerTest(unittest.TestCase):
    def confirm(
        self, clips: QueuedClips, speech: TextByClip = SAYS_YES, gate: bool = True
    ) -> tuple[bool, list[str]]:
        notices = RecordingNotifier()
        speaker_gate = (
            SpeakerGate(FakeEmbedder(), Voiceprint((1.0, 0.0), "speaker.onnx"), 0.8)
            if gate
            else None
        )
        confirmer = VoiceConfirmer(clips, speech, notices, speaker_gate, timeout_s=10)
        return confirmer.confirm("apagar a pasta temp"), notices.messages

    def test_yes_from_the_owner_confirms(self) -> None:
        confirmed, notices = self.confirm(QueuedClips([OWNER]))

        self.assertTrue(confirmed)
        self.assertEqual(["confirma, senhor? apagar a pasta temp"], notices)

    def test_a_question_that_already_asks_is_not_asked_twice(self) -> None:
        notices = RecordingNotifier()
        confirmer = VoiceConfirmer(QueuedClips([OWNER]), SAYS_YES, notices, None)

        confirmer.confirm("Fechar o Spotify? Confirma?")

        self.assertEqual(["Fechar o Spotify? Confirma?"], notices.messages)

    def test_yes_in_another_voice_cancels(self) -> None:
        confirmed, notices = self.confirm(QueuedClips([VIDEO, OWNER]))

        self.assertFalse(confirmed)
        self.assertEqual("cancelado", notices[-1])

    def test_no_cancels(self) -> None:
        confirmed, notices = self.confirm(QueuedClips([OWNER]), TextByClip({b"owner": "não"}))

        self.assertFalse(confirmed)
        self.assertEqual("cancelado", notices[-1])

    def test_silence_until_the_timeout_cancels(self) -> None:
        clips = QueuedClips([])

        confirmed, notices = self.confirm(clips)

        self.assertFalse(confirmed)
        self.assertEqual("cancelado", notices[-1])
        self.assertLessEqual(clips.timeouts[0], 10)

    def test_clips_heard_before_the_question_are_not_the_answer(self) -> None:
        clips = QueuedClips([], pending=2)

        confirmed, _ = self.confirm(clips)

        self.assertFalse(confirmed)
        self.assertEqual(0, clips.pending)

    def test_noise_is_skipped_and_the_next_clip_answers(self) -> None:
        noise = AudioClip(b"noise", "pc-mic-1")

        confirmed, _ = self.confirm(QueuedClips([noise, OWNER]), gate=False)

        self.assertTrue(confirmed)


class SpokenYesTest(unittest.TestCase):
    def test_only_a_clear_yes(self) -> None:
        for text in ("sim", "Sim!", "confirmo", "pode", "pode seguir", "Minerva, sim"):
            with self.subTest(text=text):
                self.assertTrue(is_spoken_yes(text))
        for text in ("Sim, pode fechar.", "sim, apaga por favor"):
            with self.subTest(text=text):
                self.assertTrue(is_spoken_yes(text))
        for text in (
            "não",
            "pode não",
            "sim, mas espera",
            "talvez",
            "",
            "não fecha",
            "sim, não apaga",
        ):
            with self.subTest(text=text):
                self.assertFalse(is_spoken_yes(text))

    def test_answers_heard_live_when_closing_cs2(self) -> None:
        # From the log: each of these came back "cancelado" and CS2 stayed open.
        question = "Fechar o Counter-Strike 2? Confirma?"
        for text in ("Confirma", "Fecha o CS2", "Eu confirmo que você fecha o CS2",
                     "Pode fechar o Counter-Strike", "Confirmado", "Ok"):  # fmt: skip
            with self.subTest(text=text):
                self.assertTrue(is_spoken_yes(text, question))

    def test_a_no_stays_a_no_even_inside_the_question(self) -> None:
        question = "Não está salvo. Fechar mesmo assim? Confirma?"
        for text in ("não", "não fecha", "pode não", "espera, não fecha o CS2",
                     "toca uma música", "pode ser depois"):  # fmt: skip
            with self.subTest(text=text):
                self.assertFalse(is_spoken_yes(text, question))


class MergedClipsTest(unittest.TestCase):
    def test_next_clip_reads_the_microphones_and_times_out(self) -> None:
        clip = AudioClip(b"owner", "pc-mic-1")
        clips = MergedClips([lambda: iter([clip])])

        self.assertEqual(clip, clips.next_clip(5.0))
        self.assertIsNone(clips.next_clip(0.01))
