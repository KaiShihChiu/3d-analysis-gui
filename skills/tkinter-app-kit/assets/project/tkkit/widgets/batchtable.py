"""A batch that ends in a log line ("done") hides what happened to each item, a table that is made
for each run changes size with the number of items, and a state shown only in a colour is lost on a
grey display. A BatchTable shows a `tkkit.core.batch.BatchResult` in a room that is there from the
start: one summary line, one row per item with its state as a WORD in a colour, and the sub-items
the chosen item skipped, with the reason of each, in a second table under it.

    table = BatchTable(parent, on_open=self.open_item, on_rerun=self.run_again)
    table.grid(row=0, column=0, sticky="nsew")
    table.set_state("busy", "Running 12 of 40...")
    table.set_result(result, seconds=8.4)
    # "40 items: 31 done, 4 refused, 5 already holds; 9 sub-items skipped; 8.4 s"

An item row has its name, its state (done, refused, cancelled or already holds), the reason, the
numbers it made and how many sub-items it skipped; a last row sums the numbers of the done items.
The State column is as wide as the longest state word and never cuts one; the other columns have
their room from `item_chars`, `reason_chars` and `numbers_chars` and cut with an ellipsis (a table
fits its columns only when the application asks: `fit_columns()`). Choosing an item (a click, the
arrow keys) fills the sub-item table with what it skipped and why; a double click or Return on an
item calls `on_open(item)`. "Run the refused again" calls `on_rerun(names)` with the names of the
refused items; the button is there from the start and is enabled only while some item is refused.

Built on the kit's VirtualTable, so thousands of items stay smooth: only the rows on screen are
drawn, sorting by a header click is the table's.

Variants: "plain" (the items and the summary line), "detail" (and the table of what an item
skipped).
"""
from tkinter import ttk

from tkkit import theme
from tkkit.core import batch
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.virtualtable import SORT_UP, Column, VirtualTable

STATES = ("empty", "busy", "loaded", "error")
STATE_COLORS = {batch.DONE: "ok", batch.REFUSED: "error", batch.CANCELLED: "warn", batch.HELD: "muted",
                "skipped": "muted"}
TOTAL_NAME = "Total of the done items"
RERUN_TEXT = "Run the refused again"
EMPTY_TEXT = "No batch has run yet"
CHOOSE_TEXT = "Choose an item to see what it skipped"
LOADING_TEXT = "Running..."


def seconds_text(seconds):
    """How long a batch took: "8.4 s", or "40 ms" below a second."""
    seconds = float(seconds)
    return "%d ms" % int(round(seconds * 1000.0)) if seconds < 1.0 else "%.1f s" % seconds


def summary_text(result, seconds=None):
    """The summary line of a result: `BatchResult.summary()` without its full stop, then the time:
    "8 items: 6 done, 1 refused, 1 already holds; 8.4 s"."""
    text = result.summary().rstrip(".")
    return text if seconds is None else "%s; %s" % (text, seconds_text(seconds))


def _color_of(value):
    key = STATE_COLORS.get(value)
    return theme.COLOR[key] if key else None


class BatchTable(ttk.Frame):
    """A batch result: summary line, an item table, and the sub-items the chosen item skipped.

    Guarantee: the item table keeps at least `min_rows` rows (8) on screen however little height the
    window gives: the detail table and the rest keep their asked room, the items give way only down
    to that floor (a window too small for the floor cuts the end of the tab, never the items). The
    summary line says the result once, in the normal text colour; neither table has a horizontal
    bar: the Reason column takes the width the others leave. The box of the summary line, the button, both tables and the caption is the same
    empty, busy, loaded with any number of items, and in error; a state word is never cut; choosing
    an item changes the detail table's rows and the caption's text and nothing else.

    Variants: "plain", "detail".
    """

    VARIANTS = ("plain", "detail")
    STATES = STATES
    MIN_ROWS = 8

    def __init__(self, parent, variant="detail", jobs=None, height_rows=8, detail_rows=4, on_open=None,
                 on_rerun=None, on_select=None, item_chars=26, reason_chars=36, numbers_chars=28,
                 summary_chars=60, min_rows=MIN_ROWS, on=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("BatchTable variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(BatchTable, self).__init__(parent, **kw)
        self.variant = variant
        self.on_open = on_open
        self.on_rerun = on_rerun
        self.on_select = on_select
        self.state_name = "empty"
        self.state_text = ""
        self.result = None
        self.seconds = None
        self._summary = ("", "muted")
        self._chosen = None
        self._detail_rows = []
        self._reruns = 0
        t = theme
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        top = self.top = ttk.Frame(self, style=t.frame_style(self._on))
        top.grid(row=0, column=0, sticky="ew", pady=(0, t.S("s")))
        top.columnconfigure(0, weight=1)
        self.summary = FixedLabel(top, summary_chars, kind="muted", on=self._on)
        self.summary.grid(row=0, column=0, sticky="ew")
        self.rerun_button = ttk.Button(top, text=RERUN_TEXT, command=self.rerun, takefocus=0)
        self.rerun_button.grid(row=0, column=1, padx=(t.S("m"), 0))
        self.rerun_button.state(["disabled"])

        columns = [Column("item", "Item", item_chars, cut="middle"),
                   Column("state", "State", t.SIZE["batch_state_chars"], color=_color_of),
                   Column("reason", "Reason", reason_chars, min_chars=12),
                   Column("numbers", "Numbers", numbers_chars),
                   Column("skipped", "Skipped", 9, anchor="e")]
        self.min_rows = max(1, int(min_rows))
        height_rows = max(int(height_rows), self.min_rows)
        self.table = VirtualTable(self, columns, variant="selectable", jobs=jobs, height_rows=height_rows,
                                  min_rows=self.min_rows, hscroll=False, on_select=self._selected, on_activate=self._activated,
                                  empty_text=EMPTY_TEXT, job_name="Batch table")
        self.table.grid(row=1, column=0, sticky="nsew")
        self._fix_state_width()
        self.table.body.bind("<Configure>", self._fill_reason, add="+")

        self.caption = self.detail = None
        if variant == "detail":
            self.caption = FixedLabel(self, summary_chars, kind="muted", on=self._on, where="middle")
            self.caption.grid(row=2, column=0, sticky="ew", pady=(t.S("m"), t.S("xs")))
            self.detail = VirtualTable(self, [Column("sub", "Skipped sub-item", item_chars, cut="middle"),
                                              Column("why", "Why", reason_chars + numbers_chars)],
                                       variant="plain", height_rows=detail_rows, empty_text="", hscroll=False,
                                       min_rows=min(2, detail_rows),
                                       job_name="Batch table: skipped")
            self.detail.grid(row=3, column=0, sticky="ew")
            self.caption.set(CHOOSE_TEXT)
            self.detail.grid_configure(sticky="nsew")
            self._squeezed = False
            self.bind("<Configure>", self._squeeze, add="+")
        self._show_summary()

    def _squeeze(self, event=None):
        """Short of height, the sub-item table gives its rows way (to two rows) before the items
        do; with height to spare the items take it all and the sub-items keep the room they asked."""
        if self.winfo_height() <= 1:
            return
        short = self.winfo_reqheight() > self.winfo_height()
        if short != self._squeezed:
            self._squeezed = short
            self.rowconfigure(1, weight=0 if short else 1)      # the items keep what they ask for
            self.rowconfigure(3, weight=1 if short else 0)

    def _fill_reason(self, _event=None):
        """The Reason column takes the width the other columns leave: the columns fit the table and
        there is no horizontal bar to scroll them."""
        col = self.table.columns[2]
        before = col.width
        self.table.fill_width("reason", need=10 ** 5)
        if col.width != before:
            self.table.widths_changed()

    def _fix_state_width(self):
        """The State column holds the longest state word, whole: its width is the word's, not the
        mean character's times a guess."""
        col = self.table.columns[1]
        pad = 2 * theme.P(theme.SIZE["cell_pad"])
        words = list(batch.STATES) + ["skipped"]
        need = max([theme.measure(w, "body") for w in words] + [theme.measure(col.title + SORT_UP, "bold")])
        col.width = max(col.width, need + pad + theme.S("xs"))
        self.table.widths_changed()

    # ------------------------------------------------------------------ the result

    def set_result(self, result, seconds=None):
        """Show a `BatchResult`: the state becomes "loaded". Nothing is fitted and nothing moves."""
        self.result = result
        self.seconds = seconds
        self.state_name, self.state_text = "loaded", ""
        self.table.set_busy("")
        self.table.set_empty_text(summary_text(result) if not result.items else "")
        self.table.set_rows(result.rows(with_skipped=False))
        self._chosen = None
        self._show_detail(None)
        self._summary = (summary_text(result, seconds), "info")
        self._show_summary()

    def fit_columns(self, **kw):
        """Fit the columns to the rows now (`VirtualTable.fit_columns`); the State column keeps at
        least the width of its longest word."""
        self.table.fit_columns(**kw)
        self._fix_state_width()

    def set_state(self, state, text=None):
        """Show one of `STATES`. "empty" and "error" take the rows away and say their words in the
        table's body and the summary line; "busy" says its words in the summary line and the table's
        header and keeps the rows that are there; "loaded" is `set_result`'s."""
        if state not in STATES:
            raise ValueError("BatchTable state %r is not one of %s" % (state, ", ".join(STATES)))
        self.state_name, self.state_text = state, text or ""
        if state in ("empty", "error"):
            self.result, self.seconds = None, None
            self.table.set_busy("")
            self.table.set_empty_text((text or "Could not run the batch") if state == "error" else (text or EMPTY_TEXT))
            self.table.set_rows(())
            self._chosen = None
            self._show_detail(None)
            self._summary = (text or "Could not run the batch", "error") if state == "error" else (text or "", "muted")
        elif state == "busy":
            words = text or LOADING_TEXT
            self.table.set_busy(words)
            if self.result is None:
                self.table.set_empty_text(words)
            self._summary = (words, "busy")
        elif self.result is not None:
            self._summary = (summary_text(self.result, self.seconds), "info")
        self._show_summary()

    def _show_summary(self):
        text, kind = self._summary
        self.summary.set(text, kind=kind)
        refused = self.refused_names()
        self._reruns_possible = bool(refused) and self.on_rerun is not None and self.state_name == "loaded"
        self.rerun_button.state(["!disabled"] if self._reruns_possible else ["disabled"])

    # ------------------------------------------------------------------ choosing and opening

    def item(self, row):
        """The `Item` of an item row (a source row of the table); None for the totals row."""
        if self.result is None or not 0 <= row < len(self.result.items):
            return None
        return self.result.items[row]

    @property
    def chosen(self):
        """The item chosen now, or None."""
        return self._chosen

    def choose(self, name):
        """Choose the (first) item called `name`, as a click on its row does."""
        if self.result is None:
            return None
        for i, it in enumerate(self.result.items):
            if it.name == name:
                self.table.select([i])
                return it
        return None

    def _selected(self):
        row = self.table.current()
        item = self.item(row) if row is not None and self.table.is_selected(row) else None
        self._chosen = item
        self._show_detail(item)
        if self.on_select is not None:
            self.on_select(item)

    def _show_detail(self, item):
        if self.detail is None:
            return
        if item is None:
            self._detail_rows = []
            self.caption.set(CHOOSE_TEXT if self.result is not None and self.result.items else "")
        else:
            self._detail_rows = list(item.skipped)
            n = len(item.skipped)
            self.caption.set("%s: %s" % (item.name, "skipped %s" % ("{:,} sub-item{}".format(n, "" if n == 1 else "s"))
                                         if n else "nothing skipped"))
        self.detail.set_rows(self._detail_rows)

    def _activated(self, row):
        item = self.item(row)
        if item is not None and self.on_open is not None:
            self.on_open(item)

    def refused_names(self):
        """The names of the refused items, in order."""
        if self.result is None:
            return []
        return [it.name for it in self.result.items if it.state == batch.REFUSED]

    def rerun(self):
        """What "Run the refused again" does: `on_rerun(names)` with the refused items' names.
        Returns whether it called."""
        names = self.refused_names()
        if not names or self.on_rerun is None:
            return False
        self._reruns += 1
        self.on_rerun(names)
        return True

    # ------------------------------------------------------------------ for tests

    def probe_widgets(self):
        """table (this widget), summary, rerun, items, "items.header", "items.body", and with the
        detail variant caption, detail, "detail.header", "detail.body"."""
        out = {"table": self, "summary": self.summary, "rerun": self.rerun_button, "items": self.table,
               "items.header": self.table.header, "items.body": self.table.body}
        if self.detail is not None:
            out.update({"caption": self.caption, "detail": self.detail, "detail.header": self.detail.header,
                        "detail.body": self.detail.body})
        return out

    def test_state(self):
        """{"variant", "state", "text", "summary" (whole), "summary_kind", "items", "counts" ({state:
        n}), "refused", "rerun_enabled", "reruns", "chosen" (name or None), "detail" (the skipped
        sub-items of the chosen item), "caption", "visible" (the item rows on screen as drawn),
        "widths" (the item table's columns), "state_word_px" (what the longest state word needs),
        "busy", "req_size"}. Cost follows the rows on screen, never the number of items."""
        table = self.table.test_state()
        result = self.result
        return {
            "variant": self.variant,
            "state": self.state_name,
            "text": self.state_text,
            "summary": self.summary.text,
            "summary_kind": self._summary[1],
            "items": 0 if result is None else len(result.items),
            "counts": {} if result is None else result.counts(),
            "refused": 0 if result is None else result.counts()[batch.REFUSED],
            "rerun_enabled": not self.rerun_button.instate(["disabled"]),
            "reruns": self._reruns,
            "chosen": None if self._chosen is None else self._chosen.name,
            "detail": list(self._detail_rows[:50]),
            "caption": "" if self.caption is None else self.caption.text,
            "visible": table["visible"],
            "widths": table["widths"],
            "state_word_px": max(theme.measure(w, "body") for w in list(batch.STATES) + ["skipped"]),
            "busy": table["busy"],
            "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
        }
