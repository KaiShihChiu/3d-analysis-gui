"""A window whose panels shift when the data arrives passes every test that reads values, and a
screenshot of one state does not show it. The probe records the place and size of named widgets in
each state (empty, loading, loaded, error, ...) and says which moved, by how many pixels.

    probe = LayoutProbe(root)
    for state in ("empty", "loading", "loaded", "error"):
        drive(tab, state)
        probe.record(state, tab.probe_widgets())        # {"name": widget, ...}
    probe.assert_stable(self, allow=("results.body",))  # every state equals the first
    self.assertEqual(probe.overflow(tab.probe_widgets()), [])

What a record holds per name: the box (x, y, w, h) in the window's own pixels and whether the
widget is mapped; for a table its column widths (by column where the table names them, as the
kit's VirtualTable does); for a chart (anything with `layout()` whose
result has a `plot` rectangle) a second entry "<name>.plot", because a chart can keep its widget
size and still move its plot. A value of the dict that is already a rectangle (x, y, w, h) is
recorded as it is.

A difference is a move, a resize, a widget that appeared or disappeared (the mapped set), or a
column width that changed (a column that came or went with the data is content, not a move). A
table whose widths cannot be read raises `ProbeError`: the probe never passes over a reading.
Names in `allow` (exact, or patterns like "cards.*") are reported but do not fail: they are for
content inside a fixed room that is replaced as a whole.

A table that is squeezed to no rows moves nothing and cuts no text, so the two checks above pass
it. `rows_visible(table)` and `assert_rows_visible(test, table, at_least)` read the rows a table
shows and fail when it holds at least `at_least` rows and shows fewer.

Works on any tkinter widgets; nothing of the kit is imported. Standard library only.
"""
import fnmatch
from collections import OrderedDict

LABEL_CLASSES = ("TLabel", "Label", "TButton", "Button", "TCheckbutton", "Checkbutton",
                 "TRadiobutton", "Radiobutton", "Message")


# ---- reading widgets -------------------------------------------------------------------------------

def _is_rect(value):
    return (isinstance(value, (tuple, list)) and len(value) == 4
            and all(isinstance(v, (int, float)) for v in value))


def _rect_xywh(obj):
    """(x, y, w, h) from a rectangle of a chart's layout: a 4-sequence (x0, y0, x1, y1) or an
    object with x0/y0/x1/y1, left/top/right/bottom or x/y/w/h. None when it is none of them."""
    if obj is None:
        return None
    if _is_rect(obj):
        x0, y0, x1, y1 = obj
        return (int(round(x0)), int(round(y0)), int(round(x1 - x0)), int(round(y1 - y0)))
    for names in (("x0", "y0", "x1", "y1"), ("left", "top", "right", "bottom")):
        if all(hasattr(obj, n) for n in names):
            x0, y0, x1, y1 = (getattr(obj, n) for n in names)
            return (int(round(x0)), int(round(y0)), int(round(x1 - x0)), int(round(y1 - y0)))
    if all(hasattr(obj, n) for n in ("x", "y", "w", "h")):
        return (int(round(obj.x)), int(round(obj.y)), int(round(obj.w)), int(round(obj.h)))
    if all(hasattr(obj, n) for n in ("x", "y", "width", "height")):
        return (int(round(obj.x)), int(round(obj.y)), int(round(obj.width)), int(round(obj.height)))
    return None


def box(widget):
    """(x, y, w, h, mapped) of a widget in its window's own pixels (the window's top left is 0, 0).
    `mapped` is whether it is on the window now (itself and every ancestor mapped)."""
    try:
        top = widget.winfo_toplevel()
        mapped = bool(widget.winfo_viewable())
        return (int(widget.winfo_rootx() - top.winfo_rootx()), int(widget.winfo_rooty() - top.winfo_rooty()),
                int(widget.winfo_width()), int(widget.winfo_height()), mapped)
    except Exception:  # noqa: BLE001 - the widget was destroyed
        return (0, 0, 0, 0, False)


def snapshot(widgets):
    """{name: (x, y, w, h, mapped)} of a dict of named widgets, in the window's own pixels. A chart
    (an object whose `layout()` has a `plot` rectangle) also gives "<name>.plot"; a value that is
    a rectangle (x, y, w, h) is taken as it is, mapped."""
    out = OrderedDict()
    for name, w in widgets.items():
        if _is_rect(w):
            # a rectangle with corners (a chart layout's Rect) or a plain (x, y, w, h)
            r = _rect_xywh(w) if hasattr(w, "x0") else w
            out[name] = (int(r[0]), int(r[1]), int(r[2]), int(r[3]), True)
            continue
        b = box(w)
        out[name] = b
        plot = _plot_rect(w)
        if plot is not None:
            out[name + ".plot"] = (b[0] + plot[0], b[1] + plot[1], plot[2], plot[3], b[4])
    return out


def _plot_rect(widget):
    fn = getattr(widget, "layout", None)
    if not callable(fn):
        return None
    try:
        lay = fn()
    except Exception:  # noqa: BLE001 - a chart not drawn yet
        return None
    return _rect_xywh(getattr(lay, "plot", None))


class ProbeError(RuntimeError):
    """The probe could not read what it was asked to record. A reading that fails is said: a
    probe that passes over what it cannot read reports a layout as stable that nobody measured."""


def _widths(got, table, how):
    """Column widths as they were read: {column: px} in the table's order when the table names
    its columns, else [px, ...]."""
    try:
        if isinstance(got, dict):
            return dict((str(k), int(v)) for k, v in got.items())
        return [int(v) for v in got]
    except (TypeError, ValueError) as e:
        raise ProbeError("the column widths of %r, read from %s, are not pixel numbers: %r (%s: %s)"
                         % (table, how, got, type(e).__name__, e))


def _ask(fn, table, how):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - said, with what was being read, never passed over
        raise ProbeError("could not read the column widths of %r from %s: %s: %s"
                         % (table, how, type(e).__name__, e))


def column_widths(table):
    """The column widths of a table in pixels; None when `table` is not one. Read from
    `column_widths()` ({column key: px} or a sequence), from a ttk.Treeview (display order), from
    `test_state()["column_widths"]`, or from a `columns` list whose items have a `width`. A dict
    stays a dict, so a comparison names the column; anything else is a list. A table whose widths
    cannot be read raises `ProbeError`: nothing is swallowed here."""
    fn = getattr(table, "column_widths", None)
    if callable(fn):
        return _widths(_ask(fn, table, "column_widths()"), table, "column_widths()")
    klass = getattr(table, "winfo_class", None)
    if callable(klass):
        try:
            name = klass()
        except Exception:  # noqa: BLE001 - a destroyed widget: its box says that it is gone
            return None
        if name == "Treeview":
            def read():
                cols = list(table["displaycolumns"])
                if cols == ["#all"] or "#all" in cols:
                    cols = list(table["columns"])
                if "tree" in str(table["show"]):
                    cols = ["#0"] + cols
                return [table.column(c, "width") for c in cols]
            return _widths(_ask(read, table, "the Treeview's columns"), table, "the Treeview's columns")
    state = getattr(table, "test_state", None)
    if callable(state):
        got = _ask(state, table, "test_state()")
        if isinstance(got, dict) and got.get("column_widths") is not None:
            return _widths(got["column_widths"], table, 'test_state()["column_widths"]')
    cols = getattr(table, "columns", None)
    if isinstance(cols, (list, tuple)) and cols:
        if all(hasattr(c, "width") for c in cols):
            return _widths([c.width for c in cols], table, "columns[i].width")
        if all(isinstance(c, dict) and "width" in c for c in cols):
            return _widths([c["width"] for c in cols], table, 'columns[i]["width"]')
    return None


def _columns_delta(a, b):
    """What changed between two readings of one table's widths, in words; "" when nothing did. Two
    dicts are compared column by column over the columns both have: a column that came or went is
    content, as a row is, and a column that stayed must keep its width."""
    if isinstance(a, dict) and isinstance(b, dict):
        parts = ["%s %d -> %d" % (k, a[k], b[k]) for k in a if k in b and a[k] != b[k]]
        return "column widths changed: " + ", ".join(parts) if parts else ""
    a = list(a.values()) if isinstance(a, dict) else list(a)
    b = list(b.values()) if isinstance(b, dict) else list(b)
    return "" if a == b else "column widths changed %s -> %s" % (a, b)


def _font_of(widget):
    font = ""
    try:
        font = str(widget.cget("font"))
    except Exception:  # noqa: BLE001
        font = ""
    if not font:
        try:
            style = str(widget.cget("style")) or widget.winfo_class()
            font = str(widget.tk.call("ttk::style", "lookup", style, "-font"))
        except Exception:  # noqa: BLE001
            font = ""
    return font or "TkDefaultFont"


def _int_option(widget, name):
    try:
        return int(float(str(widget.winfo_fpixels(widget.cget(name)))))
    except Exception:  # noqa: BLE001
        return 0


def text_room(label):
    """(pixels the label's text needs, pixels it has) across, for its widest line. (0, 0) for a
    widget with no text."""
    try:
        text = str(label.cget("text"))
    except Exception:  # noqa: BLE001
        return (0, 0)
    if not text:
        return (0, 0)
    font = _font_of(label)
    need = max(int(label.tk.call("font", "measure", font, "-displayof", label, line))
               for line in text.split("\n"))
    pad = 2 * (_int_option(label, "padx") + _int_option(label, "borderwidth")
               + _int_option(label, "highlightthickness"))
    return (need, int(label.winfo_width()) - pad)


def text_fits(label):
    """Whether a label's (or button's) text is whole on the window: its widest line has the pixels
    it needs, or (with `wraplength`) the wrapped text has its height. A text cut by the window
    reads as a wrong word; a label that follows data gets a fixed room and an ellipsis instead.
    True for a widget that is not on the window or has no text."""
    try:
        if not label.winfo_viewable():
            return True
        need, room = text_room(label)
        if need == 0:
            return True
        if _int_option(label, "wraplength") > 0:
            return label.winfo_reqheight() <= label.winfo_height() + 1
        return need <= room + 1
    except Exception:  # noqa: BLE001
        return True


def _under_canvas(widget, stop):
    """A widget inside a canvas window follows the scroll, not the layout."""
    p = widget.master
    while p is not None and p is not stop:
        try:
            if p.winfo_class() == "Canvas":
                return True
        except Exception:  # noqa: BLE001
            return False
        p = p.master
    return False


def _walk(widget):
    for child in widget.winfo_children():
        yield child
        for deeper in _walk(child):
            yield deeper


def _label_of(widget, names):
    for key, w in names.items():
        if w is widget:
            return key
    try:
        text = str(widget.cget("text"))
    except Exception:  # noqa: BLE001
        text = ""
    path = str(widget)
    return "%s %r" % (path, text[:30]) if text else path


def overflow(widgets):
    """The children that end outside their parent, among the named widgets and everything inside
    them: rows {"name", "box", "parent", "parent_box", "by": (px right, px down), "text"}. A widget
    placed with `place` (an overlay on purpose), one inside a scrolled canvas, one that is not on
    the window and a Toplevel are left out. [] means every child ends inside its parent."""
    rows, seen = [], set()
    named = dict((k, w) for k, w in widgets.items() if not _is_rect(w))
    for cname, container in named.items():
        for w in [container] + list(_walk(container)):
            if id(w) in seen:
                continue
            seen.add(id(w))
            try:
                if w.winfo_class() == "Toplevel" or not w.winfo_viewable():
                    continue
                parent = w.master
                if parent is None or w.winfo_manager() == "place" or w.winfo_manager() == "":
                    continue
                if w is not container and _under_canvas(w, container):
                    continue
                if parent.winfo_class() in ("Canvas", "TNotebook", "TPanedwindow", "Panedwindow"):
                    continue
                b, pb = box(w), box(parent)
                if b[2] <= 1 or b[3] <= 1:
                    continue
                dx = (b[0] + b[2]) - (pb[0] + pb[2])
                dy = (b[1] + b[3]) - (pb[1] + pb[3])
                if dx > 1 or dy > 1:
                    name, pname = _label_of(w, named), _label_of(parent, named)
                    rows.append({"name": name, "box": list(b[:4]), "parent": pname,
                                 "parent_box": list(pb[:4]), "by": (max(0, dx), max(0, dy)),
                                 "text": "%s %s ends outside %s %s by %d px right, %d px down" % (
                                     name, tuple(b[:4]), pname, tuple(pb[:4]), max(0, dx), max(0, dy))})
            except Exception:  # noqa: BLE001 - destroyed while walking
                continue
    return rows


def cut_texts(widgets):
    """The labels and buttons, among the named widgets and everything inside them, whose text is
    not whole (`text_fits` is false): rows {"name", "text", "need", "room"}."""
    rows, seen = [], set()
    named = dict((k, w) for k, w in widgets.items() if not _is_rect(w))
    for container in named.values():
        for w in [container] + list(_walk(container)):
            if id(w) in seen:
                continue
            seen.add(id(w))
            try:
                if w.winfo_class() in LABEL_CLASSES and not text_fits(w):
                    need, room = text_room(w)
                    rows.append({"name": _label_of(w, named), "text": str(w.cget("text"))[:60],
                                 "need": need, "room": room})
            except Exception:  # noqa: BLE001
                continue
    return rows


# ---- comparing states -------------------------------------------------------------------------------

def _allowed(name, allow):
    return any(name == a or fnmatch.fnmatchcase(name, a) for a in allow)


def _signed(n):
    return "%+d" % n


def compare(first, second, allow=(), names=("first", "second"), tolerance=0):
    """The differences between two records ({"boxes": snapshot, "columns": {...}}) or two
    snapshots, as rows: {"name", "kind", "from", "to", "before", "after", "dx", "dy", "dw", "dh",
    "allowed", "text"}. `kind` is "moved", "resized", "moved and resized", "appeared",
    "disappeared", "missing" (not in both records) or "columns" (a row named "<table>.columns":
    a column both records have changed its width; `before` and `after` are the two readings).
    Rows of allowed names are in the list with "allowed": True."""
    def is_record(r):
        return isinstance(r.get("boxes"), dict) and "columns" in r
    a_boxes = first["boxes"] if is_record(first) else first
    b_boxes = second["boxes"] if is_record(second) else second
    rows = []

    def add(name, kind, before, after, deltas, detail):
        rows.append({"name": name, "kind": kind, "from": names[0], "to": names[1],
                     "before": list(before) if before is not None else None,
                     "after": list(after) if after is not None else None,
                     "dx": deltas[0], "dy": deltas[1], "dw": deltas[2], "dh": deltas[3],
                     "allowed": _allowed(name, allow),
                     "text": "%s: %s between %r and %r" % (name, detail, names[0], names[1])})

    keys = list(a_boxes) + [k for k in b_boxes if k not in a_boxes]
    for name in keys:
        a, b = a_boxes.get(name), b_boxes.get(name)
        if a is None or b is None:
            add(name, "missing", a and a[:4], b and b[:4], (0, 0, 0, 0),
                "recorded only in %r" % (names[0] if b is None else names[1]))
            continue
        if bool(a[4]) != bool(b[4]):
            kind = "appeared" if b[4] else "disappeared"
            add(name, kind, a[:4], b[:4], (0, 0, 0, 0), kind)
            continue
        if not a[4]:
            continue                        # on the window in neither state: nothing to compare
        d = (b[0] - a[0], b[1] - a[1], b[2] - a[2], b[3] - a[3])
        moved = abs(d[0]) > tolerance or abs(d[1]) > tolerance
        sized = abs(d[2]) > tolerance or abs(d[3]) > tolerance
        if not (moved or sized):
            continue
        parts = []
        if moved:
            parts.append("moved %s px across, %s px down" % (_signed(d[0]), _signed(d[1])))
        if sized:
            parts.append("resized %s px wide, %s px high" % (_signed(d[2]), _signed(d[3])))
        kind = "moved and resized" if (moved and sized) else ("moved" if moved else "resized")
        add(name, kind, a[:4], b[:4], d,
            "%s (%s -> %s)" % (", ".join(parts), tuple(a[:4]), tuple(b[:4])))
    a_cols = first["columns"] if is_record(first) else {}
    b_cols = second["columns"] if is_record(second) else {}
    for name in a_cols:
        detail = _columns_delta(a_cols[name], b_cols[name]) if name in b_cols else ""
        if detail:
            add(name + ".columns", "columns", None, None, (0, 0, 0, 0), detail)
            rows[-1]["before"], rows[-1]["after"] = (
                v if isinstance(v, dict) else list(v) for v in (a_cols[name], b_cols[name]))
    return rows


class LayoutProbe(object):
    """Records the geometry of named widgets state by state and compares the states.

    `record(state, widgets)` stores a state; `diff(a, b, allow)` and `moves(allow)` give the
    differences; `assert_stable(testcase, allow)` fails the test with each widget's name and the
    pixels it moved; `overflow`, `cut_texts`, `text_fits` and `column_widths` check one state;
    `text()` and `rows()` give the result for a log and for the HTML report."""

    def __init__(self, root=None, tolerance=0):
        self.root = root
        self.tolerance = int(tolerance)
        self.states = OrderedDict()         # state name -> {"boxes": snapshot, "columns": {name: widths}}

    def record(self, state_name, widgets):
        """Store the geometry of `widgets` ({name: widget}) under `state_name` after Tk has laid
        the window out; returns the record {"boxes": snapshot, "columns": {name: widths}}, the
        widths of each table as `column_widths` reads them ({column: px}, or a list). A table
        whose widths cannot be read raises `ProbeError` and the state is not recorded."""
        target = self.root
        if target is None:
            for w in widgets.values():
                if not _is_rect(w):
                    target = w
                    break
        if target is not None:
            try:
                target.update_idletasks()
            except Exception:  # noqa: BLE001
                pass
        columns = OrderedDict()
        for name, w in widgets.items():
            if _is_rect(w):
                continue
            widths = column_widths(w)
            if widths is not None:
                columns[name] = widths
        rec = {"boxes": snapshot(widgets), "columns": columns}
        self.states[str(state_name)] = rec
        return rec

    def _state(self, which):
        if isinstance(which, dict):
            return which, "given"
        return self.states[str(which)], str(which)

    def diff(self, a, b, allow=()):
        """The differences between two states (names, or records) that are not allowed, as rows
        (see `compare`). [] means the two states have the same geometry."""
        ra, na = self._state(a)
        rb, nb = self._state(b)
        return [r for r in compare(ra, rb, allow, (na, nb), self.tolerance) if not r["allowed"]]

    def moves(self, allow=(), include_allowed=False):
        """Every difference between the first recorded state and each later one."""
        names = list(self.states)
        rows = []
        for other in names[1:]:
            got = compare(self.states[names[0]], self.states[other], allow, (names[0], other),
                          self.tolerance)
            rows += [r for r in got if include_allowed or not r["allowed"]]
        return rows

    def assert_stable(self, testcase, allow=()):
        """Fail `testcase` unless every recorded state has the geometry of the first: same place
        and size of every name, same mapped set, same column widths, except names in `allow`. The
        message names each widget, the pixels it moved and the two states."""
        if len(self.states) < 2:
            testcase.fail("the layout probe has %d state(s) recorded: nothing was compared"
                          % len(self.states))
        rows = self.moves(allow)
        if rows:
            testcase.fail("the layout moved (%d difference(s) from state %r):\n  %s" % (
                len(rows), list(self.states)[0], "\n  ".join(r["text"] for r in rows)))

    def overflow(self, widgets):
        """Children that end outside their parent (see `overflow`)."""
        self._settle(widgets)
        return overflow(widgets)

    def cut_texts(self, widgets):
        """Labels and buttons whose text is not whole (see `cut_texts`)."""
        self._settle(widgets)
        return cut_texts(widgets)

    def text_fits(self, label):
        """Whether the label's text is whole on the window (see `text_fits`)."""
        self._settle({"label": label})
        return text_fits(label)

    def column_widths(self, table):
        """The table's column widths in pixels ({column: px} or a list), or None when it is not
        a table."""
        return column_widths(table)

    def _settle(self, widgets):
        for w in widgets.values():
            if not _is_rect(w):
                try:
                    w.update_idletasks()
                except Exception:  # noqa: BLE001
                    pass
                return

    def table(self, state_name, allow=()):
        """One state as rows for a report, a row per name: {"name", "x", "y", "w", "h", "mapped",
        "status", "delta"}. `status` is "first" (the state others are compared with), "same",
        "moved" or "allowed"; `delta` says what changed against the first state."""
        names = list(self.states)
        rec = self.states[str(state_name)]
        first = self.states[names[0]]
        changed = {}
        if str(state_name) != names[0]:
            for r in compare(first, rec, allow, (names[0], str(state_name)), self.tolerance):
                changed[r["name"]] = r
        rows = []
        for name, b in rec["boxes"].items():
            r = changed.pop(name, None)
            status = "first" if str(state_name) == names[0] else "same"
            delta = ""
            if r is not None:
                status = "allowed" if r["allowed"] else "moved"
                delta = r["text"].split(": ", 1)[1].rsplit(" between ", 1)[0]
            rows.append({"name": name, "x": b[0], "y": b[1], "w": b[2], "h": b[3], "mapped": bool(b[4]),
                         "status": status, "delta": delta})
        for name, r in changed.items():      # columns, or a name missing from this state
            rows.append({"name": name, "x": None, "y": None, "w": None, "h": None, "mapped": False,
                         "status": "allowed" if r["allowed"] else "moved",
                         "delta": r["text"].split(": ", 1)[1].rsplit(" between ", 1)[0]})
        return rows

    def rows(self, allow=()):
        """The whole comparison as rows for the HTML report: every difference of every state from
        the first, allowed ones included (marked)."""
        return self.moves(allow, include_allowed=True)

    def text(self, allow=()):
        """The comparison in plain text: one line per difference, then the count."""
        rows = self.moves(allow, include_allowed=True)
        lines = []
        for r in rows:
            lines.append(("  allowed  " if r["allowed"] else "  MOVED    ") + r["text"])
        bad = sum(1 for r in rows if not r["allowed"])
        head = "layout: %d state(s) (%s), %d difference(s), %d allowed" % (
            len(self.states), ", ".join(self.states), bad, len(rows) - bad)
        return "\n".join([head] + lines)


# ---- the rows a table shows --------------------------------------------------------------------------

def rows_visible(table):
    """(shown, total): the rows of `table` that are on screen and how many it holds. `table` is a
    VirtualTable, or anything that has one in `.table` (a BatchTable); it reads `test_state()`,
    after the pending layout is done."""
    inner = getattr(table, "table", None)
    if inner is not None and hasattr(inner, "test_state"):
        table = inner
    table.update_idletasks()
    state = table.test_state()
    return len(state["visible"]), int(state["total"])


def assert_rows_visible(test, table, at_least, what="the table"):
    """Fail `test` when `table` holds `at_least` rows or more and shows fewer than `at_least` of
    them. A table of fewer rows must show them all. Returns the shown count."""
    shown, total = rows_visible(table)
    need = min(int(at_least), total)
    test.assertGreaterEqual(shown, need, "%s shows %d of its %d rows (at least %d must be visible)"
                            % (what, shown, total, need))
    return shown
