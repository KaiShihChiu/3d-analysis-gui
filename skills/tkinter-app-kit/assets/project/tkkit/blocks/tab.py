"""A tab that draws whenever its data changes draws while nobody sees it, twice in one Tk pass when
two results arrive together, and on a tab the user has already left. TabBase draws only when shown.

    class Overview(TabBase):
        name, title = "overview", "Overview"

        def build(self):                       # once: make the widgets in self.frame
            self.panel = ChartPanel(self.frame, title="Trend")
            self.panel.pack(fill="both", expand=True)

        def on_context(self, ctx, changed):    # the context changed (only ever called while shown)
            self.submit(load, ctx["source"], view="load", on_done=self.loaded)

        def loaded(self, data):                # a job's result: keep it, ask for a draw
            self.data = data
            self.mark_stale()

        def redraw(self):                      # runs when the tab is shown, one draw per Tk pass
            self.panel.chart.set_data(self.data)

        def probe_widgets(self):
            return dict(self.panel.probe_widgets(), frame=self.frame)

Lifecycle, driven by the shell: the tab object is made cheaply; `build()` runs once, the first time
the tab is shown or in an idle slot before that; `redraw()` when the tab is first shown and after
each `mark_stale()` since; `on_show()` / `on_hide()` on each switch. A change
that arrives while the tab is hidden costs nothing: `mark_stale()` only sets a flag, a context
change is only remembered; both are acted on when the tab is next shown. Hiding a tab never cancels
its jobs: their callbacks still arrive and update the tab's data.

No file, database or number work belongs in any method here: it goes through `self.submit(...)`,
whose key is prefixed with the tab's name, so only the latest request of a view is answered.

`park_when_hidden`: the shell keeps a tab it has shown mapped under the shown one, so that switching
back only raises a frame (mapping a frame again costs about 0.5 ms per mapped descendant). The price:
a covered but mapped frame is still displayed by Tk. Measured in the application the kit came from,
a covered frame of 2,000 canvas items paid 37 ms of display, and the stall under running jobs was
worse with the stack while the switch was cheaper. A tab heavy with canvas items sets
`park_when_hidden = True`: it is unmapped when hidden (costs nothing then) and mapped again when
shown (the switch to it pays the mapping). Measure both the switch and the stall before choosing.
"""
import time

from tkkit import theme
from tkkit.runtime.debounce import Debouncer

# A chart draw that starts less than this after another one ended is in the same Tk pass: it waits
# for the next pass, so that Tk paints and runs its timers between two draws. Two draws back to back
# held the Tk thread twice as long as either alone.
DRAW_GAP_S = 0.004

SHORT = "short"
TALL = "tall"


class TabBase(object):
    """What every tab of the shell is.

    Guarantees: `build()` runs once; `redraw()` and `on_context()` never run while the tab is
    hidden (they run once when it is next shown, with everything it missed); at most one draw
    given to `draw_turn` runs per Tk pass; `destroy()` leaves no timer of the tab behind.

    Variants: a stacked tab (the default: stays mapped under the shown one, the switch is a raise)
    and a parked tab (`park_when_hidden = True`: unmapped while hidden, see the module text).
    """

    name = "tab"
    title = "Tab"
    park_when_hidden = False
    # A tab lower than this many REAL pixels is "short" (see size_class). Not a scaled length: 800
    # design pixels are 1000 real ones at 125 %, where a tab may be 915 px high, and the fold would
    # then also happen on the large window. Take the number from the tab heights a walk measures at
    # the smallest and at the usual window size, and write both heights beside it.
    fold_height_px = None           # None: theme.SIZE["fold_h"]

    VARIANTS = ("stacked", "parked")

    def __init__(self, shell, name=None, title=None):
        spec = getattr(shell, "making", None)
        self.shell = shell
        self.name = name or (spec.name if spec is not None else type(self).name)
        self.title = title or (spec.title if spec is not None else type(self).title)
        self.frame = shell.tab_frame(self.name)
        self.built = False
        self.visible = False
        self.stale = True               # nothing is drawn yet: the first show draws
        self.build_ms = 0.0
        self.draw_count = 0
        self.context_count = 0
        self._missed = set()
        self._unsubs = []
        self._size_class = None
        self.timers = Debouncer(self.frame, on_hold=lambda n: shell.hold(self.key(n)),
                                on_release=lambda n: shell.release(self.key(n)))

    # ------------------------------------------------------------------ for subclasses

    def build(self):
        """Create the widgets into `self.frame`. Called once."""

    def redraw(self):
        """Draw from the data the tab holds. Called only while the tab is shown, through
        `draw_turn`: once when the tab is first shown, then after each `mark_stale()`."""

    def on_show(self):
        """The tab was just shown (after any missed context change and redraw were asked)."""

    def on_hide(self):
        """The tab was just hidden. Its jobs go on."""

    def on_context(self, ctx, changed):
        """The shell's context changed: `ctx` is the whole context (a dict), `changed` the names
        that changed ("*": everything). Called at once when the tab is shown, else once when it is
        next shown with every name it missed. Cheap: submit jobs, keep the old drawing until they
        answer. By default the tab asks for a redraw."""
        self.mark_stale()

    def on_size_class(self, size_class):
        """The tab's height crossed `fold_height_px`: "short" or "tall". Fold or unfold here; this
        is the only thing that may fold a part of a tab, never the data."""

    def probe_widgets(self):
        """name -> widget: the containers whose geometry must not move between the tab's states
        (empty, busy, loaded, error). The layout check and the walk read this."""
        return {"frame": self.frame}

    def charts(self):
        """name -> chart: the charts of the tab, for the chart rules of a walk. By default every
        probe widget that has `layout()` (a chart of tkkit.plot) under its probe name, and the
        `chart` of a probe that is a panel holding one as "<probe>.chart". Each chart is given
        once: a tab that names a panel and the panel's own probes (its chart among them) gets the
        chart under the chart's probe name. A tab with charts elsewhere overrides this."""
        probes = self.probe_widgets()
        out = dict((name, widget) for name, widget in probes.items()
                   if callable(getattr(widget, "layout", None)))
        given = set(id(chart) for chart in out.values())
        for name, widget in probes.items():
            chart = getattr(widget, "chart", None)
            if (name not in out and chart is not None and id(chart) not in given
                    and callable(getattr(chart, "layout", None))):
                out.setdefault(name + ".chart", chart)
                given.add(id(chart))
        return out

    @property
    def dialogs(self):
        """The shell's dialog service (`tkkit.blocks.dialogs.Dialogs`): every question, file
        choice and window of the tab goes through it, never through tkinter.messagebox or
        filedialog, so a test answers it and no window is made."""
        return self.shell.dialogs

    # ------------------------------------------------------------------ staleness

    def mark_stale(self):
        """The tab's drawing no longer matches its data. Shown: `redraw()` runs in its draw turn.
        Hidden: nothing happens now; it redraws when it is next shown."""
        if self.visible and self.built:
            self.draw_turn("redraw", self._redraw)
        else:
            self.stale = True

    def _redraw(self):
        self.stale = False
        self.draw_count += 1
        self.redraw()

    def draw_turn(self, name, fn):
        """Run a draw `fn` now, or, when a draw of any tab ended just now (the same Tk pass), in
        the next pass (the latest `fn` of `name` wins). Returns True when it ran now."""
        shell = self.shell
        if time.perf_counter() - float(getattr(shell, "drawn_at", -1.0)) < DRAW_GAP_S:
            self.timers.call(name, 1, lambda: self.draw_turn(name, fn))
            return False
        try:
            fn()
        finally:
            shell.drawn_at = time.perf_counter()
        return True

    # ------------------------------------------------------------------ helpers

    def key(self, view):
        """The job or timer key of one of the tab's views: "<tab>.<view>"."""
        return "%s.%s" % (self.name, view)

    def submit(self, fn, *args, **kwargs):
        """Submit a job to the shell's JobManager. `view="load"` keys it "<tab>.load", so a newer
        request of the same view supersedes it. Other keywords as JobManager.submit."""
        view = kwargs.pop("view", None)
        if view is not None:
            kwargs["key"] = self.key(view)
        return self.shell.jobs.submit(fn, *args, **kwargs)

    def debounce(self, name, ms, fn):
        """Call `fn` once, `ms` after the last call with this name. `shell.wait_idle` waits for it."""
        self.timers.call(name, ms, fn)

    def subscribe(self, topic, fn):
        """Subscribe to a topic of the shell's bus until the tab is destroyed."""
        self._unsubs.append(self.shell.bus.subscribe(topic, fn))

    def when_ready(self, fn):
        """Call `fn` once the application is ready (its project or data is open): at once when it
        already is. A tab built before the application's data is open reads it through this."""
        self.shell.when_ready(fn)

    def status(self, text, kind=None):
        """A line in the status bar: a sentence ("info" unless `kind` says otherwise) or the
        `(text, kind)` pair of `tkkit.widgets.words.status`, which keeps a neutral sentence neutral."""
        self.shell.set_status(text, kind)

    def size_class(self):
        """"short" when the tab's frame is lower than `fold_height_px` real pixels, else "tall";
        None before the frame has a size."""
        h = self.frame.winfo_height()
        if h <= 1:
            return None
        limit = self.fold_height_px if self.fold_height_px is not None else theme.SIZE["fold_h"]
        return SHORT if h < limit else TALL

    # ------------------------------------------------------------------ driven by the shell

    def do_build(self):
        """The shell's call: build once, timed."""
        if self.built:
            return
        t0 = time.perf_counter()
        self.built = True
        self.build()
        self.frame.bind("<Configure>", self._on_frame_size, add="+")
        self.build_ms = (time.perf_counter() - t0) * 1000.0

    def do_show(self):
        """The shell's call: the tab is shown now. Missed context changes and a stale drawing are
        acted on, then `on_show()`."""
        self.visible = True
        if self._missed:
            changed, self._missed = frozenset(self._missed), set()
            self._context(changed)
        if self.stale:
            self.stale = False
            self.draw_turn("redraw", self._redraw)
        self._check_size_class()
        self.on_show()

    def do_hide(self):
        """The shell's call: the tab is hidden now."""
        self.visible = False
        self.on_hide()

    def do_context(self, changed):
        """The shell's call: the context changed. Shown: `on_context` now; hidden: remembered."""
        if self.visible and self.built:
            self._context(frozenset(changed))
        else:
            self._missed |= set(changed)

    def _context(self, changed):
        self.context_count += 1
        self.on_context(self.shell.context, changed)

    def _on_frame_size(self, event=None):
        if event is not None and event.widget is self.frame and self.visible:
            self._check_size_class()

    def _check_size_class(self):
        cls = self.size_class()
        if cls is not None and cls != self._size_class:
            self._size_class = cls
            self.on_size_class(cls)

    def destroy(self):
        """Cancel the tab's timers and subscriptions (the shell's close calls it)."""
        self.timers.cancel_all()
        for unsub in self._unsubs:
            unsub()
        self._unsubs = []

    # ------------------------------------------------------------------ the test hook

    def test_state(self):
        """{"name", "built", "visible", "stale", "draw_count", "context_count", "size_class",
        "parked" (park_when_hidden), "mapped" (the frame is mapped)}: constant cost. A tab adds
        what a test may read of it (`state = super().test_state(); state["rows"] = ...`), counts
        and names, never the rows themselves; the shell's test_state() holds it under the tab's
        name."""
        return {"name": self.name, "built": self.built, "visible": self.visible, "stale": self.stale,
                "draw_count": self.draw_count, "context_count": self.context_count,
                "size_class": self._size_class, "parked": bool(self.park_when_hidden),
                "mapped": bool(self.frame.winfo_ismapped())}

    def test_action(self, action, **kw):
        """A named user action for tests and walks: calls the method `act_<action>(**kw)`. A step
        of a walk reaches it through the shell, as a callable step (the shell does not expose its
        tabs as attributes: a tab's name could be one of its own):

            {"tab": "table", "call": lambda app: app.tab("table").test_action("load"), "state": "loaded"}
        """
        fn = getattr(self, "act_" + action, None)
        if fn is None:
            raise KeyError("%s has no action %r (it has: %s)" % (
                self.name, action, ", ".join(sorted(a[4:] for a in dir(self) if a.startswith("act_")))))
        return fn(**kw)
