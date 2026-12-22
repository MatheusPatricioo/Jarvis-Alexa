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

    def test_a_failed_check_changes_nothing(self) -> None:
        events: list[str] = []

        def broken() -> bool:
            raise OSError("snapshot failed")

        GameWatcher(lambda: events.append("opened"), lambda: None, broken).check()

        self.assertEqual([], events)
