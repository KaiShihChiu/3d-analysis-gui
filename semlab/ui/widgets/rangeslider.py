"""RangeSlider: a two-ended slider on a canvas (the viewer's contrast, ui.md 7).

`on_change(lo, hi)` is called while a handle is dragged (the owner debounces the work it starts);
`set(lo, hi)` moves the handles without calling it. Values lie in [`low`, `high`].
"""
import tkinter as tk
from typing import Any, Callable, Optional, Tuple

from semlab.ui import theme

TRACK = "#d1d5db"
SPAN = "#2563eb"
HANDLE = "#1f2937"


class RangeSlider(tk.Canvas):
    def __init__(self, master: Any, low: float = 0.0, high: float = 100.0, lo: float = 1.0, hi: float = 99.0,
                 on_change: Optional[Callable[[float, float], None]] = None, width: int = 160, **kw: Any) -> None:
        kw.setdefault("height", theme.px(18))
        kw.setdefault("highlightthickness", 0)
        kw.setdefault("borderwidth", 0)
        kw.setdefault("background", "white")
        super(RangeSlider, self).__init__(master, width=width, **kw)
        self.low, self.high = float(low), float(high)
        self.lo, self.hi = float(lo), float(hi)
        self.on_change = on_change
        self._drag = None           # type: Optional[str]
        r = theme.px(5)
        self._track = self.create_line(0, 0, 0, 0, fill=TRACK, width=theme.px(3))
        self._span = self.create_line(0, 0, 0, 0, fill=SPAN, width=theme.px(3))
        self._h_lo = self.create_oval(0, 0, 2 * r, 2 * r, fill=HANDLE, outline="")
        self._h_hi = self.create_oval(0, 0, 2 * r, 2 * r, fill=HANDLE, outline="")
        self.bind("<Configure>", lambda e: self._draw(), add="+")
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))

    def _ends(self) -> Tuple[float, float]:
        pad = theme.px(7)
        return pad, max(pad + 1, self.winfo_width() - pad)

    def _x(self, v: float) -> float:
        a, b = self._ends()
        return a + (b - a) * (v - self.low) / max(1e-12, self.high - self.low)

    def _v(self, x: float) -> float:
        a, b = self._ends()
        return self.low + (self.high - self.low) * min(1.0, max(0.0, (x - a) / max(1e-12, b - a)))

    def _draw(self) -> None:
        a, b = self._ends()
        y = self.winfo_height() / 2.0
        r = theme.px(5)
        self.coords(self._track, a, y, b, y)
        x0, x1 = self._x(self.lo), self._x(self.hi)
        self.coords(self._span, x0, y, x1, y)
        self.coords(self._h_lo, x0 - r, y - r, x0 + r, y + r)
        self.coords(self._h_hi, x1 - r, y - r, x1 + r, y + r)

    def set(self, lo: float, hi: float) -> None:
        self.lo, self.hi = float(lo), float(hi)
        self._draw()

    def values(self) -> Tuple[float, float]:
        return self.lo, self.hi

    def _press(self, e: Any) -> None:
        self._drag = "lo" if abs(e.x - self._x(self.lo)) <= abs(e.x - self._x(self.hi)) else "hi"
        self._motion(e)

    def _motion(self, e: Any) -> None:
        if self._drag is None:
            return
        v = round(self._v(e.x), 1)
        gap = (self.high - self.low) / 100.0
        if self._drag == "lo":
            self.lo = min(v, self.hi - gap)
        else:
            self.hi = max(v, self.lo + gap)
        self._draw()
        if self.on_change:
            self.on_change(self.lo, self.hi)
