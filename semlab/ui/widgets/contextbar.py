"""The context bar: SEM dataset, Wafer, Care area, Rows, TEM (ui.md section 2).

The bar knows nothing about where its choices come from: a tab (the Registry, once it has loaded the
workspace) calls `set_options(field, options)` with `(value, label)` pairs, and a pick calls
`AppState.set(field=value)`, which publishes one "context" event. Values set elsewhere are shown here
because the bar listens to that event too.

D-48 (W6-ui-scope-rows): `add_item(key, label, widget, after=)` puts a control of another kind among the
comboboxes (the data scope's Rows, `semlab.ui.scope`); it flows with them to a second row when the bar is narrow.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.state import SEPARATOR

# W6-ui-scope-rows: with Rows (13 characters) the five controls ask 1,355 px at 1280x775 and 125 % (two rows, the
# Alignment tab's charts then "Too small"); the care area box (values "500", "LE500") and TEM gave the room
FIELDS = (("sem_dataset", "SEM data", 26), ("wafer", "Wafer", 18), ("carearea", "Care area", 9),
          ("tem_dataset", "TEM", 15))
GAP = 12            # px at 100 % between two items
EMPTY_TEXT = "No data yet - add a folder in Registry"


class ContextBar(ttk.Frame):
    def __init__(self, master: Any, state: Any, **kw: Any) -> None:
        super(ContextBar, self).__init__(master, style="Bar.TFrame", padding=(theme.px(8), theme.px(6)), **kw)
        self.app_state = state
        self._choices = {}     # type: Dict[str, List[Tuple[Any, str]]]
        self._combos = {}      # type: Dict[str, ttk.Combobox]
        self._vars = {}        # type: Dict[str, tk.StringVar]
        self._labels = {}      # type: Dict[str, ttk.Label]
        self._items = []       # type: List[Tuple[str, Any, Any]]   (key, label, control) in the bar's order
        self._two_rows = False
        for field, label, width in FIELDS:
            lab = self._labels[field] = ttk.Label(self, text=label, style="Bar.TLabel")
            var = tk.StringVar()
            cb = ttk.Combobox(self, textvariable=var, state="disabled", width=width)
            cb.bind("<<ComboboxSelected>>", lambda e, f=field: self._picked(f))
            self._combos[field] = cb
            self._vars[field] = var
            self._choices[field] = []
            self._items.append((field, lab, cb))
        self.empty = ttk.Label(self, text=EMPTY_TEXT, style="Bar.TLabel", foreground=theme.COLORS["muted"])
        self._empty_col = 0
        self._grid_items()
        # at 1280x775 (125 %) the hint ran off the window: it moves under the fields when it does not fit
        self.bind("<Configure>", self._wrap_empty, add="+")
        # D-40: at interface 150 % on a 1280 window the four boxes ask more than the width (the TEM box was cut
        # to "TE", W3-ui-tabs-g c2): the last ones then go to a second row
        self.bind("<Configure>", self._flow, add="+")
        self._unsub = state.bus.subscribe("context", self._on_context)
        self.bind("<Destroy>", lambda e: self._unsub() if e.widget is self else None, add="+")

    def add_item(self, key: str, label: Any, control: Any, after: Optional[str] = None) -> None:
        """Put `label` and `control` (children of the bar) after the item `after` (at the end when None)."""
        keys = [k for k, _, _ in self._items]
        at = keys.index(after) + 1 if after in keys else len(self._items)
        self._items.insert(at, (key, label, control))
        self._grid_items()
        self._flow()

    def item_keys(self) -> List[str]:
        return [k for k, _, _ in self._items]

    def _grid_items(self) -> None:
        """Lay the items out on one row, or the second half on a second row (`_two_rows`)."""
        two = self._two_rows
        n = len(self._items)
        first = (n + 1) // 2 if two else n
        for i, (key, lab, ctl) in enumerate(self._items):
            second = i >= first
            row = 1 if second else 0
            col = 2 * (i - first if second else i)
            pady = (theme.px(4), 0) if second else 0
            lab.grid(row=row, column=col, padx=(0 if col == 0 else theme.px(GAP), theme.px(6)), pady=pady, sticky="w")
            ctl.grid(row=row, column=col + 1, pady=pady, sticky="w")
        col = 2 * n
        if col != self._empty_col:
            if self._empty_col:
                self.columnconfigure(self._empty_col, weight=0)
            self._empty_col = col
            self.columnconfigure(col, weight=1)
            shown = bool(self.empty.winfo_manager())
            self.empty.grid(row=0, column=col, columnspan=1, sticky="w", padx=(theme.px(16), 0), pady=0)
            if shown or not getattr(self, "_has_sem", False):
                self._wrap_empty()
            else:
                self.empty.grid_remove()

    def _fields_width(self) -> int:
        """The width the items ask on one row (labels, controls and the gaps between them)."""
        w = 0
        for i, (_k, lab, ctl) in enumerate(self._items):
            w += lab.winfo_reqwidth() + ctl.winfo_reqwidth() + theme.px(6)
            if i:
                w += theme.px(GAP)
        return w + theme.px(16)

    def _flow(self, event: Any = None) -> None:
        width = int(getattr(event, "width", 0) or self.winfo_width())
        if width <= 1:
            return
        two = self._fields_width() > width
        if two == self._two_rows:
            return
        self._two_rows = two
        self._grid_items()

    def two_rows(self) -> bool:
        return self._two_rows

    def _wrap_empty(self, event: Any = None) -> None:
        """The hint sits right of the fields when it fits there, else on its own line under them."""
        if not self.empty.winfo_manager():
            return                      # hidden: a SEM dataset is registered
        col = self._empty_col
        x0 = self.grid_bbox(col - 1, 0)
        room = self.winfo_width() - (x0[0] + x0[2]) - theme.px(32)
        below = room < self.empty.winfo_reqwidth()
        if below != (int(self.empty.grid_info().get("row", 0)) >= 2):
            if below:
                self.empty.grid(row=2, column=0, columnspan=col + 1, sticky="w", padx=0, pady=(theme.px(4), 0))
            else:
                self.empty.grid(row=0, column=col, columnspan=1, sticky="w", padx=(theme.px(16), 0), pady=0)

    def set_options(self, field: str, options: Sequence[Tuple[Any, str]]) -> None:
        """Choices of one combobox, `(value, label)`; the current value is shown when it is listed."""
        self._choices[field] = list(options)
        cb = self._combos[field]
        cb.configure(values=[lab for _, lab in self._choices[field]],
                     state="readonly" if self._choices[field] else "disabled")
        self._show(field)
        has_sem = self._has_sem = bool(self._choices["sem_dataset"])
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
