"""ThumbGrid: a virtualised grid of thumbnails on one canvas (ui.md 7).

Only the rows on screen have canvas items. The canvas scrolls natively (yview over a scroll region as
tall as every row), so a scroll moves the items already there in one Tcl call and only the rows that
come into view get items (taken from a free list) and those that leave give theirs back (R-26).

The grid owns no image: `photo_of(i)` gives the PhotoImage of cell `i` or None (a neutral placeholder
is drawn), `failed_of(i)` the reason a thumbnail could not be made or None (a mark is drawn, the
reason is in the tooltip). The owner calls `refresh(indices)` when either changes and is told through
`on_range(first, last)` which cells are on screen after every scroll, resize or size change.

Attributes are named not to shadow tkinter internals (R-13): `cell_px`, `count`, `chosen`.
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from semlab.ui import theme
from semlab.ui.widgets.tooltip import Tooltip

PLACEHOLDER = "#e5e7eb"
FAILED_BG = "#fee2e2"
FAILED_FG = "#b91c1c"
SELECT = "#2563eb"
GAP = 8


class ThumbGrid(ttk.Frame):
    def __init__(self, master: Any, photo_of: Callable[[int], Any], failed_of: Callable[[int], Optional[str]],
                 label_of: Callable[[int], str], tip_of: Callable[[int], str],
                 on_range: Optional[Callable[[int, int], None]] = None,
                 on_pick: Optional[Callable[[int], None]] = None,
                 on_open: Optional[Callable[[int], None]] = None, cell_px: int = 128, **kw: Any) -> None:
        super(ThumbGrid, self).__init__(master, **kw)
        self.photo_of = photo_of
        self.failed_of = failed_of
        self.label_of = label_of
        self.tip_of = tip_of
        self.on_range = on_range
        self.on_pick = on_pick
        self.on_open = on_open
        self.cell_px = int(cell_px)
        self.count = 0
        self.chosen = None              # type: Optional[int]
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, background="white", highlightthickness=0, borderwidth=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self._yview)
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=self.vbar.set)
        self.empty = self.canvas.create_text(theme.px(12), theme.px(12), text="", anchor="nw", fill="#6b7280",
                                             width=theme.px(360))
        self.ncols = 1
        self.x_shift = 0
        self._rows_shown = {}           # type: Dict[int, List[Tuple[int, ...]]]   row -> slots
        self._free = []                 # type: List[Tuple[int, ...]]
        self._slot_of = {}              # type: Dict[int, Tuple[int, ...]]   cell -> slot
        self._sel_item = self.canvas.create_rectangle(0, 0, 0, 0, outline=SELECT, width=2, state="hidden")
        self._last_range = None         # type: Optional[Tuple[int, int]]
        self.tcl_calls = 0              # items created or changed by the last layout (R-26)
        self.canvas.bind("<Configure>", lambda e: self.relayout(), add="+")
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Double-Button-1>", self._double)
        self.canvas.bind("<Left>", lambda e: self.move(-1))
        self.canvas.bind("<Right>", lambda e: self.move(1))
        self.canvas.bind("<Return>", lambda e: self.on_open(self.chosen) if self.on_open and self.chosen is not None
                         else None)
        self.tip = Tooltip(self.canvas, self._tip)

    # ----------------------------------------------------------------------------- geometry
    def _label_h(self) -> int:
        return theme.px(18)

    def _pitch(self) -> Tuple[int, int]:
        s = self.cell_px
        return s + theme.px(GAP), s + self._label_h() + theme.px(GAP)

    def _origin(self, i: int) -> Tuple[int, int]:
        pw, ph = self._pitch()
        r, c = divmod(i, self.ncols)
        return theme.px(GAP) // 2 + c * pw, theme.px(GAP) // 2 + r * ph

    def index_at(self, x: int, y: int) -> Optional[int]:
        cy = self.canvas.canvasy(y)
        cx = self.canvas.canvasx(x)
        pw, ph = self._pitch()
        if cx < theme.px(GAP) // 2:
            return None
        c = int((cx - theme.px(GAP) // 2) // pw)
        r = int((cy - theme.px(GAP) // 2) // ph)
        if c < 0 or c >= self.ncols or r < 0:
            return None
        i = r * self.ncols + c
        return i if 0 <= i < self.count else None

    def visible_range(self) -> Tuple[int, int]:
        """(first, last) cell index on screen; (0, -1) when none."""
        if not self.count:
            return 0, -1
        h = max(1, self.canvas.winfo_height())
        top = self.canvas.canvasy(0)
        _pw, ph = self._pitch()
        r0 = max(0, int(top // ph))
        r1 = int((top + h) // ph)
        first = r0 * self.ncols
        last = min(self.count - 1, (r1 + 1) * self.ncols - 1)
        return first, last

    # ----------------------------------------------------------------------------- public
    def set_count(self, n: int, empty_text: str = "") -> None:
        """A new list: every row's items go back to the free list and the view goes to the top."""
        for r in list(self._rows_shown):
            self._release_row(r)
        self.count = int(n)
        self.chosen = None
        self.canvas.itemconfigure(self._sel_item, state="hidden")
        self.canvas.itemconfigure(self.empty, text="" if n else empty_text)
        self.canvas.yview_moveto(0)
        self._last_range = None
        self.relayout()

    def set_cell_px(self, px: int) -> None:
        if int(px) == self.cell_px:
            return
        first, _ = self.visible_range()
        for r in list(self._rows_shown):
            self._release_row(r)
        for slot in self._free:
            for it in slot:
                self.canvas.delete(it)
        self._free = []
        self.cell_px = int(px)
        self._last_range = None
        self.relayout()
        self.show(first, top=True)

    def relayout(self) -> None:
        w = max(1, self.canvas.winfo_width())
        pw, ph = self._pitch()
        ncols = max(1, (w - theme.px(GAP)) // pw)
        if ncols != self.ncols:
            for r in list(self._rows_shown):
                self._release_row(r)
            self.ncols = ncols
        nrows = (self.count + self.ncols - 1) // self.ncols
        # centred: the free width is split on both sides by shifting the scroll region, one Tcl call
        # whatever the cell count (walk 2048: a dead band right of the last column)
        off = max(0, (w - self.ncols * pw) // 2)
        self.x_shift = off
        self.canvas.configure(scrollregion=(-off, 0, w - off, max(1, nrows * ph + theme.px(GAP))))
        # the empty message from the canvas's left edge, wrapped in its width: at the shifted origin with a fixed
        # 360 px it ran off the right edge at 1280 (W7-ui-layout-rest)
        pad = theme.px(12)
        self.canvas.coords(self.empty, pad - off, pad)
        self.canvas.itemconfigure(self.empty, width=max(theme.px(60), w - 2 * pad))
        self._place_sel()
        self._sync_rows()

    def _place_sel(self) -> bool:
        """The selection frame around the chosen cell, at the current cell size and column count (a new
        Size or width moves the cell: walk 1280 found the frame left at the old place)."""
        i = self.chosen
        if i is None or not (0 <= i < self.count):
            self.canvas.itemconfigure(self._sel_item, state="hidden")
            return False
        x, y = self._origin(i)
        s = self.cell_px
        self.canvas.coords(self._sel_item, x - 3, y - 3, x + s + 3, y + s + self._label_h() + 1)
        self.canvas.itemconfigure(self._sel_item, state="normal")
        self.canvas.tag_raise(self._sel_item)
        return True

    def refresh(self, indices: Sequence[int]) -> None:
        """Redraw the cells `indices` that are on screen (a photo arrived or failed)."""
        for i in indices:
            slot = self._slot_of.get(int(i))
            if slot is not None:
                self._paint(int(i), slot)

    def refresh_all(self) -> None:
        for i, slot in list(self._slot_of.items()):
            self._paint(i, slot)

    def show(self, i: int, top: bool = False) -> None:
        """Scroll so that cell `i` is on screen (at the top with `top`)."""
        if not self.count:
            return
        _pw, ph = self._pitch()
        r = int(i) // self.ncols
        total = max(1, ((self.count + self.ncols - 1) // self.ncols) * ph + theme.px(GAP))
        y = r * ph
        h = self.canvas.winfo_height()
        cur = self.canvas.canvasy(0)
        if top or y < cur or y + ph > cur + h:
            self.canvas.yview_moveto(max(0.0, min(1.0, y / float(total))))
            self._sync_rows()

    def select(self, i: Optional[int]) -> None:
        self.chosen = i
        if self._place_sel():
            self.show(int(i))

    def move(self, step: int) -> None:
        if self.chosen is None or not self.count:
            return
        j = max(0, min(self.count - 1, self.chosen + int(step)))
        if j != self.chosen:
            self.select(j)
            if self.on_pick:
                self.on_pick(j)

    def scroll_rows(self, rows: int) -> None:
        self.canvas.yview_scroll(int(rows), "units")
        self._sync_rows()

    def margins(self) -> Tuple[int, int]:
        """(left, right) empty px beside the cells on screen; equal within a pixel when centred."""
        w = max(1, self.canvas.winfo_width())
        pw, _ph = self._pitch()
        left = int(round(theme.px(GAP) // 2 - self.canvas.canvasx(0)))
        used = self.ncols * pw - theme.px(GAP)
        return left, w - left - used

    def items_count(self) -> int:
        """Canvas items alive (the bounded cost of 20,000 cells)."""
        return len(self.canvas.find_all())

    # ----------------------------------------------------------------------------- rows
    def _yview(self, *args: Any) -> None:
        self.canvas.yview(*args)
        self._sync_rows()

    def _wheel(self, e: Any) -> None:
        self.canvas.yview_scroll(-1 * int(e.delta / 120) * 2, "units")
        self._sync_rows()

    def _sync_rows(self) -> None:
        calls = 0
        first, last = self.visible_range()
        if last < first:
            for r in list(self._rows_shown):
                self._release_row(r)
            self._last_range = None
            return
        r0, r1 = first // self.ncols, last // self.ncols
        for r in list(self._rows_shown):
            if r < r0 or r > r1:
                self._release_row(r)
        for r in range(r0, r1 + 1):
            if r not in self._rows_shown:
                calls += self._take_row(r)
        self.tcl_calls = calls
        if (first, last) != self._last_range:
            self._last_range = (first, last)
            if self.on_range:
                self.on_range(first, last)

    def _new_slot(self) -> Tuple[int, ...]:
        cv = self.canvas
        rect = cv.create_rectangle(0, 0, 0, 0, fill=PLACEHOLDER, outline="")
        img = cv.create_image(0, 0, anchor="center")
        mark = cv.create_text(0, 0, text="", fill=FAILED_FG, font=("TkDefaultFont", 14, "bold"))
        text = cv.create_text(0, 0, text="", anchor="n", fill="#374151")
        return rect, img, mark, text

    def _take_row(self, r: int) -> int:
        slots = []
        calls = 0
        for c in range(self.ncols):
            i = r * self.ncols + c
            if i >= self.count:
                break
            slot = self._free.pop() if self._free else self._new_slot()
            self._place(i, slot)
            calls += 6
            slots.append(slot)
            self._slot_of[i] = slot
        self._rows_shown[r] = slots
        return calls

    def _release_row(self, r: int) -> None:
        slots = self._rows_shown.pop(r, [])
        for k, slot in enumerate(slots):
            self._slot_of.pop(r * self.ncols + k, None)
            rect, img, mark, text = slot
            # a hidden slot holds no photo: the owner may delete it (Tk re-reads -image on any configure)
            self.canvas.itemconfigure(img, image="", state="hidden")
            for it in (rect, mark, text):
                self.canvas.itemconfigure(it, state="hidden")
            self._free.append(slot)

    def _place(self, i: int, slot: Tuple[int, ...]) -> None:
        cv = self.canvas
        rect, img, mark, text = slot
        x, y = self._origin(i)
        s = self.cell_px
        cv.coords(rect, x, y, x + s, y + s)
        cv.coords(img, x + s // 2, y + s // 2)
        cv.coords(mark, x + s // 2, y + s // 2)
        cv.coords(text, x + s // 2, y + s + 1)
        self._paint(i, slot)
        for it in slot:
            cv.itemconfigure(it, state="normal")

    def _paint(self, i: int, slot: Tuple[int, ...]) -> None:
        cv = self.canvas
        rect, img, mark, text = slot
        why = self.failed_of(i)
        ph = None if why else self.photo_of(i)
        cv.itemconfigure(rect, fill=FAILED_BG if why else PLACEHOLDER)
        cv.itemconfigure(img, image=ph if ph is not None else "")
        cv.itemconfigure(mark, text="x" if why else "")
        cv.itemconfigure(text, text=self.label_of(i))

    # ----------------------------------------------------------------------------- events
    def _click(self, e: Any) -> None:
        self.canvas.focus_set()
        i = self.index_at(e.x, e.y)
        if i is None:
            return
        self.select(i)
        if self.on_pick:
            self.on_pick(i)

    def _double(self, e: Any) -> None:
        i = self.index_at(e.x, e.y)
        if i is not None and self.on_open:
            self.on_open(i)

    def _tip(self, e: Any) -> Optional[str]:
        i = self.index_at(e.x, e.y)
        if i is None:
            return None
        why = self.failed_of(i)
        base = self.tip_of(i)
        return "%s\nNo thumbnail: %s" % (base, why) if why else base
