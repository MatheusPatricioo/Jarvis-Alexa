import threading
import time
from collections.abc import Callable
from dataclasses import replace

from minerva_agent.domain.avatar_frame import AvatarFrame
from minerva_agent.domain.avatar_state import AvatarState
from minerva_agent.domain.command_outcome import CommandOutcome

LEVEL_STEP = 0.03
"""Smaller voice-level changes are not worth a message to the screen."""


class AvatarHub:
    """The avatar's live picture: state, voice level, last phrase and current action.

    The voice pipeline writes it (it is the AvatarDisplay and a CommandOutcomeListener);
    screens read it with `wait_change`, which wakes on every change. A reply stays on
    screen for `reply_hold_s` and an error for `error_hold_s` even when idle follows at
    once; while Windows is locked the state is LOCKED whatever else happens.
    """

    def __init__(
        self,
        reply_hold_s: float = 6.0,
        error_hold_s: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._reply_hold_s = reply_hold_s
        self._error_hold_s = error_hold_s
        self._clock = clock
        self._changed = threading.Condition()
        self._frame = AvatarFrame()
        self._version = 0
        self._hold_until = 0.0
        self._locked = False

    # AvatarDisplay
    def show(self, state: AvatarState) -> None:
        with self._changed:
            if self._holding() and state in (AvatarState.IDLE, AvatarState.SPEAKING):
                return
            self._hold_until = 0.0
            if state is AvatarState.SPEAKING:
                self._hold_until = self._clock() + self._reply_hold_s
            self._set(state=state)

    def heard(self, text: str) -> None:
        with self._changed:
            self._hold_until = 0.0
            self._set(transcript=text.strip(), action="", action_status="", detail="")

    def doing(self, action: str) -> None:
        with self._changed:
            self._hold_until = 0.0
            self._set(
                state=AvatarState.EXECUTING, action=action, action_status="running", detail=""
            )

    # CommandOutcomeListener
    def on_outcome(self, outcome: CommandOutcome) -> None:
        result = outcome.result
        failed = result.status == "failed"
        with self._changed:
            self._hold_until = self._clock() + (
                self._error_hold_s if failed else self._reply_hold_s
            )
            self._set(
                state=AvatarState.ERROR if failed else AvatarState.SPEAKING,
                action=outcome.action or "",
                action_status="failed" if failed else "done",
                detail=result.detail if failed or result.shown else "",
            )

    def level(self, amplitude: float) -> None:
        amplitude = min(max(amplitude, 0.0), 1.0)
        with self._changed:
            if abs(amplitude - self._frame.amplitude) < LEVEL_STEP and amplitude > 0:
                return
            self._set(amplitude=round(amplitude, 3))

    def set_locked(self, locked: bool) -> None:
        with self._changed:
            if locked != self._locked:
                self._locked = locked
                self._hold_until = 0.0
                self._set(state=AvatarState.LOCKED if locked else AvatarState.IDLE)

    def set_game_mode(self, gaming: bool) -> None:
        with self._changed:
            self._set(game_mode=gaming)

    def track_loading(self, steps: int) -> Callable[[], None]:
        """Starts the gray start-up picture; each call of the returned function marks one
        of `steps` loads done, and the last one gives Minerva her colors back."""
        done = [0]

        def step_done() -> None:
            with self._changed:
                done[0] += 1
                self._set(loading=round(min(done[0] / steps, 1.0), 3))

        with self._changed:
            self._set(loading=0.0)
        return step_done

    def set_form(self, level: int) -> None:
        """A form asked for by voice, 1 to 4; 0 hands the choice back to the preset."""
        with self._changed:
            self._set(form_level=min(max(level, 0), 4))

    # screens
    def current(self) -> AvatarFrame:
        with self._changed:
            self._expire()
            return self._frame

    def wait_change(self, seen: int, timeout_s: float) -> tuple[int, AvatarFrame]:
        """Blocks until the frame differs from version `seen` (or the timeout passes)."""
        with self._changed:
            self._expire()
            if self._version == seen:
                self._changed.wait(timeout_s)
                self._expire()
            return self._version, self._frame

    def _holding(self) -> bool:
        return self._clock() < self._hold_until

    def _expire(self) -> None:
        if self._hold_until and not self._holding():
            self._hold_until = 0.0
            self._set(state=AvatarState.IDLE)

    def _set(self, **changes: object) -> None:
        if self._locked and "state" in changes:
            changes["state"] = AvatarState.LOCKED
        frame = replace(self._frame, **changes)  # type: ignore[arg-type]
        if frame != self._frame:
            self._frame = frame
            self._version += 1
            self._changed.notify_all()
