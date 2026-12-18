"""A widget that is only ever seen inside an application is checked with that application's data:
the label that cannot hold a long name, the table that moves when it fills and the notice that
pushes a card down are found by a user. The gallery shows every module of `tkkit.widgets` and
`tkkit.blocks` in every variant on one window, with one control that takes all of them through
empty -> busy -> loaded -> error with hostile data. Nothing may move between the states.

    python -m tkkit.gallery                       # the window; "Simulate data" goes to the next state
    python -m tkkit.gallery --state loaded --page tables      # pages: text, cards, controls, tables,
                                                              # frames, bars, filter, chart, form,
                                                              # steps, stepped, image, batch, batchrun, batchrundetail,
                                                              # dialogs, runtime
    python -m tkkit.gallery --background          # a window nobody sees (as TKKIT_BACKGROUND=1)
    python -m tkkit.gallery --stall-report        # the Tk thread's stalls, printed at close

    gallery = build(root)                         # in a test: the root is a background window
    gallery.set_state("loaded")
    boxes = snapshot(gallery.probe_widgets("tables"))

It is built on the kit itself, the way an application is: an `AppShell` whose tabs are the pages;
the state is a field of the shell's context (`set_context(state=...)`); a page hears it in
`on_context`, asks for a draw and applies it in `redraw()`, so a page that is hidden applies the
state when it is next shown and costs nothing until then. The page of the chart panels is a parked
tab (`park_when_hidden`), the others are stacked.

"loaded" is hostile on purpose: texts far longer than their room, 120,000 rows in every table,
1,000 items in every list, more lines than a fixed list has. "error" uses long error texts. Texts
are cut with an ellipsis and whole in their tooltips; the rest waits behind "+N more".

The page "Runtime" runs real jobs when its buttons are pressed (a thread job with progress and
Cancel, a process job, a debounced field, a throttled slider, an error raised in a callback); the
state cycle itself starts no job. The charts of `tkkit.plot` have a gallery of their own
(`python -m tkkit.plot.gallery`); here one line chart stands in a ChartPanel, and a plain canvas
takes its place when `tkkit.plot` cannot be imported.

The functions of the two sample jobs are top-level functions of this module and the module ends in
a main guard: the process pool starts its workers by importing the main module again, and without
the guard every worker would open a gallery of its own.
"""
import math
import sys
import time

from tkkit import theme
from tkkit.blocks.tab import TabBase

STATES = ("empty", "busy", "loaded", "error")
BIG_ROWS = 120000             # the rows of every table in the state "loaded"
MANY_ITEMS = 1000             # the items of every list in the state "loaded"
WINDOW = (1280, 800)          # px: the window `main` opens
HOLDER = (200, 110)           # px at 96 dpi: the area an EmptyState demo lies over
COLUMN_H = 120                # px at 96 dpi: the view of a ScrollFrame demo
CHART_ASK = (300, 140)        # px at 96 dpi: what a chart area asks for itself
DIALOG_SIZE = (420, 220)      # px at 96 dpi: the gallery's own dialog
LONG = ("A text far longer than any room it is given, so that the label, the slot or the cell that "
        "holds it must cut it and keep the whole of it in its tooltip. ") * 3
LONG_ERROR = ("Could not read the source: the reader stopped at line 48,213 of 120,000 because the "
              "value in column 7 is not a number, and the message goes on well past its line. ") * 2
LONG_NAME = "a-name-without-any-space-that-is-much-longer-than-the-room-of-its-label-" * 3

__all__ = ["STATES", "Gallery", "build", "main", "count_slowly", "sum_of_squares", "sample_rows",
           "sample_items"]


# ------------------------------------------------------------------------------ the sample jobs

def count_slowly(ctx, steps=50, pause_s=0.02):
    """The sample thread job: `steps` short steps, each reported as progress, each a point where
    a cancel takes effect. Returns the number of steps. It runs in a worker thread only."""
    for i in range(int(steps)):
        ctx.check()
        ctx.progress((i + 1) / float(steps), "Step %d of %d" % (i + 1, steps))
        time.sleep(pause_s)      # tkkit: allow sleep - the sample work of a job, in a worker thread
    return int(steps)


def sum_of_squares(n):
    """The sample process job: 0*0 + 1*1 + ... below `n`, computed in a pool process. A top-level
    function of an importable module, as every process job's function must be."""
    return sum(i * i for i in range(int(n)))


# ------------------------------------------------------------------------------ the sample data

class _Texts(object):
    """`n` texts made when they are read (`pattern % index`): a column of any length costs nothing
    to make and nothing to keep."""

    def __init__(self, n, pattern):
        self._n = int(n)
        self._pattern = pattern

    def __len__(self):
        return self._n

    def __getitem__(self, i):
        if isinstance(i, slice):
            return [self._pattern % k for k in range(*i.indices(self._n))]
        if i < 0:
            i += self._n
        if not 0 <= i < self._n:
            raise IndexError(i)
        return self._pattern % i


def sample_rows(n=BIG_ROWS):
    """`n` rows of (id, name, value) as a ColumnSource whose columns are made on demand: handing
    120,000 rows to a table takes no time on the Tk thread."""
    from tkkit.widgets.virtualtable import ColumnSource
    return ColumnSource([range(n), _Texts(n, "Record %06d with a name longer than its column"),
                         range(n * 3, 0, -3)])


def sample_items(n=MANY_ITEMS):
    """`n` list items (key, label, extra) with labels longer than a list is wide."""
    return [("k%d" % i, "Item %04d %s" % (i, LONG_NAME[:60]), "%d kB" % (i * 37 % 900)) for i in range(n)]


def _wave(n, turns, lift=0.0):
    return [math.sin(i * turns * 6.283 / n) + lift for i in range(n)]


class _SampleJob(object):
    """What a JobIndicator and a JobPopover read of a job, for the pages that show them without
    running anything."""

    def __init__(self, number, name, state="running", fraction=None, message="", error=None):
        self.id = number
        self.name = name
        self.key = None
        self.kind = "thread"
        self.state = state
        self.fraction = fraction
        self.message = message
        self.error = error

    @property
    def active(self):
        return self.state in ("queued", "running")

    def cancel(self):
        self.state = "cancelled"


class _SampleJobs(object):
    """The part of a JobManager the job widgets use: `jobs()`, `active_jobs()`, `subscribe()`."""

    def __init__(self):
        self._jobs = []
        self._listeners = []

    def put(self, jobs):
        self._jobs = list(jobs)
        for fn in list(self._listeners):
            fn(None)

    def jobs(self):
        return list(self._jobs)

    def active_jobs(self):
        return [j for j in self._jobs if j.active]

    def subscribe(self, fn):
        self._listeners.append(fn)

        def unsubscribe():
            if fn in self._listeners:
                self._listeners.remove(fn)
        return unsubscribe


def _running(n, fraction=None, name="Read part %d of the source with a long name"):
    return [_SampleJob(i + 1, name % (i + 1), "running", fraction, "Step 4 of 10: " + LONG)
            for i in range(n)]


# ------------------------------------------------------------------------------------ the pages

class _Page(TabBase):
    """One page of the gallery: `make()` builds the demos once and registers each with `demo()`;
    `apply(state)` shows one state in all of them.

    Guarantee: `apply` changes the box of no widget of `probe_widgets()`; it runs only while the
    page is shown (through `redraw`), once for the newest state."""

    SHOWS = ()                   # (module, class, variant) of every demo the page makes

    def __init__(self, shell, gallery):
        super(_Page, self).__init__(shell)
        self.gallery = gallery
        self.probes = {}
        self.made = []
        self.applied = None
        self.closers = []

    # -- the tab

    def build(self):
        self.frame.configure(padding=theme.S("s"))
        self.make()
        self.mark_stale()        # the state is applied when the page is first shown

    def redraw(self):
        state = self.shell.context.get("state") or STATES[0]
        self.apply(state)
        self.applied = state

    def probe_widgets(self):
        return dict(self.probes, frame=self.frame)

    def destroy(self):
        for close in self.closers:
            try:
                close()
            except Exception:  # noqa: BLE001 - the window is going
                pass
        self.closers = []
        super(_Page, self).destroy()

    # -- for the pages

    def make(self):
        """Build the demos into `self.frame`."""

    def apply(self, state):
        """Show `state` in every demo of the page."""

    def demo(self, widget, variant, name, probe=None, also=()):
        """Register a demo: the class of `widget` in `variant`, and its probe under `name`."""
        cls = widget if isinstance(widget, type) else type(widget)
        self.made.append((cls.__module__.rsplit(".", 1)[-1], cls.__name__, variant))
        box = probe if probe is not None else (None if isinstance(widget, type) else widget)
        if box is not None and hasattr(box, "winfo_width"):
            self.probes[name] = box
        for extra_name, extra in also:
            self.probes["%s.%s" % (name, extra_name)] = extra
        return widget

    def columns(self, n, stretch_row=None):
        for c in range(n):
            self.frame.columnconfigure(c, weight=1, uniform="cards")
        if stretch_row is not None:
            self.frame.rowconfigure(stretch_row, weight=1)

    def card(self, title, row, column, span=1, variant="plain", **kw):
        """A card of the page's grid; its body has one stretching column."""
        from tkkit.widgets.card import Card, card_gap
        card = Card(self.frame, title, variant=variant, **kw)
        half = card_gap() // 2
        card.grid(row=row, column=column, columnspan=span, sticky="nsew", padx=half, pady=half)
        card.body.columnconfigure(0, weight=1)
        return card

    @staticmethod
    def put(body, widget, sticky="ew", **kw):
        """Grid `widget` on the next free row of `body`."""
        kw.setdefault("pady", (0, theme.S("s")))
        widget.grid(row=body.grid_size()[1], column=0, sticky=sticky, **kw)
        return widget

    def caption(self, body, text):
        """A fixed line of muted words over a demo (its text never follows data)."""
        from tkinter import ttk
        return self.put(body, ttk.Label(body, text=text, style=theme.label_style("muted", "panel")),
                        sticky="w", pady=(0, theme.S("xs")))

    def panel_probes(self, name, panel):
        for key, widget in panel.probe_widgets().items():
            if widget is not None:
                self.probes["%s.%s" % (name, key)] = widget


class _TextPage(_Page):
    name, title = "text", "Text"
    SHOWS = (("slot", "Slot", "text"), ("slot", "Slot", "lines"), ("slot", "Slot", "child"),
             ("fixedlabel", "FixedLabel", "end"), ("fixedlabel", "FixedLabel", "middle"),
             ("fixedlabel", "FixedLabel", "words"),
             ("tooltip", "Tooltip", "text"), ("tooltip", "Tooltip", "function"))

    def make(self):
        from tkinter import ttk
        from tkkit.widgets.fixedlabel import FixedLabel
        from tkkit.widgets.slot import Slot
        from tkkit.widgets.tooltip import Tooltip
        self.columns(3)
        chars = 34
        body = self.card("Slot: a place of fixed size", 0, 0).body
        self.caption(body, "One line of text")
        self.slot_text = self.demo(self.put(body, Slot(body, lines=1, width_chars=chars)), "text", "slot_text")
        self.caption(body, "Two lines of text")
        self.slot_lines = self.demo(self.put(body, Slot(body, lines=2, width_chars=chars)), "lines", "slot_lines")
        self.caption(body, "A control that comes and goes")
        self.slot_child = self.demo(self.put(body, Slot(body, lines=1, width_chars=chars,
                                                         height_px=theme.control_h())), "child", "slot_child")
        self.child = ttk.Button(self.slot_child, text="Open the result", takefocus=0,
                                command=lambda: self.status("The button of the slot was pressed"))

        body = self.card("FixedLabel: a text that follows data", 0, 1).body
        self.labels = []
        for where, lines, says in (("end", 1, "Cut at the end"), ("middle", 1, "Cut in the middle (names, paths)"),
                                   ("words", 2, "Cut at a word, two lines")):
            self.caption(body, says)
            label = self.put(body, FixedLabel(body, chars, lines=lines, where=where))
            self.labels.append(self.demo(label, where, "label_" + where))

        body = self.card("Tooltip and words", 0, 2).body
        self.caption(body, "Rest the pointer on a line")
        fixed = self.put(body, ttk.Label(body, text="A fixed tip", style=theme.label_style("info", "panel")),
                         sticky="w")
        self.tip_text = Tooltip(fixed, "")
        self.demo(self.tip_text, "text", "tip_text", probe=fixed)
        moving = self.put(body, ttk.Label(body, text="A tip that follows the pointer",
                                          style=theme.label_style("info", "panel")), sticky="w")
        self.tip_function = Tooltip(moving, lambda event=None: "The pointer is at x = %d"
                                    % (getattr(event, "x", 0) or 0))
        self.demo(self.tip_function, "function", "tip_function", probe=moving)
        self.caption(body, "Counts, labelled values, joined lists")
        self.words = [self.put(body, FixedLabel(body, chars)) for _ in range(3)]
        for i, label in enumerate(self.words):
            self.probes["words_%d" % i] = label

    def apply(self, state):
        from tkkit.widgets.words import count, join_more, labelled
        text, kind = {"empty": ("", "info"), "busy": ("Loading...", "busy"), "loaded": (LONG, "info"),
                      "error": (LONG_ERROR, "error")}[state]
        for slot in (self.slot_text, self.slot_lines):
            if text:
                slot.show(text, kind)
            else:
                slot.clear()
        if state == "loaded":
            self.slot_child.show(self.child)
        elif text:
            self.slot_child.show(text, kind)
        else:
            self.slot_child.clear()
        label_kind = "muted" if state == "busy" else kind
        self.labels[0].set(text, label_kind)
        self.labels[1].set(LONG_NAME if state == "loaded" else text, label_kind)
        self.labels[2].set(text, label_kind)
        self.tip_text.set(text or "Nothing to say yet")
        n = {"empty": 0, "busy": 1, "loaded": BIG_ROWS, "error": 0}[state]
        names = ["part %d" % i for i in range(min(n, 40))]
        self.words[0].set(count(n, "row") + ", " + count(min(n, 1), "entry", "entries"))
        self.words[1].set(labelled("Group", LONG_NAME if state == "loaded" else None))
        self.words[2].set(join_more(names, 3) or "(none)")


class _CardPage(_Page):
    name, title = "cards", "Cards"
    SHOWS = (("card", "Card", "plain"), ("card", "Card", "busy"), ("card", "Card", "notice"),
             ("card", "Card", "collapsible"), ("emptystate", "EmptyState", "plain"),
             ("emptystate", "EmptyState", "action"), ("emptystate", "EmptyState", "error"))
    TITLES = {"plain": "Plain card", "busy": "Card with a progress line", "notice": "Card with a notice slot",
              "collapsible": "Card that folds"}

    def make(self):
        from tkinter import ttk
        from tkkit.widgets.emptystate import EmptyState
        self.columns(12, stretch_row=1)
        self.cards = {}
        for i, variant in enumerate(("plain", "busy", "notice", "collapsible")):
            actions = [("Action", lambda: self.status("The action of the card was pressed"))] if i == 0 else ()
            card = self.card(self.TITLES[variant], 0, i * 3, span=3, variant=variant, actions=actions,
                             title_chars=18)
            card.grid_configure(sticky="new")
            self.put(card.body, ttk.Label(card.body, text="The body of the card.\nIt keeps its place.",
                                          style=theme.label_style("muted", "panel"), justify="left"), sticky="w")
            self.cards[variant] = self.demo(card, variant, "card_" + variant,
                                            also=(("body", card.body),) if variant != "collapsible" else ())
        self.empties = {}
        for i, variant in enumerate(("plain", "action", "error")):
            card = self.card("EmptyState: %s" % variant, 1, i * 4, span=4)
            card.body.rowconfigure(0, weight=1)
            holder = ttk.Frame(card.body, style="CardBody.TFrame", width=theme.P(HOLDER[0]),
                               height=theme.P(HOLDER[1]))
            holder.grid(row=0, column=0, sticky="nsew")
            ttk.Label(holder, text="The data lies here", style=theme.label_style("muted", "panel")).place(
                relx=0.5, rely=0.5, anchor="center")
            empty = EmptyState(holder, "No data yet", "Load a file to begin", variant=variant,
                               action_text="Simulate data", action=self.gallery.next_state)
            self.empties[variant] = self.demo(empty, variant, "empty_" + variant, probe=holder,
                                              also=(("card", card),))

    def apply(self, state):
        for variant, card in self.cards.items():
            card.set_title(self.TITLES[variant] + (": " + LONG if state == "loaded" else ""))
            if state == "busy":
                card.busy("Loading " + LONG, fraction=0.4 if variant == "busy" else None)
            else:
                card.idle()
            if state == "error":
                card.notice(LONG_ERROR, "error", actions=[("Retry", self.gallery.next_state)])
            elif state == "loaded" and variant == "notice":
                card.notice("3 rows could not be read: " + LONG, "warn")
            else:
                card.clear_notice()
        for empty in self.empties.values():
            if state == "empty":
                empty.show("No data yet", "Load a file to begin", kind="muted")
            elif state == "busy":
                empty.show("Loading...", "", kind="muted")
            elif state == "error":
                empty.show(LONG_ERROR, LONG, kind="error")
            else:
                empty.hide()


class _ControlPage(_Page):
    name, title = "controls", "Inputs"
    SHOWS = (("segmented", "Segmented", "row"), ("segmented", "Segmented", "wrap"),
             ("formrow", "FormRow", "entry"), ("formrow", "FormRow", "combo"), ("formrow", "FormRow", "check"),
             ("formrow", "FormRow", "custom"), ("progressslot", "ProgressSlot", "bar"),
             ("progressslot", "ProgressSlot", "text"), ("progressslot", "ProgressSlot", "bar+text"))
    PERIODS = ("Day", "Week", "Month", "A period with a very long name that is cut when the row is narrow")
    PARTS = tuple("Part %d of the result" % i for i in range(1, 10))

    def make(self):
        from tkinter import ttk
        from tkkit.widgets.formrow import FormRow
        from tkkit.widgets.progressslot import ProgressSlot
        from tkkit.widgets.segmented import Segmented
        self.columns(2, stretch_row=1)
        body = self.card("Segmented: one of several", 0, 0).body
        self.caption(body, "One row: labels are cut when the row is narrow")
        self.seg_row = self.demo(self.put(body, Segmented(body, self.PERIODS, variant="row")), "row", "seg_row")
        self.caption(body, "Wrapped: two rows reserved")
        self.seg_wrap = self.demo(self.put(body, Segmented(body, self.PARTS, variant="wrap", rows=2)),
                                  "wrap", "seg_wrap")

        body = self.card("ProgressSlot: room for progress from the start", 1, 0).body
        self.progress = {}
        for variant, says in (("bar", "A bar"), ("text", "Words"), ("bar+text", "A bar and words")):
            self.caption(body, says)
            slot = self.put(body, ProgressSlot(body, variant=variant), sticky="w")
            self.progress[variant] = self.demo(slot, variant, "progress_" + variant)

        card = self.card("FormRow: label, control, message", 0, 1)
        card.grid_configure(rowspan=2)
        body = card.body
        self.rows = {}
        for key, label, kind, options in (
                ("entry", "Name", "entry", {}),
                ("combo", "Method", "combo", {"values": ("Fast", "Exact", "A method with a long name")}),
                ("check", "Write a log", "check", {}),
                ("custom", "Level", "custom", {"control": lambda parent: ttk.Spinbox(parent, from_=0, to=10, width=8)}),
                ("below", "Output name", "entry", {"message": "below"})):
            row = self.put(body, FormRow(body, label, kind=kind, message_chars=20, **options))
            self.rows[key] = row
            if key == "below":
                self.probes["row_below"] = row
                self.probes["row_below.message"] = row.message_slot
            else:
                self.demo(row, kind, "row_" + key, also=(("control", row.control), ("message", row.message_slot)))

    def apply(self, state):
        chosen = {"empty": 0, "busy": 1, "loaded": 3, "error": 2}[state]
        self.seg_row.set(self.PERIODS[chosen])
        self.seg_wrap.set(self.PARTS[chosen * 2])
        for seg, values in ((self.seg_row, self.PERIODS), (self.seg_wrap, self.PARTS)):
            for value in values:
                seg.set_enabled(value, state != "busy")
        values = {"empty": ("", "", False, 0), "busy": ("run 12", "Fast", True, 3),
                  "loaded": (LONG_NAME, "A method with a long name", True, 7),
                  "error": ("run 12 ?", "Exact", False, 10)}[state]
        for key, value in zip(("entry", "combo", "check", "custom"), values):
            self.rows[key].set(value)
        self.rows["below"].set(values[0])
        message, kind = {"empty": ("", "info"), "busy": ("Checking...", "muted"),
                         "loaded": ("Looks right: " + LONG, "ok"), "error": (LONG_ERROR, "error")}[state]
        for row in self.rows.values():
            row.set_enabled(state != "busy")
            row.set_message(message, kind)
        for variant, slot in self.progress.items():
            if state == "busy":
                if variant == "bar":
                    slot.start()
                else:
                    slot.set(0.4, "Step 4 of 10: " + LONG)
            else:
                slot.stop({"empty": "", "loaded": "Done: " + LONG, "error": LONG_ERROR}[state])


class _TablePage(_Page):
    name, title = "tables", "Tables"
    SHOWS = (("virtualtable", "VirtualTable", "plain"), ("virtualtable", "VirtualTable", "sortable"),
             ("virtualtable", "VirtualTable", "selectable"),
             ("searchlist", "SearchList", "plain"), ("searchlist", "SearchList", "checkable"))

    def make(self):
        from tkkit.widgets.searchlist import SearchList
        from tkkit.widgets.virtualtable import Column, VirtualTable
        self.columns(6, stretch_row=1)
        self.tables = {}
        for i, variant in enumerate(("plain", "sortable", "selectable")):
            card = self.card("VirtualTable: %s" % variant, 0, i * 2, span=2)
            card.body.rowconfigure(0, weight=1)
            columns = [Column("id", "Id", 7, anchor="e"), Column("name", "Name", 18, cut="middle"),
                       Column("value", "Value", 8, anchor="e")]
            table = VirtualTable(card.body, columns, variant=variant, jobs=self.shell.jobs, height_rows=5,
                                 job_name="Table (%s)" % variant)
            table.grid(row=0, column=0, sticky="nsew")
            self.tables[variant] = self.demo(table, variant, "table_" + variant, also=(
                ("header", table.header), ("body", table.body), ("vsb", table.vsb), ("hsb", table.hsb)))
        self.lists = {}
        for i, variant in enumerate(("plain", "checkable")):
            card = self.card("SearchList: %s" % variant, 1, i * 3, span=3)
            card.body.rowconfigure(0, weight=1)
            found = SearchList(card.body, variant=variant, height_rows=4, width_chars=30,
                               extra_title="Size" if variant == "checkable" else "")
            found.grid(row=0, column=0, sticky="nsew")
            self.lists[variant] = self.demo(found, variant, "list_" + variant)

    def apply(self, state):
        for table in self.tables.values():
            table.set_busy("Loading..." if state == "busy" else "")
            if state == "loaded":
                table.set_rows(sample_rows())
            elif state in ("empty", "error"):
                table.set_empty_text(LONG_ERROR if state == "error" else "No rows")
                table.set_rows([])
        for found in self.lists.values():
            if state == "loaded":
                found.set_items(sample_items())
            elif state in ("empty", "error"):
                found.set_items([])


class _FramePage(_Page):
    name, title = "frames", "Frames"
    SHOWS = (("scrollframe", "ScrollFrame", "fits"), ("scrollframe", "ScrollFrame", "scrolls"),
             ("splitter", "Splitter", "horizontal"), ("splitter", "Splitter", "vertical"))
    LINES = {"fits": 3, "scrolls": 30}

    def make(self):
        from tkinter import ttk
        from tkkit.widgets.card import Card
        from tkkit.widgets.fixedlabel import FixedLabel
        from tkkit.widgets.scrollframe import ScrollFrame
        from tkkit.widgets.splitter import Splitter
        self.columns(2, stretch_row=1)
        self.column_lines = {}
        for i, variant in enumerate(("fits", "scrolls")):
            card = self.card("ScrollFrame: the content %s" % variant, 0, i)
            card.body.rowconfigure(0, weight=1)
            column = ScrollFrame(card.body, height=COLUMN_H, on="panel")
            column.grid(row=0, column=0, sticky="nsew")
            if variant == "scrolls":
                fold = Card(column.inner, "A part that folds inside the column", variant="collapsible")
                fold.pack(fill="x")
                ttk.Label(fold.body, text="Fold it: the scroll region follows.",
                          style=theme.label_style("muted", "panel")).pack(anchor="w")
                column.watch(fold)
            lines = []
            for _ in range(self.LINES[variant]):
                line = FixedLabel(column.inner, 20, on="panel")
                line.pack(fill="x")
                column.bind_wheel(line)
                lines.append(line)
            self.column_lines[variant] = lines
            self.demo(column, variant, "column_" + variant, also=(("canvas", column.canvas), ("bar", column.vsb)))
        self.panes = []
        for i, orient in enumerate(("horizontal", "vertical")):
            card = self.card("Splitter: %s" % orient, 1, i)
            card.body.rowconfigure(0, weight=1)
            splitter = Splitter(card.body, orient=orient, default=(0.35,))
            splitter.grid(row=0, column=0, sticky="nsew")
            for _ in range(2):
                pane = ttk.Frame(splitter, style="CardBody.TFrame", padding=theme.S("s"))
                pane.columnconfigure(0, weight=1)
                label = FixedLabel(pane, 8, lines=2, where="words", on="panel")
                label.grid(row=0, column=0, sticky="ew")
                splitter.add(pane, weight=1)
                self.panes.append(label)
            self.demo(splitter, orient, "splitter_" + orient)

    def apply(self, state):
        text, kind = {"empty": ("", "info"), "busy": ("Loading...", "muted"), "loaded": (LONG, "info"),
                      "error": (LONG_ERROR, "error")}[state]
        for lines in self.column_lines.values():
            for i, line in enumerate(lines):
                line.set(("%d. %s" % (i + 1, text)) if text else "", kind)
        for label in self.panes:
            label.set(text or "An empty pane", kind if text else "muted")


class _BarPage(_Page):
    name, title = "bars", "Bars"
    SHOWS = (("contextbar", "ContextBar", "choices"), ("contextbar", "ContextBar", "choices and fields"),
             ("contextbar", "ContextBar", "with hint"),
             ("statusbar", "StatusBar", "plain"), ("statusbar", "StatusBar", "with jobs"),
             ("toast", "Toast", "note"), ("toast", "Toast", "note with action"),
             ("jobindicator", "JobIndicator", "idle"), ("jobindicator", "JobIndicator", "determinate"),
             ("jobindicator", "JobIndicator", "indeterminate"), ("jobindicator", "JobPopover", "list"))

    def make(self):
        from tkkit.widgets.contextbar import ContextBar, Field
        from tkkit.widgets.statusbar import StatusBar
        self.frame.columnconfigure(0, weight=1)
        self._make_jobs()
        body = self.card("ContextBar: the choices every view obeys", 0, 0).body
        choices = [Field("source", "Source", width_chars=16), Field("mode", "Mode", width_chars=8)]
        self.bars = [
            self.demo(self.put(body, ContextBar(body, choices)), "choices", "bar_choices"),
            self.demo(self.put(body, ContextBar(body, choices + [Field("find", "Find", kind="text",
                                                                        width_chars=16)])),
                      "choices and fields", "bar_fields"),
            self.demo(self.put(body, ContextBar(body, choices, hint="Pick a source to begin")),
                      "with hint", "bar_hint")]

        body = self.card("StatusBar and Toast: message, note, jobs", 1, 0).body
        self.bar_jobs = _SampleJobs()
        self.status_plain = self.put(body, StatusBar(body, note_chars=22))
        self.demo(self.status_plain, "plain", "status_plain", also=(
            ("message", self.status_plain.message_slot), ("note", self.status_plain.note_slot),
            ("indicator", self.status_plain.indicator)))
        self.status_jobs = self.put(body, StatusBar(body, jobs=self.bar_jobs, note_chars=22))
        self.demo(self.status_jobs, "with jobs", "status_jobs", also=(
            ("message", self.status_jobs.message_slot), ("note", self.status_jobs.note_slot),
            ("indicator", self.status_jobs.indicator)))
        self.demo(self.status_plain.toast, "note", "toast_note", probe=self.status_plain.note_slot)
        self.demo(self.status_jobs.toast, "note with action", "toast_action", probe=self.status_jobs.note_slot)

    def apply(self, state):
        options = [("s%d" % i, "Source %03d %s" % (i, LONG_NAME[:40])) for i in range(200)]
        for bar in self.bars:
            keys = bar.item_keys()
            bar.set_options("source", options if state == "loaded" else [])
            bar.set_options("mode", ["Fast", "Exact"] if state in ("loaded", "busy") else [])
            bar.set("source", "s7" if state == "loaded" else None)
            bar.set("mode", "Exact" if state in ("loaded", "busy") else None)
            if "find" in keys:
                bar.set("find", LONG_NAME if state == "loaded" else "")
            for key in keys:
                bar.set_enabled(key, state != "busy")
        self.bars[2].set_hint(*{"empty": ("Pick a source to begin", "muted"), "busy": ("Reading the sources...", "muted"),
                                "loaded": ("200 sources: " + LONG, "muted"), "error": (LONG_ERROR, "error")}[state])
        text, kind = {"empty": ("", "info"), "busy": ("Loading " + LONG, "info"),
                      "loaded": ("Loaded 120,000 rows. " + LONG, "ok"), "error": (LONG_ERROR, "error")}[state]
        details = [LONG_ERROR] * 30 if state == "error" else None
        for bar in (self.status_plain, self.status_jobs):
            bar.set_message(text, kind, details=details, title="What went wrong")
        if state == "empty":
            self.status_plain.clear_note()
            self.status_jobs.clear_note()
        else:
            self.status_plain.note(text, kind)
            self.status_jobs.note(text, kind, "Details", lambda: self.status("The note's action was pressed"))
        self.bar_jobs.put(_running(3, 0.4) if state == "busy" else [])
        self.status_jobs.indicator.refresh()
        self._apply_jobs(state)

    def _make_jobs(self):
        """The right column: the job indicator in its three variants and the job list."""
        from tkinter import ttk
        from tkkit.widgets.jobindicator import JobIndicator, JobPopover
        body = self.card("JobIndicator: one width for any number of jobs", 0, 1).body
        self.indicators = {}
        for variant in ("idle", "determinate", "indeterminate"):
            self.caption(body, variant.capitalize())
            jobs = _SampleJobs()
            holder = self.put(body, ttk.Frame(body, style="Bar.TFrame", padding=theme.S("s")), sticky="w")
            indicator = JobIndicator(holder, jobs)
            indicator.grid(row=0, column=0)
            self.indicators[variant] = (jobs, self.demo(indicator, variant, "indicator_" + variant))

        body = self.card("JobPopover: the list over the window", 1, 1).body
        self.pop_jobs = _SampleJobs()
        holder = ttk.Frame(body, style="CardBody.TFrame")
        self.popover = JobPopover(holder, self.pop_jobs, rows=3)
        holder.configure(width=self.popover.frame.winfo_reqwidth() + 2 * theme.S("m"),
                         height=self.popover.frame.winfo_reqheight() + 2 * theme.S("m"))
        holder.grid(row=0, column=0, sticky="nw")
        self.popover.show()
        self.closers.append(self.popover.destroy)
        self.demo(self.popover, "list", "popover", probe=self.popover.frame, also=(("holder", holder),))

    def _apply_jobs(self, state):
        busy = state == "busy"
        self.indicators["determinate"][0].put(_running(120 if busy else 1, 0.4 if busy else 0.75))
        self.indicators["indeterminate"][0].put(_running(120 if busy else 1))
        for _jobs, indicator in self.indicators.values():
            indicator.refresh()
        self.pop_jobs.put({
            "empty": [],
            "busy": _running(2, 0.4) + _running(1),
            "loaded": [_SampleJob(i, "Read part %d %s" % (i, LONG_NAME[:30]), "done", 1.0, "120,000 rows")
                       for i in range(1, 101)],
            "error": [_SampleJob(i, "Read part %d" % i, "error", 0.3, LONG_ERROR, error=LONG_ERROR)
                      for i in range(1, 4)]}[state])
        self.popover.refresh()


class _PanelTablePage(_Page):
    name, title = "filter", "Filter"
    SHOWS = (("panels", "FilterTablePanel", "selectable"), ("panels", "FilterTablePanel", "sortable"),
             ("panels", "FilterTablePanel", "plain"))

    def make(self):
        from tkkit.blocks.panels import FilterTablePanel
        from tkkit.widgets.virtualtable import Column
        self.columns(3, stretch_row=0)
        self.panels = {}
        for i, variant in enumerate(("selectable", "sortable", "plain")):
            columns = [Column("id", "Id", 7, anchor="e"), Column("name", "Name", 16, cut="middle"),
                       Column("value", "Value", 8, anchor="e")]
            panel = FilterTablePanel(self.frame, columns, title="Records (%s)" % variant, jobs=self.shell.jobs,
                                     height_rows=9, variant=variant, timers=self.timers, filter_chars=16,
                                     count_chars=18)
            panel.grid(row=0, column=i, sticky="nsew", padx=theme.S("s"), pady=theme.S("s"))
            self.panels[variant] = self.demo(panel, variant, "panel_" + variant)
            self.panel_probes("panel_" + variant, panel)

    def apply(self, state):
        for variant, panel in self.panels.items():
            panel.clear_notice()
            if state == "loaded":
                panel.set_rows(sample_rows())
                if variant == "selectable":
                    panel.notice("3 rows could not be read: " + LONG, "warn")
            elif state == "empty":
                panel.set_rows([])
            elif state == "busy":
                panel.set_state("busy", "Reading " + LONG)
            else:
                panel.set_state("error", LONG_ERROR)


class _PanelChartPage(_Page):
    name, title = "chart", "Chart, list"
    park_when_hidden = True          # canvas-heavy: unmapped while hidden (the variant "parked")
    SHOWS = (("panels", "ChartPanel", "canvas"), ("panels", "ChartPanel", "factory"),
             ("panels", "MasterDetailPanel", "plain"), ("panels", "MasterDetailPanel", "checkable"))
    MODES = ("Lines", "Lines and points", "A mode with a long name")

    def make(self):
        from tkkit.blocks.panels import ChartPanel, MasterDetailPanel
        self.columns(2, stretch_row=0)
        self.lists = {}
        for i, (variant, orient) in enumerate((("plain", "horizontal"), ("checkable", "vertical"))):
            panel = MasterDetailPanel(
                self.frame, title="Items (%s)" % variant, detail_title="Details", detail_lines=3,
                list_variant=variant, height_rows=4, orient=orient, list_chars=20, label_chars=9,
                value_chars=16, on_select=lambda key, v=variant: self._selected(v, key))
            panel.grid(row=1, column=i, sticky="nsew", padx=theme.S("s"), pady=theme.S("s"))
            self.lists[variant] = self.demo(panel, variant, "list_" + variant)
            self.panel_probes("list_" + variant, panel)
        self.plain = ChartPanel(self.frame, title="Your own drawing on a canvas", caption_lines=2,
                                chart_size=CHART_ASK)
        self.plain.grid(row=0, column=0, sticky="nsew", padx=theme.S("s"), pady=theme.S("s"))
        self.plain.chart.bind("<Configure>", self._draw_plain, add="+")
        self.demo(self.plain, "canvas", "chart_canvas")
        self.panel_probes("chart_canvas", self.plain)
        self.made_chart = ChartPanel(self.frame, title="A chart made by a factory", chart=self._chart,
                                     options=self.MODES, caption_lines=2, chart_size=CHART_ASK)
        self.made_chart.grid(row=0, column=1, sticky="nsew", padx=theme.S("s"), pady=theme.S("s"))
        self.demo(self.made_chart, "factory", "chart_factory")
        self.panel_probes("chart_factory", self.made_chart)
        self.has_plot = hasattr(self.made_chart.chart, "set_data")
        self._drawn = False
        self._series = None

    def _chart(self, parent):
        """A line chart of tkkit.plot, or a plain canvas when the charts cannot be imported."""
        try:
            from tkkit.plot import LineChart
            return LineChart(parent)
        except Exception:  # noqa: BLE001 - the gallery of the widgets builds without the charts
            import tkinter as tk
            return tk.Canvas(parent, background=theme.COLOR["panel"], highlightthickness=0, borderwidth=0)

    def _draw_plain(self, event=None):
        canvas = self.plain.chart
        canvas.delete("demo")
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if not self._drawn or w < 8 or h < 8:
            return
        pad = theme.S("l")
        ys = _wave(120, 3)
        points = []
        for i, y in enumerate(ys):
            points += [pad + (w - 2 * pad) * i / float(len(ys) - 1), h / 2.0 - y * (h / 2.0 - pad)]
        canvas.create_line(*points, fill=theme.COLOR["accent"], width=theme.P(theme.SIZE["border"]) * 2,
                           tags="demo")

    def _selected(self, variant, key):
        if key is not None:
            self.lists[variant].set_detail([("Key", key), ("Name", LONG_NAME), ("Size", "37 kB")]
                                           + [("Field %d" % i, LONG) for i in range(1, 9)])

    def apply(self, state):
        if state == "loaded":
            self._drawn = True
            if self.has_plot:
                if self._series is None:
                    self._series = {"First series with a long name": _wave(5000, 9),
                                    "Second": _wave(5000, 4, 0.5)}
                chart = self.made_chart.chart
                chart.set_titles(title="Two long series", x="Position", y="Value")
                chart.set_data(self._series)
        elif state in ("empty", "error"):
            self._drawn = False
        self._draw_plain()
        text = {"empty": None, "busy": "Drawing " + LONG, "loaded": None, "error": LONG_ERROR}[state]
        for panel in (self.plain, self.made_chart):
            panel.set_state(state, text)
            panel.set_caption({"empty": "", "busy": "", "loaded": "5,000 points a line. " + LONG,
                               "error": ""}[state])
        for panel in self.lists.values():
            if state == "loaded":
                panel.set_items(sample_items())
                panel.select("k3")
            elif state == "empty":
                panel.set_items([])
            elif state == "busy":
                panel.set_state("busy", "Reading " + LONG)
            else:
                panel.set_state("error", LONG_ERROR)


class _PanelFormPage(_Page):
    name, title = "form", "Form"
    SHOWS = (("panels", "FormRunPanel", "entry"), ("panels", "FormRunPanel", "combo"),
             ("panels", "FormRunPanel", "check"), ("panels", "FormRunPanel", "custom"),
             ("panels", "ResultPages", "wrap"))
    PAGES = (("summary", "Summary"), ("rows", "Rows"), ("notes", "Notes"), ("checks", "Checks"),
             ("log", "A log with a long name"), ("files", "Files"), ("more", "More"))

    def make(self):
        from tkinter import ttk
        from tkkit.blocks.panels import FormRunPanel, ResultPages
        from tkkit.widgets.fixedlabel import FixedLabel
        self.columns(2, stretch_row=0)
        self.job = None
        fields = [("name", "Name", "entry"), ("method", "Method", "combo", ("Fast", "Exact")),
                  ("log", "Write a log", "check"),
                  {"key": "level", "label": "Level", "kind": "custom",
                   "control": lambda parent: ttk.Spinbox(parent, from_=1, to=9, width=6)}]
        self.form = FormRunPanel(self.frame, title="Run something", fields=fields, readiness_lines=3,
                                 on_run=self._run, on_cancel=self._cancel, message_chars=18)
        self.form.grid(row=0, column=0, sticky="nsew", padx=theme.S("s"), pady=theme.S("s"))
        for kind in ("entry", "combo", "check", "custom"):
            self.demo(self.form, kind, "form")
        self.panel_probes("form", self.form)
        self.results = ResultPages(self.frame, self.PAGES, summary_lines=2, rows=2)
        self.results.grid(row=0, column=1, sticky="nsew", padx=theme.S("s"), pady=theme.S("s"))
        self.page_labels = []
        for key, name in self.PAGES:
            page = self.results.page(key)
            page.columnconfigure(0, weight=1)
            label = FixedLabel(page, 20, lines=3, where="words")
            label.grid(row=0, column=0, sticky="ew", padx=theme.S("m"), pady=theme.S("m"))
            self.page_labels.append((name, label))
        self.demo(self.results, "wrap", "results")
        self.panel_probes("results", self.results)

    def _run(self, values):
        """Run pressed: a real thread job, as an application would start one."""
        self.job = self.submit(count_slowly, 40, 0.02, view="run", name="Sample run",
                               on_progress=self.form.set_progress,
                               on_done=lambda steps: self.form.set_state("loaded", "Done: %d steps" % steps),
                               on_cancel=lambda: self.form.set_state("empty", "Cancelled"),
                               on_error=lambda exc, text: self.form.set_state("error", str(exc)))

    def _cancel(self):
        if self.job is not None:
            self.job.cancel()

    def apply(self, state):
        form, results = self.form, self.results
        if self.job is not None and self.job.active:
            self.job.cancel()                 # the state cycle takes the panel over
        form.set_values({"name": {"empty": "", "busy": "run 12", "loaded": LONG_NAME, "error": "run 12 ?"}[state],
                         "method": "Exact" if state == "loaded" else "Fast", "log": state == "loaded",
                         "level": {"empty": 1, "busy": 3, "loaded": 9, "error": 5}[state]})
        form.set_field_message("name", LONG_ERROR if state == "error" else "", "error")
        form.set_readiness({
            "empty": [("error", "Give the run a name")],
            "busy": [("ok", "The name is free"), ("ok", "The source is open")],
            "loaded": [("ok", "The name is free: " + LONG), ("warn", "12 rows hold a blank value")],
            "error": [("error", "Reason %d: %s" % (i, LONG_ERROR)) for i in range(1, 11)]}[state])
        form.set_state(state, {"empty": None, "busy": "Running " + LONG, "loaded": "Done: " + LONG,
                               "error": LONG_ERROR}[state])
        if state == "busy":
            form.set_progress(0.4, "Step 4 of 10: " + LONG)
        for name, label in self.page_labels:
            label.set(("%s: %s" % (name, LONG)) if state == "loaded" else "")
        results.set_summary({"empty": [], "busy": [], "error": [],
                             "loaded": ["Line %d of the summary: %s" % (i, LONG) for i in range(1, 6)]}[state])
        results.set_state(state, {"empty": None, "busy": "Updating " + LONG, "loaded": None,
                                  "error": LONG_ERROR}[state])


class _DialogPage(_Page):
    name, title = "dialogs", "Dialogs"
    SHOWS = (("dialogs", "Dialogs", "native"), ("dialogs", "Dialogs", "test"),
             ("dialogs", "Dialog", "modal"), ("dialogs", "Dialog", "modeless"))
    ASKS = (("ask_directory", "Choose a folder"), ("ask_open_file", "Open a file"),
            ("ask_open_files", "Open files"), ("ask_save_file", "Save as"), ("confirm", "Confirm"),
            ("info", "Tell"), ("ask_string", "Ask for a text"))
    SCRIPTED = {"ask_directory": "reports/2024", "ask_open_file": "reports/2024/summary.txt",
                "ask_open_files": ["a.txt", "b.txt", "c.txt"], "ask_save_file": "reports/copy of summary.txt",
                "confirm": True, "info": None, "ask_string": "a scripted answer"}

    def make(self):
        from tkinter import ttk
        from tkkit.blocks.dialogs import Dialog, Dialogs
        from tkkit.widgets.segmented import Segmented
        from tkkit.widgets.slot import Slot
        self.columns(2)
        # the window's own service: native on a real window, test mode under a background window
        self.services = {"native": Dialogs(self.shell.root), "test": Dialogs(self.shell.root, test_mode=True)}
        self.demo(self.services["native"], "native", "service_native")
        self.demo(self.services["test"], "test", "service_test")
        self.last_dialog = None
        body = self.card("Dialogs: the system's dialogs through one service", 0, 0).body
        self.caption(body, "Answers come from")
        self.mode = self.put(body, Segmented(body, (("native", "The system's dialog"),
                                                    ("test", "A scripted answer (test mode)"))))
        self.probes["mode"] = self.mode
        row = self.put(body, ttk.Frame(body, style="CardBody.TFrame"))
        for i, (kind, text) in enumerate(self.ASKS):
            ttk.Button(row, text=text, takefocus=0, command=lambda k=kind: self.act_ask(k)).grid(
                row=i // 4, column=i % 4, sticky="ew", padx=(0, theme.S("s")), pady=(0, theme.S("s")))
        self.probes["ask_buttons"] = row
        self.caption(body, "The answer")
        self.answer = self.put(body, Slot(body, lines=2, width_chars=34))
        self.probes["answer"] = self.answer

        body = self.card("Dialog: sized and placed before it is seen", 0, 1).body
        row = self.put(body, ttk.Frame(body, style="CardBody.TFrame"))
        ttk.Button(row, text="Open a modal dialog", takefocus=0,
                   command=lambda: self.act_open(True)).grid(row=0, column=0, padx=(0, theme.S("s")))
        ttk.Button(row, text="Open a modeless dialog", takefocus=0,
                   command=lambda: self.act_open(False)).grid(row=0, column=1)
        self.demo(Dialog, "modal", "dialog_modal")
        self.demo(Dialog, "modeless", "dialog_modeless")
        self.probes["open_buttons"] = row
        self.caption(body, "How it closed")
        self.closed_with = self.put(body, Slot(body, lines=2, width_chars=34))
        self.probes["closed_with"] = self.closed_with
        self.closers.append(self._close_dialogs)

    def _close_dialogs(self):
        for service in self.services.values():
            service.close_all()

    def act_ask(self, kind):
        """What a button of the first card does; returns the answer."""
        service = self.services[self.mode.value or "native"]
        title = dict(self.ASKS)[kind]
        fn = getattr(service, kind)
        scripted = self.SCRIPTED[kind]
        if kind == "confirm":
            answer = fn(title, "Replace the 3 files that are there?", answer=scripted)
        elif kind == "info":
            answer = fn(title, "The 3 files were written.")
        elif kind == "ask_string":
            answer = fn(title, "The name of the copy", initial="copy", answer=scripted)
        else:
            answer = fn(title, answer=scripted)
        self.answer.show("%s: %r%s" % (title, answer, " (scripted)" if service.test_mode else ""), "info")
        return answer

    def _fill_dialog(self, dialog):
        from tkinter import ttk
        dialog.body.columnconfigure(0, weight=1)
        ttk.Label(dialog.body, justify="left", wraplength=dialog.size[0] - 2 * theme.S("xl"),
                  text="This window had its size and its place before it was shown: centred on the "
                       "gallery, inside the screen. Escape closes it without a result.").grid(
            row=0, column=0, sticky="w")
        dialog.add_buttons([("Apply", "apply"), ("Close", None)], default="apply")

    def act_open(self, modal=True):
        """What a button of the second card does; returns the Dialog (it is not waited for)."""
        kind = "modal" if modal else "modeless"
        service = self.services["native"]
        self.last_dialog = service.open(
            "A %s dialog" % kind, build=self._fill_dialog, size=DIALOG_SIZE, modal=modal,
            on_close=lambda result: self.closed_with.show("The %s dialog closed with %r" % (kind, result)))
        self.closed_with.show("The %s dialog is open" % kind, "muted")
        return self.last_dialog

    def apply(self, state):
        text, kind = {"empty": ("", "info"), "busy": ("Waiting for an answer...", "busy"),
                      "loaded": ("reports/" + LONG_NAME, "info"), "error": (LONG_ERROR, "error")}[state]
        for slot in (self.answer, self.closed_with):
            if text:
                slot.show(text, kind)
            else:
                slot.clear()


class _RuntimePage(_Page):
    name, title = "runtime", "Runtime"
    SHOWS = ()

    def make(self):
        import tkinter as tk
        from tkinter import ttk
        from tkkit.runtime.debounce import Throttle
        from tkkit.widgets.progressslot import ProgressSlot
        from tkkit.widgets.slot import Slot
        self.columns(2)
        self.jobs_started = {}
        body = self.card("Jobs: the Tk thread never waits", 0, 0).body
        row = self.put(body, ttk.Frame(body, style="CardBody.TFrame"))
        for i, (text, command) in enumerate((("Start a thread job", self.act_thread),
                                             ("Start a process job", self.act_process),
                                             ("Cancel", self.act_cancel))):
            ttk.Button(row, text=text, takefocus=0, command=command).grid(row=0, column=i, padx=(0, theme.S("s")))
        self.probes["job_buttons"] = row
        self.progress = self.put(body, ProgressSlot(body, variant="bar+text", text_chars=24), sticky="w")
        self.probes["job_progress"] = self.progress
        self.job_result = self.put(body, Slot(body, lines=2, width_chars=36))
        self.probes["job_result"] = self.job_result

        body = self.card("Debouncer and Throttle: work that follows a gesture", 0, 1).body
        self.caption(body, "Type: the work runs once, 300 ms after the last key")
        self.typed = tk.StringVar(master=self.frame)
        self.typed_runs = 0
        self.put(body, ttk.Entry(body, textvariable=self.typed, width=30), sticky="w")
        self._trace = self.typed.trace_add("write", lambda *_a: self.debounce("typed", 300, self._typed))
        self.typed_result = self.put(body, Slot(body, lines=1, width_chars=36))
        self.probes["typed_result"] = self.typed_result
        self.caption(body, "Drag: the work runs at most every 100 ms, and once at the end")
        self.throttle = Throttle(self.frame, 100, self._moved)
        self.put(body, ttk.Scale(body, from_=0, to=100, command=self.throttle.call), sticky="ew")
        self.closers.append(self.throttle.cancel)
        self.moved_result = self.put(body, Slot(body, lines=1, width_chars=36))
        self.probes["moved_result"] = self.moved_result

        body = self.card("Errors and notes", 1, 0, span=2).body
        row = self.put(body, ttk.Frame(body, style="CardBody.TFrame"))
        self.raise_button = ttk.Button(row, text="Raise in a callback", takefocus=0, command=self.act_raise)
        self.raise_button.grid(row=0, column=0, padx=(0, theme.S("s")))
        ttk.Button(row, text="Say a note once", takefocus=0, command=self.act_note_once).grid(row=0, column=1)
        self.probes["error_buttons"] = row
        self.caption(body, "An exception in a Tk callback is recorded, shown in the status bar and kept "
                           "for the test; a note about a whole set is said once, with its lines behind a click.")

    # -- what the buttons do (also `test_action`)

    def act_thread(self, steps=50, pause_s=0.02):
        """Start the sample thread job; returns its Job."""
        self.progress.start("Starting...")
        job = self.jobs_started["thread"] = self.submit(
            count_slowly, steps, pause_s, view="thread", name="Sample thread job",
            on_progress=self.progress.set,
            on_done=lambda n: self._ended("The thread job ended after %d steps" % n, "ok"),
            on_cancel=lambda: self._ended("The thread job was cancelled", "warn"),
            on_error=lambda exc, text: self._ended("The thread job failed: %s" % exc, "error"))
        return job

    def act_process(self, n=200000):
        """Start the sample process job (the pool starts with the first one); returns its Job."""
        self.job_result.show("The process job runs in a pool process...", "muted")
        job = self.jobs_started["process"] = self.submit(
            sum_of_squares, n, kind="process", view="process", name="Sample process job",
            on_done=lambda total: self.job_result.show("The process job answered: {:,}".format(total), "ok"),
            on_cancel=lambda: self.job_result.show("The process job was cancelled", "warn"),
            on_error=lambda exc, text: self.job_result.show("The process job failed: %s" % exc, "error"))
        return job

    def act_cancel(self):
        """Cancel the sample jobs that still run; returns how many were asked."""
        asked = 0
        for job in self.jobs_started.values():
            if job.active:
                job.cancel()
                asked += 1
        return asked

    def _ended(self, text, kind):
        self.progress.stop("")
        self.job_result.show(text, kind)

    def _typed(self):
        self.typed_runs += 1
        self.typed_result.show("Ran %d time(s); the text is %r" % (self.typed_runs, self.typed.get()))

    def _moved(self, value=0):
        self.moved_result.show("Ran %d time(s); the value is %.0f" % (self.throttle.runs, float(value)))

    def act_type(self, text="abc"):
        """Type `text` key by key into the debounced field."""
        for i in range(1, len(text) + 1):
            self.typed.set(text[:i])

    def act_raise(self):
        """Raise in a Tk callback, on purpose: the shell records it and says so."""
        raise RuntimeError("raised on purpose by the gallery's error demo")

    def act_note_once(self):
        """Say a note about a whole set: shown the first time only. Returns whether it was shown."""
        return self.shell.note_once("gallery", "12 of 120,000 rows hold a blank value",
                                    details=["Row %d: the value is blank" % (i * 9973) for i in range(1, 13)])

    def destroy(self):
        try:
            self.typed.trace_remove("write", self._trace)
        except Exception:  # noqa: BLE001 - the interpreter is going
            pass
        super(_RuntimePage, self).destroy()

    def apply(self, state):
        running = any(job.active for job in self.jobs_started.values())
        text, kind = {"empty": ("", "info"), "busy": ("", "info"), "loaded": ("The last run: " + LONG, "ok"),
                      "error": (LONG_ERROR, "error")}[state]
        if not running:
            if state == "busy":
                self.progress.set(0.4, "Step 4 of 10: " + LONG)
            else:
                self.progress.stop("")
            if text:
                self.job_result.show(text, kind)
            else:
                self.job_result.clear()


IMAGE_SIDE = 2000             # px: the sample image is IMAGE_SIDE x IMAGE_SIDE with numpy
IMAGE_SIDE_PURE = 160         # px: ... and this many without it (lists of lists)
IMAGE_POINTS = 5000           # points laid over the sample image
BATCH_ITEMS = 5000            # the items of a batch in the state "loaded"
_SAMPLE = {}


def sample_image():
    """The sample image, made once: a 2-D float array (numpy) or a list of rows (without numpy):
    soft blobs and a ramp, so that the profiles have peaks."""
    if "image" not in _SAMPLE:
        try:
            import numpy as np
        except ImportError:
            n = IMAGE_SIDE_PURE
            _SAMPLE["image"] = [[((x * 3 + y) % 255) + 60 * math.sin(x / 9.0) for x in range(n)] for y in range(n)]
        else:
            n = IMAGE_SIDE
            ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
            blobs = np.exp(-((ramp[None, :] - 0.3) ** 2 + (ramp[:, None] - 0.6) ** 2) * 60.0)
            blobs += np.exp(-((ramp[None, :] - 0.7) ** 2 + (ramp[:, None] - 0.3) ** 2) * 90.0)
            _SAMPLE["image"] = (ramp[None, :] * 0.4 + blobs).astype(np.float32)
    return _SAMPLE["image"]


def sample_prepared():
    """The sample image made ready once (`imageview.prepare`), shared by every view of the gallery."""
    if "prepared" not in _SAMPLE:
        from tkkit.widgets.imageview import prepare
        _SAMPLE["prepared"] = prepare(sample_image())
    return _SAMPLE["prepared"]


def sample_points(n=IMAGE_POINTS):
    """`n` points (x, y, state) over the sample image, in the three states, in a fixed scatter."""
    size = sample_prepared()
    states = ("found", "not found", "chosen")
    return [((i * 7919) % 10007 / 10007.0 * size.width, (i * 104729) % 10009 / 10009.0 * size.height,
             states[i % 3]) for i in range(int(n))]


def sample_batch(n=BATCH_ITEMS):
    """A `BatchResult` of `n` items with long names: done, refused, already holds, some with skipped
    sub-items, and the last few cancelled."""
    from tkkit.core import batch
    result = batch.BatchResult()
    for i in range(int(n)):
        name = "wafer-%05d-%s" % (i, LONG_NAME[:50])
        if i >= n - 3:
            result.add(name, batch.CANCELLED, "cancelled before it was started")
        elif i % 7 == 3:
            result.add(name, batch.REFUSED, "the file has no header row; add one and run it again. " + LONG[:60])
        elif i % 7 == 5:
            result.add(name, batch.HELD, "the output of this run is already in the workspace")
        else:
            skipped = [("point %d" % k, "outside the image: " + LONG[:50]) for k in range(1, 4)] if i % 3 == 0 else []
            result.add(name, batch.DONE, "", {"points": 100 + i % 40, "area": 12.5 + i % 9}, skipped)
    return result


class _StepPage(_Page):
    name, title = "steps", "Steps"
    SHOWS = (("stepbar", "StepBar", "labelled"), ("stepbar", "StepBar", "compact"),
             ("stepbar", "StepPane", "stack"))
    STEPS = (("load", "Load"), ("find", "Find"), ("check", "Check"), ("write", "Write the result with a long name"))

    def make(self):
        from tkinter import ttk
        from tkkit.widgets.stepbar import StepBar, StepPane
        self.columns(1)
        self.pressed = []
        self.bars = {}
        body = self.card("StepBar: where the work stands", 0, 0).body
        for variant in ("labelled", "compact"):
            self.caption(body, variant.capitalize())
            bar = StepBar(body, self.STEPS, variant=variant, on_step=self.pressed.append, label_chars=9)
            self.bars[variant] = self.demo(self.put(body, bar, sticky="w"), variant, "bar_" + variant)
        body = self.card("StepPane: one step's controls at a time", 1, 0).body
        self.pane = StepPane(body, self.STEPS, room=(260, 70), on_back=self.pressed.append)
        self.pane.grid(row=0, column=0, sticky="nw")
        for key, label in self.STEPS:
            ttk.Label(self.pane.page(key), text="The controls of %s." % label.lower()[:30],
                      style=theme.label_style("muted", "panel")).grid(row=0, column=0, sticky="w")
        self.demo(self.pane, "stack", "pane", also=(("heading", self.pane.heading), ("stack", self.pane.stack)))

    def apply(self, state):
        done = state == "loaded"
        for variant, bar in self.bars.items():
            bar.set_steps(self.STEPS, current="check" if done else "load")
            if state == "empty":
                bar.set_step_state("write", "disabled", "Check the points first")
            elif done:
                bar.set_step_state("load", "done")
                bar.set_step_state("find", "done")
            elif state == "error":
                bar.set_step_state("check", "disabled", LONG_ERROR)
        for key, _label in self.STEPS:
            self.pane.set_summary(key, LONG if done and key in ("load", "find") else "", "ok")
        self.pane.show("check" if done else "load")


class _SteppedPage(_Page):
    name, title = "stepped", "Stepped work"
    SHOWS = (("stepped", "SteppedPanel", "side"), ("stepped", "SteppedPanel", "below"))
    STEPS = _StepPage.STEPS

    def make(self):
        from tkkit.blocks.stepped import SteppedPanel
        from tkkit.widgets.imageview import ImageView
        self.columns(2, stretch_row=0)
        self.panels = {}
        for i, variant in enumerate(("side", "below")):
            main = (lambda area: ImageView(area, size=(150, 110))) if variant == "side" else None
            panel = SteppedPanel(self.frame, self.STEPS, variant=variant, main=main, room=(160, 60),
                                 main_size=(200, 150), note_chars=26, bar_variant="compact",
                                 empty_text="Nothing to show yet")
            panel.grid(row=0, column=i, sticky="nsew", padx=theme.S("s"), pady=theme.S("s"))
            self.panels[variant] = self.demo(panel, variant, "panel_" + variant)
            self.panel_probes("panel_" + variant, panel)

    def apply(self, state):
        for variant, panel in self.panels.items():
            if state == "empty":
                for key, _label in self.STEPS:
                    panel.reopen(key)
                panel.set_step_state("write", "disabled", "Check the points first")
                panel.show("load")
            elif state == "loaded":
                panel.finish("load", LONG)
                panel.finish("find", LONG)
                panel.show("check")
                if panel.main is not None:
                    panel.main.set_image(sample_prepared())
            panel.set_state(state, {"empty": None, "busy": "Finding " + LONG, "loaded": None,
                                    "error": LONG_ERROR}[state])
            panel.say(LONG if state in ("loaded", "error") else "")


class _ImagePage(_Page):
    name, title = "image", "Image"
    park_when_hidden = True          # canvas-heavy
    SHOWS = (("imageview", "ImageView", "plain"), ("imageview", "ImageView", "profiles"))

    def make(self):
        from tkkit.widgets.imageview import ImageView
        self.columns(2, stretch_row=0)
        self.views = {}
        for i, variant in enumerate(("plain", "profiles")):
            body = self.card("ImageView: %s" % variant, 0, i).body
            body.rowconfigure(0, weight=1)
            view = ImageView(body, variant=variant, size=(260, 180))
            view.grid(row=0, column=0, sticky="nw")
            self.views[variant] = self.demo(view, variant, "view_" + variant, also=(
                ("canvas", view.canvas), ("readout", view.readout)))

    def apply(self, state):
        for variant, view in self.views.items():
            if state == "loaded":
                view.set_image(sample_prepared())
                size = view.image_size
                view.set_points(sample_points())
                view.set_rois({"top left": (size[0] // 10, size[1] // 10, size[0] // 3, size[1] // 3)})
                view.set_lines([(0, 0, size[0], size[1], "accent")])
                if variant == "profiles":
                    view.set_peaks(x=[size[0] // 3, size[0] * 2 // 3], y=[size[1] // 2])
            elif state == "busy":
                view.set_state("busy", "Reading " + LONG)
            elif state == "error":
                view.set_state("error", LONG_ERROR)
            else:
                view.set_state("empty")


class _BatchPage(_Page):
    name, title = "batch", "Batch"
    SHOWS = (("batchtable", "BatchTable", "plain"), ("batchtable", "BatchTable", "detail"))
    NARROW = {"item_chars": 10, "reason_chars": 10, "numbers_chars": 10, "summary_chars": 20}

    def make(self):
        from tkkit.widgets.batchtable import BatchTable
        self.columns(2, stretch_row=0)
        self.opened, self.reruns = [], []
        self.tables = {}
        for i, variant in enumerate(("plain", "detail")):
            body = self.card("BatchTable: %s" % variant, 0, i).body
            body.rowconfigure(0, weight=1)
            table = BatchTable(body, variant=variant, jobs=self.shell.jobs, height_rows=4, detail_rows=2,
                               on_open=self.opened.append, on_rerun=self.reruns.append, **self.NARROW)
            table.grid(row=0, column=0, sticky="nsew")
            self.tables[variant] = self.demo(table, variant, "table_" + variant)
            self.panel_probes("table_" + variant, table)

    def apply(self, state):
        result = sample_batch() if state == "loaded" else None
        for variant, table in self.tables.items():
            if state == "loaded":
                table.set_result(result, 8.4)
            elif state == "busy":
                table.set_state("busy", "Running 12 of %d: %s" % (BATCH_ITEMS, LONG))
            elif state == "error":
                table.set_state("error", LONG_ERROR)
            else:
                table.set_state("empty")


class _BatchRunPage(_Page):
    """One BatchPanel on a page of its own: the compact form row and the items table's floor of rows
    need the width and the height of a tab, so a page holds one."""

    name, title = "batchrun", "Batch run"
    VARIANT = "plain"
    SHOWS = (("stepped", "BatchPanel", "plain"),)
    NARROW = _BatchPage.NARROW

    def make(self):
        from tkkit.blocks.stepped import BatchPanel
        self.columns(1, stretch_row=0)
        variant = self.VARIANT
        panel = BatchPanel(self.frame, "", fields=[("folder", "Folder")], variant=variant,
                           jobs=self.shell.jobs, height_rows=8, detail_rows=2, readiness_lines=1,
                           table_options=self.NARROW, form_options={"control_chars": 14, "message_chars": 14,
                                                                    "label_chars": 8})
        panel.grid(row=0, column=0, sticky="nsew", padx=theme.S("s"), pady=theme.S("s"))
        self.panels = {variant: self.demo(panel, variant, "panel_" + variant)}
        self.panel_probes("panel_" + variant, panel)

    def apply(self, state):
        result = sample_batch() if state == "loaded" else None
        for variant, panel in self.panels.items():
            panel.form.set_values({"folder": LONG_NAME if state == "loaded" else ""})
            panel.set_readiness([("ok", "The folder is there: " + LONG)] if state != "empty" else
                                [("error", "Choose a folder")])
            if state == "loaded":
                panel.set_result(result, 8.4)
            else:
                panel.set_state(state, {"empty": None, "busy": "Running " + LONG, "error": LONG_ERROR}[state])


class _BatchRunDetailPage(_BatchRunPage):
    name, title = "batchrundetail", "Batch run (detail)"
    VARIANT = "detail"
    SHOWS = (("stepped", "BatchPanel", "detail"),)


PAGES = (_TextPage, _CardPage, _ControlPage, _TablePage, _FramePage, _BarPage, _PanelTablePage,
         _PanelChartPage, _PanelFormPage, _StepPage, _SteppedPage, _ImagePage, _BatchPage, _BatchRunPage, _BatchRunDetailPage, _DialogPage,
         _RuntimePage)
# what the gallery's own shell and tabs show of their variants
SHELL_SHOWS = (("shell", "AppShell", "with context bar"), ("shell", "AppShell", "with notice line"),
               ("tab", "TabBase", "stacked"), ("tab", "TabBase", "parked"))


# ---------------------------------------------------------------------------------- the gallery

class Gallery(object):
    """The window of the gallery: an AppShell whose tabs are the pages, and the state they show.

    Guarantee: `set_state` and `next_state` change the box of no widget of `probe_widgets()`, on
    any page, in any order; a page that is hidden does nothing until it is shown; the state cycle
    starts no job, so the gallery is idle again as soon as the shown page has drawn.
    """

    def __init__(self, root, jobs=None, state=None, stall_report=None):
        from tkinter import ttk
        from tkkit.blocks.shell import AppShell, TabSpec
        from tkkit.widgets.contextbar import Field
        self.root = root
        specs = [TabSpec(cls.name, cls.title, self._factory(cls)) for cls in PAGES]
        self.shell = AppShell(
            root, "tkkit gallery", tabs=specs, context_fields=[Field("state", "State", width_chars=10)],
            notice_lines=1, jobs=jobs, stall_report=stall_report,
            hint="Every module in every variant. Simulate data shows the next state everywhere.")
        bar = self.shell.context_bar
        bar.set_options("state", [(s, s.capitalize()) for s in STATES])
        self.button = ttk.Button(bar, text="Simulate data", takefocus=0, command=self.next_state)
        bar.add_item("simulate", None, self.button)
        self.shell.bus.subscribe("context_changed", self._context_changed)
        self.set_state(state or STATES[0])

    def _factory(self, cls):
        return lambda shell: cls(shell, self)

    # ------------------------------------------------------------------ the state

    @property
    def state_name(self):
        """The state every page shows (or will show when it is next shown)."""
        return self.shell.context.get("state") or STATES[0]

    def set_state(self, state):
        """Show one of `STATES` everywhere: the shown page now, the others when they are shown."""
        if state not in STATES:
            raise ValueError("the gallery's state %r is not one of %s" % (state, ", ".join(STATES)))
        self.shell.set_context(state=state)

    def next_state(self):
        """What "Simulate data" does: empty -> busy -> loaded -> error -> empty. Returns the new
        state."""
        state = STATES[(STATES.index(self.state_name) + 1) % len(STATES)]
        self.set_state(state)
        return state

    def _context_changed(self, changed, context):
        """The window's own lines follow the state: the status bar and the notice line."""
        state = context.get("state") or STATES[0]
        shell = self.shell
        if state == "empty":
            shell.set_status("No data yet")
        elif state == "busy":
            shell.set_status("Loading " + LONG)
        elif state == "loaded":
            shell.set_status("Loaded 120,000 rows. " + LONG, "ok")
        else:
            shell.set_status(LONG_ERROR, "error", details=[LONG_ERROR] * 30, title="What went wrong")
        shell.notice(LONG_ERROR if state == "error" else "", "error")

    # ------------------------------------------------------------------ the pages

    def pages(self):
        """The names of the pages, in the order of the tabs."""
        return self.shell.names()

    def show(self, page):
        """Show a page (by name); returns its tab."""
        self.shell.select(page)
        return self.shell.tab(page)

    def page(self, name):
        """The tab object of a page (built now if it was not yet)."""
        return self.shell.tab(name)

    def probe_widgets(self, page=None):
        """name -> widget of one page ("<page>.<demo>"), or of every page and the shell's own rows
        ("shell.<row>") when `page` is None: the widgets whose box no state may change."""
        out = {}
        for name in ([page] if page is not None else self.pages()):
            for key, widget in self.shell.tab(name).probe_widgets().items():
                out["%s.%s" % (name, key)] = widget
        if page is None:
            for key, widget in self.shell.row_widgets().items():
                out["shell.%s" % key] = widget
        return out

    def entries(self):
        """Every (module, class, variant) the gallery shows, in the order of the pages; a test
        compares it with the `VARIANTS` of every class of the kit."""
        out = list(SHELL_SHOWS)
        for cls in PAGES:
            out.extend(cls.SHOWS)
        return out

    def test_state(self):
        """{"state", "page", "pages", "built", "applied" (page -> the state it last drew),
        "entries": n, "busy"}: constant cost."""
        shell = self.shell
        applied = dict((tab.name, tab.applied) for tab in shell.tabs if tab is not None)
        return {"state": self.state_name, "page": shell.current, "pages": self.pages(),
                "built": shell.built_tabs(), "applied": applied, "entries": len(self.entries()),
                "busy": shell.busy() if not shell.closed else False}

    def close(self):
        """Close the window and everything of it (the shell's close)."""
        self.shell.close()


def build(root, jobs=None, state=None, stall_report=None):
    """Build the gallery into `root` (a root made by `make_app_root`, or a test's background root)
    and return the `Gallery`. Makes no window of its own and starts no loop."""
    return Gallery(root, jobs=jobs, state=state, stall_report=stall_report)


def main(argv=None):
    """The entry point of `python -m tkkit.gallery`: one window, closed by the user. With
    `--background` (or TKKIT_BACKGROUND=1) the window is a background window that is never shown
    and never takes the keyboard, for unattended runs."""
    import argparse
    import os
    parser = argparse.ArgumentParser(prog="python -m tkkit.gallery", description=(
        "Every module of the kit in every variant; Simulate data cycles empty, busy, loaded, error."))
    parser.add_argument("--state", choices=STATES, default=STATES[0], help="the state to start in")
    parser.add_argument("--page", default=None, help="the page to start on (%s)" % ", ".join(
        cls.name for cls in PAGES))
    parser.add_argument("--size", default="%dx%d" % WINDOW, help="the window's size, WxH in pixels")
    parser.add_argument("--background", action="store_true",
                        help="a window nobody sees (the same as TKKIT_BACKGROUND=1)")
    parser.add_argument("--stall-report", action="store_true",
                        help="measure the Tk thread's stalls and print them at close")
    args = parser.parse_args(argv)
    if args.page is not None and args.page not in [cls.name for cls in PAGES]:
        parser.error("no page %r" % (args.page,))
    try:
        size = tuple(int(v) for v in args.size.lower().split("x"))
        if len(size) != 2 or min(size) < 1:
            raise ValueError(args.size)
    except ValueError:
        parser.error("--size is WxH, for example 1280x800")
    if args.background:
        os.environ["TKKIT_BACKGROUND"] = "1"
    from tkkit.blocks.shell import make_app_root
    root = make_app_root(size, class_name="TkkitGallery")
    gallery = build(root, state=args.state, stall_report=args.stall_report or None)
    if args.page is not None:
        gallery.show(args.page)
    gallery.shell.run()
    return 0


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(main())
