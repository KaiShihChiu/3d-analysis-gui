"""The data scope's Rows condition (decision D-48, W6-ui-scope-rows; ui.md 2 "Rows", contracts 1.6).

The owner was not sure of the Model tab's Rows filter (D-44); main's answer is D-48: a metadata condition (a
recipe, a tool, a re-measurement) is the same kind of thing as the care area, so it is part of the data scope,
in the top bar beside Care area, and every tab that reads SEM rows (Features, Alignment, Model, Predict) obeys
it. The owner may still overturn this: where the condition lives is this module's matter alone.

- **One call for the tabs: `rows(app)`**, the condition at hand, {column: [values]} ({} for every row).
  `App.prepared` hands it to every table it reads (`semlab.ui.project`: `prepare_table(where=)`,
  `prepare_training(where=)`, `prepare_alignment(where=)`); Predict reads `rows_for(app, target)`. A tab compares
  `key(app)` with the key its table was read for.
- **The state**: the AppState field "where" (None for every row), so a change is one "context" event naming
  "where" and a hidden tab refreshes when shown (StaleTracker). It belongs to the SEM data, as the care area
  does: each SEM data keeps its own condition (`AppState.follow`), kept with the project in the workspace
  settings "context.where" ({str(sem key): {column: [values]}}); a workspace of before starts from the Model
  tab's "model.where" (D-44).
- **The control**: "Rows" after Care area in the context bar, "all" or the condition cut to fit; its tooltip
  has the whole condition and the rows kept; a click opens the list (`RowsPanel`, under the bar): a column, its
  values with their rows and "in n csv" (`Workspace.meta_values`, no table read), and what a value of a column
  constant inside every csv means. A condition that keeps no row of the care area reads "no row: ..." in the
  error colour; each tab's empty state says it with "Change rows..." (`NoRowsNote`, `no_rows_words`).

Test hooks: `app.scope.page_state()` (keys listed there) and `app.scope.test_action(name, **kw)` (`act_open`,
`act_column`, `act_check`, `act_apply`).
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui import rows as rw

SETTING = "context.where"
OLD_SETTING = "model.where"       # D-44: the Model tab's conditions per SEM data, read once as the start
BUTTON_CHARS = 13                 # the Rows control's width in characters (the bar holds five controls at 1280)
PANEL_WIDTH = 440                 # px at 100 %: the list under the bar
NONE_PREFIX = "no row: "


# ------------------------------------------------------------------ the one call

def rows(app: Any) -> Dict[str, List[str]]:
    """The scope's Rows condition at hand ({} for every row): what every tab reads (D-48)."""
    state = getattr(app, "state", None)
    if state is None:
        return {}
    try:
        return rw.clean_where(state.get("where"))
    except KeyError:
        return {}


def rows_for(app: Any, sem_key: Any) -> Dict[str, List[str]]:
    """The condition of a SEM data (the one at hand: `rows(app)`; another: the one it keeps)."""
    if sem_key is None or sem_key == app.state.sem_dataset:
        return rows(app)
    sc = getattr(app, "scope", None)
    return sc.stored(sem_key) if sc is not None else {}


def key(app: Any) -> Tuple[Tuple[str, Tuple[str, ...]], ...]:
    """A hashable form of `rows(app)` for the key a tab's table was read for."""
    return rw.where_key(rows(app))


def no_rows_words(exc: Any, where: Any) -> str:
    """What a tab's empty state says when the condition keeps no row (project.NoRowKept), with what to do."""
    text = str(exc).strip().rstrip(".")
    if not text:
        text = "No row is kept by %s" % rw.where_words(where)
    return text + ". Change the rows in the top bar (Rows), or keep every row."


def _cut_end(text: str, width_px: int, font: Any = "TkDefaultFont") -> str:
    """`text` cut at its end with "…" to fit `width_px`."""
    import tkinter.font as tkfont
    f = tkfont.nametofont(font) if isinstance(font, str) else font
    if width_px <= 0 or f.measure(text) <= width_px:
        return text
    lo, hi, best = 0, len(text), "…"
    while lo <= hi:
        k = (lo + hi) // 2
        s = text[:k].rstrip() + "…"
        if f.measure(s) <= width_px:
            best, lo = s, k + 1
        else:
            hi = k - 1
    return best


# ------------------------------------------------------------------ the scope

class Scope(object):
    """The Rows condition of the data scope: its state, its control in the context bar and its list."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.wheres = self._load()            # type: Dict[str, Dict[str, List[str]]]
        self.counts = None                    # type: Optional[Dict[str, Any]]   kept_counts for _counts_for
        self._counts_for = None               # type: Any
        self.draft = {}                       # type: Dict[str, List[str]]   the condition being edited in the list
        self.columns = []                     # type: List[str]
        self.columns_note = ""
        self._cols_for = None                 # type: Any
        self.column = None                    # type: Optional[str]
        self.values = []                      # type: List[Tuple[str, int]]
        self.values_csv = {}                  # type: Dict[str, int]
        self.values_note = ""
        self.constant_note = ""
        self.panel = None                     # type: Optional[RowsPanel]
        self.listeners = []                   # type: List[Any]   called with no argument when the line changes
        app.state.follow["where"] = lambda values: self.stored(values.get("sem_dataset")) or None
        bar = app.context_bar
        self.label = ttk.Label(bar, text="Rows", style="Bar.TLabel")
        self.button = ttk.Button(bar, text="all", width=BUTTON_CHARS, style="Rows.TButton",
                                 command=lambda: self.act_open(not self.is_open()))
        bar.add_item("where", self.label, self.button, after="carearea")
        from semlab.ui.widgets.tooltip import Tooltip
        self._tip = Tooltip(self.button, lambda e=None: self.tip_text())
        app.bus.subscribe("context", self._on_context)
        app.bus.subscribe("datasets", lambda **kw: self._datasets_changed())
        self.show_line()

    # -------------------------------------------------------------- stored with the project
    def _load(self) -> Dict[str, Dict[str, List[str]]]:
        s = self.app.settings
        got = s.get(SETTING)
        if got is None:
            got = s.get(OLD_SETTING) or {}
        out = {}
        for k, w in dict(got or {}).items():
            cw = rw.clean_where(w)
            if cw:
                out[str(k)] = cw
        return out

    def stored(self, sem_key: Any) -> Dict[str, List[str]]:
        """The condition kept for a SEM data ({} for every row)."""
        if sem_key is None:
            return {}
        return rw.clean_where(self.wheres.get(str(sem_key)))

    def where(self) -> Dict[str, List[str]]:
        return rows(self.app)

    # -------------------------------------------------------------- the line, its counts and its tooltip
    def _count_key(self) -> Any:
        st = self.app.state
        return (st.sem_dataset, st.carearea, rw.where_key(self.where()))

    def counts_now(self) -> Optional[Dict[str, Any]]:
        """kept_counts of the condition at hand in the care area (None while they are read, or for every row)."""
        return self.counts if self._counts_for == self._count_key() else None

    def keeps_none(self) -> bool:
        return rw.keeps_none(self.counts_now())

    def _recount(self) -> None:
        w = self.where()
        k = self._count_key()
        st = self.app.state
        if not w:
            self.counts, self._counts_for = None, k
            return
        if k == self._counts_for or self.app.ws is None or st.sem_dataset is None or st.carearea is None:
            return
        self._counts_for = k
        self.counts = None
        self.app.jobs.submit(rw.kept_counts, self.app.ws, k[0], k[1], w, name="Counting the rows kept",
                             key="scope.count", on_done=lambda c, k=k: self._counted(c, k),
                             on_error=lambda exc, t, k=k: self._counted(None, k))

    def _counted(self, counts: Optional[Dict[str, Any]], k: Any) -> None:
        if k != self._count_key():
            return
        self.counts = counts
        self.show_line()

    def button_text(self) -> str:
        w = self.where()
        if not w:
            return "all"
        words = rw.where_text(w)
        return (NONE_PREFIX + words) if self.keeps_none() else words

    def show_line(self) -> None:
        """The control's words (cut to its width) and colour, then the listeners (the Model tab's Rows line)."""
        text = self.button_text()
        try:
            import tkinter.font as tkfont
            f = tkfont.nametofont("TkDefaultFont")
            room = f.measure("0") * BUTTON_CHARS - theme.px(4)
            shown = _cut_end(text, room, f)
        except tk.TclError:
            shown = text
        style = "Rows.TButton" if not self.where() else ("RowsNone.TButton" if self.keeps_none() else "RowsOn.TButton")
        if self.button.cget("text") != shown:
            self.button.configure(text=shown)
        if str(self.button.cget("style")) != style:
            self.button.configure(style=style)
        for fn in list(self.listeners):
            try:
                fn()
            except Exception:  # noqa: BLE001 - a listener of a closed tab
                pass

    def line_words(self) -> str:
        """The Model tab's line: "Rows: all" / "Rows: RECIPE = A (19,860 of 63,552 rows)"."""
        return rw.rows_line(self.where(), self.counts_now())

    def tip_text(self) -> str:
        w = self.where()
        st = self.app.state
        from semlab.ui.project import carearea_text
        ca = carearea_text(st.carearea) if st.carearea is not None else ""
        if not w:
            return ("Rows: every row of the SEM data is kept, in every tab (Features, Alignment, Model, Predict).\n"
                    "Click to keep the rows of some values of a metadata column (a recipe, a tool).")
        c = self.counts_now()
        lines = ["Rows kept in every tab (Features, Alignment, Model, Predict): " + rw.where_words(w)]
        if self.keeps_none():
            lines.append("This condition keeps no row of %s: change it, or keep every row." % (ca or "the care area"))
        elif c:
            lines.append("%s in %s" % (rw.counts_words(c), ca or "the care area"))
        else:
            lines.append("Counting the rows kept...")
        lines.append("Click to change.")
        return "\n".join(lines)

    # -------------------------------------------------------------- following the context
    def _on_context(self, changed: Any, state: Any) -> None:
        if "sem_dataset" in changed:
            self._cols_for = None
            if self.is_open():
                self.act_open(False)
        if {"sem_dataset", "carearea", "where"} & set(changed):
            self._recount()
            self.show_line()
            if "carearea" in changed and self.is_open() and self.column:
                self.act_column(self.column)          # the counts are the care area's

    def _datasets_changed(self) -> None:
        """Roles or members changed: the columns and the counts are read again."""
        self._cols_for = None
        self._counts_for = None
        self._recount()
        self.show_line()

    # -------------------------------------------------------------- the list
    def is_open(self) -> bool:
        return self.panel is not None and bool(self.panel.winfo_manager())

    def act_open(self, show: bool = True) -> None:
        """Open (or close) the list under the bar; it starts from the condition in use."""
        if not show:
            if self.panel is not None:
                self.panel.place_forget()
            self.show_line()
            return
        if self.panel is None:
            self.panel = RowsPanel(self.app.root, self)
        self.draft = dict(self.where())
        self.panel.show()
        self._draft_words()
        self.show_line()
        sem = self.app.state.sem_dataset
        if sem is None or self.app.ws is None:
            self._cols_in({"columns": [], "note": "Pick the SEM data first."}, None)
            return
        if self._cols_for == sem and self.columns:
            self._cols_in({"columns": self.columns, "note": self.columns_note}, sem)
            return
        self.app.jobs.submit(rw.meta_columns, self.app.ws, sem, name="Reading the metadata columns",
                             key="scope.cols", on_done=lambda r, s=sem: self._cols_in(r, s),
                             on_error=lambda exc, t: self._cols_in({"columns": [], "note": str(exc)}, None))

    def _cols_in(self, r: Dict[str, Any], sem: Any) -> None:
        self._cols_for = sem
        self.columns = list(r["columns"])
        self.columns_note = str(r.get("note") or "")
        if self.panel is None:
            return
        self.panel.col_cb.configure(values=self.columns)
        self._note()
        if not self.columns:
            self.panel.values_list.set_items([], keep_state=False)
            return
        col = next((c for c in self.draft if c in self.columns), None) or \
            (self.column if self.column in self.columns else self.columns[0])
        self.act_column(col)

    def act_column(self, column: str) -> None:
        """Show one metadata column's values with their row counts and csv in the care area (no table read)."""
        self.column = column
        self.values, self.values_csv, self.values_note, self.constant_note = [], {}, "", ""
        if self.panel is not None:
            self.panel.col_var.set(column)
            self.panel.values_list.set_items([], keep_state=False)
            self._note()
        st = self.app.state
        if self.app.ws is None or st.sem_dataset is None:
            return
        self.app.jobs.submit(rw.column_values, self.app.ws, st.sem_dataset, st.carearea, column,
                             name="Reading the values of %s" % column, key="scope.values",
                             on_done=self._values_in,
                             on_error=lambda exc, t: self._values_failed(column, exc))

    def _values_failed(self, column: str, exc: Any) -> None:
        self.values_note = "%s: %s" % (column, exc)
        self._note()

    def _values_in(self, r: Dict[str, Any]) -> None:
        if r["column"] != self.column:
            return
        self.values = list(r["values"])
        self.values_csv = dict(r.get("n_csv") or {})
        self.values_note = str(r.get("note") or "")
        self.constant_note = rw.constant_words(r)
        if self.panel is None:
            return
        self._note()
        self.panel.values_list.set_items([(v, rw.value_text(v), "{:,}".format(n), rw.csv_words(self.values_csv.get(v)))
                                          for v, n in self.values], keep_state=False)
        self.panel.values_list.set_checked([v for v in self.draft.get(r["column"], [])])

    def _note(self) -> None:
        if self.panel is not None:
            self.panel.set_note(" ".join(x for x in (self.values_note or self.columns_note, self.constant_note) if x))

    def _checked(self, keys: Sequence[str]) -> None:
        col = self.column
        if col is None:
            return
        if keys:
            self.draft[col] = list(keys)
        else:
            self.draft.pop(col, None)
        self._draft_words()

    def act_check(self, values: Sequence[str]) -> None:
        """Tick these values of the column shown (a click in the list does the same)."""
        if self.panel is None:
            self.act_open(True)
        self.panel.values_list.set_checked([str(v) for v in values], notify=True)

    def _draft_words(self) -> None:
        if self.panel is None:
            return
        w = rw.clean_where(self.draft)
        self.panel.draft_label.configure(text=("Keeps the rows where " + rw.where_words(w)) if w else
                                         "No condition: every row is kept.")

    def act_apply(self, where: Optional[Dict[str, Sequence[str]]] = None) -> None:
        """Keep the rows of this condition (None: the list's) for the SEM data at hand, in every tab; {} keeps every
        row. Stored with the project; one "context" event naming "where" (D-48)."""
        w = rw.clean_where(self.draft if where is None else where)
        sem = self.app.state.sem_dataset
        if sem is not None:
            k = str(sem)
            if w:
                self.wheres[k] = w
            else:
                self.wheres.pop(k, None)
            self.app.settings.set(SETTING, dict(self.wheres))
        self.act_open(False)
        self.app.state.set(where=w or None)
        self.show_line()

    def store(self, sem_key: Any, where: Optional[Dict[str, Sequence[str]]]) -> None:
        """Keep a condition for a SEM data (a run's settings read back); applied at once when it is the data at
        hand, else when that data is picked."""
        if sem_key is None:
            return
        if str(self.app.state.sem_dataset) == str(sem_key):
            self.act_apply(where or {})
            return
        w = rw.clean_where(where)
        if w:
            self.wheres[str(sem_key)] = w
        else:
            self.wheres.pop(str(sem_key), None)
        self.app.settings.set(SETTING, dict(self.wheres))

    # -------------------------------------------------------------- test hooks
    def page_state(self) -> Dict[str, Any]:
        """where ({column: [values]}), text (the control's words as shown), full (uncut), tip (its tooltip),
        style, none (the condition keeps no row of the care area), counts ({"kept", "total", "exact", "where"} or
        None), line (the Model tab's words), open, columns, column, values [(value, n_rows)], csv {value: n csv},
        checked, note (the list's note: too many values, the column constant inside every csv), draft."""
        p = self.panel
        return {"where": self.where(), "text": str(self.button.cget("text")), "full": self.button_text(),
                "tip": self.tip_text(), "style": str(self.button.cget("style")), "none": self.keeps_none(),
                "counts": dict(self.counts_now()) if self.counts_now() else None, "line": self.line_words(),
                "open": self.is_open(), "columns": list(self.columns), "column": self.column,
                "values": list(self.values), "csv": dict(self.values_csv),
                "checked": p.values_list.checked() if p is not None else [],
                "note": p.note_text() if p is not None else "",
                "draft": str(p.draft_label.cget("text")) if p is not None else ""}

    def test_action(self, action: str, **kw: Any) -> Any:
        fn = getattr(self, "act_" + action, None)
        if fn is None:
            raise KeyError("the scope has no action %r" % action)
        return fn(**kw)


# ------------------------------------------------------------------ the list under the bar

class RowsPanel(ttk.Frame):
    """The list of the Rows condition, placed over the window under the context bar (as the jobs popover is
    over the status bar): Column, the values (rows, "in n csv"), the condition being edited, Apply / Every row /
    Close."""

    def __init__(self, root: Any, scope: Scope) -> None:
        super(RowsPanel, self).__init__(root, style="Popover.TFrame", padding=theme.px(8))
        self.scope = scope
        P = theme.px
        self.columnconfigure(1, weight=1)
        ttk.Label(self, text="Rows kept in every tab", style="Popover.TLabel", font="TkHeadingFont").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, P(4)))
        ttk.Label(self, text="Column", style="Popover.TLabel").grid(row=1, column=0, sticky="w", padx=(0, P(4)))
        self.col_var = tk.StringVar(value="")
        self.col_cb = ttk.Combobox(self, textvariable=self.col_var, state="readonly", width=18)
        self.col_cb.grid(row=1, column=1, sticky="w")
        self.col_cb.bind("<<ComboboxSelected>>", lambda e=None: scope.act_column(self.col_var.get()))
        self.note_label = ttk.Label(self, text="", style="PopoverMuted.TLabel", justify="left",
                                    wraplength=P(PANEL_WIDTH - 20))
        self.note_label.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(P(2), 0))
        self.note_label.grid_remove()
        from semlab.ui.widgets.searchlist import SearchList
        self.values_list = SearchList(self, checkable=True, height=6, extra_title="Rows", extra_width=80,
                                      extra2_title="csv", extra2_width=70,
                                      on_checked=lambda keys: scope._checked(keys))
        self.values_list.tree.heading("#0", text="Value", anchor="w")
        self.values_list.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(P(4), 0))
        self.draft_label = ttk.Label(self, text="", style="PopoverMuted.TLabel", justify="left",
                                     wraplength=P(PANEL_WIDTH - 20))
        self.draft_label.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(P(4), 0))
        bt = ttk.Frame(self, style="Popover.TFrame")
        bt.grid(row=5, column=0, columnspan=2, sticky="w", pady=(P(6), 0))
        self.apply_btn = ttk.Button(bt, text="Apply", style="Accent.TButton", width=-4,
                                    command=lambda: scope.act_apply())
        self.apply_btn.pack(side="left")
        ttk.Button(bt, text="Every row", width=-4, command=lambda: scope.act_apply({})).pack(side="left", padx=(P(4), 0))
        ttk.Button(bt, text="Close", width=-4, command=lambda: scope.act_open(False)).pack(side="left", padx=(P(4), 0))
        self.bind("<Escape>", lambda e=None: scope.act_open(False), add="+")

    def set_note(self, text: str) -> None:
        self.note_label.configure(text=text)
        if text:
            self.note_label.grid()
        else:
            self.note_label.grid_remove()

    def note_text(self) -> str:
        return str(self.note_label.cget("text")) if self.note_label.winfo_manager() else ""

    def show(self) -> None:
        """Under the bar, its left edge at the Rows control's, kept inside the window."""
        app = self.scope.app
        root, bar, btn = app.root, app.context_bar, self.scope.button
        try:
            root.update_idletasks()
        except tk.TclError:
            pass
        w = theme.px(PANEL_WIDTH)
        x = btn.winfo_rootx() - root.winfo_rootx()
        rw_ = max(root.winfo_width(), 1)
        x = max(theme.px(8), min(x, rw_ - w - theme.px(8)))
        y = bar.winfo_rooty() - root.winfo_rooty() + bar.winfo_height()
        self.place(in_=root, x=x, y=y, width=w)
        self.lift()


# ------------------------------------------------------------------ a tab's empty state

class NoRowsNote(ttk.Frame):
    """A tab's empty state when the scope's condition keeps no row of its SEM data (D-48): the words, "Change
    rows..." (the list under the bar) and "Every row", over the middle of the tab, never an empty plot or table.
    `show(text)` / `hide()`; `shown_text()` for the tab's test_state."""

    def __init__(self, master: Any, app: Any) -> None:
        super(NoRowsNote, self).__init__(master, style="Popover.TFrame", padding=theme.px(10))
        self.app = app
        P = theme.px
        self.label = ttk.Label(self, text="", style="PopoverError.TLabel", justify="left", wraplength=P(380))
        self.label.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Button(self, text="Change rows...", width=-4, command=lambda: app.scope.act_open(True)).grid(
            row=1, column=0, sticky="w", pady=(P(6), 0))
        ttk.Button(self, text="Every row", width=-4, command=lambda: app.scope.act_apply({})).grid(
            row=1, column=1, sticky="w", padx=(P(4), 0), pady=(P(6), 0))

    def show(self, text: str, host: Any = None) -> None:
        """Over the middle of `host` (a card's body the tab names, `TabBase.no_rows_host`; the tab when None), its
        words wrapped in the host's width: over the middle of the tab it ran over two cards at 1280 (the Alignment
        tab's empty Positions card and the Candidates' empty text; W6-ui-after-scope)."""
        self.label.configure(text=text)
        if host is not None and host is not self.__dict__.get("_host"):
            self._host = host
            host.bind("<Configure>", lambda e=None: self._fit(), add="+")
        host = self.__dict__.get("_host")
        if host is None:
            self.place(relx=0.5, rely=0.35, anchor="center")
        else:
            self.place(in_=host, relx=0.5, rely=0.5, anchor="center")
        self._fit()
        self.lift()

    def _fit(self) -> None:
        """The words wrap in the host's width, at most P(380); the note never wider than its host."""
        host = self.__dict__.get("_host")
        if host is None or not self.winfo_manager():
            return
        P = theme.px
        w = host.winfo_width()
        room = P(380) if w <= 1 else max(P(120), min(P(380), w - 2 * P(10) - P(8)))
        if int(self.__dict__.get("_wrap", 0)) != room:
            self._wrap = room
            self.label.configure(wraplength=room)

    def hide(self) -> None:
        if self.winfo_manager():
            self.place_forget()

    def shown_text(self) -> str:
        return str(self.label.cget("text")) if self.winfo_manager() else ""
