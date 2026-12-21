"""SearchList: a filter box over a list with optional checkboxes (used for features).

Typing filters as you type, debounced 120 ms. One item is *current* (click, Up/Down); with
`checkable=True` several can be *checked* (click the box, or Space). Items are `(key, label, extra)`;
`extra` is a short muted second column (a location group name, a count). With `extra2_title` a third
column (the Model pool's "Enters as") takes the items' fourth element; a click in it calls
`on_extra2(key)` (the "align it" link).
"""
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from semlab.ui import theme

BOX_ON = "☑"
BOX_OFF = "☐"


class SearchList(ttk.Frame):
    def __init__(self, master: Any, checkable: bool = False, extra_title: str = "",
                 on_current: Optional[Callable[[Optional[str]], None]] = None,
                 on_checked: Optional[Callable[[List[str]], None]] = None,
                 placeholder: str = "Filter", height: int = 12, extra_width: int = 120,
                 extra_tip: Optional[Callable[[str], Optional[str]]] = None, extra2_title: str = "",
                 extra2_width: int = 120, on_extra2: Optional[Callable[[str], None]] = None, hscroll: bool = False,
                 **kw: Any) -> None:
        super(SearchList, self).__init__(master, **kw)
        self.hscroll = bool(hscroll)    # W15 H: a bar under the list (always shown) and columns as wide as their content
        self.checkable = checkable
        self.on_current = on_current
        self.on_checked = on_checked
        self.on_extra2 = on_extra2      # a click in the second column (an "align it" link)
        self._items = []           # type: List[Tuple[str, str, str]]
        self._extra2 = {}          # type: Dict[str, str]   key -> the second column's text
        self._checked = set()      # type: Set[str]
        self._current = None       # type: Optional[str]
        self._after = None
        self._filter = ""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._var = tk.StringVar()
        # `top`: the filter box's line; its column 1 and beyond take the owner's controls beside the box
        # (the Model tab puts Image features there: one line less on a short window, W4-ui-budgets)
        self.top = ttk.Frame(self)
        self.top.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, theme.px(4)))
        self.top.columnconfigure(0, weight=1)
        self.entry = ttk.Entry(self.top, textvariable=self._var)
        self.entry.grid(row=0, column=0, sticky="ew")
        self._var.trace_add("write", lambda *a: self._typed())
        self._two = bool(extra2_title)
        cols = ("extra", "extra2") if self._two else ("extra",)
        # with a title the extra column has a header ("Location group": the owner asked what G1 means)
        holder = self
        if self.hscroll:
            from semlab.ui.widgets.hscroll import host
            holder = self._host = host(self)       # keeps the list's size whatever the names are (W15 H)
        self.tree = ttk.Treeview(holder, columns=cols, show="tree headings" if extra_title else "tree",
                                 selectmode="browse", height=height)
        self.tree.column("#0", stretch=True, width=200)
        self.tree.column("extra", stretch=False, width=theme.px(extra_width), anchor="w")
        if self._two:
            self.tree.column("extra2", stretch=False, width=theme.px(extra2_width), anchor="w")
            self.tree.heading("extra2", text=extra2_title, anchor="w")
        if extra_title:
            self.tree.heading("#0", text="Feature", anchor="w")
            self.tree.heading("extra", text=extra_title, anchor="w")
        self.extra_tip = extra_tip
        if extra_tip is not None:
            from semlab.ui.widgets.tooltip import Tooltip
            self._tip = Tooltip(self.tree, lambda e: self._tip_text(e))
        self.tree.tag_configure("muted", foreground=theme.COLORS["muted"])
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        sb.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=sb.set)
        if self.hscroll:
            from semlab.ui.widgets.hscroll import seal
            seal(holder, self.tree)
            holder.grid(row=1, column=0, sticky="nsew")
        else:
            self.tree.grid(row=1, column=0, sticky="nsew")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._selected())
        self.tree.bind("<Button-1>", self._click, add="+")
        self.tree.bind("<space>", lambda e: self._toggle(self._current))
        self.entry.bind("<Down>", lambda e: (self.tree.focus_set(), self._move(1)))
        self.bind_all_filter = None
        self._placeholder = placeholder

    def _tip_text(self, e: Any) -> Optional[str]:
        """The tooltip of the row under the pointer: `extra_tip(key)`."""
        iid = self.tree.identify_row(e.y)
        if not iid or self.extra_tip is None:
            return None
        return self.extra_tip(iid)

    # -- data
    def set_items(self, items: Iterable[Sequence[str]], keep_state: bool = True) -> None:
        items = [tuple(i) for i in items]
        self._items = [(str(i[0]), str(i[1]) if len(i) > 1 else str(i[0]), str(i[2]) if len(i) > 2 else "")
                       for i in items]
        self._extra2 = {str(i[0]): str(i[3]) for i in items if len(i) > 3}
        keys = set(k for k, _, _ in self._items)
        if keep_state:
            self._checked &= keys
            if self._current not in keys:
                self._current = None
        else:
            self._checked = set()
            self._current = None
        self._rebuild()
        if self.hscroll:
            self._fit_columns()

    def _fit_columns(self) -> None:
        """W15 H: every column as wide as its longest text (all items, not only those the filter shows: typing does not move
        the columns); the checkbox glyph and its gap come with the label."""
        from semlab.ui.widgets.hscroll import fit_tree
        texts = {"#0": [(BOX_OFF + "  " + l) if self.checkable else l for _k, l, _e in self._items],
                 "extra": [e for _k, _l, e in self._items]}
        if self._two:
            texts["extra2"] = list(self._extra2.values())
        fit_tree(self.tree, texts)

    def _label(self, key: str, label: str) -> str:
        if not self.checkable:
            return label
        return "%s  %s" % (BOX_ON if key in self._checked else BOX_OFF, label)

    def _rebuild(self) -> None:
        t = self.tree
        t.delete(*t.get_children())
        needle = self._filter.strip().lower()
        for key, label, extra in self._items:
            if needle and needle not in label.lower() and needle not in extra.lower():
                continue
            vals = (extra, self._extra2.get(key, "")) if self._two else (extra,)
            t.insert("", "end", iid=key, text=self._label(key, label), values=vals)
        if self._current is not None and t.exists(self._current):
            t.selection_set(self._current)
            t.see(self._current)

    def visible_keys(self) -> List[str]:
        return list(self.tree.get_children())

    # -- filter
    def _typed(self) -> None:
        if self._after is not None:
            self.after_cancel(self._after)
        self._after = self.after(120, self._apply_filter)

    def _apply_filter(self) -> None:
        self._after = None
        self._filter = self._var.get()
        self._rebuild()

    def set_filter(self, text: str) -> None:
        self._var.set(text)
        if self._after is not None:
            self.after_cancel(self._after)
        self._apply_filter()

    def focus_filter(self) -> None:
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    # -- current and checked
    @property
    def current(self) -> Optional[str]:
        return self._current

    def set_current(self, key: Optional[str], notify: bool = False) -> None:
        self._current = key
        if key is not None and self.tree.exists(key):
            self.tree.selection_set(key)
            self.tree.see(key)
        elif key is None:
            self.tree.selection_remove(*self.tree.selection())
        if notify and self.on_current is not None:
            self.on_current(key)

    def checked(self) -> List[str]:
        return [k for k, _, _ in self._items if k in self._checked]

    def set_checked(self, keys: Iterable[str], notify: bool = False) -> None:
        self._checked = set(keys)
        for k, label, _ in self._items:
            if self.tree.exists(k):
                self.tree.item(k, text=self._label(k, label))
        if notify and self.on_checked is not None:
            self.on_checked(self.checked())

    def _toggle(self, key: Optional[str]) -> str:
        if key is None or not self.checkable:
            return "break"
        if key in self._checked:
            self._checked.discard(key)
        else:
            self._checked.add(key)
        label = next((l for k, l, _ in self._items if k == key), key)
        if self.tree.exists(key):
            self.tree.item(key, text=self._label(key, label))
        if self.on_checked is not None:
            self.on_checked(self.checked())
        return "break"

    def check_visible(self, on: bool = True) -> None:
        """"Select all" / "Select none" over the items the filter shows."""
        vis = set(self.visible_keys())
        self.set_checked((self._checked | vis) if on else (self._checked - vis), notify=True)

    def check_range(self, first: str, last: str, on: bool = True) -> None:
        """Check (or uncheck) every visible item from `first` to `last`, both included."""
        vis = self.visible_keys()
        if first not in vis or last not in vis:
            return
        i, j = sorted((vis.index(first), vis.index(last)))
        part = set(vis[i:j + 1])
        self.set_checked((self._checked | part) if on else (self._checked - part), notify=True)

    def extra2(self, key: str) -> str:
        return self._extra2.get(key, "")

    def _click(self, e: Any) -> Optional[str]:
        iid = self.tree.identify_row(e.y)
        if iid and self._two and self.on_extra2 is not None and self.tree.identify_column(e.x) == "#2":
            self.on_extra2(iid)
            return "break"
        if not self.checkable:
            return None
        if not iid:
            return None
        bbox = self.tree.bbox(iid, "#0")
        # the box is the first glyph of the label, right after the (empty) tree indent
        if bbox and e.x < bbox[0] + theme.px(28):
            last = getattr(self, "_last_toggled", None)
            self._last_toggled = iid
            if (e.state & 0x1) and last is not None and last != iid:     # Shift: a range
                self.check_range(last, iid, on=last in self._checked)
                return "break"
            return self._toggle(iid)
        return None

    def _selected(self) -> None:
        sel = self.tree.selection()
        key = sel[0] if sel else None
        if key != self._current:
            self._current = key
            if self.on_current is not None:
                self.on_current(key)

    def destroy(self) -> None:
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except (tk.TclError, ValueError):
                pass
            self._after = None
        super(SearchList, self).destroy()

    def _move(self, step: int) -> None:
        kids = self.tree.get_children()
        if not kids:
            return
        i = kids.index(self._current) + step if self._current in kids else 0
        i = max(0, min(len(kids) - 1, i))
        self.set_current(kids[i], notify=False)
        self._selected()
