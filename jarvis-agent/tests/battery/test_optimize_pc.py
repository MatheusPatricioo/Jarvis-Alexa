import os
import struct
import tempfile
import time
import unittest
from pathlib import Path

from minerva_agent.application.actions.optimize_pc import CleanupSize, spoken_size
from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.areas.system import build_system_area
from minerva_agent.infrastructure.windows_pc_cleaner import FILETIME_TO_UNIX_S, WindowsPcCleaner
from tests.battery.harness import VoicePath, assert_not_silent, build_voice_path

GB = 1024**3


class FakeCleaner:
    def __init__(self, size: CleanupSize, error: OSError | None = None) -> None:
        self.size = size
        self.error = error
        self.cleaned = 0

    def measure(self) -> CleanupSize:
        if self.error:
            raise self.error
        return self.size

    def clean(self) -> int:
        self.cleaned += 1
        return self.size.total_bytes


class AnswerConfirmer:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answer


class OptimizePcBatteryTest(unittest.TestCase):
    def build(
        self, answer: bool = True, size: CleanupSize | None = None, error: OSError | None = None
    ) -> VoicePath:
        self.cleaner = FakeCleaner(size or CleanupSize(int(1.5 * GB), 200 * 1024**2, 12), error)
        self.confirmer = AnswerConfirmer(answer)
        area = build_system_area({}, ConfirmationGate(self.confirmer), cleaner=self.cleaner)
        return build_voice_path(areas=[area])

    def test_phrases_ask_then_clean_without_ai(self) -> None:
        for phrase in (
            "otimizar o PC",
            "otimiza o computador",
            "limpa o pc",
            "faz uma limpeza no computador",
            "limpa os arquivos temporários",
            "esvazia a lixeira",
        ):
            with self.subTest(phrase):
                path = self.build()
                outcome = path.say(phrase)
                assert_not_silent(outcome, path.notices)
                assert outcome is not None
                self.assertFalse(path.asked_ai)
                self.assertEqual(1, self.cleaner.cleaned)
                self.assertIn("1,5 GB", self.confirmer.questions[0])
                self.assertIn("12 itens", self.confirmer.questions[0])
                self.assertEqual("Pronto, liberei 1,7 GB.", outcome.result.detail)

    def test_no_deletes_nothing(self) -> None:
        path = self.build(answer=False)
        outcome = path.say("otimizar o pc")
        assert outcome is not None
        self.assertEqual(0, self.cleaner.cleaned)
        self.assertEqual("Tudo bem, não apaguei nada.", outcome.result.detail)

    def test_already_clean_does_not_ask(self) -> None:
        path = self.build(size=CleanupSize(0, 0, 0))
        outcome = path.say("otimizar o pc")
        assert outcome is not None
        self.assertEqual([], self.confirmer.questions)
        self.assertIn("já está limpo", outcome.result.detail)

    def test_measure_error_is_shown(self) -> None:
        path = self.build(error=OSError("acesso negado"))
        assert_not_silent(path.say("otimizar o pc"), path.notices)
        self.assertEqual(0, self.cleaner.cleaned)

    def test_spoken_size(self) -> None:
        self.assertEqual("230 MB", spoken_size(230 * 1024**2))
        self.assertEqual("2,0 GB", spoken_size(2 * GB))


class WindowsPcCleanerTest(unittest.TestCase):
    def test_deletes_only_old_files_and_never_follows_links(self) -> None:
        with tempfile.TemporaryDirectory(dir=os.environ.get("TEMP")) as work:
            temp, outside = Path(work, "temp"), Path(work, "outside")
            (temp / "sub").mkdir(parents=True)
            outside.mkdir()
            old, new = temp / "sub" / "old.tmp", temp / "new.tmp"
            keep = outside / "precious.txt"
            for path in (old, new, keep):
                path.write_bytes(b"x" * 10)
            day_ago = time.time() - 2 * 24 * 3600
            for path in (old, keep):
                os.utime(path, (day_ago, day_ago))
            try:
                (temp / "link").symlink_to(outside, target_is_directory=True)
            except OSError:
                pass  # no symlink rights on this machine: the rest still holds

            # The real recycle bin is the owner's: a test only ever gets a fake one.
            cleaner = WindowsPcCleaner([temp], recycle_bins=[])
            self.assertEqual(10, cleaner.measure().temporary_bytes)
            cleaner.clean()

            self.assertFalse(old.exists())
            self.assertFalse((temp / "sub").exists())
            self.assertTrue(new.exists())
            self.assertTrue(keep.exists())

    def test_empties_only_what_went_to_the_bin_over_a_day_ago(self) -> None:
        with tempfile.TemporaryDirectory(dir=os.environ.get("TEMP")) as work:
            fake_bin = Path(work)
            now = time.time()

            def recycled(name: str, deleted: float, folder: bool) -> tuple[Path, Path]:
                filetime = int((deleted + FILETIME_TO_UNIX_S) * 10_000_000)
                info = fake_bin / f"$I{name}"
                info.write_bytes(struct.pack("<qqq", 2, 7, filetime))
                item = fake_bin / f"$R{name}"
                if folder:
                    (item / "inside").mkdir(parents=True)
                    (item / "inside" / "f.txt").write_bytes(b"x" * 7)
                else:
                    item.write_bytes(b"x" * 7)
                return info, item

            old_info, old_item = recycled("OLD.txt", now - 3 * 24 * 3600, folder=False)
            old_dir_info, old_dir = recycled("DIR", now - 2 * 24 * 3600, folder=True)
            new_info, new_item = recycled("NEW.txt", now - 3600, folder=False)

            cleaner = WindowsPcCleaner([], recycle_bins=[fake_bin])
            size = cleaner.measure()
            freed = cleaner.clean()

            self.assertEqual((14, 2), (size.recycle_bin_bytes, size.recycle_bin_items))
            self.assertEqual(14, freed)
            for path in (old_info, old_item, old_dir_info, old_dir):
                self.assertFalse(path.exists())
            self.assertTrue(new_info.exists())
            self.assertTrue(new_item.exists())
