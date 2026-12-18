"""Toasts: a short note for things that finished elsewhere ("2 experiments #1 to #2 saved  Register model...").

W5-ui-meta-filter (D-47; main's reading of W5-ui-wafer-by walk2, where the note lay over the TEM datasets buttons):
in the window a note covers no control and no chart. `Toasts(root, host=frame)` grids the note **inside** the
status bar's note slot, between the message and the job indicator, one line high (cut after a whole word, the
whole text in its tooltip), one at a time: a new note replaces the one before. It stays `INLINE_MS` (6 s), or
`ACTION_MS` (12 s) when it offers an action, then goes; the status line keeps the text after it. It never takes
focus. Without a host (the widget test) a note is placed at the bottom right of `root`, as before.
"""
from tkinter import ttk
from typing import Any, Callable, List, Optional

from semlab.ui import theme

MAX_LIVE = 2            # placed notes (no host); a host shows one
INLINE_MS = 6000
ACTION_MS = 12000
INLINE_WIDTH = 460      # px at 100 %: the note's text is cut to this width in the status bar


class Toasts(object):
    def __init__(self, root: Any, bottom_offset: Callable[[], int] = lambda: 0, host: Any = None,
                 room: Optional[Callable[[], int]] = None) -> None:
        self.root = root
        self.bottom_offset = bottom_offset
        self.host = host
        self.room = room            # D-55: the width of the host's slot (the status bar's); INLINE_WIDTH without
        self._live = []        # type: List[ttk.Frame]

    def show(self, text: str, action_text: Optional[str] = None,
             action: Optional[Callable[[], None]] = None, ms: Optional[int] = None, kind: str = "info") -> ttk.Frame:
        inline = self.host is not None
        if ms is None:
            ms = (ACTION_MS if action_text and action is not None else INLINE_MS) if inline else 5000
        P = theme.px
        f = ttk.Frame(self.host if inline else self.root, style="Toast.TFrame",
                      padding=(P(8), 0) if inline else (P(12), P(8)), takefocus=0)
        mark = {"error": "⚠  ", "ok": "✓  "}.get(kind, "")
        b = None
        if action_text and action is not None:
            def run() -> None:
                self.dismiss(f)
                action()
            b = ttk.Button(f, text=action_text, style="Toast.TButton", command=run, takefocus=0)
            if inline:
                b.configure(padding=(P(4), 0))
            b.grid(row=0, column=1, padx=(P(8), 0))
        if inline:
            from semlab.ui.widgets.tooltip import Tooltip, ellipsize_words
            room = self.room() if self.room is not None else P(INLINE_WIDTH)
            if b is not None and self.room is not None:
                room -= b.winfo_reqwidth() + P(8)
            shown = ellipsize_words(mark + text, max(P(40), room - P(16)))
            lab = ttk.Label(f, text=shown, style="Toast.TLabel")
            f._tip = Tooltip(lab, lambda e, t=mark + text, s=shown: t if s != t else None)
        else:
            lab = ttk.Label(f, text=mark + text, style="Toast.TLabel", wraplength=P(360))
        lab.grid(row=0, column=0)
        f._toast_text = mark + text
        # a new note of the same kind replaces the one before it; at most MAX_LIVE are placed (main's walk: three
        # toasts at once covered the chart at 1280), one in the status bar
        for old in [o for o in self._live if getattr(o, "_toast_kind", None) == kind or inline]:
            self.dismiss(old)
        while len(self._live) >= MAX_LIVE:
            self.dismiss(self._live[0])
        f._toast_kind = kind
        self._live.append(f)
        f.after(ms, lambda: self.dismiss(f))
        if inline:
            f.grid(row=0, column=0, sticky="e")
        else:
            self._restack()
        return f

    def dismiss(self, f: ttk.Frame) -> None:
        if f in self._live:
            self._live.remove(f)
            try:
                f.destroy()
            except Exception:  # noqa: BLE001 - the window may be gone
                pass
            if self.host is None:
                self._restack()

    @property
    def live(self) -> List[ttk.Frame]:
        return list(self._live)

    def texts(self) -> List[str]:
        """The whole text of each note shown (tests)."""
        return [str(getattr(f, "_toast_text", "")) for f in self._live]

    def _restack(self) -> None:
        """Placed at idle time, once for any number of changes: `update_idletasks` here redrew the whole
        window inside the job callback that showed the toast (22 ms of a 49 ms Tk stall at the end of a
        model run, W3-ui-tabs-e). Idle callbacks run after the grid has sized the new toast."""
        if getattr(self, "_restack_id", None) is not None:
            return
        try:
            self._restack_id = self.root.after_idle(self._restack_now)
        except Exception:  # noqa: BLE001 - the window is closing
            self._restack_id = None

    def _restack_now(self) -> None:
        self._restack_id = None
        y = self.bottom_offset() + theme.px(12)
        for f in reversed(self._live):
            try:
                f.place(relx=1.0, rely=1.0, anchor="se", x=-theme.px(16), y=-y)
                f.lift()
                y += f.winfo_reqheight() + theme.px(6)
            except Exception:  # noqa: BLE001 - a toast dismissed meanwhile
                pass
