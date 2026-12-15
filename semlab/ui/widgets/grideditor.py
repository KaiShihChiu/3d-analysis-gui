"""GridEditor: a spreadsheet-like grid that draws only the cells on screen, in both directions.

For the TEM editor (one row per die, one column per structure, up to 600 structures) and for previews
of wide files. Rows have a frozen label column, columns a frozen header. Values are held as a list of
row lists (`None` for an empty cell); the grid never runs pandas.

Editing (`editable=True`): typing or F2 or a double click opens an entry on the current cell; Enter
commits and moves down, Tab commits and moves right, Esc drops the edit. Shift+arrows extend a block;
Ctrl+C copies the block as tab-separated text; Ctrl+V pastes a tab-separated block at the current cell
(the grid grows no rows or columns: what falls outside is counted and reported). Delete clears the
block. `on_change()` is called after every change.
"""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any, Callable, List, Optional, Sequence, Tuple

from semlab.ui import theme


def _fmt(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return "" if v != v else "%.6g" % v
    return str(v)


def parse_cell(text: str) -> Any:
    """A typed or pasted cell: '' -> None, a number -> float, else ValueError."""
    t = text.strip()
    if t == "":
        return None
    return float(t.replace(",", ".")) if t.count(",") == 1 and "." not in t else float(t)


class GridEditor(ttk.Frame):
    def __init__(self, master: Any, editable: bool = True, col_width: int = 80, label_width: int = 150,
                 on_change: Optional[Callable[[], None]] = None, **kw: Any) -> None:
        super(GridEditor, self).__init__(master, **kw)
        self.editable = editable
        self.on_change = on_change
        self.col_w = theme.px(col_width)
        self.label_w = theme.px(label_width)
        self._font = tkfont.nametofont("TkDefaultFont")
        self.row_h = self._font.metrics("linespace") + theme.px(8)
        self._char_w = max(1, self._font.measure("0"))
        self.rows = []          # type: List[str]
        self.cols = []          # type: List[str]
        self.values = []        # type: List[List[Any]]
        self.top = 0
        self.left = 0
        self.cur = (0, 0)
        self.anchor = (0, 0)
        self.dirty = False
        self.message = ""
        self._entry = None      # type: Optional[ttk.Entry]
        self._paint_id = None
        c = theme.COLORS
        self._c = c
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, background=c["panel"], highlightthickness=1,
                                highlightbackground=c["border"], highlightcolor=c["accent"], takefocus=1,
                                width=500, height=240)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self._yview)
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self._xview)
        self.hsb.grid(row=1, column=0, sticky="ew")
        cv = self.canvas
        cv.bind("<Configure>", lambda e: self.schedule())
        cv.bind("<Button-1>", self._click)
        cv.bind("<Shift-Button-1>", lambda e: self._click(e, extend=True))
        cv.bind("<Double-Button-1>", lambda e: self.begin_edit())
        cv.bind("<MouseWheel>", lambda e: self._scroll_rows(-3 if e.delta > 0 else 3))
        cv.bind("<Shift-MouseWheel>", lambda e: self._scroll_cols(-2 if e.delta > 0 else 2))
        for key, d in (("Up", (-1, 0)), ("Down", (1, 0)), ("Left", (0, -1)), ("Right", (0, 1))):
            cv.bind("<%s>" % key, lambda e, d=d: self.move(d[0], d[1]))
            cv.bind("<Shift-%s>" % key, lambda e, d=d: self.move(d[0], d[1], extend=True))
        cv.bind("<Prior>", lambda e: self.move(-self._nrows_vis(), 0))
        cv.bind("<Next>", lambda e: self.move(self._nrows_vis(), 0))
        cv.bind("<Tab>", lambda e: (self.move(0, 1), "break")[1])
        cv.bind("<Return>", lambda e: self.move(1, 0))
        cv.bind("<F2>", lambda e: self.begin_edit())
        cv.bind("<Control-c>", lambda e: self.copy_block())
        cv.bind("<Control-v>", lambda e: self.paste_text(self._clipboard()))
        cv.bind("<Delete>", lambda e: self.clear_block())
        cv.bind("<Key>", self._typed)

    # ------------------------------------------------------------------ data

    def set_data(self, rows: Sequence[str], cols: Sequence[str], values: List[List[Any]]) -> None:
        self.cancel_edit()
        self.rows = [str(r) for r in rows]
        self.cols = [str(c) for c in cols]
        self.values = values
        self.top = min(self.top, max(0, len(self.rows) - 1))
        self.left = min(self.left, max(0, len(self.cols) - 1))
        self.cur = self.anchor = (0, 0)
        self.dirty = False
        self.schedule()

    def add_row(self, label: str) -> None:
        self.rows.append(label)
        self.values.append([None] * len(self.cols))
        self._changed()

    def add_col(self, title: str) -> None:
        self.cols.append(title)
        for r in self.values:
            r.append(None)
        self._changed()

    def delete_rows(self, which: Sequence[int]) -> None:
        drop = set(which)
        keep = [i for i in range(len(self.rows)) if i not in drop]
        self.rows = [self.rows[i] for i in keep]
        self.values = [self.values[i] for i in keep]
        self.cur = self.anchor = (min(self.cur[0], max(0, len(self.rows) - 1)), self.cur[1])
        self._changed()

    def block(self) -> Tuple[int, int, int, int]:
        (r0, c0), (r1, c1) = self.anchor, self.cur
        return min(r0, r1), min(c0, c1), max(r0, r1), max(c0, c1)

    def set_cell(self, r: int, c: int, value: Any) -> None:
        self.values[r][c] = value
        self._changed()

    def _changed(self) -> None:
        self.dirty = True
        self.schedule()
        if self.on_change is not None:
            self.on_change()

    # ------------------------------------------------------------------ clipboard

    def _clipboard(self) -> str:
        try:
            return self.clipboard_get()
        except tk.TclError:
            return ""

    def _to_clipboard(self, text: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)

    def copy_block(self) -> str:
        r0, c0, r1, c1 = self.block()
        lines = ["\t".join(_fmt(self.values[r][c]) for c in range(c0, c1 + 1)) for r in range(r0, r1 + 1)]
        text = "\n".join(lines)
        self._to_clipboard(text)
        return text

    def paste_text(self, text: str) -> Tuple[int, int]:
        """Paste a tab-separated block at the current cell; returns (cells written, cells skipped)."""
        if not self.editable or not text:
            return 0, 0
        r0, c0 = self.cur
        written = skipped = 0
        bad = 0
        for i, line in enumerate(text.replace("\r\n", "\n").rstrip("\n").split("\n")):
            for j, cell in enumerate(line.split("\t")):
                r, c = r0 + i, c0 + j
                if r >= len(self.rows) or c >= len(self.cols):
                    skipped += 1
                    continue
                try:
                    self.values[r][c] = parse_cell(cell)
                    written += 1
                except ValueError:
                    bad += 1
        self.message = "Pasted %d cells" % written + (", %d outside the grid" % skipped if skipped else "") + \
            (", %d not numbers (left as they were)" % bad if bad else "")
        self._changed()
        return written, skipped

    def clear_block(self) -> None:
        if not self.editable:
            return
        r0, c0, r1, c1 = self.block()
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                self.values[r][c] = None
        self._changed()

    # ------------------------------------------------------------------ editing

    def _typed(self, e: Any) -> Optional[str]:
        if not self.editable or not e.char or not e.char.isprintable() or (e.state & 0x4):
            return None
        self.begin_edit(e.char)
        return "break"

    def begin_edit(self, initial: Optional[str] = None) -> None:
        if not self.editable or not self.rows or not self.cols:
            return
        self.cancel_edit()
        r, c = self.cur
        self._see(r, c)
        x, y = self._cell_xy(r, c)
        ent = ttk.Entry(self.canvas)
        ent.insert(0, _fmt(self.values[r][c]) if initial is None else initial)
        if initial is None:
            ent.select_range(0, "end")
        self.canvas.create_window(x, y, window=ent, anchor="nw", width=self.col_w, height=self.row_h,
                                  tags=("edit",))
        ent.focus_set()
        ent.icursor("end")
        ent.bind("<Return>", lambda ev: (self.commit_edit(), self.move(1, 0), "break")[2])
        ent.bind("<Tab>", lambda ev: (self.commit_edit(), self.move(0, 1), "break")[2])
        ent.bind("<Escape>", lambda ev: (self.cancel_edit(), "break")[1])
        ent.bind("<FocusOut>", lambda ev: self.commit_edit())
        self._entry = ent

    def commit_edit(self) -> bool:
        ent = self._entry
        if ent is None:
            return True
        text = ent.get()
        r, c = self.cur
        try:
            value = parse_cell(text)
        except ValueError:
            self.message = "%r is not a number" % text
            self.cancel_edit()
            return False
        self.cancel_edit()
        if value != self.values[r][c]:
            self.set_cell(r, c, value)
        return True

    def cancel_edit(self) -> None:
        ent, self._entry = self._entry, None
        if ent is not None:
            self.canvas.delete("edit")
            ent.destroy()
            try:
                self.canvas.focus_set()
            except tk.TclError:
                pass

    # ------------------------------------------------------------------ moving and scrolling

    def move(self, dr: int, dc: int, extend: bool = False) -> str:
        if not self.rows or not self.cols:
            return "break"
        r = max(0, min(len(self.rows) - 1, self.cur[0] + dr))
        c = max(0, min(len(self.cols) - 1, self.cur[1] + dc))
        self.cur = (r, c)
        if not extend:
            self.anchor = self.cur
        self._see(r, c)
        self.schedule()
        return "break"

    def select(self, r: int, c: int, extend: bool = False) -> None:
        self.cur = (r, c)
        if not extend:
            self.anchor = self.cur
        self._see(r, c)
        self.schedule()

    def _nrows_vis(self) -> int:
        return max(1, (self.canvas.winfo_height() - self.row_h) // self.row_h)

    def _ncols_vis(self) -> int:
        return max(1, (self.canvas.winfo_width() - self.label_w) // self.col_w)

    def _see(self, r: int, c: int) -> None:
        nr, nc = self._nrows_vis(), self._ncols_vis()
        if r < self.top:
            self.top = r
        elif r >= self.top + nr:
            self.top = r - nr + 1
        if c < self.left:
            self.left = c
        elif c >= self.left + nc:
            self.left = c - nc + 1

    def _scroll_rows(self, k: int) -> None:
        self.top = max(0, min(max(0, len(self.rows) - 1), self.top + k))
        self.schedule()

    def _scroll_cols(self, k: int) -> None:
        self.left = max(0, min(max(0, len(self.cols) - 1), self.left + k))
        self.schedule()

    def _yview(self, *a: Any) -> None:
        self._view_cmd(a, "rows")

    def _xview(self, *a: Any) -> None:
        self._view_cmd(a, "cols")

    def _view_cmd(self, a: Sequence[Any], which: str) -> None:
        n = len(self.rows) if which == "rows" else len(self.cols)
        page = self._nrows_vis() if which == "rows" else self._ncols_vis()
        pos = self.top if which == "rows" else self.left
        if a and a[0] == "moveto":
            pos = int(float(a[1]) * n)
        elif a and a[0] == "scroll":
            pos += int(a[1]) * (page if a[2] == "pages" else 1)
        pos = max(0, min(max(0, n - 1), pos))
        if which == "rows":
            self.top = pos
        else:
            self.left = pos
        self.schedule()

    def _cell_xy(self, r: int, c: int) -> Tuple[int, int]:
        return self.label_w + (c - self.left) * self.col_w, self.row_h + (r - self.top) * self.row_h

    def _click(self, e: Any, extend: bool = False) -> None:
        self.commit_edit()
        self.canvas.focus_set()
        if e.x < self.label_w or e.y < self.row_h:
            return
        r = self.top + (e.y - self.row_h) // self.row_h
        c = self.left + (e.x - self.label_w) // self.col_w
        if r < len(self.rows) and c < len(self.cols):
            self.select(int(r), int(c), extend)

    # ------------------------------------------------------------------ drawing

    def schedule(self) -> None:
        if self._paint_id is None:
            self._paint_id = self.after_idle(self.paint)

    def destroy(self) -> None:
        if self._paint_id is not None:
            try:
                self.after_cancel(self._paint_id)
            except tk.TclError:
                pass
            self._paint_id = None
        super(GridEditor, self).destroy()

    def paint(self) -> None:
        """Redraw the visible cells only (a few hundred items whatever the size of the grid)."""
        self._paint_id = None
        cv = self.canvas
        c = self._c
        cv.delete("cell")
        w, h = cv.winfo_width(), cv.winfo_height()
        nr, nc = self._nrows_vis() + 1, self._ncols_vis() + 1
        r_end = min(len(self.rows), self.top + nr)
        c_end = min(len(self.cols), self.left + nc)
        r0, c0, r1, c1 = self.block()
        rh, cw, lw = self.row_h, self.col_w, self.label_w
        cv.create_rectangle(0, 0, w, rh, fill=c["header"], outline="", tags="cell")
        for j in range(self.left, c_end):
            x = lw + (j - self.left) * cw
            cv.create_text(x + 4, rh // 2, text=self.cols[j][:12], anchor="w", fill=c["text"],
                           font="TkHeadingFont", tags="cell")
            cv.create_line(x, 0, x, h, fill=c["border"], tags="cell")
        for i in range(self.top, r_end):
            y = rh + (i - self.top) * rh
            cv.create_rectangle(0, y, lw, y + rh, fill=c["header"], outline="", tags="cell")
            cv.create_text(4, y + rh // 2, text=self.rows[i], anchor="w", fill=c["text"], tags="cell")
            row = self.values[i]
            for j in range(self.left, c_end):
                x = lw + (j - self.left) * cw
                if r0 <= i <= r1 and c0 <= j <= c1:
                    cv.create_rectangle(x, y, x + cw, y + rh, fill=c["select"], outline="", tags="cell")
                s = self._fit(_fmt(row[j]))
                if s:
                    cv.create_text(x + cw - 4, y + rh // 2, text=s, anchor="e", fill=c["text"], tags="cell")
            cv.create_line(0, y + rh, w, y + rh, fill=c["border"], tags="cell")
        if self.rows and self.cols and self.top <= self.cur[0] < r_end and self.left <= self.cur[1] < c_end:
            x, y = self._cell_xy(*self.cur)
            cv.create_rectangle(x, y, x + cw, y + rh, outline=c["accent"], width=2, tags="cell")
        if not self.rows or not self.cols:
            cv.create_text(w // 2, h // 2, text="Empty: add a die and a structure" if self.editable else "No data",
                           fill=c["muted"], tags="cell")
        cv.tag_raise("edit")
        nrows, ncols = max(1, len(self.rows)), max(1, len(self.cols))
        self.vsb.set(self.top / float(nrows), min(1.0, (self.top + nr - 1) / float(nrows)))
        self.hsb.set(self.left / float(ncols), min(1.0, (self.left + nc - 1) / float(ncols)))

    def _fit(self, s: str) -> str:
        """The text of a cell cut to its width (a long number is shown with 6 significant digits)."""
        room = max(1, (self.col_w - 8) // self._char_w)
        if len(s) <= room:
            return s
        try:
            s = "%.6g" % float(s)
        except ValueError:
            pass
        return s if len(s) <= room else s[:max(1, room - 1)] + "~"

    def visible_cells(self) -> Tuple[int, int]:
        """(rows, columns) drawn now; at most a screenful whatever the size."""
        return (min(len(self.rows), self.top + self._nrows_vis() + 1) - self.top,
                min(len(self.cols), self.left + self._ncols_vis() + 1) - self.left)
