import logging
import time
from typing import Any

from minerva_agent.domain.pilot import Screen, ScreenControl
from minerva_agent.infrastructure.windows_input import press_keys, type_unicode

logger = logging.getLogger(__name__)

ACTIONABLE_KINDS = {
    "ButtonControl", "EditControl", "HyperlinkControl", "MenuItemControl", "ListItemControl",
    "TabItemControl", "CheckBoxControl", "RadioButtonControl", "ComboBoxControl",
    "TreeItemControl", "SplitButtonControl", "DocumentControl", "DataItemControl",
}  # fmt: skip
MAX_CONTROLS = 150
MAX_DEPTH = 25
READ_BUDGET_S = 3.0


class UiaDesktop:
    """Reads the active window through Windows UI Automation and acts on it with the real
    mouse and keyboard. One object for both, because a click needs where the last read
    found the control.

    shortcut: controls without a name or an accessibility tree (games, canvases) are
    invisible to it; add a screenshot + vision step if Pilot needs those.
    """

    def __init__(self) -> None:
        self._centers: dict[int, tuple[int, int]] = {}
        self._window_center = (0, 0)

    def read(self) -> Screen:
        import uiautomation as auto  # Windows only; imported when Pilot first runs

        window = auto.GetForegroundControl()
        rect = window.BoundingRectangle
        self._window_center = ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
        self._centers = {}
        controls: list[ScreenControl] = []
        deadline = time.monotonic() + READ_BUDGET_S
        for control, _depth in auto.WalkControl(window, maxDepth=MAX_DEPTH):
            if len(controls) >= MAX_CONTROLS or time.monotonic() > deadline:
                break
            found = self._actionable(control)
            if found is None:
                continue
            name, kind, center, is_password = found
            number = len(controls) + 1
            controls.append(ScreenControl(number, name, kind, is_password))
            self._centers[number] = center
        return Screen(str(window.Name or ""), tuple(controls))

    @staticmethod
    def _actionable(control: Any) -> tuple[str, str, tuple[int, int], bool] | None:
        try:
            if control.ControlTypeName not in ACTIONABLE_KINDS or control.IsOffscreen:
                return None
            box = control.BoundingRectangle
            if box.width() <= 0 or box.height() <= 0:
                return None
            name = str(control.Name or "").strip()[:80]
            if not name and control.ControlTypeName != "EditControl":
                return None
            kind = control.ControlTypeName.removesuffix("Control")
            center = ((box.left + box.right) // 2, (box.top + box.bottom) // 2)
            return name, kind, center, bool(control.IsPassword)
        except Exception:  # a control can vanish while it is read
            logger.debug("skipped a control", exc_info=True)
            return None

    def click(self, control: ScreenControl) -> None:
        import uiautomation as auto

        x, y = self._centers[control.number]
        auto.Click(x, y, waitTime=0.3)

    def type_text(self, control: ScreenControl, text: str) -> None:
        self.click(control)
        type_unicode(text)

    def press(self, keys: str) -> None:
        press_keys(keys)

    def scroll(self, down: bool) -> None:
        import uiautomation as auto

        auto.MoveTo(*self._window_center, moveSpeed=0)
        (auto.WheelDown if down else auto.WheelUp)(wheelTimes=3)
