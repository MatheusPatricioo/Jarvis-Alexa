from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Routine:
    """A fixed command: one action on the PC and what Jarvis says when it is sent."""

    action: str
    confirmation: str


START_WORK_SETUP = Routine("start_work_setup", "Modo trabalho. Abrindo tudo no PC.")
START_GAME_MODE = Routine("start_game_mode", "Modo jogo. Fechando o trabalho e abrindo a Steam.")
LOCK_COMPUTER = Routine("lock_computer", "Bloqueando o PC.")
ARRIVED_HOME = Routine("arrived_home", "Bem-vindo de volta, papai. Já estou preparando tudo.")
