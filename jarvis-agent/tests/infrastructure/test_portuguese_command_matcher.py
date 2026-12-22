import unittest

from minerva_agent.domain.command import Command
from minerva_agent.domain.phrase import normalize_phrase
from minerva_agent.infrastructure.portuguese_command_matcher import PortugueseCommandMatcher


class PortugueseCommandMatcherTest(unittest.TestCase):
    def setUp(self) -> None:
        self.matcher = PortugueseCommandMatcher(
            app_names=["chrome", "vscode", "steam"], routine_names=["arrived_home"]
        )

    def match(self, spoken: str) -> Command | None:
        return self.matcher.match(normalize_phrase(spoken))

    def test_opens_known_app_without_model(self) -> None:
        self.assertEqual(Command("open_app", target="chrome"), self.match("Abre o Chrome!"))
        self.assertEqual(Command("open_app", target="vscode"), self.match("abrir o VS Code"))

    def test_opens_spoken_domain(self) -> None:
        expected = Command("open_url", target="https://youtube.com")
        self.assertEqual(expected, self.match("abre youtube.com"))
        self.assertEqual(expected, self.match("abre o site youtube ponto com"))

    def test_locks_the_pc(self) -> None:
        self.assertEqual(Command("lock_computer"), self.match("bloqueia o PC"))
        self.assertEqual(Command("lock_computer"), self.match("trava a tela"))

    def test_runs_named_routine(self) -> None:
        self.assertEqual(Command("arrived_home"), self.match("rotina arrived home"))

    def test_unknown_phrases_go_to_the_model(self) -> None:
        for spoken in (
            "abre o spotify",  # app not in the catalog
            "abre o site do youtube",  # no domain: Claude knows the address, the matcher does not
            "rotina modo jogo",  # no such routine
            "que horas são",
            "",
        ):
            with self.subTest(spoken=spoken):
                self.assertIsNone(self.match(spoken))

    def test_hands_piloto_requests_to_pilot_mode(self) -> None:
        self.assertEqual(
            Command("pilot", text="abre o bloco de notas e escreve oi"),
            self.match("Piloto, abre o bloco de notas e escreve oi"),
        )
        self.assertEqual(
            Command("pilot", text="fecha a aba"), self.match("modo piloto fecha a aba")
        )


class ProjectPhrasesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.matcher = PortugueseCommandMatcher(
            app_names=["chrome"],
            routine_names=[],
            project_names=["jarvis-alexa", "capivara-lora-training-pipeline", "video-ia"],
        )

    def match(self, spoken: str) -> Command | None:
        return self.matcher.match(normalize_phrase(spoken))

    def test_task_on_a_named_project_goes_to_the_project_agent(self) -> None:
        spoken = "Abre meus projetos, vê em que etapa tá o Jarvis Alexa e roda os testes"

        command = self.match(spoken)

        self.assertEqual(
            Command("project_task", "jarvis-alexa", text=normalize_phrase(spoken)), command
        )

    def test_a_word_only_one_project_has_is_enough(self) -> None:
        command = self.match("no projeto capivara treina mais uma época")

        self.assertEqual("capivara-lora-training-pipeline", command.target if command else None)

    def test_question_is_answered_locally_with_or_without_a_project(self) -> None:
        named = self.match("Em que etapa está o projeto video ia?")
        any_project = self.match("quais projetos estão parados?")

        self.assertEqual(
            ("project_question", "video-ia"), (named.action, named.target) if named else None
        )
        self.assertEqual(
            ("project_question", None),
            (any_project.action, any_project.target) if any_project else None,
        )

    def test_creating_a_new_project_still_goes_to_the_model(self) -> None:
        self.assertIsNone(self.match("cria um projeto chamado api-loja"))


class InstalledAppsMatcherTest(unittest.TestCase):
    def setUp(self) -> None:
        self.matcher = PortugueseCommandMatcher(
            app_names=["Counter-Strike 2", "FACEIT", "Godot_v4.7", "chrome"],
            routine_names=[],
            project_names=["jarvis-alexa", "capivara-lora-training-pipeline"],
        )

    def match(self, spoken: str) -> Command | None:
        return self.matcher.match(normalize_phrase(spoken))

    def test_an_app_by_the_name_the_owner_says(self) -> None:
        self.assertEqual(Command("open_app", target="Counter-Strike 2"), self.match("abre o CS"))
        self.assertEqual(Command("open_app", target="FACEIT"), self.match("abre o FACEIT"))
        self.assertEqual(Command("open_app", target="Godot_v4.7"), self.match("abre o Godot"))

    def test_an_app_on_a_project_with_the_rest_of_the_phrase(self) -> None:
        rest = "porque eu quero testar uma coisa na capivara"
        self.assertEqual(
            Command("open_app_context", target="Godot_v4.7", text=rest),
            self.match(f"abra o Godot {rest}"),
        )
        self.assertEqual(
            Command("open_app_context", target="chrome", text="no projeto jarvis"),
            self.match("abre o chrome no projeto jarvis"),
        )

    def test_a_project_opens_in_the_editor(self) -> None:
        matcher = PortugueseCommandMatcher(
            lambda: ["phpstorm", "chrome"], [], ["jarvis-alexa"], editor="phpstorm"
        )
        expected = Command("open_app_context", target="phpstorm", text="no projeto jarvis")
        self.assertEqual(expected, matcher.match(normalize_phrase("abre o projeto jarvis")))
        self.assertEqual(
            Command("open_app_context", target="phpstorm", text="no projeto jarvis"),
            matcher.match(normalize_phrase("abre o editor no projeto jarvis")),
        )

    def test_an_app_installed_later_is_known(self) -> None:
        installed = ["chrome"]
        matcher = PortugueseCommandMatcher(lambda: installed, [])
        installed.append("Discord")
        self.assertEqual(Command("open_app", target="Discord"), matcher.match("abre o discord"))

    def test_open_and_do_something_else_goes_to_the_ai_whole(self) -> None:
        self.assertIsNone(self.match("abre o chrome e depois pesquisa capivara"))
