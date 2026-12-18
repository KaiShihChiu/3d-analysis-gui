"""Segmented: a row of mutually exclusive buttons, for view modes."""
from tkinter import ttk
from typing import Any, Callable, Dict, Optional, Sequence, Tuple


class Segmented(ttk.Frame):
    """`options` is a list of `(value, label)`; `on_change(value)` after a user pick."""

    def __init__(self, master: Any, options: Sequence[Tuple[str, str]], value: Optional[str] = None,
                 on_change: Optional[Callable[[str], None]] = None, **kw: Any) -> None:
        super(Segmented, self).__init__(master, **kw)
        self.on_change = on_change
        self._buttons = {}     # type: Dict[str, ttk.Button]
        self._value = None     # type: Optional[str]
        for i, (val, label) in enumerate(options):
            b = ttk.Button(self, text=label, style="Seg.TButton", takefocus=0, width=-6,   # not ttk's 11-char minimum
                           command=lambda v=val: self._pick(v))
            b.grid(row=0, column=i, padx=(0 if i == 0 else 1, 0))
            self._buttons[val] = b
        self.set(value if value is not None else (options[0][0] if options else None))

    @property
    def value(self) -> Optional[str]:
        return self._value

    def set(self, value: Optional[str]) -> None:
        """Select without calling on_change."""
        self._value = value
        for val, b in self._buttons.items():
            b.configure(style="SegOn.TButton" if val == value else "Seg.TButton")

    def _pick(self, value: str) -> None:
        if value == self._value:
            return
        self.set(value)
        if self.on_change is not None:
            self.on_change(value)

    def reflow(self, width: int) -> int:
        """Lay the buttons on as many rows as `width` pixels need (one row when they fit); returns the
        number of rows. A page bar of seven pages does not fit one row of a 1280 window."""
        buttons = list(self._buttons.values())
        rows, row, col, used = 1, 0, 0, 0
        places = []
        for b in buttons:
            w = b.winfo_reqwidth() + 1
            if col and used + w > width:
                row, col, used = row + 1, 0, 0
                rows += 1
            places.append((b, row, col))
            used += w
            col += 1
        if getattr(self, "_places", None) != [(r, c) for _, r, c in places]:
            self._places = [(r, c) for _, r, c in places]
            # D-55 (W7-ui-layout-stable): each row in a frame of its own; in one grid the rows shared their columns'
            # widths, so a row of short buttons over a row of long ones ran past the card ("Stability" at 1280)
            frames = self.__dict__.setdefault("_row_frames", [])
            while len(frames) < rows:
                frames.append(ttk.Frame(self))
            for r, fr in enumerate(frames):
                if r < rows:
                    fr.grid(row=r, column=0, columnspan=len(buttons) + 1, sticky="w", pady=(0 if r == 0 else 1, 0))
                    fr.lower()                 # under the buttons it holds (they are the Segmented's children)
                else:
                    fr.grid_forget()
            for b, r, c in places:
                b.grid(in_=frames[r], row=0, column=c, padx=(0 if c == 0 else 1, 0), pady=0, sticky="ew")
        return rows

    def set_enabled(self, value: str, enabled: bool) -> None:
        self._buttons[value].state(["!disabled"] if enabled else ["disabled"])
