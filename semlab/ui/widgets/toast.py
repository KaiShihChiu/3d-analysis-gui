"""Toasts: a small note at the bottom right for things that finished elsewhere. Gone after 5 seconds;
never takes focus (it is a placed frame inside the window, not a new window)."""
from tkinter import ttk
from typing import Any, Callable, List, Optional

from semlab.ui import theme

MAX_LIVE = 2


class Toasts(object):
    def __init__(self, root: Any, bottom_offset: Callable[[], int] = lambda: 0) -> None:
        self.root = root
        self.bottom_offset = bottom_offset
        self._live = []        # type: List[ttk.Frame]

    def show(self, text: str, action_text: Optional[str] = None,
             action: Optional[Callable[[], None]] = None, ms: int = 5000, kind: str = "info") -> ttk.Frame:
        f = ttk.Frame(self.root, style="Toast.TFrame", padding=(theme.px(12), theme.px(8)), takefocus=0)
        mark = {"error": "⚠  ", "ok": "✓  "}.get(kind, "")
        ttk.Label(f, text=mark + text, style="Toast.TLabel", wraplength=theme.px(360)).grid(row=0, column=0)
        if action_text and action is not None:
            def run() -> None:
                self.dismiss(f)
                action()
            ttk.Button(f, text=action_text, style="Toast.TButton", command=run,
                       takefocus=0).grid(row=0, column=1, padx=(theme.px(8), 0))
        # a new toast of the same kind replaces the one before it, and at most MAX_LIVE show (main's walk:
        # three toasts at once covered the chart at 1280)
        for old in [o for o in self._live if getattr(o, "_toast_kind", None) == kind]:
            self.dismiss(old)
        while len(self._live) >= MAX_LIVE:
            self.dismiss(self._live[0])
        f._toast_kind = kind
        self._live.append(f)
        f.after(ms, lambda: self.dismiss(f))
        self._restack()
        return f

    def dismiss(self, f: ttk.Frame) -> None:
        if f in self._live:
            self._live.remove(f)
            try:
                f.destroy()
            except Exception:  # noqa: BLE001 - the window may be gone
                pass
            self._restack()

    @property
    def live(self) -> List[ttk.Frame]:
        return list(self._live)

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
