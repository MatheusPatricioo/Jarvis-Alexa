import unittest

from minerva_agent.infrastructure.game_watcher import GameWatcher


class GameWatcherTest(unittest.TestCase):
    def test_reports_the_start_state_then_only_changes(self) -> None:
        states = iter([False, False, True, True, False])
        events: list[str] = []
        watcher = GameWatcher(
            lambda: events.append("opened"), lambda: events.append("closed"), lambda: next(states)
        )

        for _ in range(5):
            watcher.check()

        self.assertEqual(["closed", "opened", "closed"], events)

    def test_while_gaming_runs_on_every_check_of_a_running_game(self) -> None:
        states = iter([True, True, True, False, False])
        ticks: list[str] = []
        watcher = GameWatcher(lambda: None, lambda: None, lambda: next(states), while_gaming=lambda: ticks.append("tick"))

        for _ in range(5):
            watcher.check()

        self.assertEqual(["tick", "tick"], ticks)

    def test_a_failed_check_changes_nothing(self) -> None:
        events: list[str] = []

        def broken() -> bool:
            raise OSError("snapshot failed")

        GameWatcher(lambda: events.append("opened"), lambda: None, broken).check()

        self.assertEqual([], events)
