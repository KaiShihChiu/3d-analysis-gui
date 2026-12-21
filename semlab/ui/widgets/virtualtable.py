"""VirtualTable: a table over a row source of any length that draws only the rows on screen.

Rows: any object with `len()` and `rows[i] -> sequence of cell values`, one per column. A source that
also has `column(j) -> sequence` (see `ColumnSource`) lets sorting work on whole columns at once.

Drawing: one canvas with a fixed pool of items (a background rectangle and one text per column for each
visible row); scrolling only changes their text and fill, so a million rows repaint like a hundred.

Sorting (header click) and filtering (the filter box, debounced 120 ms) compute a view, a sequence of
source row indices. Up to `SYNC_ROWS` rows that is done at once; above, as a thread job with the
table's own key (the latest request wins) while the old rows stay on screen.

Selection: click, Ctrl+click, Shift+click, arrows, Page Up/Down, Home/End (Shift extends), Ctrl+A.
Ctrl+C copies the selected rows as tab-separated text with a header line. Return or a double click
calls `on_activate(row)`.
"""
import math
import numbers
import time
import tkinter as tk
import weakref
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any, Callable, Iterable, List, Optional, Sequence, Set, Tuple

from semlab.ui import theme

SYNC_ROWS = 20000          # above this, sort, filter and copy run as thread jobs
TINT_BG = "#e0ecff"        # the header background of a tinted column (Column.tint)
_CHUNK = 50000
_YIELD_ROWS = 2000         # rows of a pure-Python loop between two cancel checks


def format_value(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        if v != v:
            return ""
        return "%.6g" % v
    if isinstance(v, str):
        return v
    if isinstance(v, numbers.Real) and not isinstance(v, (bool, numbers.Integral)):
        f = float(v)
        return "" if f != f else "%.6g" % f
    return str(v)


class Column(object):
    """`tint`: a colour for the header cell's background and the column's text (columns the program
    added beside a file's own, D-28). `color`: value -> text colour or None, per cell (an amber share)."""

    def __init__(self, key: str, title: Optional[str] = None, width: int = 120, anchor: str = "w",
                 fmt: Optional[Callable[[Any], str]] = None, minwidth: int = 36, tint: Optional[str] = None,
                 color: Optional[Callable[[Any], Optional[str]]] = None, tip: str = "", cut: str = "end") -> None:
        self.tip = tip                 # what the column's number answers: the header's tooltip
        self.cut = cut                 # where a long cell is cut: "end" ("abc..."), "middle" (a path: "C:\a...\b\c")
        self.key = key
        self.title = key if title is None else title
        self.width = width
        self.anchor = anchor           # 'w' left, 'e' right (numbers)
        self.fmt = fmt or format_value
        self.minwidth = minwidth
        self.tint = tint
        self.color = color


class ColumnSource(object):
    """Rows held as equal-length columns (lists, tuples or numpy arrays)."""

    def __init__(self, columns: Sequence[Sequence[Any]]) -> None:
        self._cols = list(columns)
        self._n = len(self._cols[0]) if self._cols else 0

    def __len__(self) -> int:
        return self._n

    def __getitem__(self, i: int) -> Tuple[Any, ...]:
        return tuple(c[i] for c in self._cols)

    def column(self, j: int) -> Sequence[Any]:
        return self._cols[j]


# ---------------------------------------------------------------------- computing a view

def _sort_key(v: Any) -> Tuple[int, int, Any]:
    if v is None:
        return (1, 0, 0.0)
    if isinstance(v, numbers.Real) and not isinstance(v, bool):
        f = float(v)
        if f != f:
            return (1, 0, 0.0)
        return (0, 0, f)
    s = str(v)
    return (1, 0, 0.0) if s == "" else (0, 1, s.lower())


def _check(ctx: Any) -> None:
    if ctx is not None:
        ctx.check()


def _filter_indices(rows: Any, needle: str, formats: Sequence[Callable[[Any], str]], ctx: Any) -> List[int]:
    # No voluntary GIL yields (time.sleep(0)) in loops like this one: when the worker takes the GIL
    # straight back, CPython counts a switch and the waiting Tk thread never forces one; it starves.
    out = []
    n = len(rows)
    for start in range(0, n, _YIELD_ROWS):
        _check(ctx)
        for i in range(start, min(n, start + _YIELD_ROWS)):
            row = rows[i]
            for j, fmt in enumerate(formats):
                if needle in fmt(row[j]).lower():
                    out.append(i)
                    break
    return out


def _column_list(rows: Any, j: int, idx: Sequence[int], full: bool, ctx: Any) -> Sequence[Any]:
    col = getattr(rows, "column", None)
    if col is not None:
        values = col(j)
        if full:
            return values
        return [values[i] for i in idx]
    out = []
    for start in range(0, len(idx), _YIELD_ROWS):
        _check(ctx)
        out.extend(rows[i][j] for i in idx[start:start + _YIELD_ROWS])
    return out


def _sort_python(values: Sequence[Any], idx: Sequence[int], ascending: bool) -> List[int]:
    keyed = [(_sort_key(values[k]), i) for k, i in enumerate(idx)]
    present = [p for p in keyed if p[0][0] == 0]
    missing = [p[1] for p in keyed if p[0][0] == 1]
    present.sort(key=lambda p: p[0], reverse=not ascending)
    return [p[1] for p in present] + missing


def _sort_numpy(values: Sequence[Any], idx: Sequence[int], ascending: bool, ctx: Any) -> Any:
    """Argsort in chunks of conversions and one GIL-releasing numpy sort."""
    import numpy as np
    n = len(values)
    arr = None
    if isinstance(values, np.ndarray) and values.dtype.kind in "biuf":
        arr = values.astype(np.float64)
    else:
        try:
            parts = []
            for start in range(0, n, _CHUNK):
                _check(ctx)
                parts.append(np.asarray(values[start:start + _CHUNK], dtype=np.float64))
            arr = np.concatenate(parts) if parts else np.zeros(0)
        except (TypeError, ValueError):
            arr = None
    if arr is not None:
        order = np.argsort(arr, kind="stable")
        nan = np.isnan(arr[order])
        valid, missing = order[~nan], order[nan]
        if not ascending:
            valid = valid[::-1]
    else:
        parts = []
        for start in range(0, n, _CHUNK):
            _check(ctx)
            parts.append(np.array(["" if v is None else str(v).lower() for v in values[start:start + _CHUNK]]))
        sarr = np.concatenate(parts) if parts else np.zeros(0, dtype="U1")
        order = np.argsort(sarr, kind="stable")
        empty = sarr[order] == ""
        valid, missing = order[~empty], order[empty]
        if not ascending:
            valid = valid[::-1]
    _check(ctx)
    order = np.concatenate([valid, missing])
    return np.asarray(idx, dtype=np.int64)[order]


def compute_view(rows: Any, filter_text: str, sort: Optional[Tuple[int, bool]],
                 formats: Sequence[Callable[[Any], str]], track: Optional[int] = None,
                 ctx: Any = None) -> Tuple[Sequence[int], Optional[int]]:
    """The source indices to show, filtered then sorted, and the view position of row `track`."""
    n = len(rows)
    needle = (filter_text or "").strip().lower()
    idx = range(n)   # type: Sequence[int]
    full = True
    if needle:
        idx = _filter_indices(rows, needle, formats, ctx)
        full = False
    if sort is not None and len(idx) > 1:
        j, ascending = sort
        values = _column_list(rows, j, idx, full, ctx)
        if len(idx) > SYNC_ROWS:
            idx = _sort_numpy(values, idx, ascending, ctx)
        else:
            idx = _sort_python(values, idx, ascending)
    pos = None
    if track is not None:
        if isinstance(idx, range):
            pos = track if 0 <= track < n else None
        elif isinstance(idx, list):
            try:
                pos = idx.index(track)
            except ValueError:
                pos = None
        else:
            import numpy as np
            hit = np.flatnonzero(idx == track)
            pos = int(hit[0]) if len(hit) else None
    return idx, pos


def _view_job(ctx: Any, rows: Any, filter_text: str, sort: Optional[Tuple[int, bool]],
              formats: Sequence[Callable[[Any], str]], track: Optional[int]) -> Tuple[Sequence[int], Optional[int]]:
    return compute_view(rows, filter_text, sort, formats, track, ctx)


def rows_as_tsv(rows: Any, view: Sequence[int], selected: Optional[Set[int]],
                columns: Sequence[Column], ctx: Any = None) -> str:
    """The selected rows (all of `view` when `selected` is None) in view order as TSV with a header."""
    lines = ["\t".join(c.title for c in columns)]
    fmts = [c.fmt for c in columns]
    n = len(view)
    for start in range(0, n, _YIELD_ROWS):
        _check(ctx)
        for k in range(start, min(n, start + _YIELD_ROWS)):
            i = int(view[k])
            if selected is not None and i not in selected:
                continue
            row = rows[i]
            lines.append("\t".join(f(row[j]).replace("\t", " ").replace("\n", " ") for j, f in enumerate(fmts)))
    return "\n".join(lines) + "\n"


def _tsv_job(ctx: Any, rows: Any, view: Sequence[int], selected: Optional[Set[int]],
             columns: Sequence[Column]) -> str:
    return rows_as_tsv(rows, view, selected, columns, ctx)


# ---------------------------------------------------------------------- the widget

_TABLES = weakref.WeakSet()     # every live table, for View > Interface size
_MEASURED = {}                  # (font name, font size, text) -> width: a Tcl call each waits for the GIL


def _measure(font: Any, size: Any, text: str) -> int:
    """`font.measure(text)`, remembered per font and size: fit_columns measured the same strings on every
    rescan, each a Tcl call that waits for the GIL while a job runs (40 ms of Registry listing, W3-ui-tabs-e)."""
    key = (font.name, size, text)
    w = _MEASURED.get(key)
    if w is None:
        if len(_MEASURED) > 20000:
            _MEASURED.clear()
        w = _MEASURED[key] = font.measure(text)
    return w


def fonts_changed() -> int:
    """Every live table takes the new font's row and header height; returns how many."""
    n = 0
    for t in list(_TABLES):
        try:
            if t.winfo_exists():
                t.font_changed()
                n += 1
        except tk.TclError:
            pass
    return n


class VirtualTable(ttk.Frame):
    def __init__(self, master: Any, columns: Sequence[Any], rows: Any = (), jobs: Any = None,
                 show_filter: bool = True, selectmode: str = "extended",
                 on_select: Optional[Callable[[], None]] = None,
                 on_activate: Optional[Callable[[int], None]] = None,
                 empty_text: str = "No rows", job_name: str = "Table", **kw: Any) -> None:
        super(VirtualTable, self).__init__(master, **kw)
        _TABLES.add(self)
        self.columns = [c if isinstance(c, Column) else Column(*c) for c in columns]
        self._rows = rows
        self._view = range(len(rows))     # type: Sequence[int]
        self._jobs = jobs
        self._job_key = "vtable:%d" % id(self)
        self._job_name = job_name
        self._filter = ""
        self._sort = None                 # type: Optional[Tuple[int, bool]]
        self._top = 0
        self._cursor = None               # type: Optional[int]   view position
        self._anchor = None               # type: Optional[int]
        self._sel = set()                 # type: Set[int]        source rows
        self._sel_all = False
        self.selectmode = selectmode
        self.on_select = on_select
        self.on_activate = on_activate
        # (data row, column index, event) -> True when the click was taken (the selection is left alone)
        self.on_cell_click = None         # type: Optional[Callable[[int, int, Any], bool]]
        self._empty_text = empty_text
        self.cut_empty = False            # True: the empty text is cut to the body's width, the whole in `empty_whole()`
        self._busy_text = ""
        self._repaint_pending = False
        self._filter_after = None
        self._nvis = 0
        self._items = []                  # type: List[Tuple[int, List[int]]]
        self._cache = []                  # type: List[List[Any]]
        self._drag = None                 # type: Optional[Tuple[int, int, int]]
        self.last_repaint_ms = 0.0

        c = theme.COLORS
        self._colors = c
        self._font = tkfont.nametofont("TkDefaultFont")
        self._hfont = tkfont.nametofont("TkHeadingFont")
        line = self._font.metrics("linespace")
        self.row_h = line + theme.px(8)
        self._head_h = self._hfont.metrics("linespace") + theme.px(10)
        self._char_w = max(1.0, self._font.measure("abcdefghijklmnopqrstuvwxyz0123456789") / 36.0)

        self.columnconfigure(0, weight=1)
        r = 0
        self._filter_var = tk.StringVar()
        self.filter_entry = None          # type: Optional[ttk.Entry]
        self._count_label = None          # type: Optional[ttk.Label]
        if show_filter:
            bar = ttk.Frame(self)
            bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, theme.px(4)))
            bar.columnconfigure(0, weight=1)
            self.filter_entry = ttk.Entry(bar, textvariable=self._filter_var)
            self.filter_entry.grid(row=0, column=0, sticky="ew")
            self._count_label = ttk.Label(bar, style="Muted.TLabel")
            self._count_label.grid(row=0, column=1, padx=(theme.px(8), 0))
            self._filter_var.trace_add("write", lambda *a: self._filter_typed())
            r = 1
        self.header = tk.Canvas(self, height=self._head_h, highlightthickness=0, bd=0, background=c["header"])
        self.header.grid(row=r, column=0, sticky="ew")
        self.body = tk.Canvas(self, highlightthickness=1, highlightbackground=c["border"],
                              highlightcolor=c["accent"], bd=0, background=c["panel"], takefocus=1,
                              width=400, height=200)
        self.body.grid(row=r + 1, column=0, sticky="nsew")
        self.rowconfigure(r + 1, weight=1)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.yview)
        self.vsb.grid(row=r + 1, column=1, sticky="ns")
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.xview)
        self.hsb.grid(row=r + 2, column=0, sticky="ew")
        self.body.configure(xscrollcommand=self.hsb.set)
        self._msg_id = self.body.create_text(0, 0, text="", fill=c["muted"], anchor="center")
        self._busy_id = self.header.create_text(0, 0, text="", fill=c["accent"], anchor="e",
                                                font="TkDefaultFont")

        b = self.body
        b.bind("<Configure>", lambda e: self._layout())
        b.bind("<Button-1>", self._click)
        b.bind("<Double-Button-1>", self._double)
        b.bind("<MouseWheel>", self._wheel)
        b.bind("<Shift-MouseWheel>", self._hwheel)
        b.bind("<Button-4>", lambda e: self.scroll_rows(-3))
        b.bind("<Button-5>", lambda e: self.scroll_rows(3))
        for key, step in (("Up", -1), ("Down", 1), ("Prior", "-page"), ("Next", "page"),
                          ("Home", "home"), ("End", "end")):
            b.bind("<%s>" % key, lambda e, s=step: self._key_move(s, extend=False))
            b.bind("<Shift-%s>" % key, lambda e, s=step: self._key_move(s, extend=True))
        b.bind("<Control-a>", lambda e: self.select_all())
        b.bind("<Control-c>", lambda e: self.copy_selection())
        b.bind("<Return>", lambda e: self._activate_cursor())
        b.bind("<Control-f>", lambda e: self.focus_filter())
        h = self.header
        h.bind("<Button-1>", self._head_press)
        h.bind("<B1-Motion>", self._head_drag)
        h.bind("<ButtonRelease-1>", self._head_release)
        h.bind("<Motion>", self._head_motion)
        h.bind("<Configure>", lambda e: self._draw_header())
        from semlab.ui.widgets.tooltip import Tooltip
        self.head_tooltip = Tooltip(h, self.head_tip)
        self._draw_header()
        self._update_count()

    # ------------------------------------------------------------------ data

    def set_rows(self, rows: Any) -> None:
        """New data. Sort and filter are kept and applied; the selection is cleared."""
        self._rows = rows
        self._sel = set()
        self._sel_all = False
        self._cursor = None
        self._anchor = None
        self._view = range(len(rows))
        self._top = 0
        if self._filter or self._sort is not None:
            self._recompute(track=None)
        else:
            self._after_view_change()

    def set_columns(self, columns: Sequence[Any]) -> None:
        self.columns = [c if isinstance(c, Column) else Column(*c) for c in columns]
        self._sort = None
        self._rebuild_items()
        self._draw_header()
        self.repaint()

    def widths_changed(self) -> None:
        """Redraw after a caller set `Column.width` by hand (the sort and the rows stay)."""
        self._draw_header()
        self._place_items()
        self._invalidate_cache()
        self.repaint()

    def fit_columns(self, sample: int = 300, fill: Optional[str] = None, grow_only: bool = False) -> None:
        """Every column takes the width its title and content need (the first `sample` rows), so a
        short table never cuts a value while space is free. Only the longest strings are measured:
        a few Tcl calls per column, whatever the row count. `fill`: the key of a column that takes the
        width the others leave instead (at least its minwidth, at most what it needs; a path cut in its
        middle, D-44), in the same single redraw. `grow_only` (W15 H, a left pane's list): never narrower than the width
        the column had at the first fit, so an empty list and a full one keep the columns they were built with and a long
        name makes its column wider than the pane (the bar under the table scrolls over it)."""
        from tkinter import font as tkfont
        try:
            body_font = tkfont.nametofont("TkDefaultFont")
            head_font = tkfont.nametofont("TkHeadingFont")
        except tk.TclError:
            return
        rows = self._rows
        n = min(len(rows), sample)
        cw, hcw = self._char_w, self._hfont_char()
        bsize, hsize = body_font.cget("size"), head_font.cget("size")
        by_col = hasattr(rows, "column")
        for j, col in enumerate(self.columns):
            # a ColumnSource gives the column itself: rows[i][j] built a whole row per cell (75 ms of a
            # 90 ms Tk stall when the Registry listed its files during a model run, W3-ui-tabs-e)
            vals = rows.column(j)[:n] if by_col else [rows[i][j] for i in range(n)]
            texts = sorted(set(col.fmt(v) for v in vals), key=len)[-3:]
            need = max([_measure(head_font, hsize, col.title) + 16, int(len(col.title) * hcw) + 14] +
                       [max(_measure(body_font, bsize, s) + 16, int(len(s) * cw) + 14) for s in texts])
            if grow_only:
                need = max(need, self.__dict__.setdefault("_floor_w", {}).setdefault(col.key, col.width))
            col.width = max(col.minwidth, need)
        if fill is not None:
            self.fill_need = self.fill_width(fill)
        self._draw_header()
        self._place_items()
        self._invalidate_cache()
        self.repaint()

    fill_need = 0

    def fit_headers(self) -> None:
        """D-55: every column at least as wide as its title (its given width otherwise), once, from no row: a table
        whose widths come from its titles and its build keeps them when rows come (fit_columns on each fill moved
        the Experiments list's Name from 63 to 229 px with the first run)."""
        from tkinter import font as tkfont
        try:
            head_font = tkfont.nametofont("TkHeadingFont")
        except tk.TclError:
            return
        hcw, hsize = self._hfont_char(), head_font.cget("size")
        for col in self.columns:
            need = max(_measure(head_font, hsize, col.title) + 16, int(len(col.title) * hcw) + 14)
            col.width = max(col.width, col.minwidth, need)
        self.widths_changed()

    def fit_per_set(self) -> bool:
        """D-55 (W7-ui-layout-rest): the widths of a column set (its keys and titles) are fixed: the first time a
        set is shown its columns take their build widths, at least their titles' (fit_headers); every later fill
        with the same set gives them those widths again. Never from the rows: a table whose columns change per item
        (a run's features, a compare's runs, an output's columns) refitted on each fill moved with its data.
        True when the set was new."""
        sig = tuple((c.key, c.title) for c in self.columns)
        book = self.__dict__.setdefault("_set_widths", {})
        widths = book.get(sig)
        if widths is not None:
            if [c.width for c in self.columns] != widths:
                for c, w in zip(self.columns, widths):
                    c.width = w
                self.widths_changed()
            self._refill()
            return False
        self.fit_headers()
        book[sig] = [c.width for c in self.columns]
        self._refill()
        return True

    def keep_filled(self, key: str) -> None:
        """D-55 (W7-ui-layout-stable): column `key` takes the body width the other columns leave (at least its
        minwidth), from the table's width alone, never from its rows: the columns keep their widths when rows come."""
        self._kept_filled = key
        self.body.bind("<Configure>", lambda e=None: self._refill(), add="+")
        self._refill()

    def _refill(self) -> None:
        key = getattr(self, "_kept_filled", None)
        if key is None:
            return
        keys = [c.key for c in self.columns]
        if key not in keys:
            return
        avail = int(self.body.winfo_width())
        if avail < 50:
            return
        j = keys.index(key)
        col = self.columns[j]
        rest = sum(c.width for k, c in enumerate(self.columns) if k != j)
        w = max(col.minwidth, avail - rest - 2)
        if w != col.width:
            col.width = w
            self.widths_changed()

    def fill_width(self, key: str, need: Optional[int] = None) -> int:
        """Give column `key` the body width the other columns leave, between its minwidth and `need` (by
        default its width now, as fit_columns set it); returns the width it needs. No redraw."""
        j = [c.key for c in self.columns].index(key)
        col = self.columns[j]
        need = col.width if need is None else need
        avail = int(self.body.winfo_width())
        if avail >= 50:
            rest = sum(c.width for k, c in enumerate(self.columns) if k != j)
            col.width = max(col.minwidth, min(need, avail - rest - 2))
        return need

    @property
    def rows(self) -> Any:
        return self._rows

    def view_len(self) -> int:
        return len(self._view)

    def view_row(self, pos: int) -> int:
        """Source index of view position `pos`."""
        return int(self._view[pos])

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        self.repaint()

    def empty_whole(self) -> str:
        """The whole empty text ('' while rows are shown); `cut_empty` tables may draw it cut."""
        return "" if len(self._view) else str(self._empty_text)

    # ------------------------------------------------------------------ sort and filter

    def sort_by(self, key: Optional[str], ascending: bool = True) -> None:
        if key is None:
            self._sort = None
        else:
            j = [c.key for c in self.columns].index(key)
            self._sort = (j, bool(ascending))
        self._draw_header()
        self._recompute(track=self.current())

    def set_filter(self, text: str) -> None:
        if self.filter_entry is not None and self._filter_var.get() != text:
            self._filter_var.set(text)       # the trace schedules; apply now instead
            if self._filter_after is not None:
                self.after_cancel(self._filter_after)
                self._filter_after = None
        self._filter = text
        self._recompute(track=self.current())

    @property
    def sort(self) -> Optional[Tuple[str, bool]]:
        return None if self._sort is None else (self.columns[self._sort[0]].key, self._sort[1])

    @property
    def filter_text(self) -> str:
        return self._filter

    def focus_filter(self) -> None:
        if self.filter_entry is not None:
            self.filter_entry.focus_set()
            self.filter_entry.select_range(0, "end")

    def _filter_typed(self) -> None:
        if self._filter_after is not None:
            self.after_cancel(self._filter_after)
        self._filter_after = self.after(120, self._filter_apply)

    def _filter_apply(self) -> None:
        self._filter_after = None
        text = self._filter_var.get()
        if text != self._filter:
            self._filter = text
            self._recompute(track=self.current())

    def _recompute(self, track: Optional[int]) -> None:
        n = len(self._rows)
        formats = [c.fmt for c in self.columns]
        if not self._filter.strip() and self._sort is None:
            if self._jobs is not None:
                self._jobs.cancel_key(self._job_key)
            self._set_busy("")
            self._apply_view(range(n), track if track is not None and track < n else None)
            return
        if self._jobs is None or n <= SYNC_ROWS:
            view, pos = compute_view(self._rows, self._filter, self._sort, formats, track)
            self._apply_view(view, pos)
            return
        self._set_busy("Filtering..." if self._filter.strip() else "Sorting...")
        self._jobs.submit(_view_job, self._rows, self._filter, self._sort, formats, track,
                          name="%s: %s" % (self._job_name, "filter" if self._filter.strip() else "sort"),
                          key=self._job_key, on_done=lambda r: self._apply_view(r[0], r[1]),
                          on_error=lambda e, tb: self._set_busy("Could not sort: %s" % e))

    def _apply_view(self, view: Sequence[int], pos: Optional[int]) -> None:
        self._set_busy("")
        self._view = view
        self._cursor = pos
        if pos is None:
            self._top = 0
        else:
            self._ensure_visible(pos)
        self._after_view_change()

    def _after_view_change(self) -> None:
        self._clamp_top()
        self._update_scrollbar()
        self._update_count()
        self.repaint()

    def _update_count(self) -> None:
        if self._count_label is None:
            return
        n, v = len(self._rows), len(self._view)
        from semlab.ui.words import count
        self._count_label.configure(text=(count(n, "row") if v == n else "{:,} of {:,}".format(v, n)))

    def _set_busy(self, text: str) -> None:
        self._busy_text = text
        self.header.itemconfigure(self._busy_id, text=text)
        self.header.coords(self._busy_id, self.header.canvasx(self.header.winfo_width()) - 8,
                           self._head_h / 2)

    # ------------------------------------------------------------------ selection

    def selection(self) -> List[int]:
        """Selected source rows, in view order when the view is small, else ascending."""
        if self._sel_all:
            return [int(i) for i in self._view]
        if len(self._view) <= SYNC_ROWS:
            return [int(i) for i in self._view if int(i) in self._sel]
        return sorted(self._sel)

    def is_selected(self, row: int) -> bool:
        return self._sel_all or row in self._sel

    def current(self) -> Optional[int]:
        """The source row under the keyboard cursor."""
        if self._cursor is None or self._cursor >= len(self._view):
            return None
        return int(self._view[self._cursor])

    def select(self, rows: Iterable[int], see: bool = True) -> None:
        rows = list(rows)
        self._sel_all = False
        self._sel = set(int(r) for r in rows)
        if rows:
            pos = self._view_pos(rows[0])
            if pos is not None:
                self._cursor = self._anchor = pos
                if see:
                    self._ensure_visible(pos)
        self._selection_changed()

    def select_all(self) -> str:
        if self.selectmode == "extended":
            self._sel_all = True
            self._sel = set()
            self._selection_changed()
        return "break"

    def clear_selection(self) -> None:
        self._sel_all = False
        self._sel = set()
        self._selection_changed()

    def _view_pos(self, row: int) -> Optional[int]:
        v = self._view
        if isinstance(v, range):
            return row if 0 <= row < len(v) else None
        if isinstance(v, list):
            try:
                return v.index(row)
            except ValueError:
                return None
        import numpy as np
        hit = np.flatnonzero(np.asarray(v) == row)
        return int(hit[0]) if len(hit) else None

    def _selection_changed(self) -> None:
        self._update_scrollbar()
        self.repaint()
        if self.on_select is not None:
            self.on_select()

    def _set_cursor(self, pos: int, extend: bool, toggle: bool = False) -> None:
        n = len(self._view)
        if n == 0:
            return
        pos = max(0, min(n - 1, pos))
        row = int(self._view[pos])
        if extend and self.selectmode == "extended" and self._anchor is not None:
            lo, hi = sorted((self._anchor, pos))
            if self._sel_all:
                self._sel_all = False
            self._sel = set(int(self._view[k]) for k in range(lo, hi + 1))
        elif toggle and self.selectmode == "extended":
            if self._sel_all:
                self._sel = set(int(i) for i in self._view)
                self._sel_all = False
            if row in self._sel:
                self._sel.discard(row)
            else:
                self._sel.add(row)
            self._anchor = pos
        else:
            self._sel_all = False
            self._sel = {row}
            self._anchor = pos
        self._cursor = pos
        self._ensure_visible(pos)
        self._selection_changed()

    def _key_move(self, step: Any, extend: bool) -> str:
        n = len(self._view)
        if n == 0:
            return "break"
        cur = self._cursor if self._cursor is not None else -1
        page = max(1, self._full_rows() - 1)
        if step == "page":
            target = cur + page
        elif step == "-page":
            target = cur - page
        elif step == "home":
            target = 0
        elif step == "end":
            target = n - 1
        else:
            target = cur + step if cur >= 0 else 0
        self._set_cursor(target, extend)
        return "break"

    def _activate_cursor(self) -> str:
        row = self.current()
        if row is not None and self.on_activate is not None:
            self.on_activate(row)
        return "break"

    def copy_selection(self) -> str:
        """Ctrl+C: the selected rows (or the cursor row) as TSV on the clipboard."""
        if not self._sel_all and not self._sel:
            cur = self.current()
            if cur is None:
                return "break"
            selected = {cur}   # type: Optional[Set[int]]
        else:
            selected = None if self._sel_all else set(self._sel)
        count = len(self._view) if selected is None else len(selected)
        if self._jobs is None or len(self._view) <= SYNC_ROWS:
            self._to_clipboard(rows_as_tsv(self._rows, self._view, selected, self.columns))
        else:
            self._set_busy("Copying %s rows..." % "{:,}".format(count))
            self._jobs.submit(_tsv_job, self._rows, self._view, selected, list(self.columns),
                              name="%s: copy" % self._job_name, key=self._job_key + ":copy",
                              on_done=lambda text: (self._set_busy(""), self._to_clipboard(text)),
                              on_error=lambda e, tb: self._set_busy("Copy failed: %s" % e))
        return "break"

    def _to_clipboard(self, text: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)

    # ------------------------------------------------------------------ scrolling

    def _full_rows(self) -> int:
        h = self.body.winfo_height()
        return max(1, int(h // self.row_h))

    def _clamp_top(self) -> None:
        n = len(self._view)
        self._top = max(0, min(self._top, max(0, n - self._full_rows())))

    def _ensure_visible(self, pos: int) -> None:
        full = self._full_rows()
        if pos < self._top:
            self._top = pos
        elif pos >= self._top + full:
            self._top = pos - full + 1
        self._clamp_top()
        self._update_scrollbar()

    def scroll_rows(self, k: int) -> None:
        self.set_top(self._top + k)

    def see(self, row: int) -> None:
        """Scroll so that data row `row` is in view; the selection and on_select are left alone (a
        re-select would run the page's click again: W3-ui-train-facts, two note lines re-selecting each
        other looped)."""
        pos = self._view_pos(int(row))
        if pos is None:
            return
        old = self._top
        self._ensure_visible(pos)
        if self._top != old:
            self.schedule_repaint()

    def set_top(self, top: int) -> None:
        old = self._top
        self._top = int(top)
        self._clamp_top()
        if self._top != old:
            self._update_scrollbar()
            self.schedule_repaint()

    @property
    def top(self) -> int:
        return self._top

    def yview(self, *args: Any) -> None:
        n = len(self._view)
        if not args or n == 0:
            return
        if args[0] == "moveto":
            self.set_top(int(float(args[1]) * n))
        elif args[0] == "scroll":
            k = int(args[1])
            self.set_top(self._top + (k * max(1, self._full_rows() - 1) if args[2] == "pages" else k))

    def xview(self, *args: Any) -> None:
        self.body.xview(*args)
        self.header.xview(*args)

    def _update_scrollbar(self) -> None:
        n = len(self._view)
        if n == 0:
            self.vsb.set(0.0, 1.0)
            return
        full = self._full_rows()
        self.vsb.set(self._top / float(n), min(1.0, (self._top + full) / float(n)))

    def _wheel(self, e: Any) -> str:
        steps = -int(e.delta / 120) if abs(e.delta) >= 120 else (-1 if e.delta > 0 else 1)
        self.scroll_rows(steps * 3)
        return "break"

    def _hwheel(self, e: Any) -> str:
        self.xview("scroll", -1 if e.delta > 0 else 1, "units")
        return "break"

    # ------------------------------------------------------------------ mouse

    def _row_at(self, y: int) -> Optional[int]:
        pos = self._top + int(y // self.row_h)
        return pos if 0 <= pos < len(self._view) else None

    def _click(self, e: Any) -> None:
        self.body.focus_set()
        pos = self._row_at(e.y)
        if pos is None:
            return
        ctrl = bool(e.state & 0x0004)
        shift = bool(e.state & 0x0001)
        if self.on_cell_click is not None and not ctrl and not shift:
            hit = self.cell_at(e.x, e.y)
            if hit is not None and self.on_cell_click(hit[0], hit[1], e):
                return
        self._set_cursor(pos, extend=shift, toggle=ctrl and not shift)

    def _double(self, e: Any) -> None:
        pos = self._row_at(e.y)
        if pos is not None and self.on_activate is not None:
            self.on_activate(int(self._view[pos]))

    # ------------------------------------------------------------------ header

    def _col_x(self) -> List[int]:
        xs, x = [], 0
        for c in self.columns:
            xs.append(x)
            x += c.width
        xs.append(x)
        return xs

    def _draw_header(self) -> None:
        h = self.header
        c = self._colors
        h.delete("col")
        xs = self._col_x()
        for j, col in enumerate(self.columns):
            x0, x1 = xs[j], xs[j + 1]
            title = col.title
            if self._sort is not None and self._sort[0] == j:
                title += "  ▲" if self._sort[1] else "  ▼"
            tx = x0 + 6 if col.anchor == "w" else x1 - 6
            if col.tint:
                h.create_rectangle(x0, 0, x1 - 1, self._head_h - 1, width=0, fill=TINT_BG, tags="col")
            h.create_text(tx, self._head_h / 2, text=self._fit(title, col.width, self._hfont_char()),
                          anchor=col.anchor, font="TkHeadingFont", fill=col.tint or c["text"], tags="col")
            h.create_line(x1 - 1, 4, x1 - 1, self._head_h - 4, fill=c["border"], tags="col")
        h.create_line(0, self._head_h - 1, xs[-1] + 2000, self._head_h - 1, fill=c["border"], tags="col")
        h.configure(scrollregion=(0, 0, xs[-1], self._head_h))
        self.body.configure(scrollregion=(0, 0, xs[-1], max(1, self.body.winfo_height())))
        h.tag_raise(self._busy_id)

    def _hfont_char(self) -> float:
        return self._char_w * 1.08

    def _border_at(self, x: float) -> Optional[int]:
        xs = self._col_x()
        for j in range(len(self.columns)):
            if abs(x - xs[j + 1]) <= 5:
                return j
        return None

    def head_tip(self, e: Any) -> Optional[str]:
        """The tooltip of the header cell under the mouse: the column's `tip`, else its title when the
        header cut it."""
        x = self.header.canvasx(e.x)
        xs = self._col_x()
        for j, col in enumerate(self.columns):
            if xs[j] <= x < xs[j + 1]:
                if col.tip:
                    return "%s: %s" % (col.title, col.tip)
                return None
        return None

    def _head_motion(self, e: Any) -> None:
        x = self.header.canvasx(e.x)
        self.header.configure(cursor="sb_h_double_arrow" if self._border_at(x) is not None else "")

    def _head_press(self, e: Any) -> None:
        x = self.header.canvasx(e.x)
        j = self._border_at(x)
        if j is not None:
            self._drag = (j, int(x), self.columns[j].width)
        else:
            self._drag = None

    def _head_drag(self, e: Any) -> None:
        if self._drag is None:
            return
        j, x0, w0 = self._drag
        col = self.columns[j]
        col.width = max(col.minwidth, w0 + int(self.header.canvasx(e.x)) - x0)
        self._draw_header()
        self._place_items()
        self._invalidate_cache()
        self.repaint()

    def _head_release(self, e: Any) -> None:
        if self._drag is not None:
            self._drag = None
            return
        x = self.header.canvasx(e.x)
        xs = self._col_x()
        for j in range(len(self.columns)):
            if xs[j] <= x < xs[j + 1]:
                key = self.columns[j].key
                asc = not (self._sort is not None and self._sort[0] == j and self._sort[1])
                self.sort_by(key, asc)
                return

    # ------------------------------------------------------------------ drawing

    def font_changed(self) -> None:
        """View > Interface size changed the fonts: row and header heights follow (ui.md section 2)."""
        line = self._font.metrics("linespace")
        self.row_h = line + theme.px(8)
        self._head_h = self._hfont.metrics("linespace") + theme.px(10)
        self._char_w = max(1.0, self._font.measure("abcdefghijklmnopqrstuvwxyz0123456789") / 36.0)
        try:
            self.header.configure(height=self._head_h)
        except (AttributeError, tk.TclError):
            pass
        self._rebuild_items()
        self._nvis = -1
        self._layout()
        self._draw_header()

    def _layout(self) -> None:
        h = self.body.winfo_height()
        nvis = int(math.ceil(h / float(self.row_h))) + 1
        if nvis != self._nvis or len(self._items) != nvis:
            self._nvis = nvis
            self._resize_items()
        self.body.configure(scrollregion=(0, 0, self._col_x()[-1], max(1, h)))
        self.body.coords(self._msg_id, self.body.canvasx(self.body.winfo_width() / 2), h / 2)
        # a table that loses lines keeps its cursor row in view when it was in view (a note line under the
        # table took its last lines and hid the selected row: W3-ui-train-facts)
        old_full = self.__dict__.get("_laid_full")
        full = self._full_rows()
        self._laid_full = full
        cur = self._cursor
        if (old_full is not None and full < old_full and cur is not None and self._sel
                and 0 <= cur < len(self._view) and self._top <= cur < self._top + old_full):
            self._ensure_visible(cur)
        self._clamp_top()
        self._update_scrollbar()
        self._set_busy(self._busy_text)
        self.repaint()

    def _rebuild_items(self) -> None:
        b = self.body
        for rect, texts in self._items:
            b.delete(rect)
            for t in texts:
                b.delete(t)
        self._items = []
        for _ in range(self._nvis):
            rect = b.create_rectangle(0, 0, 0, 0, width=0, fill=self._colors["panel"])
            texts = [b.create_text(0, 0, text="", anchor=col.anchor, fill=col.tint or self._colors["text"],
                                   font="TkDefaultFont") for col in self.columns]
            self._items.append((rect, texts))
        b.tag_raise(self._msg_id)
        self._place_items()
        self._invalidate_cache()

    def _resize_items(self) -> None:
        """A height change adds or drops only the rows it needs: every Tcl call costs up to a GIL
        switch interval while a worker thread runs, so a full rebuild on each resize showed as a
        50 ms stall during an alignment search."""
        b = self.body
        n0 = len(self._items)
        if not self._items or (self._cache and len(self._cache[0]) != 1 + len(self.columns)):
            self._rebuild_items()
            return
        if self._nvis < n0:
            for rect, texts in self._items[self._nvis:]:
                b.delete(rect, *texts)
            del self._items[self._nvis:]
            del self._cache[self._nvis:]
            return
        for _ in range(self._nvis - n0):
            rect = b.create_rectangle(0, 0, 0, 0, width=0, fill=self._colors["panel"])
            texts = [b.create_text(0, 0, text="", anchor=col.anchor, fill=col.tint or self._colors["text"],
                                   font="TkDefaultFont") for col in self.columns]
            self._items.append((rect, texts))
            self._cache.append([None] * (1 + len(self.columns)))
        b.tag_raise(self._msg_id)
        self._place_items(start=n0)

    def _place_items(self, start: int = 0) -> None:
        b = self.body
        xs = self._col_x()
        width = max(xs[-1], b.winfo_width()) + 2000
        for r, (rect, texts) in enumerate(self._items):
            if r < start:
                continue
            y0 = r * self.row_h
            b.coords(rect, 0, y0, width, y0 + self.row_h)
            ym = y0 + self.row_h / 2.0
            for j, t in enumerate(texts):
                col = self.columns[j] if j < len(self.columns) else None
                if col is None:
                    continue
                b.coords(t, xs[j] + 6 if col.anchor == "w" else xs[j + 1] - 6, ym)

    def _invalidate_cache(self) -> None:
        self._cache = [[None] * (1 + len(self.columns)) for _ in self._items]

    @staticmethod
    def _fit(text: str, width: int, char_w: float, cut: str = "end") -> str:
        room = int((width - 12) / char_w)
        if len(text) <= room:
            return text
        if room <= 1:
            return ""
        if cut == "middle" and room >= 5:
            # a path keeps its drive and its last folders (D-44): the tail gets the larger half
            head = (room - 1) // 3
            tail = room - 1 - head
            return text[:head] + "…" + text[len(text) - tail:]
        return text[:room - 1] + "…"

    def cell_text(self, row: int, key: str) -> str:
        """The text column `key` shows for data row `row` (cut to the column's width as drawn)."""
        j = [c.key for c in self.columns].index(key)
        col = self.columns[j]
        return self._fit(col.fmt(self._rows[row][j]), col.width, self._char_w, col.cut)

    def cell_at(self, x: float, y: float) -> Optional[Tuple[int, int]]:
        """(data row, column index) under the body point (x, y) in widget coordinates, or None."""
        pos = self._row_at(int(y))
        if pos is None:
            return None
        cx = self.body.canvasx(x)
        xs = self._col_x()
        for j in range(len(self.columns)):
            if xs[j] <= cx < xs[j + 1]:
                return int(self._view[pos]), j
        return None

    def cell_box(self, row: int, j: int) -> Optional[Tuple[int, int, int, int]]:
        """(x, y, width, height) of a shown cell in body widget coordinates, or None when it is scrolled away."""
        pos = self._view_pos(int(row))
        if pos is None or not (self._top <= pos < self._top + self._full_rows()):
            return None                 # scrolled away, or only partly in view
        xs = self._col_x()
        x0 = int(xs[j] - self.body.canvasx(0))
        return x0, int((pos - self._top) * self.row_h), int(xs[j + 1] - xs[j]), int(self.row_h)

    def refresh(self) -> None:
        """Repaint every shown cell after the caller changed the rows' values in place; the view, the
        sort order and the selection stay (a filter or sort is not computed again)."""
        self._invalidate_cache()
        self.repaint()

    def schedule_repaint(self) -> None:
        if not self._repaint_pending:
            self._repaint_pending = self.after_idle(self._idle_repaint)

    def _idle_repaint(self) -> None:
        self._repaint_pending = False
        self.repaint()

    def destroy(self) -> None:
        for pending in (self._repaint_pending, self._filter_after):
            if pending:
                try:
                    self.after_cancel(pending)
                except (tk.TclError, ValueError):
                    pass
        self._repaint_pending = False
        self._filter_after = None
        if self._jobs is not None:
            self._jobs.cancel_key(self._job_key)
            self._jobs.cancel_key(self._job_key + ":copy")
        super(VirtualTable, self).destroy()

    def repaint(self) -> float:
        """Draw the visible rows now; returns the time it took in ms."""
        t0 = time.perf_counter()
        b = self.body
        c = self._colors
        view = self._view
        n = len(view)
        rows = self._rows
        cols = self.columns
        fmts = [col.fmt for col in cols]
        colors = [getattr(col, "color", None) for col in cols]
        widths = [col.width for col in cols]
        cuts = [col.cut for col in cols]
        cw = self._char_w
        sel_all = self._sel_all
        sel = self._sel
        cursor = self._cursor
        stripe, panel, select = c["stripe"], c["panel"], c["select"]
        for r, (rect, texts) in enumerate(self._items):
            cache = self._cache[r]
            pos = self._top + r
            if pos < n:
                src = int(view[pos])
                row = rows[src]
                if sel_all or src in sel:
                    fill = select
                else:
                    fill = stripe if pos % 2 else panel
                if pos == cursor:
                    fill = fill + "|"   # cursor row keeps its fill; outline drawn below
                if cache[0] != fill:
                    b.itemconfigure(rect, fill=fill.rstrip("|"),
                                    outline=c["accent"] if fill.endswith("|") else "",
                                    width=1 if fill.endswith("|") else 0)
                    cache[0] = fill
                for j, t in enumerate(texts):
                    s = self._fit(fmts[j](row[j]), widths[j], cw, cuts[j])
                    cfn = colors[j]
                    if cfn is not None:
                        fg = cfn(row[j]) or cols[j].tint or c["text"]
                        if cache[j + 1] != (s, fg):
                            b.itemconfigure(t, text=s, fill=fg)
                            cache[j + 1] = (s, fg)
                    elif cache[j + 1] != s:
                        b.itemconfigure(t, text=s)
                        cache[j + 1] = s
            else:
                if cache[0] != "":
                    b.itemconfigure(rect, fill=panel, outline="", width=0)
                    cache[0] = ""
                for j, t in enumerate(texts):
                    if cache[j + 1] != "":
                        b.itemconfigure(t, text="")
                        cache[j + 1] = ""
        msg = "" if n else (self._empty_text if not self._filter.strip() or not len(rows)
                            else "No row matches the filter")
        if msg and self.cut_empty:
            # W14-ui-small-fixes (D-55): a fixed slot, the width the table was built to; the whole text is the tip
            msg = self._fit(msg, max(1, min(self.body.winfo_width(), int(self._col_x()[-1]))), self._char_w)
        if b.itemcget(self._msg_id, "text") != msg:
            b.itemconfigure(self._msg_id, text=msg)
        self.last_repaint_ms = (time.perf_counter() - t0) * 1000.0
        return self.last_repaint_ms
