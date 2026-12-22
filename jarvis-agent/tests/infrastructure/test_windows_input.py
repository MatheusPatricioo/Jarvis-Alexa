import unittest

from minerva_agent.infrastructure.windows_input import parse_keys


class ParseKeysTest(unittest.TestCase):
    def test_turns_key_names_into_virtual_key_codes(self) -> None:
        self.assertEqual([0x11, 0x54], parse_keys("ctrl+t"))
        self.assertEqual([0x11, 0x10, 0x2E], parse_keys("Ctrl + Shift + Delete"))
        self.assertEqual([0x0D], parse_keys("enter"))
        self.assertEqual([0x12, 0x73], parse_keys("alt+f4"))

    def test_refuses_unknown_keys(self) -> None:
        for keys in ("", "ctrl+banana", "ç"):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                parse_keys(keys)
