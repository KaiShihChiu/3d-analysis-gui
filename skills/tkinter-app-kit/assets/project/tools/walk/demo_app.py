"""A walk needs an application to walk before the product has one, and the walk's own tests need
one that does not change when a project writes its steps. This is the smallest window that answers
everything the walk asks (select, current_tab, set_context, is_idle, probe_widgets, charts,
test_state, close), in plain tkinter, with a walk of its own at the end of this file:

    python tools/walk/walk.py --steps tools/walk/demo_app.py --out report/demo

`tools/walk/steps.py`, the default of `--steps`, is the product's walk and is written for the
product's window; this file is not part of the product and names nothing of it.

Two tabs stacked in one cell and raised in place. The layout keeps its place in every state: the
count line and the status line have a fixed room, the table's columns are sized once, the chart
draws inside a plot rectangle that `layout()` reports.
"""
import tkinter as tk
from tkinter import ttk

GROUPS = ("north", "south", "east")
ROWS = {"north": (("alpha", 12), ("beta", 30), ("gamma", 21), ("delta", 8)),
        "south": (("alpha", 25), ("beta", 9), ("gamma", 17), ("delta", 33)),
        "east": (("alpha", 5), ("beta", 14), ("gamma", 28), ("delta", 19))}


class _Layout(object):
    """What the bar chart reports of itself: the plot rectangle and its tick labels."""

    def __init__(self, plot, tick_labels, too_small):
        self.plot, self.tick_labels, self.too_small = plot, tick_labels, too_small
        self.legend = self.colorbar = self.title = self.caption = None
        self.left_out = []


class BarChart(tk.Canvas):
    """Bars with their names under them, drawn inside a plot rectangle; nothing lies over it."""

    def __init__(self, parent):
        tk.Canvas.__init__(self, parent, background="white", highlightthickness=0)
        self._rows, self._lay = (), _Layout((0, 0, 0, 0), [], True)
        self.bind("<Configure>", lambda e: self.redraw())

    def set_data(self, rows):
        """Show (name, value) rows; an empty sequence shows the empty message."""
        self._rows = tuple(rows)
        self.redraw()

    def layout(self):
        """The layout of the last draw: `plot` (x0, y0, x1, y1), `tick_labels`, `too_small`."""
        return self._lay

    def redraw(self):
        """Draw again for the current size and rows."""
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        line = int(self.tk.call("font", "metrics", "TkDefaultFont", "-linespace"))
        plot = (line * 2, line, w - line, h - line * 2)
        small = plot[2] - plot[0] < 80 or plot[3] - plot[1] < 40
        ticks = []
        if small:
            self.create_text(w // 2, h // 2, text="Too small")
        elif not self._rows:
            self.create_text(w // 2, h // 2, text="No data yet", fill="#667")
        else:
            self.create_rectangle(*plot, outline="#99a")
            top = float(max(v for _, v in self._rows)) or 1.0
            slot = (plot[2] - plot[0]) / float(len(self._rows))
            for i, (name, value) in enumerate(self._rows):
                x0 = plot[0] + slot * i + slot * 0.2
                x1 = plot[0] + slot * (i + 1) - slot * 0.2
                y = plot[3] - (plot[3] - plot[1] - 4) * value / top
                self.create_rectangle(x0, y, x1, plot[3], fill="#3b6fb6", outline="")
                item = self.create_text((x0 + x1) / 2, plot[3] + 4, text=name, anchor="n")
                ticks.append((name, self.bbox(item)))
        self._lay = _Layout(plot, ticks, small)


class DemoApp(object):
    """The window: a bar of tab buttons and a group field, the tab stack, a status line."""

    def __init__(self, root):
        self.root = root
        self._tab, self._group, self._pending, self._loaded = "Table", GROUPS[0], None, False
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        pad = int(self.root.tk.call("font", "metrics", "TkDefaultFont", "-linespace")) // 2
        self.bar = ttk.Frame(root)
        self.bar.grid(row=0, column=0, sticky="ew", padx=pad, pady=pad)
        self.buttons = {}
        for i, name in enumerate(("Table", "Chart")):
            b = ttk.Button(self.bar, text=name, width=10, command=lambda n=name: self.select(n))
            b.grid(row=0, column=i, padx=(0, pad))
            self.buttons[name] = b
        ttk.Label(self.bar, text="Group").grid(row=0, column=2, padx=(pad * 2, pad))
        self.group_box = ttk.Combobox(self.bar, values=GROUPS, width=12, state="readonly")
        self.group_box.set(self._group)
        self.group_box.grid(row=0, column=3)
        self.stack = ttk.Frame(root)
        self.stack.grid(row=1, column=0, sticky="nsew", padx=pad)
        self.stack.columnconfigure(0, weight=1)
        self.stack.rowconfigure(0, weight=1)
        # the Table tab: a count line of fixed room over a table whose columns are sized once
        self.table_tab = ttk.Frame(self.stack)
        self.table_tab.grid(row=0, column=0, sticky="nsew")
        self.table_tab.columnconfigure(0, weight=1)
        self.table_tab.rowconfigure(1, weight=1)
        self.count = ttk.Label(self.table_tab, text="No rows", width=40, anchor="w")
        self.count.grid(row=0, column=0, sticky="w", pady=(0, pad))
        self.table = ttk.Treeview(self.table_tab, columns=("name", "value"), show="headings")
        for col, width in (("name", 16), ("value", 10)):
            self.table.heading(col, text=col.title())
            self.table.column(col, width=pad * width, stretch=False)
        self.table.grid(row=1, column=0, sticky="nsew")
        # the Chart tab
        self.chart_tab = ttk.Frame(self.stack)
        self.chart_tab.grid(row=0, column=0, sticky="nsew")
        self.chart_tab.columnconfigure(0, weight=1)
        self.chart_tab.rowconfigure(0, weight=1)
        self.chart = BarChart(self.chart_tab)
        self.chart.grid(row=0, column=0, sticky="nsew")
        self.status = ttk.Label(root, text="Ready", width=60, anchor="w")
        self.status.grid(row=2, column=0, sticky="w", padx=pad, pady=pad)
        self.select("Table")

    # -- what the walk asks
    def select(self, name):
        """Raise a tab in place."""
        {"Table": self.table_tab, "Chart": self.chart_tab}[name].tkraise()
        self._tab = name

    def current_tab(self):
        """The name of the tab on top."""
        return self._tab

    def set_context(self, key, value):
        """Set a context value: only "group" exists here."""
        if key != "group" or value not in GROUPS:
            raise KeyError("%s = %r" % (key, value))
        self._group = value
        self.group_box.set(value)
        if self._loaded:
            self.load()

    def is_idle(self):
        """True when no load is under way."""
        return self._pending is None

    def probe_widgets(self):
        """The containers whose place and size must not change, for the tab on top."""
        common = {"bar": self.bar, "stack": self.stack, "status": self.status}
        if self._tab == "Table":
            common.update({"table.count": self.count, "table": self.table})
        else:
            common.update({"chart": self.chart})
        return common

    def charts(self):
        """The charts of the tab on top."""
        return {"bars": self.chart} if self._tab == "Chart" else {}

    def test_state(self):
        """What the window shows, as plain values: a step's "expect" is compared with these before
        its capture is taken."""
        return {"tab": self._tab, "group": self._group, "loaded": self._loaded,
                "table": {"rows": len(self.table.get_children())},
                "count": str(self.count.cget("text")), "status": str(self.status.cget("text"))}

    def close(self):
        """Cancel what is scheduled."""
        if self._pending is not None:
            self.root.after_cancel(self._pending)
            self._pending = None

    # -- actions
    def load(self):
        """Load the group's rows a moment later, as a job would deliver them."""
        self.status.configure(text="Loading %s..." % self._group)
        if self._pending is not None:
            self.root.after_cancel(self._pending)
        self._pending = self.root.after(40, self._loaded_rows)

    def _loaded_rows(self):
        self._pending, self._loaded = None, True
        rows = ROWS[self._group]
        self.table.delete(*self.table.get_children())
        for name, value in rows:
            self.table.insert("", "end", values=(name, value))
        self.count.configure(text="%d rows of %s" % (len(rows), self._group))
        self.chart.set_data(rows)
        self.status.configure(text="Loaded %s" % self._group)

    def clear(self):
        """Back to the empty state."""
        self._loaded = False
        self.table.delete(*self.table.get_children())
        self.count.configure(text="No rows")
        self.chart.set_data(())
        self.status.configure(text="Ready")


# ---- the demo's own walk: this file is a steps file --------------------------------------------------

TITLE = "Walk of the demo window"


def make_app(root):
    """The window the steps below drive, on the root the walk made."""
    return DemoApp(root)


# Every step states the values that make its state what its name says (see walk.py, "expect").
STEPS = [
    {"tab": "Table", "state": "empty",
     "expect": {"tab": "Table", "loaded": False, "table.rows": 0, "count": "No rows"}},
    {"call": "load", "state": "loaded",
     "expect": {"loaded": True, "table.rows": 4, "status": "Loaded north"}},
    {"set": {"group": "south"}, "state": "another group",
     "expect": {"group": "south", "count": "4 rows of south"}},
    {"tab": "Chart", "state": "loaded", "expect": {"tab": "Chart", "loaded": True, "group": "south"}},
    {"set": {"group": "east"}, "state": "another group",
     "expect": {"group": "east", "status": "Loaded east"}},
    {"call": "clear", "state": "empty", "expect": {"loaded": False, "status": "Ready"}},
]
