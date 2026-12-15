"""The context bar: SEM dataset, Wafer, Care area, TEM (ui.md section 2).

The bar knows nothing about where its choices come from: a tab (the Registry, once it has loaded the
workspace) calls `set_options(field, options)` with `(value, label)` pairs, and a pick calls
`AppState.set(field=value)`, which publishes one "context" event. Values set elsewhere are shown here
because the bar listens to that event too.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.state import SEPARATOR

FIELDS = (("sem_dataset", "SEM data", 26), ("wafer", "Wafer", 18), ("carearea", "Care area", 14),
          ("tem_dataset", "TEM", 18))
EMPTY_TEXT = "No data yet - add a folder in Registry"


class ContextBar(ttk.Frame):
    def __init__(self, master: Any, state: Any, **kw: Any) -> None:
        super(ContextBar, self).__init__(master, style="Bar.TFrame", padding=(theme.px(8), theme.px(6)), **kw)
        self.app_state = state
        self._choices = {}     # type: Dict[str, List[Tuple[Any, str]]]
        self._combos = {}      # type: Dict[str, ttk.Combobox]
        self._vars = {}        # type: Dict[str, tk.StringVar]
        col = 0
        self._labels = {}      # type: Dict[str, ttk.Label]
        self._two_rows = False
        for field, label, width in FIELDS:
            lab = self._labels[field] = ttk.Label(self, text=label, style="Bar.TLabel")
            lab.grid(row=0, column=col, padx=(0 if col == 0 else theme.px(16), theme.px(6)))
            var = tk.StringVar()
            cb = ttk.Combobox(self, textvariable=var, state="disabled", width=width)
            cb.grid(row=0, column=col + 1)
            cb.bind("<<ComboboxSelected>>", lambda e, f=field: self._picked(f))
            self._combos[field] = cb
            self._vars[field] = var
            self._choices[field] = []
            col += 2
        self.columnconfigure(col, weight=1)
        self.empty = ttk.Label(self, text=EMPTY_TEXT, style="Bar.TLabel", foreground=theme.COLORS["muted"])
        self.empty.grid(row=0, column=col, sticky="w", padx=(theme.px(16), 0))
        # at 1280x775 (125 %) the hint ran off the window: it moves under the fields when it does not fit
        self.bind("<Configure>", self._wrap_empty, add="+")
        # D-40: at interface 150 % on a 1280 window the four boxes ask more than the width (the TEM box was cut
        # to "TE", W3-ui-tabs-g c2): Care area and TEM then go to a second row
        self.bind("<Configure>", self._flow, add="+")
        self._unsub = state.bus.subscribe("context", self._on_context)
        self.bind("<Destroy>", lambda e: self._unsub() if e.widget is self else None, add="+")

    def _fields_width(self) -> int:
        """The width the four fields ask on one row (labels, boxes and the gaps between them)."""
        w = 0
        for i, (field, _, _) in enumerate(FIELDS):
            w += self._labels[field].winfo_reqwidth() + self._combos[field].winfo_reqwidth() + theme.px(6)
            if i:
                w += theme.px(16)
        return w + theme.px(16)

    def _flow(self, event: Any = None) -> None:
        width = int(getattr(event, "width", 0) or self.winfo_width())
        if width <= 1:
            return
        two = self._fields_width() > width
        if two == self._two_rows:
            return
        self._two_rows = two
        half = len(FIELDS) // 2
        for i, (field, _, _) in enumerate(FIELDS):
            second = two and i >= half
            row = 1 if second else 0
            col = 2 * (i - half if second else i)
            pady = (theme.px(4), 0) if second else 0
            self._labels[field].grid(row=row, column=col, padx=(0 if col == 0 else theme.px(16), theme.px(6)),
                                     pady=pady, sticky="w")
            self._combos[field].grid(row=row, column=col + 1, pady=pady, sticky="w")

    def two_rows(self) -> bool:
        return self._two_rows

    def _wrap_empty(self, event: Any = None) -> None:
        """The hint sits right of the fields when it fits there, else on its own line under them."""
        if not self.empty.winfo_manager():
            return                      # hidden: a SEM dataset is registered
        col = len(FIELDS) * 2
        x0 = self.grid_bbox(col - 1, 0)
        room = self.winfo_width() - (x0[0] + x0[2]) - theme.px(32)
        below = room < self.empty.winfo_reqwidth()
        if below != bool(int(self.empty.grid_info().get("row", 0))):
            if below:
                self.empty.grid(row=1, column=0, columnspan=col + 1, sticky="w", padx=0, pady=(theme.px(4), 0))
            else:
                self.empty.grid(row=0, column=col, columnspan=1, sticky="w", padx=(theme.px(16), 0), pady=0)

    def set_options(self, field: str, options: Sequence[Tuple[Any, str]]) -> None:
        """Choices of one combobox, `(value, label)`; the current value is shown when it is listed."""
        self._choices[field] = list(options)
        cb = self._combos[field]
        cb.configure(values=[lab for _, lab in self._choices[field]],
                     state="readonly" if self._choices[field] else "disabled")
        self._show(field)
        has_sem = bool(self._choices["sem_dataset"])
        if has_sem:
            self.empty.grid_remove()
        else:
            self.empty.grid()
            self._wrap_empty()

    def options(self, field: str) -> List[Tuple[Any, str]]:
        return list(self._choices[field])

    def _picked(self, field: str) -> None:
        label = self._vars[field].get()
        for value, lab in self._choices[field]:
            if lab == label:
                if value == SEPARATOR:      # a line between groups: nothing to pick
                    self._show(field)
                    return
                self.app_state.set(**{field: value})
                return

    def pick(self, field: str, label: str) -> None:
        """What a user pick does (for tests and keyboard shortcuts)."""
        self._vars[field].set(label)
        self._picked(field)

    def _show(self, field: str) -> None:
        value = self.app_state.get(field)
        label = ""
        for v, lab in self._choices[field]:
            if v == value:
                label = lab
                break
        if self._vars[field].get() != label:
            self._vars[field].set(label)

    def _on_context(self, changed: Any, state: Any) -> None:
        for field, _, _ in FIELDS:
            if field in changed:
                self._show(field)

    def value_label(self, field: str) -> str:
        return self._vars[field].get()

    def combobox(self, field: str) -> Optional[ttk.Combobox]:
        return self._combos.get(field)
