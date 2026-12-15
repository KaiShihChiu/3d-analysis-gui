"""The status bar: the last message on the left (fades to a neutral colour after 6 s), the job
indicator on the right."""
from tkinter import ttk
from typing import Any, Callable, List, Optional, Sequence

from semlab.ui import theme
from semlab.ui.widgets.jobs import JobIndicator

FADE_MS = 6000
KIND_COLORS = {"info": "text", "ok": "ok", "error": "error", "warn": "warn"}


class StatusBar(ttk.Frame):
    """`set_message(text, kind, details=[...])`: a message with details ("10 notes") is a link; a click
    calls `on_details(title, lines)` with all of them (the Jobs popup pattern; W3-ui-tabs-c)."""

    def __init__(self, master: Any, jobs: Any, on_jobs: Any, on_details: Optional[Callable[..., Any]] = None,
                 **kw: Any) -> None:
        super(StatusBar, self).__init__(master, style="Bar.TFrame", padding=(theme.px(8), theme.px(4)), **kw)
        self.columnconfigure(0, weight=1)
        self.message = ttk.Label(self, text="Ready", style="Status.TLabel", anchor="w")
        self.message.grid(row=0, column=0, sticky="ew")
        self.indicator = JobIndicator(self, jobs, on_jobs)
        self.indicator.grid(row=0, column=1, sticky="e")
        self._fade = None
        self.text = "Ready"
        self.details = []            # type: List[str]
        self.details_title = ""
        self.on_details = on_details
        self.message.bind("<Button-1>", lambda e: self.open_details())

    def open_details(self) -> Any:
        if self.details and self.on_details is not None:
            return self.on_details(self.details_title, list(self.details))
        return None

    def set_message(self, text: str, kind: str = "info", details: Optional[Sequence[str]] = None,
                    title: str = "") -> None:
        self.details = list(details or [])
        self.details_title = title or text
        if len(self.details) > 1:
            text += "   (click for all)"
        self.text = text
        color = theme.COLORS[KIND_COLORS.get(kind, "text")]
        self.message.configure(text=text, foreground=color, cursor="hand2" if self.details else "")
        if self._fade is not None:
            self.after_cancel(self._fade)
        self._fade = self.after(FADE_MS, self._faded)

    def destroy(self) -> None:
        if self._fade is not None:
            try:
                self.after_cancel(self._fade)
            except Exception:  # noqa: BLE001
                pass
            self._fade = None
        super(StatusBar, self).destroy()

    def _faded(self) -> None:
        self._fade = None
        self.message.configure(foreground=theme.COLORS["muted"])
