"""A list that grows with its items, or whose scrollbar appears when they no longer fit, moves what
stands beside and below it each time the items change. A SearchList has a fixed number of rows, a
fixed width in characters and a scrollbar whose room is there from the start.

    names = SearchList(parent, variant="checkable", height_rows=12, width_chars=28,
                       on_current=self.show_one, on_checked=self.use_these)
    names.grid(row=0, column=0, sticky="ns")
    names.set_items([("k1", "First name"), ("k2", "Second name", "group A")])

A filter field stands over the list; typing filters as you type, debounced 120 ms. One item is
*current* (click, Up/Down). In the "checkable" variant several can be *checked*: click the box or
press Space; Shift+click checks or unchecks a range. Items are `(key, label)` or `(key, label,
extra)`; `extra` is a short second column, shown when `extra_title` names it, and searched too. A
label longer than the column is cut by the list and its whole text is in the tooltip.

The list is a ttk.Treeview: every item is inserted, so it is for hundreds or a few thousand items.
For more, use VirtualTable.

Variants: "plain" (one current item), "checkable" (a box per row, several checked).
"""
import itertools
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.tooltip import Tooltip

BOX_ON = "☑"
BOX_OFF = "☐"
DEBOUNCE_MS = 120
STATE_SHOWN = 100          # test_state() lists at most this many keys of a kind, and counts the rest
TK_TREE_INDENT = 20       # what Tk's Treeview leaves before a row's text unless its style says else


class SearchList(ttk.Frame):
    """A filter field over a list of fixed height and width.

    Guarantee: `winfo_reqwidth()` and `winfo_reqheight()` are the same with no item, ten thousand
    items and labels of any length, and the scrollbar's column is always there: `set_items` and the
    filter never move a neighbour.

    Variants: "plain" (one current item), "checkable" (a box per row, several checked).
    """

    VARIANTS = ("plain", "checkable")

    def __init__(self, parent, variant="plain", height_rows=10, width_chars=28, placeholder="Filter",
                 extra_title="", extra_chars=10, on_current=None, on_checked=None, timers=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("SearchList variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        super(SearchList, self).__init__(parent, **kw)
        # `timers`: a Debouncer to share (a tab's `self.timers`), so that the shell knows a filter
        # is still on its way (`is_idle`, `wait_idle`); without one the list keeps its own timer
        self._timers = timers
        self._timer_name = "list-filter:%d" % id(self)
        self.variant = variant
        self.checkable = variant == "checkable"
        self.on_current = on_current
        self.on_checked = on_checked
        self._items = []           # [(key, label, extra)]
        self._labels = {}          # key -> label
        self._order = {}           # key -> its place among the items
        self._shown_keys = []      # the keys the filter shows, in order (what the tree holds)
        self._checked = set()
        self._current = None
        self._last_toggled = None
        self._after = None
        self._filter = ""
        self._has_extra = bool(extra_title)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._var = tk.StringVar(master=self)
        self.entry = ttk.Entry(self, textvariable=self._var)
        self.entry.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, theme.S("s")))
        # the placeholder lies over the empty field (placed: no geometry), and goes while there is text
        self._hint = tk.Label(self, text=placeholder, font=theme.FONT["body"], bd=0, padx=0, pady=0,
                              foreground=theme.COLOR["faint"], background=theme.COLOR["panel"],
                              cursor="xterm")
        self._hint.bind("<Button-1>", lambda e: self.focus_filter())
        self._place_hint()
        self._var.trace_add("write", lambda *a: self._typed())

        cols = ("extra",) if self._has_extra else ()
        self.tree = ttk.Treeview(self, columns=cols, show="tree headings" if self._has_extra else "tree",
                                 selectmode="browse", height=max(1, int(height_rows)))
        self._label_w = int(round(width_chars * theme.char_w("body")))
        self.tree.column("#0", stretch=True, width=self._label_w, minwidth=theme.P(theme.SIZE["indicator"]))
        if self._has_extra:
            self.tree.column("extra", stretch=False, anchor="w",
                             width=int(round(extra_chars * theme.char_w("body"))))
            self.tree.heading("#0", text="", anchor="w")
            self.tree.heading("extra", text=extra_title, anchor="w")
        self.tree.grid(row=1, column=0, sticky="nsew")
        # the scrollbar is gridded now and stays: its room never appears with the items
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.vsb.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=self.vsb.set)
        indent = ttk.Style(self).lookup("Treeview", "indent")
        try:
            self._indent = int(float(indent))
        except (TypeError, ValueError):
            self._indent = TK_TREE_INDENT
        self._box_zone = self._indent + theme.measure(BOX_ON + " ", "body")
        self.tooltip = Tooltip(self.tree, self._tip_text)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._selected())
        self.tree.bind("<Button-1>", self._click, add="+")
        self.tree.bind("<space>", lambda e: self._toggle(self._current))
        self.entry.bind("<Down>", lambda e: (self.tree.focus_set(), self._move(1)))

    # ------------------------------------------------------------------ the placeholder

    def _place_hint(self):
        if self._var.get():
            self._hint.place_forget()          # an overlay: placing and forgetting it moves nothing
        else:
            self._hint.place(in_=self.entry, x=theme.S("s") + theme.S("xs"), rely=0.5, anchor="w")
            self._hint.lift()

    # ------------------------------------------------------------------ data

    def set_items(self, items, keep_state=True):
        """The list's items: `(key, label)` or `(key, label, extra)`, keys unique. With `keep_state`
        the current item and the checked ones stay when their keys are still there. The list's size
        does not change."""
        norm = []
        for it in items:
            it = tuple(it)
            key = str(it[0])
            norm.append((key, str(it[1]) if len(it) > 1 else key, str(it[2]) if len(it) > 2 else ""))
        self._items = norm
        self._labels = dict((k, lab) for k, lab, _ in norm)
        self._order = dict((k, i) for i, (k, _lab, _extra) in enumerate(norm))
        keys = set(self._labels)
        if keep_state:
            self._checked &= keys
            if self._current not in keys:
                self._current = None
        else:
            self._checked = set()
            self._current = None
        self._rebuild()

    def _row_text(self, key, label):
        if not self.checkable:
            return label
        return "%s  %s" % (BOX_ON if key in self._checked else BOX_OFF, label)

    def _rebuild(self):
        t = self.tree
        t.delete(*t.get_children())
        needle = self._filter.strip().lower()
        shown = []
        for key, label, extra in self._items:
            if needle and needle not in label.lower() and needle not in extra.lower():
                continue
            t.insert("", "end", iid=key, text=self._row_text(key, label),
                     values=(extra,) if self._has_extra else ())
            shown.append(key)
        self._shown_keys = shown
        if self._current is not None and t.exists(self._current):
            t.selection_set(self._current)
            t.see(self._current)

    def visible_keys(self):
        """The keys the filter shows, in order."""
        return list(self.tree.get_children())

    def _tip_text(self, e):
        """The whole label of the row under the pointer, when the list cut it."""
        iid = self.tree.identify_row(e.y)
        label = self._labels.get(iid) if iid else None
        if not label:
            return None
        room = self.tree.column("#0", "width") - self._indent
        return label if theme.measure(self._row_text(iid, label), "body") > room else None

    # ------------------------------------------------------------------ filter

    def _typed(self):
        self._place_hint()
        if self._timers is not None:
            self._timers.call(self._timer_name, DEBOUNCE_MS, self._apply_filter)
            return
        if self._after is not None:
            self.after_cancel(self._after)
        self._after = self.after(DEBOUNCE_MS, self._apply_filter)

    def _cancel_timer(self):
        if self._timers is not None:
            self._timers.cancel(self._timer_name)
        if self._after is not None:
            try:
                self.after_cancel(self._after)
            except (tk.TclError, ValueError):
                pass
            self._after = None

    def _apply_filter(self):
        self._after = None
        text = self._var.get()
        if text != self._filter:
            self._filter = text
            self._rebuild()

    def set_filter(self, text):
        """Filter now (no debounce): keep the items whose label or extra holds `text`."""
        self._var.set(text)
        self._cancel_timer()
        self._apply_filter()

    def focus_filter(self):
        """Put the keyboard in the filter field with its text selected."""
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    # ------------------------------------------------------------------ current and checked

    @property
    def current(self):
        """The key of the current item (None: none)."""
        return self._current

    def set_current(self, key, notify=False):
        """Make `key` the current item (None: none); `on_current` is called only with `notify`."""
        self._current = key
        if key is not None and self.tree.exists(key):
            self.tree.selection_set(key)
            self.tree.see(key)
        elif key is None:
            self.tree.selection_remove(*self.tree.selection())
        if notify and self.on_current is not None:
            self.on_current(key)

    def checked(self):
        """The checked keys, in the items' order."""
        return [k for k, _, _ in self._items if k in self._checked]

    def set_checked(self, keys, notify=False):
        """Check exactly these keys ("checkable"); `on_checked` is called only with `notify`."""
        if not self.checkable:
            return
        self._checked = set(str(k) for k in keys) & set(self._labels)
        for k, label, _ in self._items:
            if self.tree.exists(k):
                self.tree.item(k, text=self._row_text(k, label))
        if notify and self.on_checked is not None:
            self.on_checked(self.checked())

    def _toggle(self, key):
        if key is None or not self.checkable:
            return "break"
        if key in self._checked:
            self._checked.discard(key)
        else:
            self._checked.add(key)
        if self.tree.exists(key):
            self.tree.item(key, text=self._row_text(key, self._labels.get(key, key)))
        if self.on_checked is not None:
            self.on_checked(self.checked())
        return "break"

    def toggle(self, key):
        """What a click on an item's box does: check or uncheck it and call `on_checked`."""
        self._toggle(key)

    def check_visible(self, on=True):
        """Check (or uncheck) every item the filter shows."""
        vis = set(self.visible_keys())
        self.set_checked((self._checked | vis) if on else (self._checked - vis), notify=True)

    def check_range(self, first, last, on=True):
        """Check (or uncheck) every visible item from `first` to `last`, both included."""
        vis = self.visible_keys()
        if first not in vis or last not in vis:
            return
        i, j = sorted((vis.index(first), vis.index(last)))
        part = set(vis[i:j + 1])
        self.set_checked((self._checked | part) if on else (self._checked - part), notify=True)

    def _click(self, e):
        if not self.checkable:
            return None
        iid = self.tree.identify_row(e.y)
        if not iid:
            return None
        bbox = self.tree.bbox(iid, "#0")
        # the box is the first glyph of the row's text, right after the tree's indent
        if bbox and e.x < bbox[0] + self._box_zone:
            last, self._last_toggled = self._last_toggled, iid
            if (e.state & 0x1) and last is not None and last != iid:     # Shift: a range
                self.check_range(last, iid, on=last in self._checked)
                return "break"
            return self._toggle(iid)
        return None

    def _selected(self):
        sel = self.tree.selection()
        key = sel[0] if sel else None
        if key != self._current:
            self._current = key
            if self.on_current is not None:
                self.on_current(key)

    def _move(self, step):
        kids = self.tree.get_children()
        if not kids:
            return
        i = kids.index(self._current) + step if self._current in kids else 0
        i = max(0, min(len(kids) - 1, i))
        self.set_current(kids[i], notify=False)
        self._selected()

    def destroy(self):
        """Cancel the filter's timer, then destroy the widget."""
        try:
            self._cancel_timer()
        except Exception:  # noqa: BLE001 - the shared timers may be gone already
            pass
        try:
            self.tooltip.destroy()
        except Exception:  # noqa: BLE001
            pass
        super(SearchList, self).destroy()

    def test_state(self):
        """{"variant", "total", "visible": [keys], "visible_count", "filter", "current",
        "checked": [keys], "checked_count", "texts": [row texts as drawn, of the keys in "visible"],
        "placeholder": the hint is shown, "vsb_mapped", "req_size": (w, h)}.

        Cheap by contract: its cost and its size do not follow the number of items, so a harness
        may read it after every step. "visible" is the first STATE_SHOWN keys the filter shows and
        "visible_count" how many it shows; "checked" is every checked key in the items' order up
        to STATE_SHOWN, above that STATE_SHOWN of them, and "checked_count" how many are checked.
        A walk over the items is a method of its own: `visible_keys()`, `checked()`."""
        visible = self._shown_keys[:STATE_SHOWN]
        order = self._order
        some = [k for k in itertools.islice(self._checked, STATE_SHOWN) if k in order]
        some.sort(key=order.__getitem__)
        return {"variant": self.variant, "total": len(self._items), "visible": visible,
                "visible_count": len(self._shown_keys),
                "filter": self._filter, "current": self._current, "checked": some,
                "checked_count": len(self._checked),
                "texts": [self.tree.item(k, "text") for k in visible],
                "placeholder": bool(self._hint.winfo_manager()),
                "vsb_mapped": bool(self.vsb.winfo_ismapped()),
                "req_size": (self.winfo_reqwidth(), self.winfo_reqheight())}
