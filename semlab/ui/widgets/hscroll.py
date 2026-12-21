"""A horizontal scroll bar under a list of a left pane (W15 H; the owner: "the data tables on the left side all need a
horizontal scroll bar").

Real paths and names are longer than the pane: the list shows them whole and the bar moves over them. Three parts, all of
them layout-neutral (D-55):

- `add_bar(tree, row, column)`: the bar, gridded in a row of its own under the tree and kept (shown always, so its room is
  there before there is a long name), wired both ways; Shift + wheel scrolls it.
- `fit_tree(tree, texts)`: when the rows are set, every column takes the width of its longest text (a font measure of the
  longest few strings, no Tcl call per row), never less than the width it was built with; the pane's own width does not
  change, the list gets wider than the pane and the bar has something to scroll.
- `bar_state(tree)`: what a test reads (the view's two fractions, the columns' total width against the viewport).

A `VirtualTable` has its bar already (`hsb`); `fit_table` gives its columns the widths of their content in the same way.
"""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Any, Dict, Iterable, Optional

from semlab.ui import theme

PAD = 18        # px at 100 % added to a text's measure (the cell's padding and the sort arrow's room)
INDENT = 24     # px at 100 % of the tree's indent in front of the first column's text


def _longest(texts: Iterable[Any], n: int = 3) -> list:
    """The `n` longest distinct strings of `texts` (a font measure of those is the column's need)."""
    return sorted(set(str(t) for t in texts), key=len)[-n:]


def host(parent: Any) -> Any:
    """The frame a list is built in (`ttk.Treeview(host(parent), ...)`, then `seal(host, tree)`): a tree asks for the sum of its
    columns' widths, so a list whose columns are as wide as a 180-character path would widen its pane. The host keeps the
    size the tree asked for when it was built and asks for nothing more (the pane's own width does not change, D-55)."""
    h = ttk.Frame(parent)
    h.columnconfigure(0, weight=1)
    h.rowconfigure(0, weight=1)
    return h


def seal(frame: Any, tree: Any) -> Any:
    """The tree in its host, the bar under it, the host's request fixed at what tree and bar ask for now (the build's)."""
    tree.grid(row=0, column=0, sticky="nsew")
    bar = add_bar(tree, row=1, column=0)
    frame.configure(width=tree.winfo_reqwidth(), height=tree.winfo_reqheight() + bar.winfo_reqheight())
    frame.grid_propagate(False)
    frame._hs_extra = int(bar.winfo_reqheight())
    return bar


def follow_height(frame: Any, tree: Any) -> None:
    """A sealed tree whose `height` (rows) was changed: the host asks for the tree's new height (and the bar's room). The
    request is read after the tree's own geometry is settled (idle tasks of the tree only)."""
    tree.update_idletasks()
    frame.configure(height=tree.winfo_reqheight() + int(getattr(frame, "_hs_extra", 0)))


def _shown(tree: Any) -> list:
    """The column ids the tree shows, in order (`#0` first when the tree column is shown)."""
    names = ["#0"] if "tree" in str(tree.cget("show")) else []
    shown = [str(c) for c in tree.tk.splitlist(tree.cget("displaycolumns"))]
    if not shown or shown == ["#all"]:
        shown = [str(c) for c in tree.tk.splitlist(tree.cget("columns"))]
    return names + shown


def add_bar(tree: Any, row: int, column: int = 0, columnspan: int = 1, padx: Any = 0, pady: Any = 0) -> Any:
    """The horizontal bar of `tree` in `row` of the tree's own grid master (the row must be free): shown always."""
    bar = ttk.Scrollbar(tree.master, orient="horizontal", command=tree.xview)
    bar.grid(row=row, column=column, columnspan=columnspan, sticky="ew", padx=padx, pady=pady)
    tree.configure(xscrollcommand=bar.set)
    tree.bind("<Shift-MouseWheel>", lambda e=None: _wheel(tree, e), add="+")
    tree.xbar = bar
    return bar


def _wheel(tree: Any, e: Any) -> str:
    if e is not None:
        tree.xview_scroll(-3 if getattr(e, "delta", 0) > 0 else 3, "units")
    return "break"


def reset(tree: Any, floor: bool = False) -> None:
    """Forget what the fits needed (a list filled in chunks starts again); `floor`: the widths the columns were built with
    too (the caller has just set other widths)."""
    tree.__dict__.pop("_hs_need", None)
    if floor:
        tree.__dict__.pop("_hs_floor", None)


def fit_items(tree: Any, items: Iterable[Any], keep: bool = False, grow: Optional[str] = None) -> None:
    """The rows as they are inserted, `(text, values)` each: the columns of the tree take their texts' widths (`keep`: never
    narrower than the last fit, for a list filled in chunks)."""
    cols = [str(c) for c in tree.cget("columns")]
    texts = {"#0": []}     # type: Dict[str, list]
    for c in cols:
        texts[c] = []
    for text, values in items:
        texts["#0"].append(text)
        for c, v in zip(cols, values):
            texts[c].append(v)
    fit_tree(tree, texts, keep=keep, grow=grow)


def fit_tree(tree: Any, texts: Dict[str, Iterable[Any]], keep: bool = False, grow: Optional[str] = None) -> None:
    """Column ids (`"#0"` and the columns' names) -> the texts they show: each column takes the width of its longest text
    (and its heading), at least the width it had when first fitted. No row is read. `grow`: the column that takes the room a
    list narrower than its pane leaves (the first one otherwise); `keep`: not narrower than the last call set it."""
    if grow is not None:
        tree._hs_grow = grow
    try:
        body = tkfont.nametofont("TkDefaultFont")
        head = tkfont.nametofont("TkHeadingFont")
    except tk.TclError:
        return
    floor = tree.__dict__.setdefault("_hs_floor", {})
    pad = theme.px(PAD)
    for col, vals in texts.items():
        if col not in floor:
            floor[col] = int(tree.column(col, "width"))
        need = max([body.measure(s) for s in _longest(vals)] or [0]) + pad
        if col == "#0":
            need += theme.px(INDENT)
        try:
            h = str(tree.heading(col, "text"))
        except tk.TclError:
            h = ""
        if h:
            need = max(need, head.measure(h) + theme.px(16))
        # not stretching: a stretching column is squeezed to the viewport by the tree, and the bar would have nothing to scroll
        have = tree.__dict__.setdefault("_hs_need", {})
        have[col] = max(floor[col], int(need), have.get(col, 0) if keep else 0)
        tree.column(col, width=have[col], stretch=False)
    if not tree.__dict__.get("_hs_bound"):
        tree._hs_bound = True
        tree.bind("<Configure>", lambda e=None: _fill(tree), add="+")
    _fill(tree)


def _fill(tree: Any) -> None:
    """A list narrower than its pane gives the room left to its first column (the counts stay at the pane's edge); a wider
    one is as wide as its content."""
    need = tree.__dict__.get("_hs_need")
    if not need:
        return
    view = int(tree.winfo_width())
    if view < 50:
        return
    first = tree.__dict__.get("_hs_grow") or ("#0" if "#0" in need else next(iter(need)))
    names = _shown(tree)
    others = sum(int(tree.column(c, "width")) for c in names if c not in need)     # columns nobody fitted keep theirs
    extra = max(0, view - sum(need.values()) - others - 4)
    w = need[first] + extra
    if int(tree.column(first, "width")) != w:
        tree.column(first, width=w, stretch=False)


def fit_table(table: Any, sample: int = 1000) -> None:
    """A VirtualTable of a left pane: its columns as wide as their longest content (the first `sample` rows)."""
    table.fit_columns(sample=sample)


def bar_state(tree: Any) -> Dict[str, Any]:
    """For tests: the bar is there and shown, the view's fractions, the columns' total width and the viewport's."""
    bar = getattr(tree, "xbar", None)
    cols = _shown(tree)
    total = sum(int(tree.column(c, "width")) for c in cols)
    return {"bar": bar is not None, "mapped": bool(bar is not None and bar.winfo_ismapped()),
            "view": tuple(tree.xview()), "total": total, "viewport": int(tree.winfo_width()),
            "bar_h": 0 if bar is None else int(bar.winfo_height())}
