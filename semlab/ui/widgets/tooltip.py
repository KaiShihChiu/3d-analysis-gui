"""A tooltip for any widget, and text cut in the middle to a pixel width.

`Tooltip(widget, text_of)`: `text_of(event)` gives the text for the pointer's place (None: no tip).
The tip is a borderless Toplevel made once, through `semlab.ui.background.follow`: in the background
(tests, SEMLAB_BACKGROUND=1) it is cloaked like every other window and never shown.
"""
import tkinter as tk
from tkinter import font as tkfont
from typing import Any, Callable, Optional

from semlab.ui import background, theme

DELAY_MS = 450


def ellipsize_middle(text: str, width_px: int, font: Any = "TkDefaultFont") -> str:
    """`text` cut in its middle ("C:\\data\\…\\sample_data") so that it fits `width_px` pixels."""
    f = tkfont.nametofont(font) if isinstance(font, str) else font
    if width_px <= 0 or f.measure(text) <= width_px:
        return text
    lo, hi = 0, len(text)          # how many characters are kept; binary search: a few Tcl calls
    best = "…"
    while lo <= hi:
        keep = (lo + hi) // 2
        head = (keep + 1) // 2
        tail = keep - head
        s = text[:head] + "…" + (text[len(text) - tail:] if tail else "")
        if f.measure(s) <= width_px:
            best, lo = s, keep + 1
        else:
            hi = keep - 1
    return best


MORE = " … more"


def ellipsize_words(text: str, width_px: int, font: Any = "TkDefaultFont", more: str = MORE) -> str:
    """`text` cut after its last whole word that fits `width_px` with `more` behind it (W3-ui-tabs-f: a
    sentence cut in its middle loses its numbers and says nothing); the whole text when it fits."""
    f = tkfont.nametofont(font) if isinstance(font, str) else font
    if width_px <= 0 or f.measure(text) <= width_px:
        return text
    words = text.split(" ")
    lo, hi, best = 1, len(words), 0       # how many words are kept; binary search
    while lo <= hi:
        k = (lo + hi) // 2
        if f.measure(" ".join(words[:k]).rstrip(",;:- ") + more) <= width_px:
            best, lo = k, k + 1
        else:
            hi = k - 1
    if best == 0:
        return ellipsize_middle(text, width_px, f)
    return " ".join(words[:best]).rstrip(",;:- ") + more


class Tooltip(object):
    def __init__(self, widget: Any, text_of: Callable[[Any], Optional[str]]) -> None:
        self.widget = widget
        self.text_of = text_of
        self.top = None             # type: Any
        self.label = None           # type: Any
        self.in_background = False
        self.text = None            # type: Optional[str]
        self._after = None          # type: Any
        widget.bind("<Motion>", self._motion, add="+")
        # R-94: a bound callback takes e=None (W3-ui-train-facts walk3 c3: one was called without its event)
        widget.bind("<Leave>", lambda e=None: self.hide(), add="+")
        widget.bind("<ButtonPress>", lambda e=None: self.hide(), add="+")

    def _motion(self, e: Any) -> None:
        text = self.text_of(e)
        if text == self.text:
            return
        self.hide()
        self.text = text
        if text:
            x, y = e.x_root, e.y_root
            self._after = self.widget.after(DELAY_MS, lambda: self.show(x, y))

    def show(self, x: int, y: int) -> None:
        self._after = None
        if not self.text:
            return
        if self.top is None:
            top = tk.Toplevel(self.widget)
            top.withdraw()
            top.overrideredirect(True)
            self.in_background = background.follow(top, self.widget, "")
            c = theme.COLORS
            self.label = tk.Label(top, text="", background=c["toast"], foreground=c["toast_text"],
                                  padx=theme.px(6), pady=theme.px(3), justify="left")
            self.label.pack()
            self.top = top
        self.label.configure(text=self.text)
        if not self.in_background:
            self.top.geometry("+%d+%d" % (x + theme.px(12), y + theme.px(16)))
            self.top.deiconify()

    def hide(self) -> None:
        if self._after is not None:
            try:
                self.widget.after_cancel(self._after)
            except (tk.TclError, ValueError):
                pass
            self._after = None
        self.text = None
        if self.top is not None and not self.in_background:
            self.top.withdraw()

    def destroy(self) -> None:
        self.hide()
        if self.top is not None:
            self.top.destroy()
            self.top = None
