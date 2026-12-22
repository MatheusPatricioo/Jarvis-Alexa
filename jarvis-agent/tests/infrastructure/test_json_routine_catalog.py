import tempfile
import unittest
from pathlib import Path

from minerva_agent.domain.routine_step import RoutineStep
from minerva_agent.infrastructure.config import ConfigError
from minerva_agent.infrastructure.json_routine_catalog import JsonRoutineCatalog


class JsonRoutineCatalogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.routines_file = Path(self.temporary_directory.name) / "routines.json"

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_reads_the_steps_of_each_routine(self) -> None:
        self.routines_file.write_text(
            '{"start_game_mode": [{"action": "open_app", "target": "steam"}]}', encoding="utf-8"
        )

        routines = JsonRoutineCatalog.from_file(self.routines_file).routines()

        self.assertEqual({"start_game_mode": [RoutineStep("open_app", "steam")]}, routines)

    def test_step_without_target_has_none(self) -> None:
        self.routines_file.write_text(
            '{"leave_home": [{"action": "lock_computer"}]}', encoding="utf-8"
        )

        routines = JsonRoutineCatalog.from_file(self.routines_file).routines()

        self.assertEqual([RoutineStep("lock_computer")], routines["leave_home"])

    def test_fails_when_routines_file_does_not_exist(self) -> None:
        with self.assertRaisesRegex(ConfigError, "routines file not found"):
            JsonRoutineCatalog.from_file(self.routines_file)

    def test_fails_when_routines_file_is_not_valid_json(self) -> None:
        self.routines_file.write_text("start_game_mode = steam", encoding="utf-8")

        with self.assertRaisesRegex(ConfigError, "not valid JSON"):
            JsonRoutineCatalog.from_file(self.routines_file)

    def test_fails_when_routines_file_is_not_an_object(self) -> None:
        self.routines_file.write_text('["start_game_mode"]', encoding="utf-8")

        with self.assertRaisesRegex(ConfigError, "must map routine names"):
            JsonRoutineCatalog.from_file(self.routines_file)

    def test_fails_when_a_routine_has_no_steps(self) -> None:
        self.routines_file.write_text('{"start_game_mode": []}', encoding="utf-8")

        with self.assertRaisesRegex(ConfigError, "non-empty list"):
            JsonRoutineCatalog.from_file(self.routines_file)

    def test_fails_when_a_step_has_no_action(self) -> None:
        self.routines_file.write_text(
            '{"start_game_mode": [{"target": "steam"}]}', encoding="utf-8"
        )

        with self.assertRaisesRegex(ConfigError, "needs a text 'action'"):
            JsonRoutineCatalog.from_file(self.routines_file)

    def test_fails_when_a_target_is_not_text(self) -> None:
        self.routines_file.write_text(
            '{"start_game_mode": [{"action": "open_app", "target": 7}]}', encoding="utf-8"
        )

        with self.assertRaisesRegex(ConfigError, "optional text 'target'"):
            JsonRoutineCatalog.from_file(self.routines_file)

    def test_the_example_file_is_valid(self) -> None:
        example_file = Path(__file__).parents[2] / "routines.example.json"

        routines = JsonRoutineCatalog.from_file(example_file).routines()

        self.assertEqual({"start_work_setup", "start_game_mode", "arrived_home"}, set(routines))
