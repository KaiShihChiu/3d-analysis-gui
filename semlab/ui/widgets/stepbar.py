"""StepBar: the steps of a piece of work, numbered, left to right in the order of the work (W11-ui-split D-59; W11-ui-recipe
A3).

One fixed-size widget: for each step a mark slot (a check when the step is finished, else blank, always the same width),
the step as a button "1 Place", and a chevron between one step and the next. The step shown is the pressed button; a step
that cannot be entered yet is disabled with the reason in its tooltip, an enabled one has its hint there.
`set_step(key, enabled, reason)` changes one step, `set_done(key, done)` marks a finished one; `on_change(key)` follows a
user's pick. Adding a step is one more `(key, label)` in the list the owner passes.

page_state(): {"value", "steps": [(key, label, enabled, reason)], "shown": {key: button text}, "done": [keys]}
"""
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.widgets.tooltip import Tooltip

DONE_MARK = "✓"
CHEVRON = "›"


class StepBar(ttk.Frame):
    def __init__(self, master: Any, steps: Sequence[Tuple[str, str]], value: Optional[str] = None,
                 on_change: Optional[Callable[[str], None]] = None, hints: Optional[Dict[str, str]] = None,
                 **kw: Any) -> None:
        super(StepBar, self).__init__(master, **kw)
        self.on_change = on_change
        self._labels = dict(steps)
        self._order = [k for k, _l in steps]
        self._reasons = dict((k, "") for k in self._order)       # type: Dict[str, str]
        self._on = dict((k, True) for k in self._order)          # type: Dict[str, bool]
        self._done = dict((k, False) for k in self._order)       # type: Dict[str, bool]
        self._hints = dict(hints or {})
        self._buttons = {}      # type: Dict[str, ttk.Button]
        self._marks = {}        # type: Dict[str, ttk.Label]
        self._value = None      # type: Optional[str]
        P = theme.px
        col = 0
        for i, (key, label) in enumerate(steps):
            if i:
                ttk.Label(self, text=CHEVRON, style="Muted.TLabel").grid(row=0, column=col, padx=(P(3), P(3)))
                col += 1
            mark = ttk.Label(self, text="", width=2, anchor="e", style="Muted.TLabel")
            mark.grid(row=0, column=col)
            self._marks[key] = mark
            col += 1
            b = ttk.Button(self, text="%d %s" % (i + 1, label), style="Seg.TButton", takefocus=0, width=-6,
                           command=lambda k=key: self._pick(k))
            b.grid(row=0, column=col)
            self._buttons[key] = b
            col += 1
            Tooltip(b, lambda e=None, k=key: self.tip_of(k))
        self.set(value if value is not None else (self._order[0] if self._order else None))

    @property
    def value(self) -> Optional[str]:
        return self._value

    def set(self, value: Optional[str]) -> None:
        """The step shown (no on_change)."""
        self._value = value
        for k, b in self._buttons.items():
            b.configure(style="SegOn.TButton" if k == value else "Seg.TButton")

    def _pick(self, key: str) -> None:
        if key == self._value or not self._on.get(key, False):
            return
        self.set(key)
        if self.on_change is not None:
            self.on_change(key)

    def tip_of(self, key: str) -> Optional[str]:
        """What the step's button says on hover: why it is disabled, else its hint."""
        if not self._on.get(key, True):
            return self._reasons.get(key) or None
        done = " (finished)" if self._done.get(key) else ""
        h = self._hints.get(key) or ""
        return (h + done) if h else (done.strip(" ()") or None)

    def set_step(self, key: str, enabled: bool, reason: str = "") -> None:
        if key not in self._on:
            return
        self._on[key] = bool(enabled)
        self._reasons[key] = "" if enabled else str(reason)
        self.set_enabled(key, bool(enabled))

    def set_enabled(self, key: str, enabled: bool) -> None:
        self._buttons[key].state(["!disabled"] if enabled else ["disabled"])

    def set_done(self, key: str, done: bool) -> None:
        if key not in self._done or self._done[key] == bool(done):
            return
        self._done[key] = bool(done)
        self._marks[key].configure(text=DONE_MARK if done else "")

    def is_enabled(self, key: str) -> bool:
        return bool(self._on.get(key, False))

    def done_steps(self) -> List[str]:
        return [k for k in self._order if self._done[k]]

    def page_state(self) -> Dict[str, Any]:
        return {"value": self.value,
                "steps": [(k, self._labels[k], self._on[k], self._reasons[k]) for k in self._order],
                "shown": dict((k, self._buttons[k].cget("text")) for k in self._order),
                "marks": dict((k, self._marks[k].cget("text")) for k in self._order),
                "done": self.done_steps()}
