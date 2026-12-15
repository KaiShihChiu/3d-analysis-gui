"""A tab that says what it will hold. Used until the real tab is built (semlab.data, semlab.ml and
semlab.plot are written alongside this shell)."""
from tkinter import ttk
from typing import Any, FrozenSet

from semlab.ui import theme
from semlab.ui.tabs.base import TabBase

FIELD_LABELS = (("sem_dataset", "SEM dataset"), ("wafer", "Wafer"), ("carearea", "Care area"),
                ("tem_dataset", "TEM dataset"), ("die", "Die"), ("feature", "Feature"))


class PlaceholderTab(TabBase):
    def __init__(self, app: Any, frame: Any, name: str, title: str, purpose: str,
                 holds: str) -> None:
        super(PlaceholderTab, self).__init__(app, frame)
        self.name = name
        self.title = title
        self.purpose = purpose
        self.holds = holds
        self.refreshes = 0

    def build_content(self) -> None:
        f = ttk.Frame(self.frame, padding=theme.px(24))
        f.grid(row=0, column=0, sticky="nsew")
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(0, weight=1)
        ttk.Label(f, text=self.title, style="Title.TLabel", font=(theme.font_family(), 14, "bold")).grid(
            row=0, column=0, sticky="w")
        ttk.Label(f, text=self.purpose, wraplength=theme.px(720)).grid(row=1, column=0, sticky="w",
                                                                       pady=(theme.px(8), 0))
        ttk.Label(f, text=self.holds, style="Muted.TLabel", wraplength=theme.px(720), justify="left").grid(
            row=2, column=0, sticky="w", pady=(theme.px(8), 0))
        ttk.Label(f, text="This tab is being built; the window, the jobs and the context around it work.",
                  style="Muted.TLabel").grid(row=3, column=0, sticky="w", pady=(theme.px(16), 0))
        self.context_label = ttk.Label(f, text="", style="Muted.TLabel", justify="left")
        self.context_label.grid(row=4, column=0, sticky="w", pady=(theme.px(8), 0))
        self._show_context()

    def refresh(self, changed: FrozenSet[str]) -> None:
        self.refreshes += 1
        self._show_context()

    def _show_context(self) -> None:
        values = self.app.state.as_dict()
        parts = ["%s: %s" % (label, "-" if values[key] is None else values[key]) for key, label in FIELD_LABELS]
        self.context_label.configure(text="Context   " + "    ".join(parts))
