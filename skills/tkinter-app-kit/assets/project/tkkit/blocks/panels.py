"""A view put together where it is needed - a table here, a count label there, "No data" as a label
that is gridded while there is nothing, a progress bar that comes with the work - has one geometry
per state, and the window jumps every time the state changes. The five panels here are whole views
built once: every part they will ever show has its room from the start.

    FilterTablePanel    a filter field, a count line and a VirtualTable in a card
    ChartPanel          a chart, an options row and a reserved caption in a card
    FormRunPanel        form rows, readiness lines, Run and Cancel, a progress slot, a result line
    MasterDetailPanel   a list beside a detail card of fixed height, in a splitter
    ResultPages         page buttons over pages stacked in one area, and fixed summary lines

    panel = FilterTablePanel(parent, [Column("name", "Name", 24), Column("value", "Value", 10)],
                             title="Measurements", jobs=shell.jobs)
    panel.grid(row=0, column=0, sticky="nsew")
    panel.set_state("busy", "Reading...")          # the words stand in the card's title line
    panel.set_rows(rows)                            # "loaded", or "empty" when there is no row
    panel.set_state("error", "Could not read the file")

The contract of every panel:

- `STATES` are "empty", "busy", "loaded" and "error"; `set_state(state, text=None)` shows one and
  `state_name` says which. No state changes the place or the size of anything.
- busy is said in the card's title line (`Card.busy`, never over the body: a body may hold a chart)
  or by a ProgressSlot that is there from the start; empty and error are an EmptyState placed over
  the data area (or the chart's own message); a notice fills the card's reserved notice slot.
- busy before anything was loaded: the words that lie over the data area anyway say the work, not
  "nothing yet": `set_state("busy", "The fit is running")` shows the caller's words there, and
  without words the panel's own ("Loading..." for rows and items, `BUSY_TEXT` for a chart and for
  results). With data on screen nothing is laid over it. The overlay is the one that was there:
  no box changes.
- `probe_widgets()` names the widgets whose box must be the same in every state: a layout test
  takes a snapshot of them in each state, at two scales and two window sizes, and compares.
- `test_state()` is a plain dict read from memory (never the rows of a table or the items of a list).

A text that follows data stands in a FixedLabel or a Slot: it is cut with an ellipsis and its
whole text is in the tooltip. Where a panel has a fixed number of lines (readiness, detail,
summary) and is given more, the last line says "+N more" and names what is left.

Variants: see each panel.
"""
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.runtime.debounce import Debouncer
from tkkit.widgets.card import Card
from tkkit.widgets.emptystate import EmptyState
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.formrow import FormRow
from tkkit.widgets.progressslot import ProgressSlot
from tkkit.widgets.searchlist import SearchList
from tkkit.widgets.segmented import Segmented
from tkkit.widgets.slot import Slot
from tkkit.widgets.splitter import Splitter
from tkkit.widgets.virtualtable import VirtualTable

STATES = ("empty", "busy", "loaded", "error")
BUSY_TEXT = "Working..."      # what a panel with nothing loaded says while busy, given no words
LOADING_TEXT = "Loading..."   # ... a panel of rows or items
UPDATING_TEXT = "Updating..."  # busy over what is loaded: the title line's words, given none
FILTER_MS = 120               # a keystroke reaches the table this long after the last one
MORE = "+%d more"
AREA_ASK = (320, 200)         # px at 96 dpi: what a chart area or a page stack asks for itself
_WHO = "panel"                # the owner name of a panel's busy mark on its card
_MARK = {"ok": "✓ ", "warn": "! ", "error": "× "}
_WORST = {"info": 0, "ok": 0, "muted": 0, "warn": 1, "error": 2}

__all__ = ["STATES", "BUSY_TEXT", "Panel", "FilterTablePanel", "ChartPanel", "FormRunPanel",
           "MasterDetailPanel", "ResultPages", "count_words", "fold_lines"]


def count_words(shown, total, noun="row"):
    """The count line of a filtered list: "1,250 rows", or "12 of 1,250 rows" while a filter
    hides some."""
    try:
        from tkkit.widgets.words import count
    except ImportError:                      # the words module is optional to the panels
        def count(n, singular, plural=None):
            n = int(n)
            return "{:,} {}".format(n, singular if n == 1 else (plural or singular + "s"))
    if int(shown) == int(total):
        return count(total, noun)
    return "{:,} of {}".format(int(shown), count(total, noun))


def fold_lines(texts, room, sep="; "):
    """`texts` for `room` lines: all of them when they fit, else the first `room` - 1 and a last
    line "+N more: ..." that names what is left (a Slot cuts it and keeps the whole of it in its
    tooltip). Returns (the lines, how many are folded into the last one)."""
    texts = [str(t) for t in texts]
    room = max(0, int(room))
    if len(texts) <= room:
        return texts, 0
    if room == 0:
        return [], len(texts)
    rest = texts[room - 1:]
    return texts[:room - 1] + [(MORE % len(rest)) + ": " + sep.join(rest)], len(rest)


def _cover(overlay, state, text, has_data, empty_text, error_text, busy_text=BUSY_TEXT):
    """What lies over a data area in a state: the error, the empty words, the busy words while
    there is nothing to show yet, or nothing."""
    if state == "error":
        overlay.show(text or error_text, detail="", kind="error")
    elif state == "empty":
        overlay.show(text or empty_text, detail="", kind="muted")
    elif state == "loaded" or has_data:
        overlay.hide()
    else:                                    # busy before anything was loaded: the work is said,
        overlay.show(text or busy_text, detail="", kind="muted")     # not "nothing yet"


class Panel(ttk.Frame):
    """What the five panels share: the four states and the two things a test reads.

    Guarantee: `set_state` with any state and any text changes neither the requested size of the
    panel nor the box of any widget of `probe_widgets()`.

    Variants: the panels of this module; a panel of your own subclasses this, builds its parts
    once in `__init__`, and gives `_show_state`, `probe_widgets` and `test_state`.
    """

    STATES = STATES
    VARIANTS = ()

    def __init__(self, parent, **kw):
        kw.setdefault("style", theme.frame_style(theme.surface_of(parent)))
        super(Panel, self).__init__(parent, **kw)
        self.state_name = "empty"
        self.state_text = ""

    def set_state(self, state, text=None):
        """Show one of `STATES`. `text` is the busy words, the error, or other words for "empty";
        nothing moves. Busy with nothing loaded yet says its words over the data area too (where
        the empty words were); busy over what is loaded says them in the title line only."""
        if state not in STATES:
            raise ValueError("%s state %r is not one of %s" % (type(self).__name__, state, ", ".join(STATES)))
        self.state_name = state
        self.state_text = text or ""
        self._show_state(state, text)

    def _show_state(self, state, text):
        raise NotImplementedError

    def probe_widgets(self):
        """name -> widget: the widgets whose box is the same in every state."""
        raise NotImplementedError

    def test_state(self):
        """A plain dict of what the panel shows, read from memory."""
        return {"state": self.state_name, "text": self.state_text}


# ------------------------------------------------------------------------------ filter + table

class FilterTablePanel(Panel):
    """A card holding a filter field, a count line and a VirtualTable.

    Guarantee: empty, busy, loaded with any number of rows, a filter, a notice and an error all
    have the same geometry; typing reaches the table once, `FILTER_MS` after the last keystroke;
    a fill never fits a column (`fit_columns()` is the application's own call); `destroy()` leaves
    no timer.

    Variants: "selectable" (sort, selection, copy, activate), "sortable", "plain": the table's.
    """

    VARIANTS = ("selectable", "sortable", "plain")

    def __init__(self, parent, columns, title="", jobs=None, height_rows=12, variant="selectable",
                 placeholder="Filter", on_select=None, on_activate=None, empty_text="No rows yet",
                 filter_chars=28, count_chars=24, noun="row", timers=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("FilterTablePanel variant %r is not one of %s"
                             % (variant, ", ".join(self.VARIANTS)))
        super(FilterTablePanel, self).__init__(parent, **kw)
        self.variant = variant
        self.empty_text = empty_text
        self.noun = noun
        # `timers`: a Debouncer to share (a tab's, which the shell waits for); else its own
        self._own_timers = timers is None
        self._timers = timers if timers is not None else Debouncer(self)
        self._timer = "filter" if timers is None else "filter:%d" % id(self)
        self._quiet = False
        self._count_text = ""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        card = self.card = Card(self, title, variant="notice")
        card.grid(row=0, column=0, sticky="nsew")
        body = card.body
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)

        controls = self.controls = ttk.Frame(body, style="CardBody.TFrame")
        controls.grid(row=0, column=0, sticky="ew", pady=(0, theme.S("s")))
        controls.columnconfigure(1, weight=1)
        controls.rowconfigure(0, minsize=theme.control_h())
        self._var = tk.StringVar(master=self)
        self.filter_entry = ttk.Entry(controls, textvariable=self._var, width=int(filter_chars))
        self.filter_entry.grid(row=0, column=0, sticky="w")
        # the placeholder lies over the empty field (placed: no geometry) and goes while there is text
        self._hint = tk.Label(controls, text=placeholder, font=theme.FONT["body"], bd=0, padx=0, pady=0,
                              foreground=theme.COLOR["faint"], background=theme.COLOR["panel"],
                              cursor="xterm")
        self._hint.bind("<Button-1>", lambda e=None: self.focus_filter())
        self.count_label = FixedLabel(controls, count_chars, kind="muted", anchor="e")
        self.count_label.grid(row=0, column=2, sticky="e", padx=(theme.S("m"), 0))

        area = self.area = ttk.Frame(body, style="CardBody.TFrame")
        area.grid(row=1, column=0, sticky="nsew")
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        self.table = VirtualTable(area, columns, variant=variant, jobs=jobs, height_rows=height_rows,
                                  on_select=on_select, on_activate=on_activate, on_view=self._on_view,
                                  empty_text="", job_name=title or "Table", style="CardBody.TFrame")
        self.table.grid(row=0, column=0, sticky="nsew")
        self.empty = EmptyState(area, empty_text)
        self._trace = self._var.trace_add("write", self._typed)
        self._place_hint()
        self._show_count(0, 0)
        self._show_state("empty", None)

    # ------------------------------------------------------------------ the filter

    def _place_hint(self):
        if self._var.get():
            self._hint.place_forget()          # an overlay: placing and forgetting it moves nothing
        else:
            self._hint.place(in_=self.filter_entry, x=theme.S("s") + theme.S("xs"), rely=0.5, anchor="w")
            self._hint.tk.call("raise", self._hint._w)

    def _typed(self, *_args):
        self._place_hint()
        if not self._quiet:
            self._timers.call(self._timer, FILTER_MS, self._apply_filter)

    def _apply_filter(self):
        self.table.set_filter(self._var.get())

    def set_filter(self, text):
        """Filter now, without the wait of typing: the field shows `text` and the table keeps the
        rows that hold it."""
        self._quiet = True
        try:
            self._var.set(text or "")
        finally:
            self._quiet = False
        self._timers.cancel(self._timer)
        self._apply_filter()

    def focus_filter(self):
        """Put the keyboard in the filter field with its text selected."""
        self.filter_entry.focus_set()
        self.filter_entry.select_range(0, "end")

    # ------------------------------------------------------------------ rows and count

    def _on_view(self, shown, total):
        self._show_count(shown, total)

    def _show_count(self, shown, total):
        self._count_text = count_words(shown, total, self.noun)
        self.count_label.set(self._count_text)

    def set_rows(self, rows):
        """New rows (anything the table takes). The panel is "loaded", or "empty" when there is no
        row. The filter and the sort stay in force; no column is fitted; nothing moves."""
        self.table.set_rows(rows)
        self.set_state("loaded" if len(rows) else "empty")

    def set_table(self, columns, rows):
        """Other columns and their rows in one step (`VirtualTable.set_table`): no row is painted
        against columns it was not made for. The panel is "loaded", or "empty" when there is no
        row; the filter stays in force, the sort is dropped; nothing moves."""
        self.table.set_table(columns, rows)
        self.set_state("loaded" if len(rows) else "empty")

    def counts(self):
        """(rows shown after the filter, rows in all)."""
        return self.table.counts()

    def fit_columns(self, **kw):
        """Fit the columns to what the table holds now. The application calls it, once, when it
        chooses to (after the first load); the panel never does."""
        return self.table.fit_columns(**kw)

    def notice(self, text, kind="info", actions=()):
        """A notice in the card's reserved notice slot ("3 rows could not be read")."""
        self.card.notice(text, kind, actions)

    def clear_notice(self):
        """Take the notice away."""
        self.card.clear_notice()

    # ------------------------------------------------------------------ states

    def _show_state(self, state, text):
        if state == "busy":
            self.card.busy(text or LOADING_TEXT, who=_WHO)
        else:
            self.card.idle(_WHO)
        _cover(self.empty, state, text, self.table.counts()[1] > 0, self.empty_text,
               "Could not load the rows", LOADING_TEXT)

    def destroy(self):
        """Cancels the filter's timer and drops the field's trace, then destroys the panel."""
        if self._own_timers:
            self._timers.cancel_all()
        else:
            self._timers.cancel(self._timer)
        if self._trace:
            try:
                self._var.trace_remove("write", self._trace)
            except Exception:  # noqa: BLE001 - the interpreter is going
                pass
            self._trace = None
        super(FilterTablePanel, self).destroy()

    def probe_widgets(self):
        """panel, card, notice, controls, filter, count, area, table, table_header, table_body,
        table_vsb, table_hsb."""
        t = self.table
        return {"panel": self, "card": self.card, "notice": self.card.notice_slot,
                "controls": self.controls, "filter": self.filter_entry, "count": self.count_label,
                "area": self.area, "table": t, "table_header": t.header, "table_body": t.body,
                "table_vsb": t.vsb, "table_hsb": t.hsb}

    def test_state(self):
        """{"state", "text", "filter" (the field), "table_filter" (in force), "pending" (a keystroke
        waits), "shown", "total", "count_text", "empty_shown", "empty_text" (the words over the
        table), "busy" (the card's words), "notice"}."""
        shown, total = self.table.counts()
        return {"state": self.state_name, "text": self.state_text, "filter": self._var.get(),
                "table_filter": self.table.filter_text, "pending": self._timer in self._timers.pending(),
                "shown": shown, "total": total, "count_text": self._count_text,
                "empty_shown": self.empty.shown, "empty_text": self.empty.text_label.text,
                "busy": self.card.busy_text(), "notice": self.card.test_state()["notice"]}


# --------------------------------------------------------------------------------------- chart

class ChartPanel(Panel):
    """A card holding a chart that takes the room left, an options row and a caption.

    Guarantee: the chart's box is the same empty, busy, loaded and in error, with any caption,
    and so is the plot rectangle of a chart of `tkkit.plot` (the panel calls its `reserve()`);
    busy stands in the card's title line (or its top padding) and never over the chart; the
    options row is there from the start or never; the caption has `caption_lines` lines of room
    from the start.

    Variants: "canvas" (`chart=None`: a plain canvas of the panel colour, for your own drawing),
    "factory" (`chart=callable(parent)`: a function or a chart class, parent first; a chart with
    `show_message` / `clear_message` says empty and error itself, any other gets an EmptyState
    over the chart area).
    """

    VARIANTS = ("canvas", "factory")

    def __init__(self, parent, title="", chart=None, options=(), caption_lines=1, on_option=None,
                 empty_text="No data yet", chart_size=AREA_ASK, **kw):
        super(ChartPanel, self).__init__(parent, **kw)
        self.empty_text = empty_text
        self.on_option = on_option
        self._has_data = False
        self._message = ("", "")
        self._caption = ""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        card = self.card = Card(self, title)
        card.grid(row=0, column=0, sticky="nsew")
        body = card.body
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        # the area asks for a size of its own and does not follow the chart's: whatever the chart
        # asks for with its data, nothing around it is resized
        area = self.area = ttk.Frame(body, style="CardBody.TFrame", width=theme.P(chart_size[0]),
                                     height=theme.P(chart_size[1]))
        area.grid(row=0, column=0, sticky="nsew")
        area.grid_propagate(False)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        if chart is None:
            self.variant = "canvas"
            self.chart = tk.Canvas(area, background=theme.COLOR["panel"], highlightthickness=0, bd=0)
        elif callable(chart):
            self.variant = "factory"
            self.chart = chart(area)
            # a chart of tkkit.plot keeps its bands, so that its plot rectangle is the same pixels
            # empty, busy, loaded and in error (what the factory reserved itself is kept)
            getattr(self.chart, "reserve", lambda: None)()
        else:
            raise TypeError("ChartPanel chart= is None, a factory(parent) or a chart class, not %r" % (chart,))
        self.chart.grid(row=0, column=0, sticky="nsew")
        self._own_message = (callable(getattr(self.chart, "show_message", None))
                             and callable(getattr(self.chart, "clear_message", None)))
        self.empty = None if self._own_message else EmptyState(area, empty_text)

        self.options = None
        if options:
            self.options = Segmented(body, options, variant="row", on_change=self._option_changed)
            self.options.grid(row=1, column=0, sticky="ew", pady=(theme.S("s"), 0))
        self.caption_slot = None
        if caption_lines:
            self.caption_slot = Slot(body, lines=caption_lines)
            self.caption_slot.grid(row=2, column=0, sticky="ew", pady=(theme.S("s"), 0))
        self._show_state("empty", None)

    def _option_changed(self, value):
        if self.on_option is not None:
            self.on_option(value)

    @property
    def option(self):
        """The selected option (None when the panel has no options row)."""
        return self.options.value if self.options is not None else None

    def set_option(self, value):
        """Select an option without calling `on_option`."""
        if self.options is not None:
            self.options.set(value)

    def set_caption(self, text, kind="muted"):
        """The words under the chart, in the room reserved for them: cut to `caption_lines` lines,
        the whole text in the tooltip. "" empties the room; nothing moves."""
        self._caption = text or ""
        if self.caption_slot is None:
            return
        if self._caption:
            self.caption_slot.show(self._caption, kind)
        else:
            self.caption_slot.clear()

    # ------------------------------------------------------------------ states

    def _say(self, text, kind):
        self._message = (text, kind)
        if self.empty is not None:
            self.empty.show(text, detail="", kind="error" if kind == "error" else "muted")
            return
        try:
            self.chart.show_message(text, kind)
        except TypeError:                    # a chart whose message has no kind
            self.chart.show_message(text)

    def _unsay(self):
        self._message = ("", "")
        if self.empty is not None:
            self.empty.hide()
        else:
            self.chart.clear_message()

    def _show_state(self, state, text):
        if state == "loaded":
            self._has_data = True
        elif state in ("empty", "error"):
            self._has_data = False
        if state == "busy":                  # the title line: never over the plot
            self.card.busy(text or (UPDATING_TEXT if self._has_data else BUSY_TEXT), who=_WHO)
        else:
            self.card.idle(_WHO)
        if state == "error":
            self._say(text or "Could not draw the chart", "error")
        elif state == "empty":
            self._say(text or self.empty_text, "info")
        elif self._has_data:
            self._unsay()
        else:                                # busy with no chart yet: the message's place says so
            self._say(text or BUSY_TEXT, "info")

    def probe_widgets(self):
        """panel, card, area, chart, and "options" and "caption" when the panel has them."""
        out = {"panel": self, "card": self.card, "area": self.area, "chart": self.chart}
        if self.options is not None:
            out["options"] = self.options
        if self.caption_slot is not None:
            out["caption"] = self.caption_slot
        return out

    def test_state(self):
        """{"state", "text", "variant", "message", "message_kind" (what lies in the chart's place,
        "" when the chart shows), "own_message" (the chart says it itself), "option", "caption",
        "busy" (the card's words), "busy_over_body" (always False)}."""
        card = self.card.test_state()
        return {"state": self.state_name, "text": self.state_text, "variant": self.variant,
                "message": self._message[0], "message_kind": self._message[1],
                "own_message": self._own_message, "option": self.option, "caption": self._caption,
                "busy": card["busy_text"], "busy_over_body": card["busy_over_body"]}


# ---------------------------------------------------------------------------------- form + run

def _field_spec(spec):
    """One field as a dict: from a dict, or from (key, label, kind, values)."""
    if isinstance(spec, dict):
        d = dict(spec)
    else:
        t = tuple(spec) if not isinstance(spec, str) else (spec,)
        d = {"key": t[0]}
        for name, value in zip(("label", "kind", "values"), t[1:]):
            d[name] = value
    d.setdefault("label", str(d["key"]))
    d.setdefault("kind", "entry")
    d.setdefault("values", ())
    return d


class FormRunPanel(Panel):
    """A card holding form rows, readiness lines, Run and Cancel, a progress slot and a result line.

    Guarantee: a field message, any number of readiness lines, a run, its progress, its result and
    its failure change no geometry: the readiness list has `readiness_lines` lines for good, Run
    and Cancel are both there from the start and are only enabled and disabled, and the progress
    slot and the result line have their room before the first run. Run is enabled only when no
    readiness line is an error and nothing runs; Cancel only while something runs.

    Variants: the kinds of its fields, as FormRow: "entry", "combo", "check", "custom".

    `layout="row"` puts the fields, the readiness line, Run and Cancel and the progress bar side by
    side on one line (a form of a field or two over a table that needs the height): no title line
    unless `title` is given, no result line (the owner says the result elsewhere), no progress
    text, and the readiness has one line.
    """

    VARIANTS = FormRow.VARIANTS

    def __init__(self, parent, title="", fields=(), readiness_lines=3, run_text="Run",
                 cancel_text="Cancel", on_run=None, on_cancel=None, on_change=None, label_chars=14,
                 control_chars=20, message_chars=28, layout="column", **kw):
        if layout not in ("column", "row"):
            raise ValueError("FormRunPanel layout %r is not 'column' or 'row'" % (layout,))
        super(FormRunPanel, self).__init__(parent, **kw)
        self.layout = layout
        self.on_run = on_run
        self.on_cancel = on_cancel
        self.on_change = on_change
        wide = layout == "row"
        self.readiness_lines = 1 if wide else max(1, int(readiness_lines))
        self._readiness = []
        self._more = 0
        self._cancelling = False
        self._result = ("", "")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        card = self.card = Card(self, title)
        card.grid(row=0, column=0, sticky="nsew")
        body = card.body
        if wide:
            body.columnconfigure(1, weight=1)
        else:
            body.columnconfigure(0, weight=1)
            body.rowconfigure(5, weight=1)           # what is left stays under the form

        form = self.form = ttk.Frame(body, style="CardBody.TFrame")
        form.grid(row=0, column=0, sticky="w" if wide else "ew")
        if not wide:
            form.columnconfigure(0, weight=1)
        self.rows = {}
        self.field_keys = []
        for r, spec in enumerate(fields):
            d = _field_spec(spec)
            key = d["key"]
            if key in self.rows:
                raise ValueError("FormRunPanel has two fields with the key %r" % (key,))
            row = FormRow(form, d["label"], kind=d["kind"], values=d["values"], control=d.get("control"),
                          label_chars=d.get("label_chars", label_chars),
                          control_chars=d.get("control_chars", control_chars),
                          message_chars=d.get("message_chars", message_chars),
                          on_change=lambda value, k=key: self._changed(k, value))
            if wide:
                row.grid(row=0, column=r, sticky="w", padx=(0, theme.S("m")))
            else:
                row.grid(row=r, column=0, sticky="ew", pady=(0, theme.S("s")))
            if "value" in d:
                row.set(d["value"])
            self.rows[key] = row
            self.field_keys.append(key)

        ready = self.readiness = ttk.Frame(body, style="CardBody.TFrame")
        if wide:
            ready.grid(row=0, column=1, sticky="ew", padx=(theme.S("m"), theme.S("m")))
        else:
            ready.grid(row=1, column=0, sticky="ew", pady=(theme.S("s"), 0))
        ready.columnconfigure(0, weight=1)
        self.readiness_slots = []
        for i in range(self.readiness_lines):
            slot = Slot(ready, lines=1)
            slot.grid(row=i, column=0, sticky="ew")
            self.readiness_slots.append(slot)

        buttons = self.buttons = ttk.Frame(body, style="CardBody.TFrame")
        if wide:
            buttons.grid(row=0, column=2, sticky="e")
        else:
            buttons.grid(row=2, column=0, sticky="w", pady=(theme.S("m"), 0))
        self.run_button = ttk.Button(buttons, text=run_text, style="Accent.TButton", width=-8,
                                     command=self.run)
        self.run_button.pack(side="left")
        self.cancel_button = ttk.Button(buttons, text=cancel_text, width=-8, command=self.cancel)
        self.cancel_button.pack(side="left", padx=(theme.S("m"), 0))

        self.progress = ProgressSlot(body, variant="bar" if wide else "bar+text")
        self.result_slot = Slot(body, lines=1)
        if wide:
            self.progress.grid(row=0, column=3, sticky="e", padx=(theme.S("m"), 0))
        else:
            self.progress.grid(row=3, column=0, sticky="ew", pady=(theme.S("m"), 0))
            self.result_slot.grid(row=4, column=0, sticky="ew", pady=(theme.S("s"), 0))
        self._show_state("empty", None)

    # ------------------------------------------------------------------ fields

    def _changed(self, key, value):
        if self.on_change is not None:
            self.on_change(key, value)

    def values(self):
        """{key: value} of every field (a text, or True/False of a check)."""
        return dict((key, self.rows[key].get()) for key in self.field_keys)

    def set_values(self, values):
        """Set the fields named in `values` without calling `on_change`."""
        for key, value in values.items():
            self.rows[key].set(value)

    def set_field_message(self, key, text, kind="error"):
        """Say something about one field in its row's own message slot ("" takes it away)."""
        self.rows[key].set_message(text, kind)

    # ------------------------------------------------------------------ readiness

    def set_readiness(self, items):
        """What stands between the form and a run: `(kind, text)` pairs, kind "ok", "warn" or
        "error". They fill the readiness lines; more of them than lines end in "+N more: ..." on
        the last line, coloured as the worst of what it folds. An "error" disables Run."""
        self._readiness = [(str(kind), str(text)) for kind, text in items]
        texts = [_MARK.get(kind, "") + text for kind, text in self._readiness]
        lines, self._more = fold_lines(texts, self.readiness_lines)
        kinds = [kind for kind, _text in self._readiness]
        if self._more:
            folded = kinds[len(lines) - 1:]
            kinds = kinds[:len(lines) - 1] + [max(folded, key=lambda k: _WORST.get(k, 0))]
        for i, slot in enumerate(self.readiness_slots):
            if i < len(lines):
                slot.show(lines[i], kinds[i] if kinds[i] in _WORST else "info")
            else:
                slot.clear()
        self._sync_buttons()

    @property
    def ready(self):
        """Whether a run may start: no readiness line is an error."""
        return not any(kind == "error" for kind, _text in self._readiness)

    # ------------------------------------------------------------------ run

    def _sync_buttons(self):
        busy = self.state_name == "busy"
        self.run_button.state(["!disabled"] if (self.ready and not busy) else ["disabled"])
        self.cancel_button.state(["!disabled"] if (busy and not self._cancelling) else ["disabled"])

    def run(self):
        """What the Run button does: when ready and nothing runs, show "busy" and call
        `on_run(values)`. The owner ends the run with `set_state("loaded" | "error" | "empty")`.
        Returns whether a run started."""
        if self.state_name == "busy" or not self.ready:
            return False
        values = self.values()
        self.set_state("busy")
        if self.on_run is not None:
            try:
                self.on_run(values)
            except Exception as exc:
                self.set_state("error", "Could not start: %s" % (exc,))
                raise
        return True

    def cancel(self):
        """What the Cancel button does: while something runs, call `on_cancel()` once and wait for
        the owner to end the run. Returns whether it asked."""
        if self.state_name != "busy" or self._cancelling:
            return False
        self._cancelling = True
        self.progress.start("Cancelling...")
        self._sync_buttons()
        if self.on_cancel is not None:
            self.on_cancel()
        return True

    def set_progress(self, fraction, text=None):
        """How far the run is: `fraction` in 0..1 (None: not known). Ignored when nothing runs or
        a cancel was asked, so a late report never starts the bar again. Returns whether shown."""
        if self.state_name != "busy" or self._cancelling:
            return False
        self.progress.set(fraction, text)
        return True

    def set_result(self, text, kind="ok"):
        """The result line under the progress slot ("" empties it)."""
        self._result = (text or "", kind if text else "")
        if text:
            self.result_slot.show(text, kind)
        else:
            self.result_slot.clear()

    def _show_state(self, state, text):
        self._cancelling = False
        if state == "busy":
            self.progress.start(text or "Running...")
            self.set_result("")
        else:
            self.progress.stop("")
            if state == "loaded":
                self.set_result(text or "Done", "ok")
            elif state == "error":
                self.set_result(text or "Failed", "error")
            else:
                self.set_result(text or "", "muted")
        for key in self.field_keys:
            self.rows[key].set_enabled(state != "busy")
        self._sync_buttons()

    def probe_widgets(self):
        """panel, card, form, "row:<key>" per field, readiness, "readiness:<i>" per line, buttons,
        run, cancel, progress, result."""
        out = {"panel": self, "card": self.card, "form": self.form, "readiness": self.readiness,
               "buttons": self.buttons, "run": self.run_button, "cancel": self.cancel_button,
               "progress": self.progress, "result": self.result_slot}
        for key in self.field_keys:
            out["row:%s" % (key,)] = self.rows[key]
        for i, slot in enumerate(self.readiness_slots):
            out["readiness:%d" % i] = slot
        return out

    def test_state(self):
        """{"state", "text", "ready", "run_enabled", "cancel_enabled", "cancelling", "values",
        "readiness" (every pair given), "readiness_shown" (the whole text of each line),
        "readiness_more" (how many the last line folds), "progress_active", "progress_fraction",
        "progress_text", "result", "result_kind", "messages" ({key: message} of the fields that
        have one)}."""
        prog = self.progress
        messages = {}
        for key in self.field_keys:
            text = self.rows[key].message_slot.text
            if text:
                messages[key] = text
        return {"state": self.state_name, "text": self.state_text, "ready": self.ready,
                "run_enabled": not self.run_button.instate(["disabled"]),
                "cancel_enabled": not self.cancel_button.instate(["disabled"]),
                "cancelling": self._cancelling, "values": self.values(),
                "readiness": list(self._readiness),
                "readiness_shown": [slot.text for slot in self.readiness_slots],
                "readiness_more": self._more, "progress_active": prog.active,
                "progress_fraction": prog.test_state()["fraction"],
                "progress_text": prog.test_state()["text"],
                "result": self._result[0], "result_kind": self._result[1], "messages": messages}


# ------------------------------------------------------------------------------ master + detail

class MasterDetailPanel(Panel):
    """A list in a card beside a detail card, in a splitter.

    Guarantee: the sash stands at `fraction` until the user drags it, whatever the list and the
    detail hold; the detail has exactly `detail_lines` rows of a fixed label column and a value
    cut in the middle, so a selection, a long value or more pairs than rows change no geometry;
    "Select an item" lies over the detail body while nothing is selected.

    Variants: "plain" (one current item), "checkable" (a box per item): the list's; `orient`
    "horizontal" (side by side) or "vertical".
    """

    VARIANTS = ("plain", "checkable")

    def __init__(self, parent, title="", detail_title="Details", detail_lines=6, list_variant="plain",
                 height_rows=12, fraction=0.4, orient="horizontal", on_select=None, name=None,
                 settings=None, on_checked=None, list_chars=28, label_chars=14, value_chars=28,
                 placeholder="Filter", empty_text="No items yet", detail_empty_text="Select an item",
                 timers=None, **kw):
        if list_variant not in self.VARIANTS:
            raise ValueError("MasterDetailPanel list_variant %r is not one of %s"
                             % (list_variant, ", ".join(self.VARIANTS)))
        super(MasterDetailPanel, self).__init__(parent, **kw)
        self.variant = list_variant
        self.on_select = on_select
        self.empty_text = empty_text
        self.detail_empty_text = detail_empty_text
        self.detail_lines = max(1, int(detail_lines))
        self._n_items = 0
        self._detail = []
        self._detail_more = 0
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        split = self.splitter = Splitter(self, orient=orient, name=name, settings=settings,
                                         default=(float(fraction),))
        split.grid(row=0, column=0, sticky="nsew")

        card = self.list_card = Card(split, title)
        card.body.columnconfigure(0, weight=1)
        card.body.rowconfigure(0, weight=1)
        area = self.list_area = ttk.Frame(card.body, style="CardBody.TFrame")
        area.grid(row=0, column=0, sticky="nsew")
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        self.list = SearchList(area, variant=list_variant, height_rows=height_rows,
                               width_chars=list_chars, placeholder=placeholder,
                               on_current=self._on_current, on_checked=on_checked,
                               timers=timers,      # a tab's Debouncer: the shell waits for the filter
                               style="CardBody.TFrame")
        self.list.grid(row=0, column=0, sticky="nsew")
        self.list_empty = EmptyState(area, empty_text)

        card = self.detail_card = Card(split, detail_title)
        card.body.columnconfigure(0, weight=1)
        card.body.rowconfigure(0, weight=1)
        area = self.detail_area = ttk.Frame(card.body, style="CardBody.TFrame")
        area.grid(row=0, column=0, sticky="nsew")
        area.columnconfigure(1, weight=1)
        area.rowconfigure(self.detail_lines, weight=1)     # the rows stay at the top
        self.detail_labels, self.detail_values = [], []
        for i in range(self.detail_lines):
            label = FixedLabel(area, label_chars, kind="muted")
            label.grid(row=i, column=0, sticky="w", padx=(0, theme.S("m")), pady=(0, theme.S("xs")))
            value = FixedLabel(area, value_chars, where="middle")
            value.grid(row=i, column=1, sticky="ew", pady=(0, theme.S("xs")))
            self.detail_labels.append(label)
            self.detail_values.append(value)
        self.detail_empty = EmptyState(area, detail_empty_text)

        split.add(self.list_card, weight=1)
        split.add(self.detail_card, weight=1)
        self.detail_empty.show()
        self._show_state("empty", None)

    # ------------------------------------------------------------------ the list

    def set_items(self, items, keep_state=True):
        """The list's items, `(key, label)` or `(key, label, extra)`. The panel is "loaded", or
        "empty" without items; the detail is cleared when its item is gone. Nothing moves."""
        items = list(items)
        self._n_items = len(items)
        self.list.set_items(items, keep_state=keep_state)
        if self.list.current is None:
            self.clear_detail()
        self.set_state("loaded" if items else "empty")

    def _on_current(self, key):
        if key is None:
            self.clear_detail()
        if self.on_select is not None:
            self.on_select(key)

    @property
    def current(self):
        """The key of the current item (None: none)."""
        return self.list.current

    def select(self, key, notify=True):
        """Make `key` the current item, as a click does; `on_select(key)` is called with `notify`."""
        self.list.set_current(key, notify=notify)

    # ------------------------------------------------------------------ the detail

    def set_detail(self, pairs):
        """The detail of the current item: `(label, value)` pairs in the fixed rows. More pairs
        than rows end in a last row "+N more" whose value names what is left; a long value is cut
        in the middle with the whole of it in its tooltip. Nothing moves."""
        self._detail = [(str(label), "" if value is None else str(value)) for label, value in pairs]
        room = self.detail_lines
        shown, self._detail_more = self._detail, 0
        if len(shown) > room:
            rest = shown[room - 1:]
            self._detail_more = len(rest)
            shown = shown[:room - 1] + [(MORE % len(rest), "; ".join("%s: %s" % p for p in rest))]
        for i in range(room):
            label, value = shown[i] if i < len(shown) else ("", "")
            self.detail_labels[i].set(label)
            self.detail_values[i].set(value)
        self.detail_empty.hide()

    def clear_detail(self, text=None):
        """Empty the detail rows and lay "Select an item" (or `text`) over them."""
        self._detail, self._detail_more = [], 0
        for label, value in zip(self.detail_labels, self.detail_values):
            label.set("")
            value.set("")
        self.detail_empty.show(text or self.detail_empty_text, detail="", kind="muted")

    def _show_state(self, state, text):
        if state == "busy":
            self.list_card.busy(text or LOADING_TEXT, who=_WHO)
        else:
            self.list_card.idle(_WHO)
        _cover(self.list_empty, state, text, self._n_items > 0, self.empty_text,
               "Could not load the list", LOADING_TEXT)
        if state in ("empty", "error"):
            self.clear_detail()

    def probe_widgets(self):
        """panel, splitter, list_card, list_area, list, list_entry, list_tree, detail_card,
        detail_area, and "detail_label:<i>" and "detail_value:<i>" per detail row."""
        out = {"panel": self, "splitter": self.splitter, "list_card": self.list_card,
               "list_area": self.list_area, "list": self.list, "list_entry": self.list.entry,
               "list_tree": self.list.tree, "detail_card": self.detail_card,
               "detail_area": self.detail_area}
        for i in range(self.detail_lines):
            out["detail_label:%d" % i] = self.detail_labels[i]
            out["detail_value:%d" % i] = self.detail_values[i]
        return out

    def test_state(self):
        """{"state", "text", "variant", "items" (how many), "current", "detail" (every pair given),
        "detail_shown" (the whole label and value of each row), "detail_more" (how many the last
        row folds), "detail_empty" (the words lie over the detail), "list_empty", "busy",
        "fractions" (the sash)}."""
        return {"state": self.state_name, "text": self.state_text, "variant": self.variant,
                "items": self._n_items, "current": self.list.current, "detail": list(self._detail),
                "detail_shown": [(a.text, b.text) for a, b in zip(self.detail_labels, self.detail_values)],
                "detail_more": self._detail_more, "detail_empty": self.detail_empty.shown,
                "list_empty": self.list_empty.shown, "busy": self.list_card.busy_text(),
                "fractions": self.splitter.fractions()}


# -------------------------------------------------------------------------------- result pages

class ResultPages(Panel):
    """Page buttons over a stack of pages that share one area, and fixed summary lines under it.

    Guarantee: every page is placed over the same area when the panel is made and a switch only
    raises one of them, so no page, no button and no summary line ever changes its box; the button
    rows and the `summary_lines` summary lines have their height from the start. A page's content
    never resizes the stack.

    Variants: "wrap" (the buttons take up to `rows` reserved rows).
    """

    VARIANTS = ("wrap",)

    def __init__(self, parent, pages, summary_lines=2, rows=1, on_page=None,
                 empty_text="No results yet", stack_size=AREA_ASK, **kw):
        super(ResultPages, self).__init__(parent, **kw)
        options = [(p, p) if isinstance(p, str) else (p[0], str(p[1])) for p in pages]
        if not options:
            raise ValueError("ResultPages needs at least one page")
        self.on_page = on_page
        self.empty_text = empty_text
        self.page_keys = [key for key, _title in options]
        self.summary_lines = max(0, int(summary_lines))
        self._has_data = False
        self._summary = ([], "info")
        self._page_summary = {}
        self._more = 0
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.segmented = Segmented(self, options, variant="wrap", rows=max(1, int(rows)),
                                   on_change=self._pressed)
        self.segmented.grid(row=0, column=0, sticky="ew", pady=(0, theme.S("s")))
        stack = self.stack = ttk.Frame(self, width=theme.P(stack_size[0]), height=theme.P(stack_size[1]))
        stack.grid(row=1, column=0, sticky="nsew")
        self._pages = {}
        for key in self.page_keys:
            page = ttk.Frame(stack)
            page.place(x=0, y=0, relwidth=1.0, relheight=1.0)     # all over one area, for good
            self._pages[key] = page
        self.empty = EmptyState(stack, empty_text)
        self.summary_slots = []
        for i in range(self.summary_lines):
            slot = Slot(self, lines=1)
            slot.grid(row=2 + i, column=0, sticky="ew", pady=(theme.S("s") if i == 0 else 0, 0))
            self.summary_slots.append(slot)
        self._current = self.page_keys[0]
        self._raise(self._current)
        self._show_state("empty", None)

    # ------------------------------------------------------------------ pages

    def page(self, key):
        """The frame of one page: build the page's content in it."""
        return self._pages[key]

    @property
    def current(self):
        """The key of the page shown."""
        return self._current

    def _raise(self, key):
        page = self._pages[key]
        page.tk.call("raise", page._w)
        if self.empty.shown:                         # the words stay over whatever page is up
            self.empty.tk.call("raise", self.empty._w)

    def show(self, key, notify=False):
        """Show one page: it is raised in place, nothing is mapped or unmapped. `on_page(key)` is
        called only with `notify` (a press of its button does that)."""
        if key not in self._pages:
            raise KeyError("ResultPages has no page %r" % (key,))
        self._current = key
        self.segmented.set(key)
        self._raise(key)
        self._show_summary()
        if notify and self.on_page is not None:
            self.on_page(key)

    def _pressed(self, key):
        self.show(key, notify=True)

    # ------------------------------------------------------------------ summary

    @staticmethod
    def _lines(lines):
        if lines is None:
            return []
        return [lines] if isinstance(lines, str) else [str(s) for s in lines]

    def set_summary(self, lines, kind="info"):
        """The summary of every page that has none of its own: a text or a list of texts in the
        fixed summary lines. More texts than lines end in "+N more: ..." on the last line."""
        self._summary = (self._lines(lines), kind)
        self._show_summary()

    def set_page_summary(self, key, lines, kind="info"):
        """The summary shown while page `key` is (None: that page shows the general one again)."""
        if key not in self._pages:
            raise KeyError("ResultPages has no page %r" % (key,))
        if lines is None:
            self._page_summary.pop(key, None)
        else:
            self._page_summary[key] = (self._lines(lines), kind)
        self._show_summary()

    def _show_summary(self):
        texts, kind = self._page_summary.get(self._current, self._summary)
        lines, self._more = fold_lines(texts, self.summary_lines)
        for i, slot in enumerate(self.summary_slots):
            if i == 0 and self.state_name == "busy":             # the busy words: first line
                slot.show(self.state_text or (UPDATING_TEXT if self._has_data else BUSY_TEXT), "busy")
            elif i < len(lines):
                slot.show(lines[i], kind)
            else:
                slot.clear()

    def _show_state(self, state, text):
        if state == "loaded":
            self._has_data = True
        elif state in ("empty", "error"):
            self._has_data = False
        _cover(self.empty, state, text, self._has_data, self.empty_text, "Could not make the results")
        self._show_summary()

    def probe_widgets(self):
        """panel, segmented, stack, "page:<key>" per page, "summary:<i>" per summary line."""
        out = {"panel": self, "segmented": self.segmented, "stack": self.stack}
        for key in self.page_keys:
            out["page:%s" % (key,)] = self._pages[key]
        for i, slot in enumerate(self.summary_slots):
            out["summary:%d" % i] = slot
        return out

    def test_state(self):
        """{"state", "text", "current", "pages" (keys), "summary" (the texts given for the page
        shown), "summary_shown" (the whole text of each line), "summary_more" (how many the last
        line folds), "empty_shown", "empty_text"}."""
        return {"state": self.state_name, "text": self.state_text, "current": self._current,
                "pages": list(self.page_keys),
                "summary": list(self._page_summary.get(self._current, self._summary)[0]),
                "summary_shown": [slot.text for slot in self.summary_slots],
                "summary_more": self._more, "empty_shown": self.empty.shown,
                "empty_text": self.empty.text_label.text}
