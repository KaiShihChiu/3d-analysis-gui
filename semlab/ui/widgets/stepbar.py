"""StepBar: the steps of a piece of work, left to right in the order of the work (W11-ui-split, D-59).

A `Segmented` whose steps can each be unavailable: a step that cannot be entered yet is shown, disabled, with the reason in
its tooltip; an enabled one has its hint there. `set_step(key, enabled, reason)` changes one step; `on_change(key)` follows
a user's pick. Adding a step is one more `(key, label)` in the list the owner passes.

page_state(): {"value", "steps": [(key, label, enabled, reason)]}
"""
from typing import Any, Callable, Dict, Optional, Sequence, Tuple

from semlab.ui.widgets.segmented import Segmented
from semlab.ui.widgets.tooltip import Tooltip


class StepBar(Segmented):
    def __init__(self, master: Any, steps: Sequence[Tuple[str, str]], value: Optional[str] = None,
                 on_change: Optional[Callable[[str], None]] = None, hints: Optional[Dict[str, str]] = None,
                 **kw: Any) -> None:
        super(StepBar, self).__init__(master, steps, value=value, on_change=on_change, **kw)
        self._labels = dict(steps)
        self._order = [k for k, _l in steps]
        self._reasons = dict((k, "") for k in self._order)       # type: Dict[str, str]
        self._on = dict((k, True) for k in self._order)          # type: Dict[str, bool]
        self._hints = dict(hints or {})
        for key, btn in self._buttons.items():
            Tooltip(btn, lambda e=None, k=key: self.tip_of(k))

    def tip_of(self, key: str) -> Optional[str]:
        """What the step's button says on hover: why it is disabled, else its hint."""
        if not self._on.get(key, True):
            return self._reasons.get(key) or None
        return self._hints.get(key) or None

    def set_step(self, key: str, enabled: bool, reason: str = "") -> None:
        if key not in self._on:
            return
        self._on[key] = bool(enabled)
        self._reasons[key] = "" if enabled else str(reason)
        self.set_enabled(key, bool(enabled))

    def is_enabled(self, key: str) -> bool:
        return bool(self._on.get(key, False))

    def page_state(self) -> Dict[str, Any]:
        return {"value": self.value,
                "steps": [(k, self._labels[k], self._on[k], self._reasons[k]) for k in self._order]}
