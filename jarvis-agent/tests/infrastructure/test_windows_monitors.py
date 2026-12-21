import unittest

from jarvis_agent.infrastructure.windows_monitors import Monitor, Rect, pick_monitor, window_rect

MAIN = Monitor(1, Rect(0, 0, 2560, 1440), Rect(0, 0, 2560, 1392), primary=True)
SIDE = Monitor(2, Rect(2560, 0, 4480, 1080), Rect(2560, 0, 4480, 1040), primary=False)


class MonitorsTest(unittest.TestCase):
    def test_picks_the_wanted_monitor_or_falls_back_to_the_primary(self) -> None:
        self.assertEqual(SIDE, pick_monitor([MAIN, SIDE], 2))
        self.assertEqual(MAIN, pick_monitor([MAIN], 2))
        self.assertIsNone(pick_monitor([], 2))

    def test_cinema_covers_the_whole_monitor_including_the_taskbar(self) -> None:
        self.assertEqual(SIDE.area, window_rect(SIDE, "cinema"))

    def test_focus_is_a_small_card_above_the_taskbar(self) -> None:
        rect = window_rect(SIDE, "focus")

        self.assertEqual((380, 440), (rect.width, rect.height))
        self.assertEqual(SIDE.work_area.right - 24, rect.right)
        self.assertEqual(SIDE.work_area.bottom - 24, rect.bottom)
