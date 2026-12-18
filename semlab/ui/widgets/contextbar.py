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
EMPTY_BOX = "Add a folder in Registry"       # the SEM data box while there is no SEM data (26 characters wide)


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
        self._shown = {}       # type: Dict[str, List[str]]   the labels as the boxes show them (cut to the box)
        self._tips = {}        # type: Dict[str, Any]
        from semlab.ui.widgets.tooltip import Tooltip
        for field, label, width in FIELDS:
            lab = self._labels[field] = ttk.Label(self, text=label, style="Bar.TLabel")
            var = tk.StringVar()
            cb = ttk.Combobox(self, textvariable=var, state="disabled", width=width)
            cb.bind("<<ComboboxSelected>>", lambda e=None, f=field: self._picked(f))
            self._combos[field] = cb
            self._vars[field] = var
            self._choices[field] = []
            self._shown[field] = []
            self._items.append((field, lab, cb))
            # D-49: a display name longer than the box is cut with "…"; the whole (and the csv's own name) here
            self._tips[field] = Tooltip(cb, lambda e=None, f=field: self.value_tip(f))
        # D-55 (W7-ui-layout-stable): the hint stays on the bar's first row, cut to the room the fields leave with
        # the whole in a tooltip; under the fields (as before) it made the bar a row higher with no data, and every
        # tab started 32 px lower than with data. The SEM data box says it too (EMPTY_BOX) while it has no choice.
        from semlab.ui.widgets.cutlabel import CutLabel
        self.empty = CutLabel(self, text=EMPTY_TEXT, style="Bar.TLabel", foreground=theme.COLORS["muted"])
        self._empty_col = 0
        self._grid_items()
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
            self.empty.grid(row=0, column=col, columnspan=1, sticky="ew", padx=(theme.px(16), 0), pady=0)
            if not (shown or not getattr(self, "_has_sem", False)):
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


    def set_options(self, field: str, options: Sequence[Tuple[Any, str]]) -> None:
        """Choices of one combobox, `(value, label)`; the current value is shown when it is listed."""
        self._choices[field] = list(options)
        cb = self._combos[field]
        self._shown[field] = self._cut_labels(field, [lab for _, lab in self._choices[field]])
        # W7-ui-layout-rest: the list shows the whole labels (theme.wide_popdowns widens it); the box shows the cut one
        cb.configure(values=[lab for _, lab in self._choices[field]],
                     state="readonly" if self._choices[field] else "disabled")
        self._show(field)
        has_sem = self._has_sem = bool(self._choices["sem_dataset"])
        if has_sem:
            self.empty.grid_remove()
        else:
            self.empty.grid()

    def options(self, field: str) -> List[Tuple[Any, str]]:
        return list(self._choices[field])

    def _cut_labels(self, field: str, labels: Sequence[str]) -> List[str]:
        """The labels as the box shows them (D-49): one longer than the box is cut after a whole word with " …"
        (the whole is in the box's tooltip); a cut that would read like another label keeps its end instead."""
        from tkinter import font as tkfont
        from semlab.ui.widgets.tooltip import ellipsize_middle, ellipsize_words
        width = dict((f, w) for f, _l, w in FIELDS).get(field, 20)
        try:
            font = tkfont.nametofont("TkTextFont")
        except tk.TclError:
            return list(labels)
        room = font.measure("0") * width
        out = []          # type: List[str]
        for lab in labels:
            s = str(lab)
            if font.measure(s) > room:
                cut = ellipsize_words(s, room, font, more=" …")
                s = cut if cut not in out and cut not in labels else ellipsize_middle(s, room, font)
            out.append(s)
        return out

    def _picked(self, field: str) -> None:
        cb = self._combos[field]
        try:
            idx = int(cb.current())
        except (tk.TclError, ValueError):
            idx = -1
        label = self._vars[field].get()
        hit = None
        if 0 <= idx < len(self._choices[field]) and label in (self._shown[field][idx], self._choices[field][idx][1]):
            hit = self._choices[field][idx]
        else:
            for k, (value, lab) in enumerate(self._choices[field]):
                if lab == label or self._shown[field][k] == label:
                    hit = (value, lab)
                    break
        if hit is None:
            return
        if hit[0] == SEPARATOR:             # a line between groups: nothing to pick
            self._show(field)
            return
        self.app_state.set(**{field: hit[0]})
        self._show(field)                   # the box shows the cut label, also when the pick changed nothing

    def pick(self, field: str, label: str) -> None:
        """What a user pick does (for tests and keyboard shortcuts): `label` whole or as the box shows it."""
        for k, (_v, lab) in enumerate(self._choices[field]):
            if lab == label:
                self._vars[field].set(self._shown[field][k])
                self._combos[field].current(k)
                break
        else:
            self._vars[field].set(label)
        self._picked(field)

    def _show(self, field: str) -> None:
        value = self.app_state.get(field)
        label = ""
        for k, (v, lab) in enumerate(self._choices[field]):
            if v == value:
                label = self._shown[field][k] if k < len(self._shown[field]) else lab
                break
        if field == "sem_dataset" and not self._choices[field]:
            label = EMPTY_BOX
        if self._vars[field].get() != label:
            self._vars[field].set(label)

    def whole_label(self, field: str) -> str:
        """The whole label of the value chosen ("" when none is listed)."""
        value = self.app_state.get(field)
        for v, lab in self._choices[field]:
            if v == value:
                return lab
        return ""

    def value_tip(self, field: str) -> Any:
        """The box's tooltip: the whole label when the box shows it cut, and what a display name stands for (D-49:
        the csv's own name, lot and wafer); None when the box shows all there is."""
        from semlab.ui.project import name_tip
        whole = self.whole_label(field)
        if not whole:
            return None
        more = name_tip(whole)
        if more:
            return more
        return whole if self._vars[field].get() != whole else None

    def _on_context(self, changed: Any, state: Any) -> None:
        for field, _, _ in FIELDS:
            if field in changed:
                self._show(field)

    def value_label(self, field: str) -> str:
        if field == "sem_dataset" and not self._choices[field]:
            return ""                       # EMPTY_BOX is a hint, not a value
        return self.whole_label(field) or self._vars[field].get()

    def combobox(self, field: str) -> Optional[ttk.Combobox]:
        return self._combos.get(field)
