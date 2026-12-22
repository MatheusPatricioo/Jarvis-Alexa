"""The volume and terminal adapters with the OS faked: nothing is pressed or started."""

import unittest

from minerva_agent.infrastructure.windows_terminal import (
    CREATE_NEW_CONSOLE,
    CREATE_NO_WINDOW,
    WindowsTerminal,
)
from minerva_agent.infrastructure.windows_volume import (
    VK_VOLUME_DOWN,
    VK_VOLUME_MUTE,
    VK_VOLUME_UP,
    WindowsMediaKeyVolume,
)


class WindowsMediaKeyVolumeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.keys: list[int] = []
        self.volume = WindowsMediaKeyVolume(self.keys.append)

    def test_level_goes_to_zero_then_up_in_two_percent_steps(self) -> None:
        self.volume.set_level(30)

        self.assertEqual([VK_VOLUME_DOWN] * 50 + [VK_VOLUME_UP] * 15, self.keys)

    def test_mute_unmutes_first_so_the_toggle_always_mutes(self) -> None:
        self.volume.mute()

        self.assertEqual([VK_VOLUME_UP, VK_VOLUME_DOWN, VK_VOLUME_MUTE], self.keys)


class WindowsTerminalTest(unittest.TestCase):
    def setUp(self) -> None:
        self.started: list[tuple[list[str], int]] = []

    def terminal(self, wt: str | None) -> WindowsTerminal:
        return WindowsTerminal(lambda args, flags: self.started.append((args, flags)), lambda _: wt)

    def test_opens_windows_terminal_when_installed_else_powershell(self) -> None:
        self.terminal("C:/wt.exe").open(elevated=False)
        self.terminal(None).open(elevated=False)

        self.assertEqual(
            [(["C:/wt.exe"], CREATE_NEW_CONSOLE), (["powershell.exe"], CREATE_NEW_CONSOLE)],
            self.started,
        )

    def test_runs_a_command_in_a_window_that_stays_open(self) -> None:
        self.terminal(None).run("ipconfig", elevated=False)

        self.assertEqual(
            [(["powershell.exe", "-NoExit", "-Command", "ipconfig"], CREATE_NEW_CONSOLE)],
            self.started,
        )

    def test_elevated_goes_through_runas_with_quotes_escaped(self) -> None:
        self.terminal(None).run("echo 'oi'", elevated=True)

        args, flags = self.started[0]
        self.assertEqual(CREATE_NO_WINDOW, flags)
        self.assertEqual(
            "Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoExit','-Command',"
            "'echo ''oi'''",
            args[-1],
        )
