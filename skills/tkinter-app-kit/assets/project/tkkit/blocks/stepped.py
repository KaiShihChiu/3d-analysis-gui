"""A sequence of five steps laid out as five pages of controls shows forty-five controls at once and
leaves a fifth of the window to the picture; a batch whose form, run button and result table are made
as the run goes moves the window every time it ends. The two panels here are the compositions that
fixed both: the first shows one step's controls at a time beside a main object whose box never
changes, the second is a form with Run and Cancel over a table of what happened to each item.

    SteppedPanel    a StepBar, a StepPane and a main object area (an ImageView, a chart, ...)
    BatchPanel      a form with Run, Cancel and progress, and a BatchTable under it

    panel = SteppedPanel(parent, [("load", "Load"), ("find", "Find"), ("check", "Check")],
                         main=lambda area: ImageView(area, variant="profiles"))
    panel.grid(row=0, column=0, sticky="nsew")
    ttk.Button(panel.page("find"), text="Find").grid(row=0, column=0)   # a step's controls
    panel.show("find")                                  # the bar, the heading and the page follow
    panel.finish("load", "image.tif, 2000 x 2000")      # the step is done; its line says what it made
    panel.main.set_image(array)

    batch = BatchPanel(parent, "Batch", fields=[("folder", "Folder")], on_run=start, on_cancel=stop,
                       on_rerun=run_again)
    batch.set_progress(0.4, "4 of 10")
    batch.set_result(result, seconds=8.4)               # the state becomes "loaded"

The contract is the panels' (`tkkit.blocks.panels.Panel`): `STATES`, `set_state(state, text=None)`,
`probe_widgets()`, `test_state()`; no state and no step changes the place or the size of anything
in `probe_widgets()`. In a SteppedPanel the main object's area asks for a size of its own and keeps
it, so what a step does in the pane (a longer summary, more controls than the room, a message) never
moves the picture; a state is the main object's own (`set_state` of an ImageView), or an EmptyState
over the area for a main object without one.

Variants: SteppedPanel "side" (the pane left of the main object), "below" (under it); BatchPanel
"plain" and "detail": the BatchTable's.
"""
from tkinter import ttk

from tkkit import theme
from tkkit.blocks.panels import BUSY_TEXT, FormRunPanel, Panel, _cover
from tkkit.widgets.batchtable import BatchTable
from tkkit.widgets.emptystate import EmptyState
from tkkit.widgets.fixedlabel import FixedLabel
from tkkit.widgets.stepbar import StepBar, StepPane

__all__ = ["SteppedPanel", "BatchPanel"]


class SteppedPanel(Panel):
    """A step bar on top, the pane of the current step, and the main object of the work.

    Guarantee: the bar, the pane, the main area and the note line keep their boxes through every
    step (`show`, `finish`, `set_step_state`) and every state; the main area is as large as the
    window allows and asks for `main_size` px at 96 dpi when it has the choice. A step cannot be
    shown while it is disabled (its reason is in the bar's tooltip).

    Variants: "side", "below": where the pane stands against the main object.
    """

    VARIANTS = ("side", "below")

    def __init__(self, parent, steps, variant="side", main=None, main_size=None, room=None,
                 on_step=None, on_back=None, bar_variant="labelled", empty_text="Nothing to show yet",
                 note_chars=40, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("SteppedPanel variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        super(SteppedPanel, self).__init__(parent, **kw)
        self.variant = variant
        self.on_step = on_step
        self.on_back = on_back
        self.empty_text = empty_text
        self._has_data = False
        self._note = ""
        t = theme
        size = main_size or (t.SIZE["image_w"], t.SIZE["image_h"])
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.bar = StepBar(self, steps, variant=bar_variant, on_step=self._bar_pressed)
        self.bar.grid(row=0, column=0, sticky="w", pady=(0, t.S("m")))
        body = self.body = ttk.Frame(self, style=t.frame_style(t.surface_of(self)))
        body.grid(row=1, column=0, sticky="nsew")

        side = ttk.Frame(body, style=t.frame_style(t.surface_of(self)))
        self.side = side
        pane_args = {} if room is None else {"room": room}
        self.pane = StepPane(side, steps, on_back=self._pane_back, **pane_args)
        self.pane.grid(row=0, column=0, sticky="nw")
        self.note = FixedLabel(side, note_chars, kind="muted", on=t.surface_of(self))
        self.note.grid(row=1, column=0, sticky="ew", pady=(t.S("s"), 0))

        area = self.area = ttk.Frame(body, style=t.frame_style(t.surface_of(self)), width=t.P(size[0]),
                                     height=t.P(size[1]))
        area.grid_propagate(False)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        if main is None:
            self.main = None
        elif callable(main):
            self.main = main(area)
            self.main.grid(row=0, column=0, sticky="nsew")
        else:
            raise TypeError("SteppedPanel main= is None or a factory(parent), not %r" % (main,))
        self._own_state = self.main is not None and callable(getattr(self.main, "set_state", None))
        self.empty = None if self._own_state else EmptyState(area, empty_text)

        if variant == "side":
            body.columnconfigure(1, weight=1)
            body.rowconfigure(0, weight=1)
            side.grid(row=0, column=0, sticky="nw", padx=(0, t.S("l")))
            area.grid(row=0, column=1, sticky="nsew")
        else:
            body.columnconfigure(0, weight=1)
            body.rowconfigure(0, weight=1)
            area.grid(row=0, column=0, sticky="nsew")
            side.grid(row=1, column=0, sticky="nw", pady=(t.S("m"), 0))
        self.show(self.bar.current)
        self._show_state("empty", None)

    # ------------------------------------------------------------------ steps

    @property
    def step_keys(self):
        return self.bar.step_keys

    @property
    def current(self):
        """The key of the step shown."""
        return self.bar.current

    def page(self, key):
        """The frame of one step: build its controls in it."""
        return self.pane.page(key)

    def show(self, key):
        """Show a step: the bar marks it current, the pane raises its page. Nothing is mapped or
        unmapped, nothing moves. A disabled step raises ValueError (its reason is in `reason`)."""
        if self.bar.step_state(key) == "disabled":
            raise ValueError("step %r is disabled: %s" % (key, self.bar.reason(key)))
        self.bar.set_current(key)
        self.pane.show(key)

    def finish(self, key, summary, kind="ok"):
        """The step is done: the bar shows it so, and its line in the pane says what it made. The page
        shown stays until `show` names the next step."""
        self.bar.set_step_state(key, "done")
        self.pane.set_summary(key, summary, kind)

    def reopen(self, key):
        """A finished step is to be done again: its line goes, the bar shows it available."""
        self.pane.clear_summary(key)
        self.bar.set_step_state(key, "available")

    def set_step_state(self, key, state, reason=""):
        """One step's state in the bar ("disabled" needs its reason)."""
        self.bar.set_step_state(key, state, reason)

    def say(self, text, kind="muted"):
        """A line under the pane (a message of the step, the busy words of a job); "" empties it."""
        self._note = text or ""
        self.note.set(self._note, kind=kind)

    def _bar_pressed(self, key):
        self.pane.show(key)
        if self.on_step is not None:
            self.on_step(key)

    def _pane_back(self, key):
        if self.bar.step_state(key) == "disabled":
            return
        self.bar.set_current(key)
        self.pane.show(key)
        if self.on_back is not None:
            self.on_back(key)
        elif self.on_step is not None:
            self.on_step(key)

    # ------------------------------------------------------------------ states

    def set_data(self, has_data=True):
        """Tell the panel that the main object holds something (an EmptyState over a main object
        without a `set_state` goes away; with one, the object says its own state)."""
        self._has_data = bool(has_data)
        if self.empty is not None:
            _cover(self.empty, self.state_name, self.state_text, self._has_data, self.empty_text,
                   "Could not show the result")

    def _show_state(self, state, text):
        if state == "loaded":
            self._has_data = True
        elif state in ("empty", "error"):
            self._has_data = False
        if self._own_state:
            self.main.set_state(state, text)
        else:
            _cover(self.empty, state, text, self._has_data, self.empty_text, "Could not show the result",
                   BUSY_TEXT)
        if state == "busy":
            self.say(text or BUSY_TEXT, "busy")
        elif self._note and state in ("empty", "loaded", "error"):
            self.say("")

    def probe_widgets(self):
        """panel, bar, side, pane parts ("pane", "heading", "stack", "line:<key>", "page:<key>"),
        note, area, main."""
        out = {"panel": self, "bar": self.bar, "body": self.body, "side": self.side, "note": self.note,
               "area": self.area}
        out.update(self.pane.probe_widgets())
        if self.main is not None:
            out["main"] = self.main
        return out

    def test_state(self):
        """{"state", "text", "variant", "current", "bar" (the bar's test_state), "pane" (the pane's),
        "note", "main_state" (the main object's own, when it has one), "area_size"}."""
        return {"state": self.state_name, "text": self.state_text, "variant": self.variant,
                "current": self.bar.current, "bar": self.bar.test_state(), "pane": self.pane.test_state(),
                "note": self._note,
                "main_state": self.main.test_state().get("state") if self._own_state and
                hasattr(self.main, "test_state") else None,
                "area_size": (self.area.winfo_width(), self.area.winfo_height())}


class BatchPanel(Panel):
    """A form with Run, Cancel and a progress slot, and a table of what happened to each item.

    The form is one compact row (its fields, the readiness line, Run, Cancel and the progress bar)
    and says no result: the result is said once, in the table's summary line. The items table
    keeps at least `BatchTable.MIN_ROWS` rows whatever height the panel gets, and takes the height
    the sub-item table does not need.

    Guarantee: the form (its rows, readiness lines, buttons, progress and result line) and the table
    (summary line, items, sub-items) keep their boxes empty, busy, loaded with any number of items
    and in error. "Run" is enabled only when the form is ready and nothing runs; "Cancel" only while
    something runs; "Run the refused again" only when an item is refused and nothing runs.

    Variants: "plain" and "detail": the BatchTable's (the second adds the table of what an item
    skipped).
    """

    VARIANTS = BatchTable.VARIANTS

    def __init__(self, parent, title="", fields=(), variant="detail", jobs=None, on_run=None,
                 on_cancel=None, on_open=None, on_rerun=None, on_select=None, readiness_lines=2,
                 height_rows=8, detail_rows=4, run_text="Run", table_options=None, form_options=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("BatchPanel variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        super(BatchPanel, self).__init__(parent, **kw)
        self.variant = variant
        self.on_run = on_run
        self.on_cancel = on_cancel
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.form = FormRunPanel(self, title, fields=fields, readiness_lines=readiness_lines,
                                 run_text=run_text, on_run=self._form_run, on_cancel=self._form_cancel,
                                 layout="row", **(form_options or {}))
        self.form.grid(row=0, column=0, sticky="ew", pady=(0, theme.S("m")))
        self.table = BatchTable(self, variant=variant, jobs=jobs, height_rows=height_rows,
                                detail_rows=detail_rows, on_open=on_open, on_rerun=on_rerun,
                                on_select=on_select, **(table_options or {}))
        self.table.grid(row=1, column=0, sticky="nsew")
        self._show_state("empty", None)

    # ------------------------------------------------------------------ the form

    def values(self):
        """{key: value} of the form's fields."""
        return self.form.values()

    def set_readiness(self, items):
        """The readiness lines of the form (see `FormRunPanel.set_readiness`)."""
        self.form.set_readiness(items)

    def _form_run(self, values):
        """The form's Run: the panel is busy (the table says so too), then `on_run(values)`."""
        self.state_name, self.state_text = "busy", ""
        self.table.set_state("busy", "Running...")
        if self.on_run is not None:
            self.on_run(values)

    def _form_cancel(self):
        if self.on_cancel is not None:
            self.on_cancel()

    def run(self):
        """What Run does; returns whether a run started (the panel is "busy" then)."""
        return self.form.run()

    def cancel(self):
        """What Cancel does: the owner ends the run with `set_result`. Returns whether it asked."""
        return self.form.cancel()

    def set_progress(self, fraction, text=None):
        """How far the run is (see `FormRunPanel.set_progress`); also says it in the table's summary."""
        shown = self.form.set_progress(fraction, text)
        if shown and text:
            self.table.set_state("busy", text)
        return shown

    # ------------------------------------------------------------------ the result

    def set_result(self, result, seconds=None):
        """The batch ended: show its `BatchResult` and make the panel "loaded"."""
        self.table.set_result(result, seconds)
        self.set_state("loaded", None)

    def _show_state(self, state, text):
        if state == "loaded":
            self.form.set_state("loaded", text or "Done")
            self.table.set_state("loaded")
            return
        self.form.set_state(state, text)
        self.table.set_state(state, text)

    def probe_widgets(self):
        """panel, form (and its parts as "form.<name>"), table (and its parts as "table.<name>")."""
        out = {"panel": self}
        for name, widget in self.form.probe_widgets().items():
            out["form." + name] = widget
        for name, widget in self.table.probe_widgets().items():
            out["table." + name] = widget
        return out

    def test_state(self):
        """{"state", "text", "variant", "form" (the form's test_state), "table" (the table's)}."""
        return {"state": self.state_name, "text": self.state_text, "variant": self.variant,
                "form": self.form.test_state(), "table": self.table.test_state()}
