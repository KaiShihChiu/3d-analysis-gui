"""A window grown tab by tab ends up with a notebook that maps a whole pane again on every switch
(about 0.5 ms per mapped widget on Tk 8.6: 40 ms for a tab of 80 widgets), hidden tabs that draw, a
job loop nobody owns, and a close that leaves the window's objects alive. AppShell is the window.

    def main():
        root = make_app_root((1280, 800))                  # dpi awareness, root, theme
        shell = AppShell(root, "My application",
                         tabs=[Overview, ("table", "Table", TableTab)],
                         context_fields=[Field("source", "Source", width_chars=24)])
        shell.run()

    if __name__ == "__main__":                            # the process pool starts this module
        main()                                            # again in every worker: keep the guard

What it owns, top to bottom: the menu; the `ContextBar` (the choices every tab obeys); an optional
notice line whose room is reserved from the start (a line inserted above the tabs would move every
tab); the **tab stack**; the `StatusBar` with the notes and the job indicator.

The tab stack. The notebook keeps only the tab strip; its panes stay empty. Each tab's content is
a frame of `tab_stack`, placed over the pane. A tab once shown stays mapped under the shown one, and
a switch raises it: nothing is mapped again (measured for two tabs of 80 labels: 22 ms raised, 45 ms
as panes of a plain notebook; the raise still pays the display of what it uncovers, which is why 80
empty frames came to 4 ms against 40). What follows from frames that stay mapped:
`winfo_viewable` no longer answers "is it on screen", so ask `shell.shows(widget)`; keyboard focus
is kept out of covered tabs; the bus publishes `tab_shown`. A covered frame is still displayed by
Tk: a tab that sets `park_when_hidden` is unmapped while hidden, and `park_hidden_tabs()` unmaps
all of them before a change of every tab's size or style (see tkkit.blocks.tab).

The loop. `after(15)` calls `JobManager.poll(8)`: every job callback runs there, inside a budget.
While the shell lives the GIL switch interval is 0.5 ms (restored at close): with the default 5 ms
a worker thread running Python code makes the Tk thread wait a whole interval around every Tcl
call, and a 10 ms timer arrives 100 to 200 ms late; every stall number of the kit rests on this.

Closing. `close()` runs every step in its own try: the stall report, the tabs, the jobs, every
pending `after` cancelled at the Tcl level (Tk's own timers carry scripts `after_cancel` cannot
take), `destroy`, then every Tcl command tkinter registered is replaced by one that holds nothing
(Tcl holds each callback from C, where the collector does not look: without this every closed
window of a process stays alive with all its data), and the interpreter is released on this thread.

`--stall-report` on the command line (or `stall_report=True`) measures the Tk thread's stalls for
the session and prints the report at close.

The tab strip has no answer of its own for more tabs than fit the window: ttk squeezes the labels.
Keep the titles short and count them at the smallest window size (11 short titles fill 1024 px).

Bus topics: `tab_shown` (name), `context_changed` (changed, context), `ready`, `status` (text,
kind) which the shell shows; an application adds its own.
"""
import gc
import sys
import time
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.runtime import background, tkthread
from tkkit.runtime import errors as callback_errors
from tkkit.runtime.debounce import Debouncer

POLL_MS = 15
POLL_BUDGET_MS = 8.0
IDLE_BUILD_MS = 120          # one unbuilt tab is built per this many ms after the first paint
STALL_INTERVAL_MS = 5
MAX_TAB_KEYS = 9             # Ctrl+1 .. Ctrl+9


def make_app_root(size=(1280, 800), class_name="App", scale=None):
    """The root of an application, made in the order that matters: dpi awareness before Tk exists;
    the interpreter kept so that it is deleted on this thread; a background window when the process
    was asked for one (TKKIT_BACKGROUND=1), before the first update; then the theme. `size` is in
    real pixels. Returns the root."""
    theme.enable_dpi_awareness()
    root = tk.Tk(className=class_name)
    tkthread.keep(root)
    if background.requested():
        background.make_background(root, "%dx%d" % (int(size[0]), int(size[1])))
    else:
        root.geometry("%dx%d" % (int(size[0]), int(size[1])))
    theme.init(root, scale=scale)
    return root


class EventBus(object):
    """Topics the parts of a window talk through, on the Tk thread.

    Guarantee: `publish` calls every subscriber synchronously; one that raises is reported
    (`on_error(topic, exc, text)`) and the others still run."""

    def __init__(self, on_error=None):
        self._subs = {}
        self.on_error = on_error

    def subscribe(self, topic, fn):
        """`fn(**payload)` for every publish of `topic`. Returns the function that unsubscribes."""
        self._subs.setdefault(topic, []).append(fn)

        def unsubscribe():
            subs = self._subs.get(topic, [])
            if fn in subs:
                subs.remove(fn)
        return unsubscribe

    def publish(self, topic, **payload):
        """Call the subscribers of `topic`; returns how many there were."""
        n = 0
        for fn in list(self._subs.get(topic, ())):
            n += 1
            try:
                fn(**payload)
            except Exception as exc:  # noqa: BLE001 - one subscriber must not stop the others
                import traceback
                text = traceback.format_exc()
                if self.on_error is not None:
                    self.on_error(topic, exc, text)
                else:
                    sys.stderr.write("tkkit: event %r: %s" % (topic, text))
        return n

    def clear(self):
        """Drop every subscriber (the shell's close)."""
        self._subs = {}


class TabSpec(object):
    """One tab of the shell: its `name` (the key), its `title` (the strip) and `factory(shell)`,
    which returns the TabBase (usually the TabBase subclass itself)."""

    def __init__(self, name, title, factory):
        self.name = name
        self.title = title
        self.factory = factory


def _as_spec(tab):
    if isinstance(tab, TabSpec):
        return tab
    if isinstance(tab, (tuple, list)):
        return TabSpec(*tab)
    return TabSpec(tab.name, tab.title, tab)          # a TabBase subclass


def _dropped_command(*args):
    """What a closed shell's Tcl commands call from then on: nothing."""
    return None


class _StepMonitor(object):
    """`AppShell.monitor`: a StallMonitor whose `stop()` returns its report as plain data."""

    def __init__(self, root):
        from tkkit.runtime.stall import StallMonitor
        self._stall = StallMonitor(root, interval_ms=STALL_INTERVAL_MS)
        self.source = "tkkit.runtime.stall.StallMonitor, a tick every %d ms" % STALL_INTERVAL_MS

    def start(self):
        """Forget earlier samples and begin; returns self."""
        if self._stall.running:
            self._stall.stop()
        self._stall.reset()
        self._stall.start()
        return self

    def stop(self):
        """Stop and return {"n", "p50", "p95", "p99", "max", "over_50", "over_100", "worst",
        "source"} (milliseconds)."""
        report = self._stall.stop() if self._stall.running else self._stall.report()
        data = report.as_dict()
        data["source"] = self.source
        return data

    def report(self):
        """The same data without stopping."""
        data = self._stall.report().as_dict()
        data["source"] = self.source
        return data


class AppShell(object):
    """The application window: menu, context bar, tab stack, status bar, job loop, close.

    Guarantees: switching to a tab that was shown before maps nothing again (its frame is raised);
    a hidden tab is neither built early on the Tk thread's busy time nor drawn until shown; the
    rows of the window (context bar, notice line, tabs, status bar) are the same from the first
    paint on, whatever the data; `close()` leaves no `after` callback, no Tcl command holding a
    Python object, no running job thread of its own and no kept interpreter.

    Variants: with or without a context bar (`context_fields`); with or without the reserved
    notice line (`notice_lines`); `stall_report`.

    Dialogs: `shell.dialogs` is the application's one `tkkit.blocks.dialogs.Dialogs` (a tab:
    `self.dialogs`). Nothing calls tkinter.messagebox or filedialog itself; under a background
    root every ask answers without a window (`dialogs.answer_next(kind, answer)` in a test).

    For the walk (tools/walk/walk.py) and for tests, the shell is the application object as it is:
        select(name), current_tab() -> name
        set_context(key, value)            also set_context(key=value, ...)
        is_idle() -> bool                  no job, no job event waiting, nothing held, shown tab drawn
        probe_widgets() -> {name: widget}  the window's rows and the shown tab's as "<tab>.<name>"
        charts() -> {name: chart}          the shown tab's `TabBase.charts()` as "<tab>.<name>"
        test_state() -> dict               with each built tab's state under its name ("table.rows")
        monitor                            start(), stop() -> the Tk thread's lateness as a dict
        dialogs, close()
        a named action is a callable step: lambda app: app.tab("table").test_action("load")
    """

    VARIANTS = ("tabs only", "with context bar", "with notice line")

    def __init__(self, root, title, tabs=(), context_fields=(), menu=(), jobs=None, stall_report=None,
                 ready=True, notice_lines=0, build_idle=True, start_tab=None, hint=""):
        from tkkit.blocks.dialogs import Dialogs
        from tkkit.runtime.jobs import JobManager, fast_switch_interval
        from tkkit.runtime.stall import StallMonitor
        from tkkit.widgets.jobindicator import JobPopover, show_details
        from tkkit.widgets.statusbar import StatusBar
        self.root = root
        self.title = title
        self.closed = False
        self.ready = False
        self.t0 = time.perf_counter()
        self.first_paint_s = None
        self.drawn_at = -1.0                      # when the last draw_turn ended (TabBase)
        self.making = None                        # the TabSpec being built (TabBase reads it)
        self.tab_build_ms = {}
        self._ready_fns = []
        self._wants_ready = bool(ready)
        self._pending = {}
        self._said = set()
        self._frozen = False
        self._poll_id = None
        self._current = None
        self._stacked = set()
        self._stack_rect = None
        self._show_details = show_details
        if stall_report is None:
            stall_report = "--stall-report" in sys.argv[1:]
        self.stall_report = bool(stall_report)
        self.stall_text = ""

        self._switch = fast_switch_interval()     # restored in close()
        tkthread.keep(root)
        if not theme.initialised(root):           # a root made by a test harness, not make_app_root
            theme.init(root)
        self.error_log = callback_errors.record(root, on_error=self._on_callback_error)
        self.background = background.in_background(root)
        self._own_jobs = jobs is None
        self.jobs = jobs if jobs is not None else JobManager(root)
        self.jobs.on_unhandled_error = self._on_job_error
        self.bus = EventBus(on_error=self._on_bus_error)
        self.bus.subscribe("status", lambda text, kind="info": self.set_status(text, kind))
        self.timers = Debouncer(root, on_hold=self.hold, on_release=self.release)
        # every dialog of the application goes through this (a tab never calls tkinter.messagebox
        # or filedialog itself): under a background root it answers without opening anything
        self.dialogs = Dialogs(root)
        self._monitor = None
        self.specs = [_as_spec(t) for t in tabs]
        self.tabs = [None] * len(self.specs)

        root.title(title)
        root.minsize(theme.P(theme.SIZE["min_window_w"]), theme.P(theme.SIZE["min_window_h"]))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._menus = list(menu)
        self._build_menu()

        # the rows of the window: all of them exist from the start
        m = theme.S("m")
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        self.context = {}
        self.context_bar = None
        if context_fields:
            from tkkit.widgets.contextbar import ContextBar
            self.context_bar = ContextBar(root, context_fields, on_change=self._context_picked, hint=hint)
            self.context_bar.grid(row=0, column=0, sticky="ew")
            self.context = self.context_bar.values()
        self.notice_slot = None
        if notice_lines:
            from tkkit.widgets.slot import Slot
            self.notice_slot = Slot(root, lines=int(notice_lines), pad=(m, theme.S("xs")))
            self.notice_slot.grid(row=1, column=0, sticky="ew")
        self.notebook = ttk.Notebook(root, takefocus=0)
        self.notebook.grid(row=2, column=0, sticky="nsew", padx=m, pady=(m, 0))
        self.status_bar = StatusBar(root, self.jobs, on_jobs=self.toggle_jobs, on_details=self.show_notes)
        self.status_bar.grid(row=3, column=0, sticky="ew", pady=(m, 0))
        self.popover = JobPopover(root, self.jobs, bottom_offset=lambda: self.status_bar.winfo_height())

        # the tab stack: the panes stay empty, the tabs' frames are placed over the current pane
        self.tab_panes = []
        self.tab_frames = []
        for spec in self.specs:
            pane = ttk.Frame(self.notebook, takefocus=0)
            self.notebook.add(pane, text="  %s  " % spec.title)
            pane.bind("<Configure>", self._place_stack, add="+")
            self.tab_panes.append(pane)
        self.tab_stack = ttk.Frame(self.notebook, takefocus=0)     # made after the panes: above them
        for _spec in self.specs:
            self.tab_frames.append(ttk.Frame(self.tab_stack))
        root.bind_all("<FocusIn>", self._focus_guard, add="+")
        self.notebook.bind("<<NotebookTabChanged>>", self._tab_changed)
        self._bind_keys()

        self.stall = StallMonitor(root, interval_ms=STALL_INTERVAL_MS)
        self._build_idle = bool(build_idle)
        self._mapped_bind = root.bind("<Map>", self._on_map, add="+")
        names = self.names()
        if self.specs:
            self.notebook.select(names.index(start_tab) if start_tab in names else 0)
            self._tab_changed()
        if root.winfo_ismapped():                 # a root already on screen is not mapped again
            self._painted()
        self._poll_id = root.after(POLL_MS, self._poll)

    # ------------------------------------------------------------------ menu and keys

    def _build_menu(self):
        root = self.root
        menu = tk.Menu(root, tearoff=0)
        for label, items in self._menus:
            menu.add_cascade(label=label, menu=self._cascade(menu, items))
        view = tk.Menu(menu, tearoff=0)
        for i, spec in enumerate(self.specs):
            view.add_command(label=spec.title, accelerator="Ctrl+%d" % (i + 1) if i < MAX_TAB_KEYS else "",
                             command=lambda i=i: self.select(i))
        if self.specs:
            view.add_separator()
        view.add_command(label="Jobs", accelerator="Ctrl+J", command=self.toggle_jobs)
        menu.add_cascade(label="View", menu=view)
        root.configure(menu=menu)
        self.menu = menu
        self.view_menu = view

    @staticmethod
    def _cascade(parent, items):
        m = tk.Menu(parent, tearoff=0)
        for item in items:
            if item is None:
                m.add_separator()
            else:
                m.add_command(label=item[0], command=item[1], accelerator=item[2] if len(item) > 2 else "")
        return m

    def add_menu(self, label, items):
        """Add a cascade before View: `items` are (label, command) or (label, command, accelerator)
        tuples, None for a separator. The menu bar keeps its height (a menu bar does not replace
        the window's frame)."""
        self._menus.append((label, list(items)))
        self._build_menu()

    def _bind_keys(self):
        r = self.root
        for i in range(min(len(self.specs), MAX_TAB_KEYS)):
            r.bind_all("<Control-Key-%d>" % (i + 1), lambda e=None, i=i: self.select(i))
        r.bind_all("<Control-j>", lambda e=None: self.toggle_jobs())
        r.bind_all("<Escape>", lambda e=None: self.popover.hide() if self.popover.visible else None, add="+")

    # ------------------------------------------------------------------ first paint and readiness

    def _on_map(self, event=None):
        if event is not None and event.widget is self.root:
            self._painted()

    def _painted(self):
        if self.first_paint_s is not None:
            return
        self.first_paint_s = -1.0
        self.root.after_idle(self._first_paint)
        self.root.after_idle(self._drop_map_binding)

    def _drop_map_binding(self):
        # the root's <Map> binding fires for every widget of the window (the toplevel is in every
        # widget's bindtags): hundreds of Python calls on each tab switch. Needed once.
        fid, self._mapped_bind = self._mapped_bind, None
        if not fid:
            return
        try:
            script = str(self.root.bind("<Map>"))
            self.root.bind("<Map>", "\n".join(line for line in script.split("\n") if fid not in line))
            self.root.deletecommand(fid)
        except tk.TclError:
            pass

    def _first_paint(self):
        if self.closed:
            return
        self.first_paint_s = time.perf_counter() - self.t0
        if self.stall_report:
            self.stall.start()
        if self._wants_ready:
            self.set_ready()
        if self._build_idle:
            self.root.after(IDLE_BUILD_MS, self._idle_build)

    def when_ready(self, fn):
        """Call `fn()` on the Tk thread once the application is ready (`set_ready`): at once when it
        already is. A tab built before the application's data is open reads it through this, so it
        never lists nothing because it was built too early."""
        if self.ready:
            fn()
        else:
            self._ready_fns.append(fn)

    def set_ready(self):
        """The application's data is open: run what waited in `when_ready` and publish `ready`.
        With `ready=True` (the default) the shell calls this at its first paint; an application
        that opens a project in a job passes `ready=False` and calls it from the job's on_done."""
        if self.closed or self.ready:
            return
        self.ready = True
        fns, self._ready_fns = self._ready_fns, []
        for fn in fns:
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - one tab must not stop the others
                self.error_log.add("when_ready", exc)
        self.bus.publish("ready")

    def _idle_build(self):
        """Build one unbuilt tab per idle slot, so that a first visit is a raise too."""
        if self.closed:
            return
        for i, tab in enumerate(self.tabs):
            if tab is None:
                self.root.after_idle(lambda i=i: self._ensure_tab(i))
                self.root.after(IDLE_BUILD_MS, self._idle_build)
                return
        self.freeze_heap()

    def freeze_heap(self):
        """Every tab is built: what lives now leaves the collector's full passes (`gc.freeze`;
        reference counting still frees it). A full pass walks every tracked object and holds the
        GIL meanwhile, from whatever thread starts it. `close` unfreezes."""
        if self.closed or self._frozen:
            return
        gc.collect(1)
        gc.freeze()
        self._frozen = True

    # ------------------------------------------------------------------ tabs

    def names(self):
        """The tabs' names, in the strip's order."""
        return [s.name for s in self.specs]

    def tab_frame(self, name):
        """The frame of the stack a tab builds into (TabBase takes it)."""
        return self.tab_frames[self.names().index(name)]

    def _index(self, which):
        return which if isinstance(which, int) else self.names().index(which)

    def _ensure_tab(self, i):
        tab = self.tabs[i]
        if tab is None and not self.closed:
            spec = self.specs[i]
            self.making = spec
            try:
                tab = spec.factory(self)
            finally:
                self.making = None
            self.tabs[i] = tab
            tab.do_build()
            self.tab_build_ms[spec.name] = tab.build_ms
        return tab

    def _tab_changed(self, event=None):
        if self.closed:
            return
        try:
            i = self.notebook.index("current")
        except tk.TclError:
            return
        if i == self._current:
            return
        prev = self._current
        if prev is not None and self.tabs[prev] is not None:
            self.tabs[prev].do_hide()
        self._current = i
        tab = self._ensure_tab(i)
        self._raise_frame(i, prev)
        tab.do_show()
        self.bus.publish("tab_shown", name=self.specs[i].name)

    def _place_stack(self, event=None):
        """The stack takes the rectangle the notebook gives its current pane and stays above it."""
        if event is None or self.closed:
            return
        rect = (int(event.x), int(event.y), int(event.width), int(event.height))
        if rect[2] <= 1 or rect[3] <= 1 or rect == self._stack_rect:
            return
        self._stack_rect = rect
        self.tab_stack.place(x=rect[0], y=rect[1], width=rect[2], height=rect[3])
        self.tab_stack.tk.call("raise", self.tab_stack._w)

    def _raise_frame(self, i, prev):
        """Show tab `i`'s frame: placed to the stack's size (mapped the first time, later only
        raised). The tab it covers keeps the size it had, so a window resize lays out the shown
        tab only; a parked tab, and one never laid out, leave the stack."""
        if prev is not None and prev != i and prev in self._stacked:
            p = self.tab_frames[prev]
            w, h = p.winfo_width(), p.winfo_height()
            parked = bool(getattr(self.tabs[prev], "park_when_hidden", False))
            if w > 1 and h > 1 and not parked:
                p.place_configure(relwidth=0, relheight=0, width=w, height=h)
            else:
                p.place_forget()
                self._stacked.discard(prev)
        f = self.tab_frames[i]
        f.place(x=0, y=0, relwidth=1, relheight=1, width=0, height=0)
        f.tk.call("raise", f._w)
        self._stacked.add(i)
        self.tab_stack.tk.call("raise", self.tab_stack._w)

    def park_hidden_tabs(self):
        """Unmap the tabs stacked under the shown one; each is mapped again when next shown. For
        the rare changes of every tab at once (a size factor, the theme): a covered tab would lay
        out and draw now, unseen. Returns how many were parked."""
        n = 0
        for i in sorted(self._stacked):
            if i != self._current:
                try:
                    self.tab_frames[i].place_forget()
                except tk.TclError:
                    pass
                self._stacked.discard(i)
                n += 1
        return n

    def tab_index_of(self, widget):
        """The index of the tab whose frame holds `widget`; None outside the tabs."""
        try:
            path = str(widget)
        except Exception:  # noqa: BLE001
            return None
        for i, f in enumerate(self.tab_frames):
            fp = str(f)
            if path == fp or path.startswith(fp + "."):
                return i
        return None

    def shows(self, widget):
        """Whether a widget is on screen: viewable, and in the shown tab when it is in a tab (a tab
        stacked under the shown one is mapped and viewable to Tk)."""
        try:
            if not widget.winfo_viewable():
                return False
        except tk.TclError:
            return False
        i = self.tab_index_of(widget)
        return i is None or i == self._current

    def _focus_guard(self, event=None):
        """Keyboard traversal never stops in a tab stacked under the shown one."""
        w = getattr(event, "widget", None)
        if w is None or isinstance(w, str) or self.closed:
            return
        i = self.tab_index_of(w)
        if i is not None and i != self._current:
            try:
                self.notebook.focus_set()
            except tk.TclError:
                pass

    def select(self, which):
        """Show a tab by name or index."""
        self.notebook.select(self._index(which))
        self._tab_changed()

    @property
    def current(self):
        """The name of the shown tab (None without tabs)."""
        return None if self._current is None else self.specs[self._current].name

    def current_tab(self):
        """The name of the shown tab, as a method (what a walk asks before every capture)."""
        return self.current

    def tab(self, name):
        """The tab object of a name (built now if it was not yet)."""
        return self._ensure_tab(self._index(name))

    def built_tabs(self):
        """The names of the tabs built so far."""
        return [s.name for s, t in zip(self.specs, self.tabs) if t is not None]

    # ------------------------------------------------------------------ context

    def _context_picked(self, key, value):
        self.set_context(**{key: value})

    def set_context(self, *pair, **fields):
        """Change context values and publish one `context_changed` naming every field that changed:
        `set_context(source="a", mode="b")`, or one `set_context("source", "a")` (the form a walk
        calls). Shown tabs hear it now (`on_context`), hidden ones when next shown. Returns the
        changed names. A field of the context bar shows its new value; a name the bar does not
        have is context all the same (an open file, a mode)."""
        if pair:
            if len(pair) != 2:
                raise TypeError("set_context takes one (key, value) pair or keywords, not %d values" % len(pair))
            fields = dict(fields)
            fields[pair[0]] = pair[1]
        changed = set()
        bar = self.context_bar.values() if self.context_bar is not None else {}
        for key, value in fields.items():
            if self.context.get(key, self) != value:
                self.context[key] = value
                changed.add(key)
            if key in bar and bar[key] != value:
                self.context_bar.set(key, value)
        frozen = frozenset(changed)
        if frozen:
            for tab in self.tabs:
                if tab is not None:
                    tab.do_context(frozen)
            self.bus.publish("context_changed", changed=frozen, context=dict(self.context))
        return frozen

    def invalidate(self):
        """Everything changed (another project was opened): every tab gets `on_context(ctx,
        {"*"})`, the hidden ones when next shown."""
        frozen = frozenset(("*",))
        for tab in self.tabs:
            if tab is not None:
                tab.do_context(frozen)
        self.bus.publish("context_changed", changed=frozen, context=dict(self.context))

    # ------------------------------------------------------------------ jobs and messages

    def _poll(self):
        self._poll_id = None
        if self.closed:
            return
        try:
            self.jobs.poll(POLL_BUDGET_MS)
            if getattr(self.jobs, "root", None) is None:
                tkthread.drain(self.root)
        except Exception as exc:  # noqa: BLE001 - the loop must go on
            self.error_log.add("poll", exc)
        self._poll_id = self.root.after(POLL_MS, self._poll)

    def set_status(self, text, kind="info", details=None, title=""):
        """A line in the status bar's message place (cut with an ellipsis, whole in its tooltip);
        with `details` a click opens all of them."""
        self.status_bar.set_message(text, kind, details=details, title=title)

    def note(self, text, kind="info", action_text=None, action=None, ms=None):
        """A short note in the status bar's note place (never over a control or a chart)."""
        return self.status_bar.note(text, kind, action_text, action, ms)

    def note_once(self, key, text, kind="warn", details=None):
        """Say something about a whole set once: the first call with this `key` and text shows it
        in the status bar (with `details` behind a click) and returns True; later calls do nothing.
        A note about everything is never copied into every row."""
        mark = (key, text, tuple(details or ()))
        if mark in self._said:
            return False
        self._said.add(mark)
        self.set_status(text, kind, details=details, title=str(key))
        return True

    def notice(self, text, kind="info"):
        """Fill the reserved notice line under the context bar (`notice_lines=1`); "" clears it.
        The tabs do not move either way. Without the line the text goes to the status bar."""
        if self.notice_slot is None:
            if text:
                self.set_status(text, kind)
            return
        if text:
            self.notice_slot.show(text, kind)
        else:
            self.notice_slot.clear()

    def show_notes(self, title, lines):
        """Every line of a status message in a copyable window (the status bar's click)."""
        self.notes_window = self._show_details(self.root, "\n".join("- " + s for s in lines), title=title)
        return self.notes_window

    def toggle_jobs(self):
        """Show or hide the job list (Ctrl+J, the status bar's button)."""
        self.popover.toggle()

    @property
    def errors(self):
        """Every error text of this window so far: Tk callbacks, bus subscribers, job callbacks."""
        return list(self.error_log.errors)

    def _on_callback_error(self, text, exc):
        try:
            self.set_status("Internal error: %s" % exc, "error", details=text.splitlines(), title="Internal error")
        except Exception:  # noqa: BLE001 - the window may be closing
            pass

    def _on_job_error(self, job, exc, text):
        if getattr(job, "error", None) is None:
            job.error = text
        self.error_log.add("job %r" % job.name, exc, text)
        line = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
        try:
            self.note("%s failed: %s" % (job.name, line), "error", "Details",
                      lambda: self._show_details(self.root, job))
        except Exception:  # noqa: BLE001
            pass

    def _on_bus_error(self, topic, exc, text):
        self.error_log.add("event %r" % topic, exc, text)

    # ------------------------------------------------------------------ the test hook

    def hold(self, name, after_id=None):
        """Mark a pending piece of work (a debounce timer) so that `wait_idle` waits for it."""
        self._pending[name] = after_id

    def release(self, name):
        """The work marked by `hold` ended or was cancelled."""
        self._pending.pop(name, None)

    def busy(self):
        """Whether anything is still on its way: an active job, an undelivered job event, a pending
        debounce timer, or the application not ready yet."""
        return (bool(self.jobs.active_jobs()) or self.jobs.pending_events() > 0 or bool(self._pending)
                or not self.ready)

    def is_idle(self):
        """Nothing is on its way and the shown tab has drawn what it holds: no active job, no
        undelivered job event, nothing held (a debounce timer, a draw waiting for its turn), the
        application ready, and the shown tab not stale. What a walk waits for before it measures."""
        if self.closed or self.busy():
            return False
        tab = self.tabs[self._current] if self._current is not None else None
        return not (tab is not None and tab.stale)

    @property
    def monitor(self):
        """A stall monitor for one step of a walk or a test: `monitor.start()`, then
        `monitor.stop()` returns the Tk thread's lateness since the start as plain data (n, p50,
        p95, p99, max, over_50, over_100, worst). Apart from the session's `--stall-report`."""
        if self._monitor is None:
            self._monitor = _StepMonitor(self.root)
        return self._monitor

    def charts(self):
        """name -> chart of the shown tab ("<tab>.<name>"): what its `charts()` gives. A walk
        checks each with the chart rules."""
        tab = self.tabs[self._current] if self._current is not None else None
        if tab is None or not tab.built:
            return {}
        return dict(("%s.%s" % (tab.name, name), chart) for name, chart in tab.charts().items())

    def wait_idle(self, timeout_s=30.0):
        """For tests and walks: pump the Tk loop until nothing is on its way (three looks in a
        row); False on timeout. Never call it from a Tk callback."""
        end = time.monotonic() + timeout_s
        quiet = 0
        while time.monotonic() < end and not self.closed:
            try:
                self.root.update()     # tkkit: allow update - the test hook pumps the loop itself
                self.jobs.poll(POLL_BUDGET_MS)
                self.root.update_idletasks()
            except tk.TclError:
                return False
            quiet = quiet + 1 if self.is_idle() else 0
            if quiet >= 3:
                return True
            time.sleep(0.002)          # tkkit: allow sleep - between two looks of the test hook
        return False

    def row_widgets(self):
        """name -> widget: the window's own rows (context bar, notice line, tab strip and stack,
        status bar), the same whichever tab is shown."""
        out = {"notebook": self.notebook, "tab_stack": self.tab_stack, "status_bar": self.status_bar}
        if self.context_bar is not None:
            out["context_bar"] = self.context_bar
        if self.notice_slot is not None:
            out["notice_slot"] = self.notice_slot
        return out

    def probe_widgets(self):
        """name -> widget, whose geometry never moves with the data: the window's own rows
        (`row_widgets`), and the shown tab's own probes as "<tab>.<name>"."""
        out = self.row_widgets()
        tab = self.tabs[self._current] if self._current is not None else None
        if tab is not None and tab.built:
            for name, widget in tab.probe_widgets().items():
                out["%s.%s" % (tab.name, name)] = widget
        return out

    def test_state(self):
        """{"title", "current", "tabs", "built", "stacked" (names mapped in the stack), "ready",
        "context", "status" (the status bar's state), "dialogs" (the dialog service's state: asks
        answered, titles of the open ones), "errors": n, "busy", "idle", "closed", "tab": {name:
        the test_state() of each built tab}}; each built tab's state is also under its own name
        (`state["table"]["rows"]`, a walk's "table.rows") unless the shell has a key of that
        name. Cost: constant, plus that of the built tabs' own states."""
        live = not self.closed
        state = {"title": self.title, "current": self.current, "tabs": self.names(),
                 "built": self.built_tabs(), "stacked": [self.specs[i].name for i in sorted(self._stacked)],
                 "ready": self.ready, "context": dict(self.context),
                 "status": self.status_bar.test_state() if live else {},
                 "dialogs": self.dialogs.test_state(),
                 "errors": len(self.error_log.errors), "busy": self.busy() if live else False,
                 "idle": self.is_idle(), "closed": self.closed, "tab": {}}
        if live:
            for tab in self.tabs:
                if tab is not None and tab.built:
                    state["tab"][tab.name] = tab.test_state()
            for name, tab_state in state["tab"].items():
                state.setdefault(name, tab_state)
        return state

    # ------------------------------------------------------------------ running and closing

    def run(self):
        """The entry point's loop; returns when the window is closed."""
        self.root.mainloop()
        if not self.closed:
            self.close()
        if self._own_jobs:
            self.jobs.shutdown(wait=True)

    def close(self):
        """Stop everything and destroy the window. Safe to call twice. Every step runs in its own
        try: whatever fails, the window is destroyed, the jobs are stopped and the interpreter is
        released on this thread."""
        if self.closed:
            return
        self.closed = True
        steps = [self._close_report, self.dialogs.close_all, self._close_tabs, self.timers.cancel_all,
                 lambda: setattr(self.jobs, "on_unhandled_error", None)]
        if self._own_jobs:                     # a JobManager the shell was given is left running
            steps.append(lambda: self.jobs.shutdown(wait=False))
        steps += [self.bus.clear, lambda: tkthread.uninstall(self.root), self._cancel_pending_afters,
                  self.error_log.uninstall, self.root.destroy, self._drop_tcl_commands, self._unfreeze,
                  lambda: theme.forget(self.root), tkthread.release]
        for step in steps:
            try:
                step()
            except Exception as exc:  # noqa: BLE001 - closing must always finish
                sys.stderr.write("tkkit: while closing: %s: %s\n" % (type(exc).__name__, exc))
        self._switch.restore()

    def _close_report(self):
        if self.stall.running:
            report = self.stall.stop()
            self.stall_text = str(report)
        if self.stall_report:
            print(self.stall_text or str(self.stall.report()))
            sys.stdout.flush()

    def _close_tabs(self):
        for tab in self.tabs:
            if tab is not None:
                try:
                    tab.destroy()
                except Exception as exc:  # noqa: BLE001 - one tab must not stop the close
                    sys.stderr.write("tkkit: while closing tab %s: %s\n" % (tab.name, exc))
        self.popover.destroy()

    def _cancel_pending_afters(self):
        """Drop every scheduled `after` of the interpreter, so none fires into a destroyed window.
        At the Tcl level: Tk's own timers (a ttk progress bar's) carry a Tcl list as their script,
        which `after_cancel` cannot take; a close that raised there never reached `destroy`."""
        self._poll_id = None
        tcl = self.root.tk
        for after_id in tcl.splitlist(tcl.call("after", "info")):
            try:
                tcl.call("after", "cancel", after_id)
            except tk.TclError:
                pass

    def _drop_tcl_commands(self):
        """After the window is destroyed: no Python command the interpreter still has holds anything.
        `bind_all` never frees its commands, a timer cancelled at the Tcl level leaves its own, and
        each holds its callback (with the window's objects) and the interpreter itself, from C.
        tkinter names its commands id + function name; Tcl's and Tk's own never start with a digit.
        They are deleted, except the trace commands of tkinter Variables, which are replaced by one
        that holds nothing: a Variable deletes its trace commands itself when it goes, and one
        already deleted would raise there."""
        tcl = self.root.tk
        traced = set()
        try:
            for var in tcl.splitlist(tcl.call("info", "globals")):
                for item in tcl.splitlist(tcl.call("trace", "info", "variable", var)):
                    parts = tcl.splitlist(item)
                    if len(parts) > 1:
                        traced.add(str(parts[1]).split(" ")[0])
        except tk.TclError:
            pass
        for name in tcl.splitlist(tcl.call("info", "commands")):
            name = str(name)
            if name[:1].isdigit():
                try:
                    if name in traced:
                        tcl.createcommand(name, _dropped_command)
                    else:
                        tcl.deletecommand(name)
                except tk.TclError:
                    pass

    def _unfreeze(self):
        if self._frozen:
            gc.unfreeze()
            self._frozen = False
