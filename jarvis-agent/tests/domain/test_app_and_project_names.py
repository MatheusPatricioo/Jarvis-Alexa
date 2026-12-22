import unittest

from minerva_agent.domain.app_names import LiveSpokenIndex, spoken_index
from minerva_agent.domain.project_names import has_task, matching_projects

INSTALLED = [
    "Gamers Club Anti-Cheat",
    "Counter-Strike 2",
    "FACEIT",
    "FACEIT AC",
    "PhpStorm 2026.2.3",
    "Steam",
    "Steam VR",
]
PROJECTS = ["capivara-lora-training-pipeline", "jarvis-alexa", "jarvis-old", "Blender"]


class SpokenIndexTest(unittest.TestCase):
    def setUp(self) -> None:
        self.index = spoken_index(INSTALLED)

    def test_short_names_the_owner_says(self) -> None:
        self.assertEqual("Counter-Strike 2", self.index["cs"])
        self.assertEqual("Counter-Strike 2", self.index["cs2"])
        self.assertEqual("PhpStorm 2026.2.3", self.index["phpstorm"])
        self.assertEqual("Gamers Club Anti-Cheat", self.index["gamersclub"])

    def test_a_full_name_beats_an_alias(self) -> None:
        self.assertEqual("FACEIT", self.index["faceit"])
        self.assertEqual("FACEIT AC", self.index["faceitac"])
        self.assertEqual("Steam", self.index["steam"])


class FuzzyFindTest(unittest.TestCase):
    def test_a_name_whisper_cut_short_still_finds_the_app(self) -> None:
        index = LiveSpokenIndex([*INSTALLED, "Spotify", "Discord"])

        self.assertEqual("Spotify", index.find("spotif"))
        self.assertEqual("Discord", index.find("discordi"))
        self.assertEqual("Steam", index.find("steam"))

    def test_short_or_ambiguous_names_are_not_guessed(self) -> None:
        index = LiveSpokenIndex([*INSTALLED, "Spotify"])

        self.assertIsNone(index.find("spot"))
        self.assertIsNone(index.find("chrome"))


class MatchingProjectsTest(unittest.TestCase):
    def test_one_word_of_the_name_is_enough(self) -> None:
        self.assertEqual(
            ["capivara-lora-training-pipeline"],
            matching_projects("testar uma coisa na capivara", PROJECTS),
        )

    def test_a_shared_word_means_the_owner_chooses(self) -> None:
        self.assertEqual(["jarvis-alexa", "jarvis-old"], matching_projects("no jarvis", PROJECTS))

    def test_the_full_name_wins(self) -> None:
        self.assertEqual(["jarvis-alexa"], matching_projects("no jarvis alexa", PROJECTS))

    def test_no_project(self) -> None:
        self.assertEqual([], matching_projects("em tela cheia", PROJECTS))


class HasTaskTest(unittest.TestCase):
    def test_only_where_to_open(self) -> None:
        self.assertFalse(has_task("no projeto jarvis alexa", "jarvis-alexa"))
        self.assertFalse(has_task("na capivara", "capivara-lora-training-pipeline"))

    def test_something_more_to_do(self) -> None:
        self.assertTrue(
            has_task(
                "porque eu quero testar uma coisa na capivara", "capivara-lora-training-pipeline"
            )
        )


if __name__ == "__main__":
    unittest.main()
