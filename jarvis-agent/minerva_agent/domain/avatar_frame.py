from dataclasses import asdict, dataclass

from minerva_agent.domain.avatar_state import AvatarState

ACTION_STATUSES = ("", "running", "done", "failed")


@dataclass(frozen=True)
class AvatarFrame:
    """Everything the avatar screen draws at one moment: the contract between the Python
    backend and the page (sent over WebSocket as JSON)."""

    state: AvatarState = AvatarState.IDLE
    amplitude: float = 0.0
    """Voice level, 0 (silence) to 1."""
    transcript: str = ""
    """The last phrase addressed to Minerva; phrases for other people never appear."""
    action: str = ""
    action_status: str = ""
    """"" (none yet), running, done or failed."""
    detail: str = ""
    """A reply for the owner, or why the action failed; empty for silent successes."""
    form_level: int = 0
    """The form asked for by voice (1 compact orb .. 4 full presence); 0 lets the preset
    decide. Presentation only: no form grants any action."""
    game_mode: bool = False
    """A game is running: the page swaps WebGL for a light Canvas 2D sphere."""
    loading: float = 1.0
    """Start-up progress, 0 to 1: the page draws Minerva gray until it reaches 1 (ready to
    listen)."""

    def to_json(self) -> dict[str, object]:
        return {"type": "frame", **asdict(self), "state": self.state.value}
