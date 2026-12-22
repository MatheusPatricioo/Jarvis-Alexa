"""Folders and apps battery: open a user folder, close an app, polite ways to open one."""

import unittest

from minerva_agent.application.confirmation_gate import ConfirmationGate
from minerva_agent.areas.folders_apps import folders_apps_area
from minerva_agent.domain.errors import AppCloseError, UrlOpenError
from tests.battery.harness import APPS, assert_not_silent, build_voice_path
from tests.fakes import DictionaryAppCatalog


class RecordingFolderOpener:
    def __init__(self, error: str | None = None) -> None:
        self.opened: list[str] = []
        self.error = error

    def open(self, folder: str) -> str:
        if self.error:
            raise UrlOpenError(self.error)
        self.opened.append(folder)
        return f"D:/Users/owner/{folder}"


class RecordingAppCloser:
    def __init__(self, error: str | None = None) -> None:
        self.closed: list[tuple[str, bool]] = []
        self.error = error

    def close(self, executable_path: str, force: bool) -> None:
        if self.error:
            raise AppCloseError(self.error)
        self.closed.append((executable_path, force))


class FixedConfirmer:
    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.questions: list[str] = []

    def confirm(self, question: str) -> bool:
        self.questions.append(question)
        return self.answer


FOLDER_PHRASES = {
    "abre a pasta downloads": "downloads",
    "abre a pasta download": "downloads",
    "abra a pasta de downloads": "downloads",
    "abrir a pasta documentos": "documents",
    "abre minha pasta de downloads": "downloads",
    "abre a minha pasta de imagens": "pictures",
    "abre a pasta dos meus documentos": "documents",
    "Abre a pasta Área de Trabalho.": "desktop",
    "abre a área de trabalho": "desktop",
    "abre a pasta fotos": "pictures",
    "abre as fotos": "pictures",
    "abre a pasta de música": "music",
    "abre a pasta vídeos": "videos",
    "abre os meus documentos": "documents",
    "pode abrir a pasta de downloads pra mim": "downloads",
    "abre a pasta downloads por favor": "downloads",
}

OPEN_APP_PHRASES = {
    "abre o chrome": "C:/chrome.exe",
    "abrir spotify": "C:/spotify.exe",
    "inicia o spotify": "C:/spotify.exe",
    "inicie o chrome": "C:/chrome.exe",
    "executa o vs code": "C:/code.exe",
    "execute o chrome": "C:/chrome.exe",
    "pode abrir o spotify pra mim": "C:/spotify.exe",
    "você pode abrir o chrome por favor": "C:/chrome.exe",
    "por favor abre o chrome": "C:/chrome.exe",
    "abriu o spotify": "C:/spotify.exe",  # Whisper's "abre"
}

CLOSE_PHRASES = {
    "fecha o spotify": ("C:/spotify.exe", False),
    "fechar o chrome": ("C:/chrome.exe", False),
    "feche o Chrome.": ("C:/chrome.exe", False),
    "encerra o vs code": ("C:/code.exe", False),
    "pode fechar o spotify pra mim": ("C:/spotify.exe", False),
    "mata o chrome": ("C:/chrome.exe", True),
    "fecha o chrome à força": ("C:/chrome.exe", True),
    "força o fechamento do spotify": ("C:/spotify.exe", True),
}


class FoldersAppsBatteryTest(unittest.TestCase):
    def setUp(self) -> None:
        self.build(confirm=True)

    def build(
        self, confirm: bool, folder_error: str | None = None, close_error: str | None = None
    ) -> None:
        self.folders = RecordingFolderOpener(folder_error)
        self.closer = RecordingAppCloser(close_error)
        self.confirmer = FixedConfirmer(confirm)
        area = folders_apps_area(
            DictionaryAppCatalog(APPS),
            list(APPS),
            ConfirmationGate(self.confirmer),
            self.folders,
            self.closer,
        )
        self.path = build_voice_path(areas=[area])

    def test_folder_phrases_open_without_ai(self) -> None:
        for phrase, folder in FOLDER_PHRASES.items():
            with self.subTest(phrase):
                self.folders.opened.clear()
                outcome = self.path.say(phrase)

                self.assertEqual("done", outcome.result.status if outcome else None)
                self.assertEqual([folder], self.folders.opened)
                self.assertFalse(self.path.asked_ai)

    def test_app_phrase_variants_open_without_ai(self) -> None:
        for phrase, executable in OPEN_APP_PHRASES.items():
            with self.subTest(phrase):
                self.path.launcher.launched_paths.clear()
                outcome = self.path.say(phrase)

                self.assertEqual("done", outcome.result.status if outcome else None)
                self.assertEqual([executable], self.path.launcher.launched_paths)
                self.assertFalse(self.path.asked_ai)

    def test_close_phrases_without_ai(self) -> None:
        for phrase, closed in CLOSE_PHRASES.items():
            with self.subTest(phrase):
                self.closer.closed.clear()
                outcome = self.path.say(phrase)

                self.assertEqual("done", outcome.result.status if outcome else None)
                self.assertEqual([closed], self.closer.closed)
                self.assertFalse(self.path.asked_ai)

    def test_every_close_asks_first_without_exception(self) -> None:
        for phrase in CLOSE_PHRASES:
            with self.subTest(phrase):
                self.confirmer.questions.clear()
                self.path.say(phrase)

                self.assertEqual(1, len(self.confirmer.questions))
                self.assertIn("Confirma?", self.confirmer.questions[0])

    def test_a_no_closes_nothing_and_says_so(self) -> None:
        self.build(confirm=False)
        for phrase in CLOSE_PHRASES:
            with self.subTest(phrase):
                outcome = self.path.say(phrase)

                self.assertEqual([], self.closer.closed)
                self.assertEqual("done", outcome.result.status if outcome else None)
        self.assertIn("Tudo bem, não fechei o chrome.", self.path.notices.messages)

    def test_ai_can_pick_the_folder(self) -> None:
        outcome = self.path.say(
            "me mostra onde ficam os arquivos que eu baixei",
            model_reply='{"action": "open_folder", "target": "downloads"}',
        )

        self.assertTrue(self.path.asked_ai)
        self.assertEqual("done", outcome.result.status if outcome else None)
        self.assertEqual(["downloads"], self.folders.opened)

    def test_ai_can_close_a_known_app_but_not_invent_one(self) -> None:
        self.path.say(
            "tira o spotify da minha frente",
            model_reply='{"action": "close_app", "target": "spotify"}',
        )
        self.assertEqual([("C:/spotify.exe", False)], self.closer.closed)

        outcome = self.path.say(
            "fecha aquele programa", model_reply='{"action": "close_app", "target": "notepad"}'
        )
        assert_not_silent(outcome, self.path.notices)
        self.assertEqual(1, len(self.closer.closed))

    def test_ai_cannot_force_close(self) -> None:
        outcome = self.path.say(
            "derruba o chrome", model_reply='{"action": "force_close_app", "target": "chrome"}'
        )

        assert_not_silent(outcome, self.path.notices)
        self.assertEqual([], self.closer.closed)

    def test_unknown_app_to_close_goes_to_ai_never_silent(self) -> None:
        outcome = self.path.say("fecha o photoshop")

        self.assertTrue(self.path.asked_ai)
        assert_not_silent(outcome, self.path.notices)
        self.assertEqual([], self.closer.closed)

    def test_folder_failure_is_shown(self) -> None:
        self.build(confirm=True, folder_error="o Windows não achou a pasta")

        outcome = self.path.say("abre a pasta downloads")

        assert_not_silent(outcome, self.path.notices)
        self.assertIn("downloads", self.path.notices.messages[0])

    def test_app_not_running_is_shown(self) -> None:
        self.build(confirm=True, close_error="ele não está aberto")

        outcome = self.path.say("fecha o spotify")

        assert_not_silent(outcome, self.path.notices)
        self.assertIn("não está aberto", self.path.notices.messages[0])

    def test_play_music_is_not_the_music_folder(self) -> None:
        self.path.say("liga a música")

        self.assertTrue(self.path.asked_ai)
        self.assertEqual([], self.folders.opened)

    def test_unknown_folder_is_not_guessed(self) -> None:
        outcome = self.path.say("abre a pasta secreta")

        self.assertTrue(self.path.asked_ai)
        assert_not_silent(outcome, self.path.notices)
        self.assertEqual([], self.folders.opened)
