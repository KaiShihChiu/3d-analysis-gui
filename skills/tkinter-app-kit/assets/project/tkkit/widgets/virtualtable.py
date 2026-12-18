"""A table that makes a widget or a list item per row freezes at a few thousand rows, and a table
that takes its height, its column widths and its scrollbar from what it holds jumps on every fill.
VirtualTable draws only the rows on screen and has its whole geometry from the moment it is made.

    table = VirtualTable(parent, [Column("name", "Name", 24), Column("value", "Value", 10, anchor="e")],
                         variant="sortable", jobs=shell.jobs, height_rows=12)
    table.grid(row=0, column=0, sticky="nsew")
    table.set_rows(rows)             # any length; nothing moves, no column is fitted
    table.fit_columns()              # only when the application asks: once, after the first load

Rows: any object with `len()` and `rows[i] -> sequence of cell values`, one per column. A source
that also has `column(j) -> sequence` (see `ColumnSource`) lets sorting work on whole columns.

Drawing: one canvas with a fixed pool of items (a background rectangle and one text per column for
each row on screen); scrolling only changes their text and fill, so a million rows repaint like a
hundred. Only whole rows are drawn: a table stretched to a height that is no whole number of rows
leaves the rest of a row empty above its horizontal bar, and never shows half a row there. The
header is as wide as the rows' area and stands over it, a title over its cells.

Other columns come with other rows: `set_table(columns, rows)` takes both in one step.
`set_columns` alone keeps the rows only when they hold a cell for every new column, and empties
them otherwise.

What never follows the data:
- the height: `height_rows` rows are asked for, with no row and with a million;
- the scrollbars: the vertical one's column and the horizontal one's row are gridded when the table
  is made and stay, so the canvas has the same width before and after a fill;
- the column widths: set once from `Column.width_chars`; they change only by `fit_columns()` called
  by the application, by a drag of a header border, or by `widths_changed()`. A fill never fits
  (`fit_count` in `test_state()` proves it);
- messages: "No rows", an error text (`set_empty_text`) and the busy word (`set_busy`, "Sorting...")
  are drawn on the canvases, not gridded.

Sorting and filtering compute a view, a sequence of source row indices. What that costs follows
the cells read, not the rows: a filter reads every cell (rows x columns), a sort one column, a
copy every cell of the rows copied. Up to `sync_cells` cells (`SYNC_CELLS` unless the table is
given its own: `VirtualTable(..., sync_cells=n)` or `table.sync_cells = n`) it is done in the
call; above, as a thread job of `jobs` with the table's own key (the latest request wins) while
the old rows stay on screen. A table without `jobs` does all of it in the call. The table has no
filter field of its own: the owner calls `set_filter(text)` and is told the counts through
`on_view(shown, total)`.

Variants: "plain" (rows only), "sortable" (a header click sorts), "selectable" (sortable, plus
selection by mouse and keyboard, Ctrl+C copies tab-separated text, Return or a double click calls
`on_activate(row)`).
"""
import itertools
import numbers
import time
import tkinter as tk
import weakref
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.tooltip import ELLIPSIS, Tooltip, ellipsize

# What is done in the call (on the Tk thread) is limited by the cells it reads. Measured with
# Python 3.8 on the machine this was written on: a filter reads 2,800 cells a millisecond when the
# cells are names and whole numbers and 4,400 when they are fractions; a sort takes 1,000 to 2,000
# rows a millisecond. 10,000 cells are then at most 4 ms, which leaves the repaint its share of a
# 16 ms frame: 294 rows of 34 columns, 2,500 rows of 4, or a sort of 2,500 rows.
SYNC_CELLS = 10000         # above this many cells, sort, filter and copy run as thread jobs
SORT_ROW_CELLS = 4         # a row sorted costs what this many cells searched cost
SYNC_ROWS = 20000          # above this many rows a sort uses numpy; selection() is in view order below
SELECTION_SHOWN = 100      # test_state() lists at most this many selected rows, and counts the rest
SORT_UP = "  ▲"
SORT_DOWN = "  ▼"
NO_MATCH_TEXT = "No row matches the filter"
_CHUNK = 50000
_YIELD_ROWS = 2000         # rows of a pure-Python loop between two cancel checks
_LONG_CELL = 512           # a longer cell text is cut to this before it is measured


def format_value(v):
    """The text of a cell value: "" for None and NaN, six significant digits for a float."""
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
    """One column: `key`, the header `title`, its width in mean characters of the body font
    (`width_chars`; `width` in pixels is set when a table takes the column), `anchor` "w" or "e"
    (numbers), `fmt` value -> text, `min_chars` (the least a drag or a fit leaves), `cut` "end" or
    "middle" (where a long cell gets its ellipsis), `tip` (the header's tooltip) and `color`
    value -> text colour or None, per cell."""

    def __init__(self, key, title=None, width_chars=12, anchor="w", fmt=None, min_chars=4, cut="end",
                 tip="", color=None):
        self.key = key
        self.title = key if title is None else title
        self.width_chars = width_chars
        self.anchor = anchor
        self.fmt = fmt or format_value
        self.min_chars = min_chars
        self.cut = cut
        self.tip = tip
        self.color = color
        self.width = None          # pixels, once a table has taken the column
        self.minwidth = None


class ColumnSource(object):
    """Rows held as equal-length columns (lists, tuples or numpy arrays): `rows[i]` builds one row,
    `column(j)` gives a whole column, which is what makes sorting a million rows quick."""

    def __init__(self, columns):
        self._cols = list(columns)
        self._n = len(self._cols[0]) if self._cols else 0

    def __len__(self):
        return self._n

    def __getitem__(self, i):
        return tuple(c[i] for c in self._cols)

    def column(self, j):
        """Column `j` as it was given."""
        return self._cols[j]


# ------------------------------------------------------------------------------ computing a view

def _sort_key(v):
    if v is None:
        return (1, 0, 0.0)
    if isinstance(v, numbers.Real) and not isinstance(v, bool):
        f = float(v)
        if f != f:
            return (1, 0, 0.0)
        return (0, 0, f)
    s = str(v)
    return (1, 0, 0.0) if s == "" else (0, 1, s.lower())


def _check(ctx):
    if ctx is not None:
        ctx.check()


def _filter_indices(rows, needle, formats, ctx):
    # No voluntary GIL yields (time.sleep(0)) in loops like this one: when the worker takes the GIL
    # straight back, the waiting Tk thread never forces a switch and starves.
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


def _column_list(rows, j, idx, full, ctx):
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


def _sort_python(values, idx, ascending, ctx=None):
    keyed = []
    for start in range(0, len(idx), _YIELD_ROWS):
        _check(ctx)
        keyed.extend((_sort_key(values[k]), idx[k]) for k in range(start, min(len(idx), start + _YIELD_ROWS)))
    present = [p for p in keyed if p[0][0] == 0]
    missing = [p[1] for p in keyed if p[0][0] == 1]
    _check(ctx)
    present.sort(key=lambda p: p[0], reverse=not ascending)
    return [p[1] for p in present] + missing


def _sort_numpy(values, idx, ascending, ctx):
    """Argsort in chunks of conversions and one GIL-releasing numpy sort; None without numpy."""
    try:
        import numpy as np
    except ImportError:
        return None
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


def compute_view(rows, filter_text, sort, formats, track=None, ctx=None):
    """The source indices to show, filtered then sorted (`sort` is (column index, ascending) or
    None; values that are missing go last), and the view position of source row `track`. `ctx` is a
    job context: `ctx.check()` is called between slices so a superseded job stops."""
    n = len(rows)
    needle = (filter_text or "").strip().lower()
    idx = range(n)
    full = True
    if needle:
        idx = _filter_indices(rows, needle, formats, ctx)
        full = False
    if sort is not None and len(idx) > 1:
        j, ascending = sort
        values = _column_list(rows, j, idx, full, ctx)
        done = None
        if len(idx) > SYNC_ROWS:
            done = _sort_numpy(values, idx, ascending, ctx)
        idx = done if done is not None else _sort_python(values, idx, ascending, ctx)
    pos = None
    if track is not None:
        pos = _position(idx, track)
    return idx, pos


def _position(view, row):
    """Where source row `row` stands in a view (a range, a list or a numpy array); None: not in it."""
    if isinstance(view, range):
        return row if 0 <= row < len(view) else None
    if isinstance(view, list):
        try:
            return view.index(row)
        except ValueError:
            return None
    import numpy as np
    hit = np.flatnonzero(np.asarray(view) == row)
    return int(hit[0]) if len(hit) else None


def _view_job(ctx, rows, filter_text, sort, formats, track):
    return compute_view(rows, filter_text, sort, formats, track, ctx)


def rows_as_tsv(rows, view, selected, columns, ctx=None):
    """The selected rows (all of `view` when `selected` is None) in view order as tab-separated text
    with a header line."""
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


def _tsv_job(ctx, rows, view, selected, columns):
    return rows_as_tsv(rows, view, selected, columns, ctx)


# ------------------------------------------------------------------------------------ the widget

_TABLES = weakref.WeakSet()     # every live table, for a change of the fonts


def fonts_changed():
    """Every live table takes the theme's new row and header heights (after `theme.init` ran again
    with another scale); returns how many did."""
    n = 0
    for t in list(_TABLES):
        try:
            if t.winfo_exists():
                t.font_changed()
                n += 1
        except tk.TclError:
            pass
    return n


class _CharWidths(dict):
    """character -> pixels in the body font, measured once each: the cut of a cell is then plain
    arithmetic, with no Tcl call per cell."""

    def __missing__(self, ch):
        w = self[ch] = theme.measure(ch, "body")
        return w


class VirtualTable(ttk.Frame):
    """A table over a row source of any length that draws only the rows on screen.

    Guarantees: its requested and actual size, the place of its scrollbars and the widths of its
    columns are the same with no row, three rows, a million rows and an error text; `set_rows`,
    `set_filter`, `sort_by` and `refresh` never fit a column (`fit_columns()` is explicit); a repaint
    touches only the items of the visible rows; a sort, filter or copy of more than `sync_cells`
    cells runs as a job and the newest request wins; only whole rows are drawn, and the header is
    as wide as the rows' area.

    Variants: "plain" (rows only), "sortable" (a header click sorts), "selectable" (sortable plus
    selection, keyboard, copy and activate).
    """

    VARIANTS = ("plain", "sortable", "selectable")

    def __init__(self, parent, columns, variant="plain", rows=(), jobs=None, height_rows=10,
                 on_select=None, on_activate=None, on_view=None, empty_text="No rows", job_name="Table",
                 sync_cells=None, min_rows=0, hscroll=True, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("VirtualTable variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        super(VirtualTable, self).__init__(parent, **kw)
        _TABLES.add(self)
        self.variant = variant
        self.height_rows = max(1, int(height_rows))
        # min_rows: a window that gives the table less room than it asks for takes the room from
        # others, never below this many rows; hscroll=False: no horizontal bar and no room for one
        # (the owner keeps the columns inside the width)
        self.min_rows = max(0, min(int(min_rows), self.height_rows))
        self.hscroll = bool(hscroll)
        self._rows = rows
        self._view = range(len(rows))
        self._jobs = jobs
        self._job_key = "vtable:%d" % id(self)
        self._job_name = job_name
        # the cells a filter, a sort or a copy may read in the call; more go to a job (see SYNC_CELLS)
        self.sync_cells = SYNC_CELLS if sync_cells is None else int(sync_cells)
        self._filter = ""
        self._sort = None                 # (column index, ascending)
        self._top = 0
        self._cursor = None               # view position
        self._anchor = None
        self._sel = set()                 # source rows
        self._sel_all = False
        self.on_select = on_select
        self.on_activate = on_activate
        self.on_view = on_view
        # (source row, column index, event) -> True when the click was taken (the selection stays)
        self.on_cell_click = None
        # where Ctrl+C puts its text; a test or an application may replace it
        self.to_clipboard = self._clipboard_write
        self._empty_text = empty_text
        self._busy_text = ""
        self._repaint_pending = False
        self._nvis = 0
        self._items = []                  # [(rectangle id, [text ids])]
        self._cache = []                  # what each item shows now
        self._drag = None
        self._laid_full = None
        self.fit_count = 0
        self.fill_need = 0
        self.last_repaint_ms = 0.0

        self._metrics()
        self.columns = self._take_columns(columns)
        c = theme.COLOR
        border = theme.P(theme.SIZE["border"])
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._req_w = sum(col.width for col in self.columns)
        self.header = tk.Canvas(self, height=self._head_h, width=self._req_w, highlightthickness=0, bd=0,
                                background=c["header"])
        # the body's ring takes `border` pixels on each side: the header stands over the rows' area
        # inside it, so a title is over its cells and both scroll alike to the last column
        self._inset = border
        self.header.grid(row=0, column=0, sticky="ew", padx=border)
        self.body = tk.Canvas(self, highlightthickness=border, highlightbackground=c["border"],
                              highlightcolor=c["accent"], bd=0, background=c["panel"], takefocus=1,
                              width=self._req_w, height=self.height_rows * self.row_h)
        self.body.grid(row=1, column=0, sticky="nsew")
        self._floor()
        # both scrollbars are gridded now and stay: their room never appears with the data
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.yview)
        self.vsb.grid(row=1, column=1, sticky="ns")
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.xview)
        if self.hscroll:
            self.hsb.grid(row=2, column=0, sticky="ew")
        self.body.configure(xscrollcommand=self.hsb.set)
        self._far = self.winfo_screenwidth()      # a row's fill reaches past any column
        self._msg_id = self.body.create_text(0, 0, text="", fill=c["muted"], anchor="center",
                                             font=theme.FONT["body"])
        self._busy_bg = self.header.create_rectangle(0, 0, 0, 0, width=0, fill=c["header"])
        self._busy_id = self.header.create_text(0, 0, text="", fill=c["accent"], anchor="e",
                                                font=theme.FONT["body"])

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
            b.bind("<%s>" % key, lambda e, s=step: self.move_cursor(s, extend=False))
            b.bind("<Shift-%s>" % key, lambda e, s=step: self.move_cursor(s, extend=True))
        if variant == "selectable":
            b.bind("<Control-a>", lambda e: self.select_all())
            b.bind("<Control-c>", lambda e: self.copy_selection())
            b.bind("<Return>", lambda e: self._activate_cursor())
        h = self.header
        h.bind("<Button-1>", self._head_press)
        h.bind("<B1-Motion>", self._head_drag)
        h.bind("<ButtonRelease-1>", self._head_release)
        h.bind("<Motion>", self._head_motion)
        h.bind("<Configure>", lambda e: self._draw_header())
        self.head_tooltip = Tooltip(h, self.head_tip)
        self._draw_header()

    # ------------------------------------------------------------------ sizes

    def _metrics(self):
        self.row_h = theme.row_h()
        self._head_h = theme.line_h("bold") + 2 * theme.S("s") + theme.S("xs")
        self._pad = theme.P(theme.SIZE["cell_pad"])
        self._char_w = theme.char_w("body")
        self._cw = _CharWidths()
        self._ell_w = self._cw[ELLIPSIS]

    def _chars_px(self, chars):
        return int(round(chars * self._char_w)) + 2 * self._pad

    def _take_columns(self, columns):
        cols = [c if isinstance(c, Column) else Column(*c) for c in columns]
        for col in cols:
            col.minwidth = self._chars_px(col.min_chars)
            if col.width is None:                   # once: a column that has a width keeps it
                col.width = max(col.minwidth, self._chars_px(col.width_chars))
        return cols

    def column_widths(self):
        """{column key: width in pixels} as drawn now."""
        return dict((c.key, c.width) for c in self.columns)

    # ------------------------------------------------------------------ data

    def set_rows(self, rows):
        """New data. Sort and filter are kept and applied; the selection is cleared. No column is
        fitted and nothing of the table's geometry changes."""
        self._rows = rows
        self._sel = set()
        self._sel_all = False
        self._cursor = None
        self._anchor = None
        self._view = range(len(rows))
        self._top = 0
        if self._filter.strip() or self._sort is not None:
            self._recompute(track=None)
        else:
            self._after_view_change()

    def set_table(self, columns, rows):
        """Other columns and their rows in one step: nothing is painted between the two, so no row
        is ever shown against columns it was not made for. Each new column takes its width from
        `width_chars` once; the sort is dropped (its column may be gone) and a job of the old rows
        is cancelled; the filter stays and is applied, and the selection is cleared, as in
        `set_rows`. The table's own size stays."""
        if self._jobs is not None:
            self._jobs.cancel_key(self._job_key)
        self.set_busy("")
        self.columns = self._take_columns(columns)
        self._sort = None
        self._rows = ()                     # until set_rows below: nothing of the old rows is read
        self._view = range(0)
        self._rebuild_items()
        self._draw_header()
        self.set_rows(rows)

    def set_columns(self, columns):
        """Other columns for the rows on hand. Rows that hold a cell for every new column stay
        (it is the caller who knows that the cells still mean the columns); rows that are too
        narrow are emptied, never painted. Other columns with other rows: `set_table`."""
        columns = list(columns)
        rows = self._rows
        n = len(rows)
        fits = n == 0 or min(len(rows[0]), len(rows[n - 1])) >= len(columns)
        self.set_table(columns, rows if fits else ())

    def widths_changed(self):
        """Redraw after the caller set `Column.width` by hand (the sort and the rows stay)."""
        self._draw_header()
        self._place_items()
        self._invalidate_cache()
        self.repaint()

    def fit_columns(self, sample=300, fill=None):
        """Every column takes the width its title and its content need (the first `sample` rows).
        Explicit: the application calls it when it wants the widths to follow the data (once, after
        the first load), never the table itself. Only the longest strings are measured: a few Tcl
        calls per column whatever the row count. `fill`: the key of a column that takes the width
        the others leave instead (between its least width and what it needs)."""
        rows = self._rows
        n = min(len(rows), sample)
        by_col = hasattr(rows, "column")
        pad2 = 2 * self._pad
        for j, col in enumerate(self.columns):
            # a ColumnSource gives the column itself: rows[i][j] would build a whole row per cell
            vals = rows.column(j)[:n] if by_col else [rows[i][j] for i in range(n)]
            texts = sorted(set(col.fmt(v) for v in vals), key=len)[-3:]
            need = max([theme.measure(col.title + SORT_UP, "bold")] + [theme.measure(s, "body") for s in texts])
            col.width = max(col.minwidth, need + pad2 + theme.S("xs"))
        if fill is not None:
            self.fill_need = self.fill_width(fill)
        self.fit_count += 1
        self.widths_changed()

    def fill_width(self, key, need=None):
        """Give column `key` the body width the other columns leave, between its least width and
        `need` (by default its width now); returns the width it needs. No redraw."""
        j = self._col_index(key)
        col = self.columns[j]
        need = col.width if need is None else need
        avail = int(self.body.winfo_width())
        if avail > col.minwidth:
            rest = sum(c.width for k, c in enumerate(self.columns) if k != j)
            col.width = max(col.minwidth, min(need, avail - rest - 2 * theme.P(theme.SIZE["border"])))
        return need

    def _col_index(self, key):
        return [c.key for c in self.columns].index(key)

    @property
    def rows(self):
        """The row source as given."""
        return self._rows

    def view_len(self):
        """How many rows the view shows (after the filter)."""
        return len(self._view)

    def view_row(self, pos):
        """Source index of view position `pos`."""
        return int(self._view[pos])

    def counts(self):
        """(rows shown after the filter, rows in the source)."""
        return len(self._view), len(self._rows)

    def set_empty_text(self, text):
        """The message drawn in the middle of the body while there is no row ("No rows", an error).
        Drawn on the canvas: nothing moves."""
        self._empty_text = text
        self.repaint()

    # ------------------------------------------------------------------ sort and filter

    def sort_by(self, key, ascending=True):
        """Sort by column `key` (None: the source's order). Works in every variant when called."""
        if key is None:
            self._sort = None
        else:
            self._sort = (self._col_index(key), bool(ascending))
        self._draw_header()
        self._recompute(track=self.current())

    def click_header(self, key):
        """What a click on the header of column `key` does: in "sortable" and "selectable" it sorts
        by it (again: descending); in "plain" nothing. Returns whether it sorted."""
        if self.variant == "plain":
            return False
        j = self._col_index(key)
        asc = not (self._sort is not None and self._sort[0] == j and self._sort[1])
        self.sort_by(key, asc)
        return True

    def set_filter(self, text):
        """Keep the rows in which any cell's text holds `text` (case ignored; "" keeps all)."""
        text = text or ""
        if text == self._filter:
            return
        self._filter = text
        self._recompute(track=self.current())

    @property
    def sort(self):
        """(column key, ascending) or None."""
        return None if self._sort is None else (self.columns[self._sort[0]].key, self._sort[1])

    @property
    def filter_text(self):
        """The filter in force."""
        return self._filter

    def _recompute(self, track):
        n = len(self._rows)
        formats = [c.fmt for c in self.columns]
        filtering = bool(self._filter.strip())
        if not filtering and self._sort is None:
            if self._jobs is not None:
                self._jobs.cancel_key(self._job_key)
            self._apply_view(range(n), track if track is not None and track < n else None)
            return
        cells = (n * len(formats) if filtering else 0) + (n * SORT_ROW_CELLS if self._sort is not None else 0)
        if self._jobs is None or cells <= self.sync_cells:
            view, pos = compute_view(self._rows, self._filter, self._sort, formats, track)
            self._apply_view(view, pos)
            return
        self.set_busy("Filtering..." if filtering else "Sorting...")
        self._jobs.submit(_view_job, self._rows, self._filter, self._sort, formats, track,
                          name="%s: %s" % (self._job_name, "filter" if filtering else "sort"),
                          key=self._job_key, on_done=lambda r: self._apply_view(r[0], r[1]),
                          on_error=lambda e, tb: self.set_busy("Could not sort: %s" % e))

    def _apply_view(self, view, pos):
        self.set_busy("")
        self._view = view
        self._cursor = pos
        if pos is None:
            self._top = 0
        else:
            self._ensure_visible(pos)
        self._after_view_change()

    def _after_view_change(self):
        self._clamp_top()
        self._update_scrollbar()
        self.repaint()
        if self.on_view is not None:
            self.on_view(len(self._view), len(self._rows))

    def set_busy(self, text):
        """A word at the right end of the header ("Loading...", "Sorting..."; "" takes it away).
        Drawn on the header canvas: nothing moves."""
        self._busy_text = text or ""
        h = self.header
        x = h.canvasx(max(1, h.winfo_width())) - self._pad
        h.itemconfigure(self._busy_id, text=self._busy_text)
        h.coords(self._busy_id, x, self._head_h / 2.0)
        box = h.bbox(self._busy_id) if self._busy_text else None
        if box:
            h.coords(self._busy_bg, box[0] - self._pad, 0, box[2] + self._pad, self._head_h - 1)
        else:
            h.coords(self._busy_bg, 0, 0, 0, 0)
        h.tag_raise(self._busy_bg)
        h.tag_raise(self._busy_id)

    # ------------------------------------------------------------------ selection

    def selection(self):
        """Selected source rows, in view order when the view is small, else ascending."""
        if self._sel_all:
            return [int(i) for i in self._view]
        if len(self._view) <= SYNC_ROWS:
            return [int(i) for i in self._view if int(i) in self._sel]
        return sorted(self._sel)

    def is_selected(self, row):
        """Whether source row `row` is selected."""
        return self._sel_all or row in self._sel

    def current(self):
        """The source row under the keyboard cursor (None: none)."""
        if self._cursor is None or self._cursor >= len(self._view):
            return None
        return int(self._view[self._cursor])

    def select(self, rows, see=True):
        """Select these source rows ("selectable" only; elsewhere nothing happens)."""
        if self.variant != "selectable":
            return
        rows = list(rows)
        self._sel_all = False
        self._sel = set(int(r) for r in rows)
        if rows:
            pos = _position(self._view, int(rows[0]))
            if pos is not None:
                self._cursor = self._anchor = pos
                if see:
                    self._ensure_visible(pos)
        self._selection_changed()

    def select_all(self):
        """Ctrl+A: every row of the view ("selectable" only)."""
        if self.variant == "selectable":
            self._sel_all = True
            self._sel = set()
            self._selection_changed()
        return "break"

    def clear_selection(self):
        """No row selected."""
        self._sel_all = False
        self._sel = set()
        self._selection_changed()

    def _selection_changed(self):
        self._update_scrollbar()
        self.repaint()
        if self.on_select is not None:
            self.on_select()

    def _set_cursor(self, pos, extend, toggle=False):
        n = len(self._view)
        if n == 0:
            return
        pos = max(0, min(n - 1, pos))
        row = int(self._view[pos])
        if extend and self._anchor is not None:
            lo, hi = sorted((self._anchor, pos))
            self._sel_all = False
            self._sel = set(int(self._view[k]) for k in range(lo, hi + 1))
        elif toggle:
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

    def move_cursor(self, step, extend=False):
        """What the arrow keys do. `step`: a number of rows, "page", "-page", "home" or "end". In
        "selectable" the cursor row moves and is selected (`extend`: Shift, the range from the
        anchor); in the other variants the rows scroll."""
        n = len(self._view)
        if n == 0:
            return "break"
        page = max(1, self._full_rows() - 1)
        if self.variant != "selectable":
            jump = {"page": page, "-page": -page, "home": -n, "end": n}.get(step, step)
            self.scroll_rows(jump)
            return "break"
        cur = self._cursor if self._cursor is not None else -1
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

    def _activate_cursor(self):
        row = self.current()
        if row is not None and self.on_activate is not None:
            self.on_activate(row)
        return "break"

    def copy_selection(self):
        """Ctrl+C: the selected rows (or the cursor row) as tab-separated text with a header line,
        handed to `to_clipboard`. Above `sync_cells` cells the text is made in a job."""
        if not self._sel_all and not self._sel:
            cur = self.current()
            if cur is None:
                return "break"
            selected = {cur}
        else:
            selected = None if self._sel_all else set(self._sel)
        count = len(self._view) if selected is None else len(selected)
        # every cell of a copied row is formatted, and every row of the view is passed over
        cells = count * len(self.columns) + len(self._view) // 8
        if self._jobs is None or cells <= self.sync_cells:
            self.to_clipboard(rows_as_tsv(self._rows, self._view, selected, self.columns))
        else:
            self.set_busy("Copying %s rows..." % "{:,}".format(count))
            self._jobs.submit(_tsv_job, self._rows, self._view, selected, list(self.columns),
                              name="%s: copy" % self._job_name, key=self._job_key + ":copy",
                              on_done=lambda text: (self.set_busy(""), self.to_clipboard(text)),
                              on_error=lambda e, tb: self.set_busy("Copy failed: %s" % e))
        return "break"

    def _clipboard_write(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)

    # ------------------------------------------------------------------ scrolling

    def _floor(self):
        """The least height of the rows' row: `min_rows` rows and the body's ring."""
        self.rowconfigure(1, weight=1, minsize=self.min_rows * self.row_h + 2 * self._inset if self.min_rows else 0)

    def _full_rows(self):
        """The whole rows the rows' area holds (the body less its ring); at least one."""
        return max(1, int((self.body.winfo_height() - 2 * self._inset) // self.row_h))

    def rows_box(self):
        """(x, y, width, height) of the area the rows are drawn in, in body widget coordinates:
        inside the body's ring, and as high as the whole rows it holds."""
        b = self.body
        return (self._inset, self._inset, max(0, b.winfo_width() - 2 * self._inset),
                self._full_rows() * self.row_h)

    def _clamp_top(self):
        n = len(self._view)
        self._top = max(0, min(self._top, max(0, n - self._full_rows())))

    def _ensure_visible(self, pos):
        full = self._full_rows()
        if pos < self._top:
            self._top = pos
        elif pos >= self._top + full:
            self._top = pos - full + 1
        self._clamp_top()
        self._update_scrollbar()

    def scroll_rows(self, k):
        """Scroll by `k` rows (negative: up)."""
        self.set_top(self._top + k)

    def see(self, row):
        """Scroll so that source row `row` is in view; the selection and `on_select` are left
        alone."""
        pos = _position(self._view, int(row))
        if pos is None:
            return
        old = self._top
        self._ensure_visible(pos)
        if self._top != old:
            self.schedule_repaint()

    def set_top(self, top):
        """Make view position `top` the first row on screen (clamped); repaints at idle time."""
        old = self._top
        self._top = int(top)
        self._clamp_top()
        if self._top != old:
            self._update_scrollbar()
            self.schedule_repaint()

    @property
    def top(self):
        """The view position of the first row on screen."""
        return self._top

    def yview(self, *args):
        """The vertical scrollbar's command."""
        n = len(self._view)
        if not args or n == 0:
            return
        if args[0] == "moveto":
            self.set_top(int(float(args[1]) * n))
        elif args[0] == "scroll":
            k = int(args[1])
            self.set_top(self._top + (k * max(1, self._full_rows() - 1) if args[2] == "pages" else k))

    def xview(self, *args):
        """The horizontal scrollbar's command: header and body move together."""
        self.body.xview(*args)
        self.header.xview(*args)
        self.set_busy(self._busy_text)

    def _update_scrollbar(self):
        n = len(self._view)
        if n == 0:
            self.vsb.set(0.0, 1.0)
            return
        full = self._full_rows()
        self.vsb.set(self._top / float(n), min(1.0, (self._top + full) / float(n)))

    def _wheel(self, e):
        steps = -int(e.delta / 120) if abs(e.delta) >= 120 else (-1 if e.delta > 0 else 1)
        self.scroll_rows(steps * 3)
        return "break"

    def _hwheel(self, e):
        self.xview("scroll", -1 if e.delta > 0 else 1, "units")
        return "break"

    # ------------------------------------------------------------------ mouse

    def _row_at(self, y):
        """The view position under body widget y; None above, below and between the whole rows."""
        r = int((y - self._inset) // self.row_h)
        if not 0 <= r < self._full_rows():
            return None
        pos = self._top + r
        return pos if pos < len(self._view) else None

    def _click(self, e):
        self.body.focus_set()
        if self.variant != "selectable":
            return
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

    def _double(self, e):
        if self.variant != "selectable":
            return
        pos = self._row_at(e.y)
        if pos is not None and self.on_activate is not None:
            self.on_activate(int(self._view[pos]))

    # ------------------------------------------------------------------ header

    def _col_x(self):
        xs, x = [], 0
        for c in self.columns:
            xs.append(x)
            x += c.width
        xs.append(x)
        return xs

    def _draw_header(self):
        h = self.header
        c = theme.COLOR
        h.delete("col")
        xs = self._col_x()
        pad = self._pad
        for j, col in enumerate(self.columns):
            x0, x1 = xs[j], xs[j + 1]
            arrow = ""
            if self._sort is not None and self._sort[0] == j:
                arrow = SORT_UP if self._sort[1] else SORT_DOWN
            room = col.width - 2 * pad - (theme.measure(arrow, "bold") if arrow else 0)
            title = ellipsize(col.title, "bold", max(1, room)) + arrow
            h.create_text(x0 + pad if col.anchor == "w" else x1 - pad, self._head_h / 2.0, text=title,
                          anchor=col.anchor, font=theme.FONT["bold"], fill=c["text"], tags="col")
            h.create_line(x1 - 1, pad // 2, x1 - 1, self._head_h - pad // 2, fill=c["border"], tags="col")
        h.create_line(0, self._head_h - 1, xs[-1] + self._far, self._head_h - 1, fill=c["border"], tags="col")
        h.configure(scrollregion=(0, 0, xs[-1], self._head_h))
        self.body.configure(scrollregion=(0, 0, xs[-1], max(1, self.body.winfo_height())))
        h.tag_raise(self._busy_bg)
        h.tag_raise(self._busy_id)

    def _border_at(self, x):
        xs = self._col_x()
        near = theme.S("s")
        for j in range(len(self.columns)):
            if abs(x - xs[j + 1]) <= near:
                return j
        return None

    def _col_at(self, x):
        xs = self._col_x()
        for j in range(len(self.columns)):
            if xs[j] <= x < xs[j + 1]:
                return j
        return None

    def head_tip(self, e):
        """The tooltip of the header cell under the pointer: the column's `tip`, else its whole
        title when the header cut it, else None."""
        j = self._col_at(self.header.canvasx(e.x))
        if j is None:
            return None
        col = self.columns[j]
        if col.tip:
            return "%s: %s" % (col.title, col.tip)
        if theme.measure(col.title, "bold") > col.width - 2 * self._pad:
            return col.title
        return None

    def _head_motion(self, e):
        x = self.header.canvasx(e.x)
        self.header.configure(cursor="sb_h_double_arrow" if self._border_at(x) is not None else "")

    def _head_press(self, e):
        x = self.header.canvasx(e.x)
        j = self._border_at(x)
        self._drag = (j, int(x), self.columns[j].width) if j is not None else None

    def _head_drag(self, e):
        if self._drag is None:
            return
        j, x0, w0 = self._drag
        col = self.columns[j]
        col.width = max(col.minwidth, w0 + int(self.header.canvasx(e.x)) - x0)
        self.widths_changed()

    def _head_release(self, e):
        if self._drag is not None:
            self._drag = None
            return
        j = self._col_at(self.header.canvasx(e.x))
        if j is not None:
            self.click_header(self.columns[j].key)

    # ------------------------------------------------------------------ drawing

    def font_changed(self):
        """The theme's fonts or scale changed: row and header heights follow, and the columns keep
        their widths in characters. The one deliberate change of the table's size."""
        old_char = self._char_w
        self._metrics()
        k = self._char_w / old_char if old_char else 1.0
        for col in self.columns:
            col.minwidth = self._chars_px(col.min_chars)
            col.width = max(col.minwidth, int(round(col.width * k)))
        try:
            self.header.configure(height=self._head_h)
            self.body.configure(height=self.height_rows * self.row_h)
            self._floor()
        except tk.TclError:
            return
        self._rebuild_items()
        self._nvis = -1
        self._layout()
        self._draw_header()

    def _layout(self):
        h = self.body.winfo_height()
        nvis = self._full_rows()            # whole rows only: half a row is not drawn
        if nvis != self._nvis or len(self._items) != nvis:
            self._nvis = nvis
            self._resize_items()
        self.body.configure(scrollregion=(0, 0, self._col_x()[-1], max(1, h)))
        self.body.coords(self._msg_id, self.body.canvasx(self.body.winfo_width() / 2.0), h / 2.0)
        # a table that loses lines keeps its cursor row in view when it was in view
        old_full = self._laid_full
        full = self._full_rows()
        self._laid_full = full
        cur = self._cursor
        if (old_full is not None and full < old_full and cur is not None and self._sel
                and 0 <= cur < len(self._view) and self._top <= cur < self._top + old_full):
            self._ensure_visible(cur)
        self._clamp_top()
        self._update_scrollbar()
        self.set_busy(self._busy_text)
        self.repaint()

    def _new_item(self):
        b = self.body
        rect = b.create_rectangle(0, 0, 0, 0, width=0, fill=theme.COLOR["panel"])
        texts = [b.create_text(0, 0, text="", anchor=col.anchor, fill=theme.COLOR["text"],
                               font=theme.FONT["body"]) for col in self.columns]
        return rect, texts

    def _rebuild_items(self):
        b = self.body
        for rect, texts in self._items:
            b.delete(rect, *texts)
        self._items = [self._new_item() for _ in range(max(0, self._nvis))]
        b.tag_raise(self._msg_id)
        self._place_items()
        self._invalidate_cache()

    def _resize_items(self):
        """A height change adds or drops only the rows it needs: every Tcl call may wait for the
        GIL while a worker thread runs, so a full rebuild on each resize would show as a stall."""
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
            self._items.append(self._new_item())
            self._cache.append([None] * (1 + len(self.columns)))
        b.tag_raise(self._msg_id)
        self._place_items(start=n0)

    def _place_items(self, start=0):
        b = self.body
        xs = self._col_x()
        width = max(xs[-1], b.winfo_width()) + self._far
        pad = self._pad
        for r, (rect, texts) in enumerate(self._items):
            if r < start:
                continue
            y0 = r * self.row_h
            b.coords(rect, 0, y0, width, y0 + self.row_h)
            ym = y0 + self.row_h / 2.0
            for j, t in enumerate(texts):
                if j >= len(self.columns):
                    continue
                col = self.columns[j]
                b.coords(t, xs[j] + pad if col.anchor == "w" else xs[j + 1] - pad, ym)

    def _invalidate_cache(self):
        self._cache = [[None] * (1 + len(self.columns)) for _ in self._items]

    def _fit(self, text, width, cut="end"):
        """`text` cut to a cell of `width` pixels, by the sum of its characters' measured widths (no
        Tcl call once a character is known): never wider than the cell's inner room."""
        room = width - 2 * self._pad
        if len(text) > _LONG_CELL:
            text = text[:_LONG_CELL] if cut != "middle" else \
                text[:_LONG_CELL // 2] + text[len(text) - _LONG_CELL // 2:]
        cw = self._cw
        widths = [cw[ch] for ch in text]
        if sum(widths) <= room:
            return text
        room -= self._ell_w
        if room <= 0:
            return ""
        if cut == "middle":
            # a path keeps its start and its last parts: the end gets the larger share
            head_room = room // 3
            used, head = 0, 0
            for w in widths:
                if used + w > head_room:
                    break
                used += w
                head += 1
            tail = 0
            for w in reversed(widths[head:]):
                if used + w > room:
                    break
                used += w
                tail += 1
            return text[:head] + ELLIPSIS + (text[len(text) - tail:] if tail else "")
        used, keep = 0, 0
        for w in widths:
            if used + w > room:
                break
            used += w
            keep += 1
        return text[:keep] + ELLIPSIS

    def cell_text(self, row, key):
        """The text column `key` shows for source row `row`, cut to the column's width as drawn."""
        j = self._col_index(key)
        col = self.columns[j]
        return self._fit(col.fmt(self._rows[row][j]), col.width, col.cut)

    def cell_at(self, x, y):
        """(source row, column index) under the body point (x, y) in widget coordinates, or None."""
        pos = self._row_at(int(y))
        if pos is None:
            return None
        j = self._col_at(self.body.canvasx(x))
        return None if j is None else (int(self._view[pos]), j)

    def cell_box(self, row, j):
        """(x, y, width, height) of a shown cell in body widget coordinates, or None when the row is
        scrolled away."""
        pos = _position(self._view, int(row))
        if pos is None or not (self._top <= pos < self._top + self._full_rows()):
            return None
        xs = self._col_x()
        x0 = int(xs[j] - self.body.canvasx(0))
        return x0, self._inset + int((pos - self._top) * self.row_h), int(xs[j + 1] - xs[j]), int(self.row_h)

    def refresh(self):
        """Repaint every shown cell after the caller changed the rows' values in place; the view,
        the sort order, the selection and the widths stay."""
        self._invalidate_cache()
        self.repaint()

    def schedule_repaint(self):
        """Repaint once at idle time, however often this is called before."""
        if not self._repaint_pending:
            self._repaint_pending = self.after_idle(self._idle_repaint)

    def _idle_repaint(self):
        self._repaint_pending = False
        self.repaint()

    def destroy(self):
        """Cancel the pending repaint and the table's jobs, then destroy the widget."""
        if self._repaint_pending:
            try:
                self.after_cancel(self._repaint_pending)
            except (tk.TclError, ValueError):
                pass
        self._repaint_pending = False
        if self._jobs is not None:
            try:
                self._jobs.cancel_key(self._job_key)
                self._jobs.cancel_key(self._job_key + ":copy")
            except Exception:  # noqa: BLE001 - a manager already shut down
                pass
        try:
            self.head_tooltip.destroy()
        except Exception:  # noqa: BLE001
            pass
        super(VirtualTable, self).destroy()

    def _message(self):
        if len(self._view):
            return ""
        if self._filter.strip() and len(self._rows):
            return NO_MATCH_TEXT
        return self._empty_text

    def repaint(self):
        """Draw the visible rows now; returns the time it took in ms. Only what changed since the
        last paint is sent to Tk."""
        t0 = time.perf_counter()
        b = self.body
        c = theme.COLOR
        view = self._view
        n = len(view)
        rows = self._rows
        cols = self.columns
        fmts = [col.fmt for col in cols]
        colors = [col.color for col in cols]
        widths = [col.width for col in cols]
        cuts = [col.cut for col in cols]
        fit = self._fit
        sel_all = self._sel_all
        sel = self._sel
        cursor = self._cursor if self.variant == "selectable" else None
        stripe, panel, select, text_color, accent = c["stripe"], c["panel"], c["select"], c["text"], c["accent"]
        line = theme.P(theme.SIZE["border"])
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
                mark = (fill, pos == cursor)
                if cache[0] != mark:
                    b.itemconfigure(rect, fill=fill, outline=accent if mark[1] else "",
                                    width=line if mark[1] else 0)
                    cache[0] = mark
                for j, t in enumerate(texts):
                    s = fit(fmts[j](row[j]), widths[j], cuts[j])
                    cfn = colors[j]
                    if cfn is not None:
                        fg = cfn(row[j]) or text_color
                        if cache[j + 1] != (s, fg):
                            b.itemconfigure(t, text=s, fill=fg)
                            cache[j + 1] = (s, fg)
                    elif cache[j + 1] != s:
                        if isinstance(cache[j + 1], tuple):
                            b.itemconfigure(t, text=s, fill=text_color)
                        else:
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
        msg = self._message()
        if b.itemcget(self._msg_id, "text") != msg:
            b.itemconfigure(self._msg_id, text=msg)
        self.last_repaint_ms = (time.perf_counter() - t0) * 1000.0
        return self.last_repaint_ms

    # ------------------------------------------------------------------ for tests

    def test_state(self):
        """{"variant", "columns": [keys], "widths": {key: px}, "total", "shown", "sort", "filter",
        "selection", "selection_count", "current", "top", "busy", "empty_text" (the message drawn
        when no row, else ""), "visible": [[cell texts as drawn] for the rows on screen that hold
        data], "fit_count", "last_repaint_ms", "vsb_mapped", "hsb_mapped", "body_size": (w, h),
        "rows_box": (x, y, w, h) of the rows' area in the body, "req_size": (w, h) the table asks
        for, "body_items": canvas items of the body}.

        Cheap by contract: its cost and its size follow the columns and the rows on screen, never
        the number of rows, so a harness may read it after every step of a table of a million.
        "selection_count" is how many rows are selected; "selection" is all of them, ascending,
        up to SELECTION_SHOWN, and above that SELECTION_SHOWN of them (with every row selected:
        the first of the view). A walk over the rows is a method of its own: `selection()`."""
        visible = []
        for r, cache in enumerate(self._cache[:self._full_rows()]):
            if self._top + r >= len(self._view):
                break
            visible.append([(v[0] if isinstance(v, tuple) else (v or "")) for v in cache[1:]])
        if self._sel_all:
            sel_count = len(self._view)
            sel = [int(self._view[k]) for k in range(min(SELECTION_SHOWN, sel_count))]
        else:
            sel_count = len(self._sel)
            sel = sorted(itertools.islice(self._sel, SELECTION_SHOWN))
        return {"variant": self.variant, "columns": [c.key for c in self.columns],
                "widths": self.column_widths(), "total": len(self._rows), "shown": len(self._view),
                "sort": self.sort, "filter": self._filter, "selection": sel,
                "selection_count": sel_count,
                "current": self.current(), "top": self._top, "busy": self._busy_text,
                "empty_text": self._message(), "visible": visible, "fit_count": self.fit_count,
                "last_repaint_ms": self.last_repaint_ms,
                "vsb_mapped": bool(self.vsb.winfo_ismapped()), "hsb_mapped": bool(self.hsb.winfo_ismapped()),
                "body_size": (self.body.winfo_width(), self.body.winfo_height()),
                "rows_box": self.rows_box(),
                "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
                "body_items": len(self.body.find_all())}
