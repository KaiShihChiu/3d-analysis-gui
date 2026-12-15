"""Splitter (a paned window whose sash place is remembered) and Collapsible (a panel with a header
that folds it away)."""
import tkinter as tk
from tkinter import ttk
from typing import Any, List, Optional

from semlab.ui import theme


class Splitter(ttk.Panedwindow):
    """Remembers its sash places as fractions of its size under `splitters.<name>` in `settings`
    (a JsonSettings). `default` holds the fractions to use the first time."""

    def __init__(self, master: Any, name: str, settings: Any = None, orient: str = "horizontal",
                 default: Optional[List[float]] = None, **kw: Any) -> None:
        super(Splitter, self).__init__(master, orient=orient, **kw)
        self.name = name
        self.settings = settings
        self.default = list(default or [0.3])
        self._restored = False
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<ButtonRelease-1>", lambda e: self.remember(), add="+")

    def _size(self) -> int:
        return self.winfo_width() if str(self.cget("orient")) == "horizontal" else self.winfo_height()

    def fractions(self) -> List[float]:
        size = max(1, self._size())
        out = []
        for i in range(len(self.panes()) - 1):
            out.append(round(self.sashpos(i) / float(size), 4))
        return out

    def _on_configure(self, e: Any) -> None:
        if self._restored or self._size() < 20 or len(self.panes()) < 2:
            return
        self._restored = True
        fr = self.settings.get("splitters." + self.name) if self.settings is not None else None
        if not isinstance(fr, list) or not fr:
            fr = self.default
        self.restore(fr)

    def restore(self, fractions: List[float]) -> None:
        size = self._size()
        for i, f in enumerate(fractions[:len(self.panes()) - 1]):
            try:
                self.sashpos(i, int(max(0.05, min(0.95, float(f))) * size))
            except (tk.TclError, ValueError):
                pass

    def remember(self) -> None:
        if self.settings is not None and self._restored:
            self.settings.set("splitters." + self.name, self.fractions())


class Collapsible(ttk.Frame):
    """A titled panel; clicking the title folds the body. `body` is the frame to fill."""

    def __init__(self, master: Any, title: str, open: bool = True, **kw: Any) -> None:
        super(Collapsible, self).__init__(master, **kw)
        self.columnconfigure(0, weight=1)
        self._title = title
        self._open = open
        self.toggle_button = ttk.Button(self, style="Link.TButton", command=self.toggle, takefocus=0)
        self.toggle_button.grid(row=0, column=0, sticky="w")
        self.body = ttk.Frame(self, padding=(theme.px(8), theme.px(4), 0, 0))
        self._apply()

    @property
    def is_open(self) -> bool:
        return self._open

    def toggle(self) -> None:
        self._open = not self._open
        self._apply()

    def _apply(self) -> None:
        self.toggle_button.configure(text=("▾  " if self._open else "▸  ") + self._title)
        if self._open:
            self.body.grid(row=1, column=0, sticky="nsew")
            self.rowconfigure(1, weight=1)
        else:
            self.body.grid_remove()
            self.rowconfigure(1, weight=0)
