import unittest

from minerva_agent.infrastructure.windows_hotkey import MOD_NOREPEAT, parse_hotkey


class ParseHotkeyTest(unittest.TestCase):
    def test_turns_the_combo_into_windows_flags_and_key(self) -> None:
        self.assertEqual((MOD_NOREPEAT | 0x0002 | 0x0001, 0x4A), parse_hotkey("ctrl+alt+j"))
        self.assertEqual(
            (MOD_NOREPEAT | 0x0004 | 0x0008, 0x20), parse_hotkey("Win + Shift + Space")
        )

    def test_needs_a_modifier_and_exactly_one_key(self) -> None:
        for combo in ("j", "ctrl+alt", "ctrl+j+k", "ctrl+banana"):
            with self.subTest(combo=combo), self.assertRaises(ValueError):
                parse_hotkey(combo)
