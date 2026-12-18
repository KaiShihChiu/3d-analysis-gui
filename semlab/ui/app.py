"""The application window: `python -m semlab [--workspace <folder>] [--stall-report]`.

Startup order (ui.md section 2): settings files are read, the window is built with six empty tab
pages, the first tab is built, the window is mapped. Only then a thread job imports numpy, pandas,
scipy and sklearn, after which the process pool is warmed. The other tabs are built one per idle slot.

The `after(15)` loop calls `JobManager.poll(budget_ms=8)`: every job callback runs there. Switching
tabs only raises one frame over another (`_raise_frame`; a tab once shown stays mapped under the
shown one); no job is touched.

Hidden developer options: `--demo-jobs` starts long fake jobs of each kind (status bar, popover and
cancel can be seen working); `--exit-when-mapped` prints the startup time and exits.
"""
import argparse
import gc
import multiprocessing
import os
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional

from semlab.runtime import BLAS_THREAD_VARS, JobManager, StallMonitor
from semlab.ui import background, theme, tkthread
from semlab.ui.project import TableCache, TemCache, context_choices, is_collection, open_project, prepare_table
from semlab.ui.settings import AppSettings, WorkspaceSettings, default_workspace
from semlab.ui.state import SEPARATOR, AppState, EventBus
from semlab.ui.tabs import TAB_SPECS, TabBase, create_tab
from semlab.ui.widgets.contextbar import ContextBar
from semlab.ui.widgets.jobs import JobPopover, show_details
from semlab.ui.widgets.statusbar import StatusBar
from semlab.ui.widgets.toast import Toasts

APP_TITLE = "SEM/TEM Lab"
POLL_MS = 15
POLL_BUDGET_MS = 8.0
MIN_SIZE = (1100, 700)
DEFAULT_GEOMETRY = "1280x800"           # under test (background windows): the tests set their own size
FIRST_SIZE_FRACTION = 0.85              # a first start: this much of the primary work area, centred


def work_area() -> Optional[tuple]:
    """(left, top, right, bottom) of the primary monitor's work area (no taskbar) in the pixels Tk
    uses (the process is DPI aware); None off Windows."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.WinDLL("user32")
        u.SystemParametersInfoW.restype = wintypes.BOOL
        u.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
        r = wintypes.RECT()
        if u.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):   # SPI_GETWORKAREA
            return int(r.left), int(r.top), int(r.right), int(r.bottom)
    except (OSError, AttributeError):
        pass
    return None


def chart_size_label(chart: Any) -> str:
    """The chart menu's entry: "Plot size for this chart", with "(shown at 85 %)" when the chart drew
    below the size set because the plot would not fit at it (E-218, semlab.plot shown_scale)."""
    label = "Plot size for this chart"
    try:
        reduced = float(chart.drawn_scale()) < float(chart.effective_scale()) - 1e-6
        shown = float(chart.shown_scale())
    except Exception:  # noqa: BLE001 - a chart of an older semlab.plot
        return label
    if reduced:
        label += " (shown at %d %%)" % int(round(shown * 100))
    return label


def collection_note_line(name: str, notes: List[str], whole_up_to: int = 60) -> str:
    """The status bar's line for the load notes of a table: a short single note whole, else how many and
    where to read them (W3-ui-tabs-f: a note cut in the bar, "... it is a colu", said nothing)."""
    from semlab.ui.words import count
    if len(notes) == 1 and len(notes[0]) <= whole_up_to:
        return "%s: %s" % (name, notes[0])
    return "%s: %s, click here to read %s" % (name, count(len(notes), "note"), "it" if len(notes) == 1 else "them")


def first_geometry(area: tuple, fraction: float = FIRST_SIZE_FRACTION) -> str:
    """The window's geometry on a first start (no remembered geometry): `fraction` of the work area,
    centred in it, never under MIN_SIZE (nor over the area)."""
    left, top, right, bottom = area
    aw, ah = right - left, bottom - top
    w = min(aw, max(MIN_SIZE[0], int(aw * fraction)))
    h = min(ah, max(MIN_SIZE[1], int(ah * fraction)))
    return "%dx%d+%d+%d" % (w, h, left + max(0, (aw - w) // 2), top + max(0, (ah - h) // 2))
HEAVY_MODULES = ("numpy", "pandas", "scipy", "sklearn")
IDLE_BUILD_DELAY_MS = 400
SETTINGS_SAVE_DELAY_MS = 1000
# The Tk thread takes the GIL back around every Tcl call. With the default 5 ms switch interval
# (about 15 ms on Windows, whose waits round to the timer tick) a worker thread running Python code
# makes each of those waits a full interval and a 10 ms timer arrives 100-200 ms late. Below 1 ms the
# wait rounds to 0 on Windows: the Tk thread asks for the GIL at once and gets it at the worker's next
# bytecode boundary. Measured on a 1,000,000-row filter in a thread job: p99 lateness 190 ms -> 7 ms,
# the job about 8 % slower.
GIL_SWITCH_INTERVAL_S = 0.0005

_MISSING = object()
# semlab.plot.SCALE_STEPS (contracts 3.1), copied: semlab.plot is not imported before the first paint
# (tests/ui/test_tabs_e.py holds the two equal)
PLOT_STEPS = (0.8, 0.9, 1.0, 1.15, 1.3, 1.5, 1.75, 2.0, 2.5)
PLOT_STATUS_MS = 2000       # "Plots 130 %" stays this long in the status bar


def _step_key(s: float) -> str:
    return "%d" % int(round(float(s) * 100))


def next_step(steps: Any, current: float, direction: int) -> float:
    """The next of `steps` above (1) or below (-1) `current`; 0 resets to 1.0."""
    if direction == 0:
        return 1.0
    if direction > 0:
        return next((s for s in steps if s > current + 1e-9), steps[-1])
    return next((s for s in reversed(steps) if s < current - 1e-9), steps[0])

SHORTCUTS = [
    ("Ctrl+1 .. Ctrl+8", "Show a tab: Registry, Features, Alignment, Model, Images, Image features, Experiments, Models"),
    ("Ctrl+=  Ctrl+-  Ctrl+0", "Plots larger, smaller, back to 100 % (also Ctrl + mouse wheel over a chart)"),
    ("Ctrl+J", "Show or hide the job list"),
    ("Ctrl+O", "Add a folder"),
    ("Ctrl+F", "Filter of the current list or table"),
    ("Ctrl+C", "Copy the selected rows of a table"),
    ("Ctrl+A", "Select every row of a table"),
    ("Esc", "Close the job list"),
    ("F1", "This list"),
]


def _preload_libraries(ctx: Any) -> Dict[str, str]:
    """Thread job run once the window is up: pay for the heavy imports off the Tk thread."""
    versions = {}
    ctx.progress(0.0, "numpy")
    import numpy
    versions["numpy"] = numpy.__version__
    ctx.progress(0.25, "pandas")
    import pandas
    versions["pandas"] = pandas.__version__
    ctx.progress(0.5, "scipy")
    import scipy
    versions["scipy"] = scipy.__version__
    ctx.progress(0.75, "scikit-learn")
    import sklearn
    import sklearn.linear_model  # noqa: F401
    versions["sklearn"] = sklearn.__version__
    return versions


def _load_workspace_settings(ctx: Any, path: str) -> WorkspaceSettings:
    os.makedirs(path, exist_ok=True)
    return WorkspaceSettings(path).load()


class App(object):
    """The window. The test hook (contracts.md section 4) is `App(workspace, test_mode)`,
    `select_tab`, `set_context`, `wait_idle`, `tab(name).test_state()`, `tab(name).test_action()`,
    `close`. With `test_mode` no dialog is shown: a file or confirm dialog returns the value the
    action was given, and settings stay under SEMLAB_HOME.

    After the first paint: the heavy libraries are imported in a thread job, then the project is
    opened (`self.ws`, a semlab.data.Workspace, and `self.store`, a semlab.ml.ExperimentStore), then
    the process pool is warmed and the tabs waiting in `when_ready` are called."""

    def __init__(self, workspace: Optional[str] = None, test_mode: bool = False, stall_report: bool = False,
                 demo_jobs: bool = False, preload: bool = True, warm_pool: bool = True,
                 jobs: Optional[JobManager] = None, t0: Optional[float] = None,
                 exit_when_mapped: bool = False) -> None:
        # one BLAS thread per process, set before numpy loads here and before the pool spawns
        for var in BLAS_THREAD_VARS:
            os.environ[var] = "1"
        self.test_mode = test_mode
        self.ws = None                # type: Any
        self.store = None             # type: Any
        self.ready = False
        self._ready_fns = []          # type: List[Any]
        self._pending = {}            # type: Dict[str, Any]
        self.tables = TableCache()
        self.tem_cache = TemCache()
        self._tem_autopicked = False
        self._last_carearea = None
        self.wafer_source = {}
        self.members_of = {}            # E-509: {collection value: [csv names]} of the top bar's choices
        self._said_notes = set()
        self.collection_notes = []
        self.t0 = t0 if t0 is not None else time.perf_counter()
        self.preload = preload
        self.warm_pool = warm_pool
        self.demo_jobs = demo_jobs
        self.exit_when_mapped = exit_when_mapped
        self.stall_report = stall_report
        self.mapped_s = None          # type: Optional[float]
        self.first_paint_s = None     # type: Optional[float]
        self.libraries = {}           # type: Dict[str, str]
        self.closed = False
        self._poll_id = None
        self._save_id = None
        self._current = None          # type: Optional[int]
        self.errors = []              # type: List[str]

        # settings: read once, before the window exists
        self.app_settings = AppSettings().load()
        ws = workspace or self.app_settings.get("last_workspace") or default_workspace()
        self.workspace = os.path.abspath(ws)
        os.makedirs(self.workspace, exist_ok=True)
        self.settings = WorkspaceSettings(self.workspace).load()
        self.app_settings.remember_workspace(self.workspace)

        self._old_switch_interval = sys.getswitchinterval()
        sys.setswitchinterval(GIL_SWITCH_INTERVAL_S)
        theme.enable_dpi_awareness()
        self.root = root = tk.Tk(className="SemLab")
        tkthread.keep(root)     # the interpreter dies on this thread, never in a job's (tkthread)
        # D-18: under test (test_mode, or SEMLAB_BACKGROUND=1) the window is mapped outside the
        # screen and cannot activate, before it is ever shown (semlab.ui.background)
        self.offscreen = bool(test_mode or background.requested())
        if self.offscreen:
            background.make_background(root, DEFAULT_GEOMETRY)
        try:
            ui = float(self.app_settings.get("ui.scale", 1.0) or 1.0)
        except (TypeError, ValueError):
            ui = 1.0
        # E-215 (R-94): an exception in a Tk callback is recorded in App.errors with the callback's name,
        # as job and bus errors are, instead of going to stderr alone
        root.report_callback_exception = self._on_tk_error
        theme.apply(root, ui=ui)
        root.minsize(*MIN_SIZE)
        if not self.offscreen:
            root.geometry(self._initial_geometry())
        root.protocol("WM_DELETE_WINDOW", self.close)

        self._own_jobs = jobs is None
        self.jobs = jobs if jobs is not None else JobManager()
        self.jobs.on_unhandled_error = self._on_job_error
        self.bus = EventBus(on_error=self._on_bus_error)
        self.state = AppState(self.bus)
        self.bus.subscribe("status", lambda text, kind="info": self.set_status(text, kind))
        self.bus.subscribe("context", self._on_context)
        self.bus.subscribe("datasets", self._on_datasets)
        self.settings.on_change = lambda key: self._schedule_settings_save()
        self.app_settings.on_change = lambda key: self._schedule_settings_save()

        self._build_menu()
        root.columnconfigure(0, weight=1)
        root.rowconfigure(2, weight=1)
        self.context_bar = ContextBar(root, self.state)
        self.context_bar.grid(row=0, column=0, sticky="ew")
        # D-48 (W6-ui-scope-rows): the data scope's Rows condition, beside Care area, obeyed by every tab
        from semlab.ui.scope import Scope
        self.scope = Scope(self)
        self.notebook = ttk.Notebook(root, takefocus=0)
        self.notebook.grid(row=2, column=0, sticky="nsew", padx=theme.px(8), pady=(theme.px(8), 0))
        self.status_bar = StatusBar(root, self.jobs, on_jobs=self.toggle_jobs, on_details=self.show_notes)
        self.status_bar.grid(row=3, column=0, sticky="ew", pady=(theme.px(8), 0))
        # W5-ui-wafer-by: what of the TEM at hand found no SEM wafer, and what to do; D-55 (W7-ui-layout-stable): in
        # the status bar's slot of a fixed width (a row above the tabs moved every tab when it came and went)
        from semlab.ui.widgets.temline import TemLine
        self.tem_line = TemLine(self.status_bar.slot, on_assign=self.open_tem_assign,
                                on_wafer_by=self.open_wafer_by_choice)
        self.tem_line.grid(row=0, column=0, sticky="nsew")
        self.tem_line.grid_remove()
        self.status_bar.notes.lift()                  # a note stands over the TEM line while it lasts
        self.tem_words = None         # type: Optional[Dict[str, Any]]
        # W5-ui-meta-filter (D-47): notes stand in the status bar (one line, one at a time), never over a control
        self.toasts = Toasts(root, bottom_offset=lambda: self.status_bar.winfo_height(), host=self.status_bar.notes,
                             room=self.status_bar.slot_width)
        self.popover = JobPopover(root, self.jobs, bottom_offset=lambda: self.status_bar.winfo_height())

        # W7-ui-fit-and-radius: the notebook keeps the tab strip; its panes are empty, and each tab's content
        # stands in `tab_stack`, placed over the pane. A tab once shown stays mapped under the shown one, and a
        # switch raises it: Tk 8.6.12 spends about 0.47 ms per mapped widget each time a pane is mapped again
        # (80 frames: 40 ms through the notebook, 4 ms raised in a stack; the Alignment tab's 70 widgets were
        # 35-54 ms of every switch to it, ui.md section 9's budget 50)
        self.tab_panes = []           # type: List[ttk.Frame]
        self.tab_frames = []          # type: List[ttk.Frame]
        self.tabs = [None] * len(TAB_SPECS)   # type: List[Optional[TabBase]]
        self.tab_build_ms = {}        # type: Dict[str, float]
        self._stacked = set()         # type: set   tabs whose frame is placed (mapped) in the stack
        self._stack_rect = None       # type: Optional[tuple]
        for spec in TAB_SPECS:
            pane = ttk.Frame(self.notebook, takefocus=0)
            self.notebook.add(pane, text="  %s  " % spec.title)
            pane.bind("<Configure>", self._place_stack, add="+")
            self.tab_panes.append(pane)
        self.tab_stack = ttk.Frame(self.notebook, takefocus=0)   # created after the panes: above them
        for spec in TAB_SPECS:
            self.tab_frames.append(ttk.Frame(self.tab_stack))
        root.bind_all("<FocusIn>", self._focus_guard, add="+")
        names = [s.name for s in TAB_SPECS]
        start_tab = self.settings.get("ui.tab")
        start = names.index(start_tab) if start_tab in names else 0
        self.notebook.bind("<<NotebookTabChanged>>", lambda e: self._tab_changed())
        self.notebook.select(start)
        self._tab_changed()

        self._bind_keys()
        self.stall = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        self._mapped_bind = root.bind("<Map>", self._on_map, add="+")
        self._title()
        self._poll_id = root.after(POLL_MS, self._poll)

    # ------------------------------------------------------------------ window

    def _initial_geometry(self) -> str:
        g = self.app_settings.get("geometry")
        if isinstance(g, str) and "x" in g:
            try:
                w, rest = g.split("x", 1)
                h = rest.split("+", 1)[0]
                if int(w) >= MIN_SIZE[0] and int(h) >= MIN_SIZE[1]:
                    return g
            except ValueError:
                pass
        area = work_area()
        if area is None:
            area = (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        return first_geometry(area)

    def place_window(self, top: Any, size: str) -> None:
        """Size a dialog; in test mode it is mapped off screen like the main window."""
        background.follow(top, self.root, size)

    def _title(self) -> None:
        self.root.title("%s - %s" % (APP_TITLE, os.path.basename(self.workspace.rstrip("\\/")) or self.workspace))

    def _build_menu(self) -> None:
        root = self.root
        menu = tk.Menu(root, tearoff=0)
        filem = tk.Menu(menu, tearoff=0)
        filem.add_command(label="Open workspace...", command=self.ask_open_workspace)
        filem.add_command(label="New workspace...", command=self.ask_new_workspace)
        filem.add_separator()
        filem.add_command(label="Add folder...", accelerator="Ctrl+O", command=self.ask_add_folder)
        filem.add_command(label="Add files...", command=self.ask_add_files)
        filem.add_separator()
        filem.add_command(label="Exit", command=self.close)
        menu.add_cascade(label="File", menu=filem)
        # ui.md 3 (D-15): the project's names, told once and applied to every csv
        proj = tk.Menu(menu, tearoff=0)
        proj.add_command(label="Names...", command=lambda: self.open_names())
        proj.add_command(label="Image names...", command=lambda: self.open_image_names())
        menu.add_cascade(label="Project", menu=proj)
        view = tk.Menu(menu, tearoff=0)
        for i, spec in enumerate(TAB_SPECS):
            view.add_command(label=spec.title, accelerator="Ctrl+%d" % (i + 1),
                             command=lambda i=i: self.select_tab(i))
        view.add_separator()
        view.add_command(label="Jobs", accelerator="Ctrl+J", command=self.toggle_jobs)
        view.add_separator()
        # D-17, ui.md section 2: the size of what charts draw, and of the widgets themselves
        plot = self.plot_menu = tk.Menu(view, tearoff=0)
        plot.add_command(label="Smaller", accelerator="Ctrl+-", command=lambda: self.step_plot_scale(-1))
        plot.add_command(label="Larger", accelerator="Ctrl+=", command=lambda: self.step_plot_scale(1))
        plot.add_command(label="Reset", accelerator="Ctrl+0", command=lambda: self.step_plot_scale(0))
        plot.add_separator()
        self._plot_var = tk.StringVar(master=root, value="")
        for s in PLOT_STEPS:
            plot.add_radiobutton(label="%d %%" % int(round(s * 100)), value=_step_key(s), variable=self._plot_var,
                                 command=lambda s=s: self.set_plot_scale(s))
        plot.add_separator()
        self._plot_auto_var = tk.BooleanVar(master=root, value=True)
        plot.add_checkbutton(label="Grow with the window", variable=self._plot_auto_var,
                             command=lambda: self.set_plot_auto(self._plot_auto_var.get()))
        view.add_cascade(label="Plot size", menu=plot)
        ui = self.ui_menu = tk.Menu(view, tearoff=0)
        self._ui_var = tk.StringVar(master=root, value=_step_key(theme.ui_scale()))
        for s in theme.UI_STEPS:
            ui.add_radiobutton(label="%d %%" % int(round(s * 100)), value=_step_key(s), variable=self._ui_var,
                               command=lambda s=s: self.set_ui_scale(s))
        view.add_cascade(label="Interface size", menu=ui)
        menu.add_cascade(label="View", menu=view)
        helpm = tk.Menu(menu, tearoff=0)
        helpm.add_command(label="Shortcuts", accelerator="F1", command=self.show_shortcuts)
        helpm.add_command(label="About", command=self.show_about)
        menu.add_cascade(label="Help", menu=helpm)
        root.configure(menu=menu)
        self.menu = menu

    def _bind_keys(self) -> None:
        r = self.root
        for i in range(len(TAB_SPECS)):
            r.bind_all("<Control-Key-%d>" % (i + 1), lambda e, i=i: self.select_tab(i))
        r.bind_all("<Control-j>", lambda e: self.toggle_jobs())
        r.bind_all("<Control-o>", lambda e: self.ask_add_folder())
        r.bind_all("<F1>", lambda e: self.show_shortcuts())
        # Plot size (D-17): Ctrl+- / Ctrl+= (also Ctrl++ and the keypad) / Ctrl+0, and Ctrl+wheel over a
        # chart (the chart's own wheel zoom leaves Ctrl+wheel alone, inbox E-66)
        for seq, d in (("<Control-minus>", -1), ("<Control-KP_Subtract>", -1), ("<Control-equal>", 1),
                       ("<Control-plus>", 1), ("<Control-KP_Add>", 1), ("<Control-Key-0>", 0),
                       ("<Control-KP_0>", 0)):
            r.bind_all(seq, lambda e, d=d: self._plot_key(e, d))
        r.bind_all("<Control-MouseWheel>", self._plot_wheel, add="+")
        r.bind_all("<Button-3>", self._chart_menu, add="+")      # "Plot size for this chart"
        r.bind_all("<Escape>", lambda e: self.popover.hide() if self.popover.visible else None, add="+")
        r.bind_all("<Escape>", lambda e=None: self.scope.act_open(False) if self.scope.is_open() else None, add="+")

    def _on_map(self, e: Any) -> None:
        if e.widget is not self.root or self.mapped_s is not None:
            return
        self.mapped_s = time.perf_counter() - self.t0
        self.root.after_idle(self._first_paint)
        self.root.after_idle(self._drop_map_binding)

    def _drop_map_binding(self) -> None:
        """The root's <Map> binding fires for every widget of the window (the toplevel's bindtag): about
        300 Python calls on each tab switch, each waiting for the GIL while a job runs (W3-ui-tabs-e: the
        switch stalled Tk 40-60 ms during a model run). It is needed once; the binding goes after it."""
        fid = getattr(self, "_mapped_bind", None)
        if not fid:
            return
        self._mapped_bind = None
        try:
            script = self.root.bind("<Map>")
            kept = "\n".join(line for line in str(script).split("\n") if fid not in line)
            self.root.bind("<Map>", kept)
            self.root.deletecommand(fid)
        except tk.TclError:
            pass

    def _first_paint(self) -> None:
        self.first_paint_s = time.perf_counter() - self.t0
        if self.exit_when_mapped:
            heavy = sorted(m for m in HEAVY_MODULES if m in sys.modules)
            print("SEMLAB_MAPPED_S=%.3f SEMLAB_FIRST_PAINT_S=%.3f HEAVY_AT_MAP=%s"
                  % (self.mapped_s, self.first_paint_s, ",".join(heavy) or "-"))
            sys.stdout.flush()
            self.root.after(1, self.close)
            return
        if self.stall_report:
            self.stall.start()
        self.root.after(50, self._after_first_paint)

    def _after_first_paint(self) -> None:
        if self.closed:
            return
        if self.preload:
            self.jobs.submit(_preload_libraries, name="Loading libraries", key="app.preload",
                             on_done=self._libraries_loaded)
        else:
            self._open_project()
        if self.demo_jobs:
            self.start_demo_jobs()

    def _libraries_loaded(self, versions: Dict[str, str]) -> None:
        self.libraries = versions
        self._open_project()

    def _open_project(self) -> None:
        self.jobs.submit(open_project, self.workspace, name="Opening the project", key="app.project",
                         on_done=self._project_opened,
                         on_error=lambda exc, text: self.set_status("Could not open the workspace: %s" % exc,
                                                                    "error"))

    def _project_opened(self, pair: Any) -> None:
        if self.closed:
            return
        old = self.ws
        self.ws, self.store = pair
        self.tables.clear()
        self.tem_cache.drop()
        if self.warm_pool:
            self.jobs.warm_up()
        first = not self.ready
        if first:
            try:
                self._apply_plot_settings()     # remembered for the application, before any chart draws
            except Exception as exc:  # noqa: BLE001 - the window works without it
                self._report_error("plot size", exc)
        self.ready = True
        fns, self._ready_fns = self._ready_fns, []
        for fn in fns:
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - one tab must not stop the others
                self._report_error("when_ready", exc)
        if old is not None:
            self.bus.publish("project")
        self.refresh_labels()
        self.refresh_context()
        if first:
            self.root.after(IDLE_BUILD_DELAY_MS, self._idle_build)

    def open_names(self, csv: Optional[str] = None) -> Any:
        """Project > Names... (semlab.ui.widgets.names); `csv` is the file its preview shows."""
        from semlab.ui.widgets.names import open_names
        return open_names(self, csv=csv)

    def open_image_names(self) -> Any:
        from semlab.ui.widgets.imagenames import open_image_names
        return open_image_names(self)

    def names_saved(self, text: str = "") -> None:
        """The project's name map changed (Names... saved, or Treat as SEM csv remembered headers): no
        table read under the old names is served again (the workspace's own cache key holds the map's
        hash; the prepared tables here are dropped), the Registry summarises the csv it changed, and
        every tab reads its table again (contracts 1.2, 1.8; D-39: training, Predict one csv at a time
        and the members' facts all read through the workspace)."""
        self.tables.clear()
        if text:
            self.set_status(text, "ok")
        self.bus.publish("datasets", kind="sem")
        self.bus.publish("names")

    def when_ready(self, fn: Any) -> None:
        """Call `fn` on the Tk thread once the libraries are loaded and the project is open."""
        if self.ready:
            fn()
        else:
            self._ready_fns.append(fn)

    # ------------------------------------------------------------------ the project and the context

    def refresh_context(self) -> None:
        """Reload the context bar's choices (a thread job); called after anything that adds or
        removes a dataset, and when the SEM dataset changes."""
        if self.ws is None or self.closed:
            return
        self.jobs.submit(context_choices, self.ws, self.state.sem_dataset, name="Reading the datasets",
                         key="app.context", on_done=self._context_loaded)

    # ------------------------------------------------------------------ display names of csv (D-49)

    def refresh_labels(self) -> None:
        """Read the display names of the csv again (`project.label_book_job`: the workspace only, no csv row) and,
        when they name anything otherwise, rename every place at once: the context bar here, each tab on the bus's
        "labels" event (drawn again from what it holds; no table is read again)."""
        if self.ws is None or self.closed:
            return
        from semlab.ui.project import label_book_job
        self.jobs.submit(label_book_job, self.ws, self.state.sem_dataset, name="Reading the display names",
                         key="app.labels", on_done=self._labels_in,
                         on_error=lambda exc, t: self._report_error("display names", exc))

    def _labels_in(self, book: Any) -> None:
        if self.closed:
            return
        from semlab.ui.project import set_label_book
        if set_label_book(book):
            self._relabel_bar()
            self.bus.publish("labels")

    def _relabel_bar(self) -> None:
        from semlab.ui.project import relabel_options
        bar = self.context_bar
        for field in ("sem_dataset", "wafer"):
            bar.set_options(field, relabel_options(field, bar.options(field)))

    def _context_loaded(self, ch: Dict[str, Any]) -> None:
        from semlab.ui.project import relabel_options
        bar = self.context_bar
        for field in ("sem_dataset", "wafer", "carearea", "tem_dataset"):
            bar.set_options(field, relabel_options(field, ch.get(field, [])))
        st = self.state
        self.wafer_source = dict(ch.get("wafer_source") or {})
        # E-509: the SEM choices and each collection's csv of now; a Predict page built before follows them
        self.members_of = dict(ch.get("members_of") or {})
        self.bus.publish("choices")
        sem_ids = [v for v, _ in ch["sem_dataset"] if v != SEPARATOR]
        if st.sem_dataset not in sem_ids:
            # D-25: a project with several csv starts on "All SEM csv" (listed first)
            st.set(sem_dataset=sem_ids[0] if sem_ids else None)
            if sem_ids:
                return     # the context event reloads the choices of the new dataset
        changes = {}       # type: Dict[str, Any]
        cas = [v for v, _ in ch["carearea"]]
        if cas and st.carearea not in cas:
            # D-27: one care area is always chosen: the one last used in the project when it is
            # offered, else the first
            last = getattr(self, "_last_carearea", None)
            if last is None:
                last = self.settings.get("context.carearea")
            changes["carearea"] = last if last in cas else cas[0]
        wafers = [v for v, _ in ch["wafer"]]
        if wafers and st.wafer not in wafers:
            changes["wafer"] = None
        tems = [v for v, _ in ch["tem_dataset"]]
        if st.tem_dataset not in tems:
            changes["tem_dataset"] = None
        elif st.tem_dataset is None and len(tems) > 1 and not self._tem_autopicked:
            changes["tem_dataset"] = tems[1]
            self._tem_autopicked = True
        if changes:
            st.set(**changes)

    def _on_datasets(self, kind: str = "", **kw: Any) -> None:
        """A dataset changed: TEM matched to SEM data is matched again (W5-ui-wafer-by: a csv added, a
        collection's members or its wafer rule changed, a TEM dataset assigned), then the choices reload."""
        if kind == "sem":
            # E-508: a csv added, gone or rescanned, or a collection's members changed: no prepared table of a
            # collection is served again ("All SEM csv" held its six csv of before after Add folder: the
            # (collection, care area) and training keys did not change with the members)
            self.tables.drop(0)
        if kind != "roles":
            self.tem_cache.drop_sides()
            self.check_tem_match()
            self.refresh_labels()           # D-49: a csv added or gone, a collection's members or rule changed
        self.refresh_context()

    def _on_context(self, changed: Any, state: Any) -> None:
        if state.carearea is not None:
            self._last_carearea = state.carearea
            if "carearea" in changed and self.settings.get("context.carearea") != state.carearea:
                self.settings.set("context.carearea", state.carearea)    # remembered per project
        if "sem_dataset" in changed:
            self.refresh_labels()           # D-49: the wafers as the SEM data at hand names them
            self.refresh_context()
        if "sem_dataset" in changed or "tem_dataset" in changed:
            self.check_tem_match()

    # ------------------------------------------------------------------ TEM that finds no SEM wafer

    def check_tem_match(self) -> None:
        """Read how the TEM at hand matches the SEM data at hand (`Workspace.tem_for`, through the shared
        TemCache) and say what it left out in the line under the context bar (W5-ui-wafer-by)."""
        st = self.state
        if self.ws is None or self.closed or st.sem_dataset is None or st.tem_dataset is None:
            self.tem_words = None
            self.tem_line.clear()
            return
        from semlab.ui.project import tem_match_job
        self.jobs.submit(tem_match_job, self.ws, self.tem_cache, st.sem_dataset, st.tem_dataset,
                         name="Matching TEM to the SEM data", key="app.tem_match", on_done=self._tem_matched,
                         on_error=lambda exc, t: self.tem_line.clear())

    def _tem_matched(self, r: Dict[str, Any]) -> None:
        st = self.state
        if self.closed or r["sem_key"] != st.sem_dataset or r["tem_id"] != st.tem_dataset:
            return
        from semlab.ui.widgets.temline import unmatched_words
        self.tem_words = unmatched_words(r["tem_name"], r["unmatched"], r["n_matched"], r["collection"])
        self.tem_line.show(self.tem_words, r["collection"])

    def open_tem_assign(self) -> Any:
        """The line's Assign to csv...: the Registry's assignment of the TEM dataset at hand (ui.md 3)."""
        if self.state.tem_dataset is None:
            return None
        self.select_tab("registry")
        reg = self.tab("registry")
        return reg.act_assign_tem(tem_id=self.state.tem_dataset) if reg is not None else None

    def open_wafer_by_choice(self) -> Any:
        """The line's Lot + Wafer id...: the Registry's Collections card on the collection at hand, its "A wafer
        is" choice in view (the user picks; nothing is changed here)."""
        from semlab.ui.project import collection_id
        cid = collection_id(self.state.sem_dataset)
        if cid is None:
            return None
        self.select_tab("registry")
        reg = self.tab("registry")
        return reg.act_show_wafer_by(cid) if reg is not None else None

    def prepared(self, on_done: Any, key: str, name: str = "Loading the SEM table",
                 on_error: Any = None, training: bool = False, alignment: bool = False,
                 tolerance: bool = False) -> Any:
        """Submit a job for the prepared table of the context's SEM dataset and care area; `on_done`
        gets a semlab.ui.project.Prepared. Answers at once (in the next poll) when it is cached.
        `training` (the Model tab, W3-ui-few-dies): for a collection with a TEM dataset, the rows of the
        dies with TEM only (`project.prepare_training`). `alignment` (the Alignment tab, W3-ui-align-large):
        for a collection, a `project.FactsPrepared` (the collection's facts and the dies with TEM), or the
        whole table when `tolerance` (a typed tolerance) is set. Every table is read under the data scope's
        Rows condition (D-48, `semlab.ui.scope.rows`); one that keeps no row fails with `project.NoRowKept`."""
        if self.ws is None or self.state.sem_dataset is None:
            return None
        from semlab.ui.scope import rows
        w = rows(self)
        more = {"where": w} if w else {}

        def done(prep: Any) -> None:
            self._say_collection_notes(prep)
            on_done(prep)
        collection = is_collection(self.state.sem_dataset)
        if collection and name == "Loading the SEM table":
            name = "Loading the SEM collection"
        if alignment and collection and not tolerance:
            from semlab.ui.project import prepare_alignment
            return self.jobs.submit(prepare_alignment, self.ws, self.tables, self.tem_cache, self.state.sem_dataset,
                                    self.state.carearea, self.state.tem_dataset,
                                    name="Reading the facts of the SEM collection", key=key, on_done=done,
                                    on_error=on_error, **more)
        if training and collection and self.state.tem_dataset is not None:
            from semlab.ui.project import prepare_training
            return self.jobs.submit(prepare_training, self.ws, self.tables, self.tem_cache, self.state.sem_dataset,
                                    self.state.carearea, self.state.tem_dataset,
                                    name="Reading the dies with TEM of the SEM collection",
                                    key=key, on_done=done, on_error=on_error, **more)
        return self.jobs.submit(prepare_table, self.ws, self.tables, self.state.sem_dataset,
                                self.state.carearea, name=name, key=key, on_done=done, on_error=on_error, **more)

    def _say_collection_notes(self, prep: Any) -> None:
        """What a load could not take is said once per table (ui.md 2): for a collection the features
        left out, a csv that failed to load, a wafer found in two files; for any csv the loader's notes
        (D-33: "Column NOTE holds text ...: it is a column of the file, not a feature."). A click on the
        status message opens all of them."""
        notes = list(getattr(prep, "warnings", None) or [])
        key = (prep.dataset_id, prep.area, tuple(notes))
        if not notes or key in self._said_notes:
            return
        self._said_notes.add(key)
        self.collection_notes = notes
        from semlab.ui.project import csv_label
        shown = csv_label(name=prep.name) if getattr(prep, "collection", None) is None else prep.name   # D-49
        self.set_status(collection_note_line(shown, notes), "warn", details=notes, title="Notes of %s" % shown)

    def set_context(self, **fields: Any) -> None:
        """Test hook: pick context values by id, value or label (the SEM dataset first, then the
        others once its choices are loaded). Raises KeyError for a name that is not offered."""
        order = [f for f in ("sem_dataset", "tem_dataset", "carearea", "wafer") if f in fields]
        for f in set(fields) - set(order) - {"where"}:
            raise KeyError("unknown context field %r" % f)
        if "where" in fields:            # D-48: the scope's Rows condition, after the SEM data it belongs to
            rest = dict((f, v) for f, v in fields.items() if f != "where")
            if rest:
                self.set_context(**rest)
            self.scope.act_apply(fields["where"] or {})
            return
        for f in order:
            want = fields[f]
            value = self._context_value(f, want)
            if value is _MISSING:
                self.wait_idle()
                value = self._context_value(f, want)
            if value is _MISSING:          # the choices may predate the last change: read them again
                self.refresh_context()
                self.wait_idle()
                value = self._context_value(f, want)
            if value is _MISSING:
                raise KeyError("%s %r is not offered (choices: %s)" % (
                    f, want, ", ".join(lab for _, lab in self.context_bar.options(f))))
            self.state.set(**{f: value})
            if f == "sem_dataset":
                self.wait_idle()

    def _context_value(self, field: str, want: Any) -> Any:
        opts = self.context_bar.options(field)
        for v, lab in opts:
            if v == SEPARATOR:
                continue
            if want == v or (isinstance(want, str) and want == lab):
                return v
        if field == "sem_dataset" and isinstance(want, str):
            for v, lab in opts:              # "All SEM csv" for "All SEM csv (2 wafers)"
                if v != SEPARATOR and lab.startswith(want + " ("):
                    return v
        if field == "wafer" and isinstance(want, str):
            from semlab.ui.project import own_wafer_label
            for v, lab in opts:
                if v is not None and (want == v[1] or want == own_wafer_label(v[0], v[1])):
                    return v
        if field == "sem_dataset" and isinstance(want, str):
            from semlab.ui.project import label_book
            names = label_book().names       # D-49: a csv by its own name also when a display name is shown
            for v, lab in opts:
                if v != SEPARATOR and names.get(v) == want:
                    return v
        if want is None and field in ("wafer", "tem_dataset"):
            return None
        return _MISSING

    # ------------------------------------------------------------------ test hook

    def hold(self, name: str, after_id: Any = None) -> None:
        """Mark a pending piece of work (a debounce timer) so `wait_idle` waits for it."""
        self._pending[name] = after_id

    def release(self, name: str) -> None:
        self._pending.pop(name, None)

    def wait_idle(self, timeout_s: float = 30.0) -> bool:
        """Pump the Tk loop until no job is active, no event is undelivered and no debounce timer is
        pending (three checks in a row); False on timeout. Never call it from a Tk callback."""
        end = time.monotonic() + timeout_s
        quiet = 0
        while time.monotonic() < end and not self.closed:
            try:
                self.root.update()
                self.jobs.poll(POLL_BUDGET_MS)
                self.root.update_idletasks()
            except tk.TclError:
                return False
            busy = bool(self.jobs.active_jobs()) or self.jobs.pending_events() > 0 or bool(self._pending) \
                or not self.ready
            quiet = 0 if busy else quiet + 1
            if quiet >= 3:
                return True
            if busy:
                # a job's thread gets the GIL; the wait ends when a job posts an event (a job's end is seen at once,
                # not after the 15.6 ms a 5 ms sleep lasts on Windows: E-503)
                self.jobs.wait_event(0.005)
            else:
                # W7-ui-layout-rest (E-503): a quiet pass waits 2 ms on the clock, pumping Tk, instead of a sleep that
                # Windows rounds to 15.6 ms: three quiet passes took ~50 ms per call, ~1,700 calls a layout test
                spin = time.perf_counter() + 0.002
                while time.perf_counter() < spin:
                    try:
                        self.root.update()
                    except tk.TclError:
                        return False
        return False

    def _idle_build(self) -> None:
        """Build one unbuilt tab per idle slot, so a first visit is instant too."""
        if self.closed:
            return
        for i, tab in enumerate(self.tabs):
            if tab is None:
                self.root.after_idle(lambda i=i: self._ensure_tab(i))
                self.root.after(120, self._idle_build)
                return
        self._freeze_heap()

    def _freeze_heap(self) -> None:
        """Every tab is built: what lives now (the modules, the libraries, the tabs and their widgets) leaves the
        collector's full passes (`gc.freeze`; refcounting still frees it). A full pass walks every tracked object
        and holds the GIL meanwhile, from whatever thread starts it: over the ~100,000 objects of the libraries and
        the tabs it took 30-40 ms in a job thread, and a pass that fell beside a repaint pushed a Rows change past
        100 ms (W6-ui-after-scope). `close` unfreezes, so a closed window's objects can still be collected."""
        if self.closed or self.__dict__.get("_frozen"):
            return
        gc.collect(1)
        gc.freeze()
        self._frozen = True

    # ------------------------------------------------------------------ tabs

    def _ensure_tab(self, i: int) -> TabBase:
        tab = self.tabs[i]
        if tab is None and not self.closed:
            t0 = time.perf_counter()
            spec = TAB_SPECS[i]
            tab = create_tab(spec, self, self.tab_frames[i])
            tab.build()
            tab.build_ms = (time.perf_counter() - t0) * 1000.0
            self.tab_build_ms[spec.name] = tab.build_ms
            self.tabs[i] = tab
        return tab

    def _tab_changed(self) -> None:
        try:
            i = self.notebook.index("current")
        except tk.TclError:
            return
        if i == self._current:
            return
        prev = self._current
        if prev is not None and self.tabs[prev] is not None:
            self.tabs[prev].hide()
        self._current = i
        tab = self._ensure_tab(i)
        self._raise_frame(i, prev)
        tab.show()
        self.settings.set("ui.tab", TAB_SPECS[i].name)
        self.bus.publish("tab_shown", name=TAB_SPECS[i].name)

    def _place_stack(self, e: Any = None) -> None:
        """The stack takes the rectangle the notebook gives its current pane, and stays above the panes."""
        if e is None or self.closed:
            return
        rect = (int(e.x), int(e.y), int(e.width), int(e.height))
        if rect[2] <= 1 or rect[3] <= 1 or rect == self._stack_rect:
            return
        self._stack_rect = rect
        self.tab_stack.place(x=rect[0], y=rect[1], width=rect[2], height=rect[3])
        self.tab_stack.lift()

    def _raise_frame(self, i: int, prev: Optional[int]) -> None:
        """Show tab `i`'s frame: placed to the stack's size (mapped the first time, later only raised). The tab
        it covers keeps its size under it, so a window resize relays out the shown tab only, as the notebook
        did; one never laid out leaves the stack."""
        if prev is not None and prev != i and prev in self._stacked:
            p = self.tab_frames[prev]
            w, h = p.winfo_width(), p.winfo_height()
            if w > 1 and h > 1:
                p.place_configure(relwidth=0, relheight=0, width=w, height=h)
            else:
                p.place_forget()
                self._stacked.discard(prev)
        f = self.tab_frames[i]
        f.place(x=0, y=0, relwidth=1, relheight=1, width=0, height=0)
        f.lift()
        self._stacked.add(i)
        try:
            self.tab_stack.lift()
        except tk.TclError:
            pass

    def park_hidden_tabs(self) -> None:
        """Unmap the tabs stacked under the shown one, so that what asks `winfo_viewable` (a chart's plot size,
        semlab.plot) sees them hidden again; each is mapped again when next shown. For the rare changes of
        every chart (plot size, interface size)."""
        for i in sorted(self._stacked):
            if i != self._current:
                try:
                    self.tab_frames[i].place_forget()
                except tk.TclError:
                    pass
                self._stacked.discard(i)

    def tab_index_of(self, widget: Any) -> Optional[int]:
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

    def shows(self, widget: Any) -> bool:
        """The widget is on screen: viewable, and in the tab shown when it is in a tab (a tab stacked under the
        shown one is mapped and viewable to Tk)."""
        try:
            if not widget.winfo_viewable():
                return False
        except tk.TclError:
            return False
        i = self.tab_index_of(widget)
        return i is None or i == self._current

    def _focus_guard(self, e: Any = None) -> None:
        """Keyboard traversal never stops in a tab stacked under the shown one: the focus goes to the tab strip."""
        w = getattr(e, "widget", None)
        if w is None or isinstance(w, str) or self.closed:
            return
        i = self.tab_index_of(w)
        if i is not None and i != self._current:
            try:
                self.notebook.focus_set()
            except tk.TclError:
                pass

    def select_tab(self, which: Any) -> None:
        """Show a tab by index or name."""
        i = which if isinstance(which, int) else [s.name for s in TAB_SPECS].index(which)
        self.notebook.select(i)
        self._tab_changed()

    @property
    def current_tab(self) -> Optional[TabBase]:
        return None if self._current is None else self.tabs[self._current]

    def tab(self, name: str) -> TabBase:
        return self._ensure_tab([s.name for s in TAB_SPECS].index(name))

    # ------------------------------------------------------------------ jobs and messages

    def _poll(self) -> None:
        self._poll_id = None
        if self.closed:
            return
        try:
            self.jobs.poll(POLL_BUDGET_MS)
        except Exception as exc:  # noqa: BLE001 - the loop must go on
            self._report_error("poll", exc)
        self._poll_id = self.root.after(POLL_MS, self._poll)

    def set_status(self, text: str, kind: str = "info", details: Optional[List[str]] = None,
                   title: str = "") -> None:
        self.status_bar.set_message(text, kind, details=details, title=title)

    def show_notes(self, title: str, lines: List[str]) -> Any:
        """Every note of a status message in a copyable window (the status bar's click)."""
        import types
        self.notes_window = show_details(self.root, types.SimpleNamespace(
            name=title, error="", message="\n".join("- " + s for s in lines)))
        return self.notes_window

    def toast(self, text: str, action_text: Optional[str] = None, action: Any = None, kind: str = "info") -> None:
        self.toasts.show(text, action_text, action, kind=kind)

    def toggle_jobs(self) -> None:
        self.popover.toggle()

    # ------------------------------------------------------------------ plot size and interface size

    def plot_scale(self) -> float:
        return float(self.app_settings.get("plot.scale", 1.0) or 1.0)

    def set_plot_scale(self, factor: float, say: bool = True) -> float:
        """View > Plot size (D-17): every chart of every tab, remembered for the application. Shown charts
        redraw through their debounce (semlab.plot.set_plot_scale); hidden ones when shown."""
        f = min(PLOT_STEPS[-1], max(PLOT_STEPS[0], float(factor)))
        self.app_settings.set("plot.scale", f)
        self._plot_var.set(_step_key(f))
        self.park_hidden_tabs()         # a hidden tab's charts redraw when shown, not now
        if "semlab.plot" in sys.modules or self.ready:
            import semlab.plot as sp
            sp.set_plot_scale(f)
        for tab in self.tabs:
            if tab is not None and hasattr(tab, "on_plot_scale"):
                tab.on_plot_scale()
        if say:
            self._say_size("Plots %d %%" % int(round(f * 100)))
        return f

    def step_plot_scale(self, direction: int) -> float:
        """Smaller (-1), Larger (1), Reset (0)."""
        return self.set_plot_scale(next_step(PLOT_STEPS, self.plot_scale(), direction))

    def set_plot_auto(self, on: bool) -> None:
        """"Grow with the window": charts grow what they draw with their own size."""
        self.app_settings.set("plot.auto", bool(on))
        self._plot_auto_var.set(bool(on))
        self.park_hidden_tabs()
        if "semlab.plot" in sys.modules or self.ready:
            import semlab.plot as sp
            sp.set_auto_scale(bool(on))
        self._say_size("Plots grow with the window" if on else "Plots keep their size when the window grows")

    def _apply_plot_settings(self) -> None:
        import semlab.plot as sp
        sp.set_plot_scale(self.plot_scale())
        sp.set_auto_scale(bool(self.app_settings.get("plot.auto", True)))
        self._plot_var.set(_step_key(self.plot_scale()))
        self._plot_auto_var.set(bool(self.app_settings.get("plot.auto", True)))

    def _plot_key(self, e: Any, direction: int) -> Optional[str]:
        self.step_plot_scale(direction)
        return "break"

    def _plot_wheel(self, e: Any) -> Optional[str]:
        """Ctrl+wheel over a chart: the application's plot size, as Ctrl+= / Ctrl+-."""
        w = e.widget
        if "semlab.plot" not in sys.modules or isinstance(w, str):
            return None
        from semlab.plot import Chart
        if not isinstance(w, Chart):
            return None
        self.step_plot_scale(1 if getattr(e, "delta", 0) > 0 else -1)
        return "break"

    def set_chart_scale(self, chart: Any, factor: Optional[float]) -> None:
        """"Plot size for this chart": its own factor over the application's until reset (None)."""
        chart.set_scale(factor)
        self._say_size("This chart: %s" % ("as every chart (%d %%)" % int(round(self.plot_scale() * 100))
                                          if factor is None else "%d %%" % int(round(float(factor) * 100))))

    def chart_size_menu(self, parent: Any, chart_of: Any) -> Any:
        """The "Plot size for this chart" submenu: the steps and "As every chart"; `chart_of()` gives the
        chart it acts on (a tab's visible chart, or the one right-clicked)."""
        m = tk.Menu(parent, tearoff=0)
        m.add_command(label="As every chart", command=lambda: self.set_chart_scale(chart_of(), None))
        m.add_separator()
        for s in PLOT_STEPS:
            m.add_command(label="%d %%" % int(round(s * 100)),
                          command=lambda s=s: self.set_chart_scale(chart_of(), s))
        return m

    def _chart_menu(self, e: Any) -> Optional[str]:
        w = e.widget
        if "semlab.plot" not in sys.modules or isinstance(w, str):
            return None
        from semlab.plot import Chart
        if not isinstance(w, Chart):
            return None
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_cascade(label=chart_size_label(w), menu=self.chart_size_menu(menu, lambda: w))
        if not self.offscreen:      # D-18: never a popup from a background window
            menu.tk_popup(e.x_root, e.y_root)
        self.last_chart_menu = menu
        return "break"

    def set_ui_scale(self, factor: float) -> float:
        """View > Interface size (90 % to 150 %): fonts and spacing of the widgets through the theme, at
        once; tables take the new row height; remembered for the application."""
        f = min(theme.UI_STEPS[-1], max(theme.UI_STEPS[0], float(factor)))
        self.app_settings.set("ui.scale", f)
        self.park_hidden_tabs()         # hidden tabs relay out when shown, as the notebook did
        theme.apply(self.root, ui=f)
        self._ui_var.set(_step_key(f))
        from semlab.ui.widgets.virtualtable import fonts_changed
        fonts_changed()
        self.bus.publish("ui_scale", factor=f)
        self._say_size("Interface %d %%" % int(round(f * 100)))
        return f

    def _say_size(self, text: str) -> None:
        """The status bar says the new size for two seconds, then what it said before."""
        bar = self.status_bar
        before = getattr(self, "_size_before", None)
        if before is None:
            before = self._size_before = bar.text
        self.set_status(text, "info")
        if getattr(self, "_size_after", None) is not None:
            try:
                self.root.after_cancel(self._size_after)
            except tk.TclError:
                pass

        def back() -> None:
            self._size_after = None
            self._size_before = None
            if bar.text == text:
                self.set_status(before or "Ready", "info")
        self._size_after = self.root.after(PLOT_STATUS_MS, back)
        self.size_message = text

    def _on_job_error(self, handle: Any, exc: BaseException, text: str) -> None:
        line = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
        self.errors.append(text)
        sys.stderr.write("semlab: job %r failed:\n%s" % (handle.name, text))
        if handle.error is None:
            handle.error = text
        self.set_status("%s failed: %s" % (handle.name, line), "error")
        self.toast("%s failed: %s" % (handle.name, line), "Details",
                   lambda: show_details(self.root, handle), kind="error")

    def _on_bus_error(self, topic: str, exc: BaseException, text: str) -> None:
        self.errors.append(text)
        sys.stderr.write("semlab: event %r: %s" % (topic, text))
        self.set_status("Internal error (%s): %s" % (topic, exc), "error")

    def _on_tk_error(self, exc_type: Any, exc: BaseException, tb: Any) -> None:
        """Tk's report_callback_exception: the error, with the name of the callback that raised it (the
        first frame of the traceback outside tkinter), goes to App.errors, stderr and the status."""
        import traceback
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        frames = [fr for fr, _line in traceback.walk_tb(tb) if "tkinter" not in fr.f_code.co_filename]
        # the callback is the first frame outside tkinter; where it raised is in the traceback text
        name = frames[0].f_code.co_name if frames else "?"
        if not frames and tb is not None:
            # it failed before its first line (a lambda called with an argument it does not take): the
            # wrapper's function names it, with its file and line
            fn = getattr(tb.tb_frame.f_locals.get("self"), "func", None)
            code = getattr(fn, "__code__", None)
            if fn is not None:
                name = getattr(fn, "__qualname__", repr(fn)) + (
                    " (%s:%d)" % (code.co_filename, code.co_firstlineno) if code is not None else "")
        text = "Tk callback %s: %s" % (name, text)
        self.errors.append(text)
        sys.stderr.write("semlab: Exception in Tkinter callback %s" % text)
        try:
            self.set_status("Internal error (%s): %s" % (name, exc), "error")
        except Exception:  # noqa: BLE001 - the window may be closing
            pass

    def _report_error(self, where: str, exc: BaseException) -> None:
        import traceback
        text = traceback.format_exc()
        self.errors.append(text)
        sys.stderr.write("semlab: %s: %s" % (where, text))
        self.set_status("Internal error (%s): %s" % (where, exc), "error")

    # ------------------------------------------------------------------ settings

    def _schedule_settings_save(self) -> None:
        if self._save_id is None and not self.closed:
            self._save_id = self.root.after(SETTINGS_SAVE_DELAY_MS, self._save_settings_async)

    def _save_settings_async(self) -> None:
        self._save_id = None
        if self.closed:
            return
        self.settings.save_async(self.jobs)
        self.app_settings.save_async(self.jobs)

    # ------------------------------------------------------------------ menu commands

    def _command(self, name: str, **args: Any) -> None:
        self.tab("registry")          # the Registry handles the data commands: build it first
        if self.bus.publish("command", name=name, args=args) == 0:
            self.select_tab("registry")
            self.set_status("Adding data arrives with the Registry tab.", "warn")

    # -- dialogs: in test mode none is shown and the answer given by the caller is returned

    def ask_directory(self, title: str = "Add a folder", answer: Optional[str] = None) -> Optional[str]:
        if self.test_mode or self.offscreen:
            return answer
        return filedialog.askdirectory(parent=self.root, title=title, mustexist=True) or None

    def ask_open_file(self, title: str = "Open a file", answer: Optional[str] = None) -> Optional[str]:
        """One csv file (Add file... of a TEM dataset); in test mode `answer`."""
        if self.test_mode or self.offscreen:
            return answer
        return filedialog.askopenfilename(parent=self.root, title=title,
                                          filetypes=[("csv files", "*.csv"), ("All files", "*.*")]) or None

    def ask_files(self, title: str = "Add files", answer: Optional[List[str]] = None) -> List[str]:
        if self.test_mode or self.offscreen:
            return list(answer or [])
        return list(filedialog.askopenfilenames(
            parent=self.root, title=title,
            filetypes=[("Data files", "*.csv *.tif *.tiff"), ("All files", "*.*")]) or [])

    def confirm(self, title: str, text: str, answer: Optional[bool] = None) -> bool:
        """A yes/no question; in test mode `answer` (default yes)."""
        if self.test_mode or self.offscreen:
            return True if answer is None else bool(answer)
        return bool(messagebox.askyesno(title, text, parent=self.root))

    def tem_names(self) -> List[str]:
        """The TEM datasets' names as the context bar lists them."""
        return [lab for v, lab in self.context_bar.options("tem_dataset") if v is not None]

    def ask_string(self, title: str, prompt: str, initial: str = "", answer: Optional[str] = None) -> Optional[str]:
        """A one-line text question (a collection's name); in test mode `answer`."""
        if self.test_mode or self.offscreen:
            return answer
        from tkinter import simpledialog
        return simpledialog.askstring(title, prompt, initialvalue=initial, parent=self.root)

    def ask_add_folder(self, answer: Optional[str] = None) -> None:
        path = self.ask_directory("Add a folder", answer)
        if path:
            self._command("add_folder", paths=[path])

    def ask_add_files(self, answer: Optional[List[str]] = None) -> None:
        paths = self.ask_files("Add files", answer)
        if paths:
            self._command("add_files", paths=list(paths))

    def ask_open_workspace(self, answer: Optional[str] = None) -> None:
        path = self.ask_directory("Open workspace", answer)
        if path:
            self.open_workspace(path)

    def ask_new_workspace(self, answer: Optional[str] = None) -> None:
        if self.test_mode or self.offscreen:
            path = answer
        else:
            path = filedialog.askdirectory(parent=self.root, title="New workspace (pick or make an empty folder)",
                                           mustexist=False)
        if path:
            self.open_workspace(path)

    def open_workspace(self, path: str) -> None:
        """Switch workspace: the settings are read in a thread job; tabs go stale."""
        path = os.path.abspath(path)
        self.settings.save_async(self.jobs)
        self.set_status("Opening workspace %s..." % path)
        self.jobs.submit(_load_workspace_settings, path, name="Opening workspace", key="app.workspace",
                         on_done=lambda s: self._workspace_opened(path, s))

    def _workspace_opened(self, path: str, settings: WorkspaceSettings) -> None:
        self.workspace = path
        self.settings = settings
        self.settings.on_change = lambda key: self._schedule_settings_save()
        self.app_settings.remember_workspace(path)
        self._title()
        self._tem_autopicked = False
        self._last_carearea = None
        self.wafer_source = {}
        self.members_of = {}            # E-509: {collection value: [csv names]} of the top bar's choices
        self._said_notes = set()
        self.collection_notes = []
        from semlab.ui.project import set_label_book
        set_label_book(None)                         # D-49: another project's display names name nothing here
        self.scope.wheres = self.scope._load()       # D-48: the conditions kept with this project
        self.state.set(sem_dataset=None, tem_dataset=None, wafer=None, carearea=None, die=None, feature=None,
                       where=None)
        self.bus.publish("workspace", path=path)
        self._open_project()
        for tab in self.tabs:
            if tab is not None:
                tab.tracker.invalidate()
        self.set_status("Workspace %s" % path, "ok")

    def show_shortcuts(self) -> None:
        top = tk.Toplevel(self.root)
        background.follow(top, self.root, "")      # also makes it transient, before it is treated
        top.title("Shortcuts")
        top.configure(background=theme.COLORS["bg"])
        f = ttk.Frame(top, padding=theme.px(16))
        f.grid(row=0, column=0, sticky="nsew")
        for r, (keys, what) in enumerate(SHORTCUTS):
            ttk.Label(f, text=keys, font="TkHeadingFont").grid(row=r, column=0, sticky="w", padx=(0, theme.px(16)))
            ttk.Label(f, text=what).grid(row=r, column=1, sticky="w")
        ttk.Button(f, text="Close", command=top.destroy).grid(row=len(SHORTCUTS), column=1, sticky="e",
                                                               pady=(theme.px(12), 0))
        top.bind("<Escape>", lambda e: top.destroy())

    def show_about(self) -> None:
        from semlab import __version__
        libs = ", ".join("%s %s" % kv for kv in sorted(self.libraries.items())) or "loading..."
        text = "%s %s\nPython %s, Tk %s\n%s\n\nWorkspace: %s" % (
            APP_TITLE, __version__, sys.version.split()[0], tk.TkVersion, libs, self.workspace)
        if self.test_mode or self.offscreen:      # a native box cannot be cloaked (D-18)
            self.set_status(text.replace("\n", "  "))
            return
        messagebox.showinfo("About", text, parent=self.root)

    # ------------------------------------------------------------------ demo jobs

    def start_demo_jobs(self) -> List[Any]:
        """Long fake jobs of each kind (developer option --demo-jobs)."""
        from semlab.runtime import demo
        j = self.jobs
        done = lambda what: (lambda r: self.toast("%s finished" % what, kind="ok"))  # noqa: E731
        handles = [
            j.submit(demo.thread_work, 8.0, name="Demo: reading files", on_done=done("Reading files")),
            j.submit(demo.thread_work, 14.0, name="Demo: loading a table", on_done=done("Loading a table")),
            j.submit(demo.thread_work, 4.0, True, name="Demo: a job that fails"),
            j.submit_process(demo.busy_cpu, 6.0, name="Demo: fitting a model (process)",
                             on_done=done("Fitting a model")),
            j.submit_map(demo.map_item, [(i, 0.6, i == 7) for i in range(24)],
                         name="Demo: image features (process map)", tolerate_errors=True,
                         on_done=done("Image features")),
        ]
        self.set_status("Demo jobs started: Ctrl+J lists them; Cancel stops one.")
        self.popover.show()
        return handles

    # ------------------------------------------------------------------ running and closing

    def run(self) -> None:
        self.root.mainloop()
        if not self.closed:
            self.close()
        if self._own_jobs:
            self.jobs.shutdown(wait=True)

    def close(self) -> None:
        """Save settings, stop the jobs, destroy the window. Safe to call twice. Every step is
        guarded: whatever fails, the window is destroyed and the jobs are stopped."""
        if self.closed:
            return
        self.closed = True
        from semlab.ui.project import set_label_book
        steps = [self._close_report, self._close_save, self._close_tabs, lambda: set_label_book(None)]
        if self._own_jobs:
            steps.append(lambda: self.jobs.shutdown(wait=False))
        steps += [self._cancel_pending_afters, self.root.destroy, self._drop_tcl_commands, gc.unfreeze,
                  tkthread.release]
        for step in steps:
            try:
                step()
            except Exception as exc:  # noqa: BLE001 - closing must always finish
                sys.stderr.write("semlab: while closing: %s: %s\n" % (type(exc).__name__, exc))
        sys.setswitchinterval(self._old_switch_interval)

    def _close_report(self) -> None:
        if self.stall.running:
            self.stall.stop()
        if self.stall_report:
            print(StallMonitor.format_report(self.stall.report()))
            sys.stdout.flush()

    def _close_save(self) -> None:
        if self.root.state() == "normal":
            g = self.root.geometry()
            # off screen (tests) only the size is kept: the off-screen place is not the user's
            self.app_settings.set("geometry", g.split("+", 1)[0] if self.offscreen else g)
        for s in (self.settings, self.app_settings):
            try:
                if s.dirty:
                    s.save()          # at exit, on this thread: the window is going away anyway
            except OSError as exc:
                sys.stderr.write("semlab: could not save %s: %s\n" % (s.path, exc))

    def _close_tabs(self) -> None:
        for tab in self.tabs:
            if tab is not None:
                tab.destroy()
        self.popover.destroy()

    def _cancel_pending_afters(self) -> None:
        """Drop every scheduled `after` of the interpreter, so none fires into a destroyed window.
        Cancelled at the Tcl level: Tk's own timers (a ttk progressbar's) carry a Tcl list as their
        script, which `after_cancel` cannot take."""
        tcl = self.root.tk
        for after_id in tcl.splitlist(tcl.call("after", "info")):
            try:
                tcl.call("after", "cancel", after_id)
            except tk.TclError:
                pass

    def _drop_tcl_commands(self) -> None:
        """After the window is destroyed: delete every Python command the interpreter still holds (the afters
        cancelled at the Tcl level above, registered callbacks of widgets Tk destroyed by itself). Tcl holds each
        command's callback, which holds its widget, the tab and so the whole App, from C where the collector
        does not look, and tkthread keeps the interpreter until `release`: every closed App of a test process
        stayed alive with its tables, and the full collections of the UI suite grew from 10 ms to 160 ms and
        stalled the Tk thread past 100 ms (W6-ui-after-scope). tkinter names its commands id + function name;
        Tcl's and Tk's own never start with a digit. Each is replaced by a command that holds nothing (Tcl lets
        go of the old callback), not deleted: a tkinter Variable deletes its trace commands itself when it goes,
        and one already deleted raised "can't delete Tcl command" there."""
        tcl = self.root.tk
        for name in tcl.splitlist(tcl.call("info", "commands")):
            name = str(name)
            if name[:1].isdigit():
                try:
                    tcl.createcommand(name, _dropped_command)
                except tk.TclError:
                    pass


def _dropped_command(*args: Any) -> None:
    """What a closed App's Tcl commands call from then on: nothing (App._drop_tcl_commands)."""
    return None


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m semlab", description="SEM/TEM Lab")
    p.add_argument("--workspace", help="workspace folder (default: the last one, or ~/.semlab/default)")
    p.add_argument("--stall-report", action="store_true",
                   help="measure Tk-thread stalls during the session and print the report on exit")
    p.add_argument("--demo-jobs", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--exit-when-mapped", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--no-preload", action="store_true", help=argparse.SUPPRESS)
    return p.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    t0 = time.perf_counter()
    multiprocessing.freeze_support()
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    app = App(workspace=args.workspace, stall_report=args.stall_report, demo_jobs=args.demo_jobs,
              preload=not args.no_preload and not args.exit_when_mapped, t0=t0,
              exit_when_mapped=args.exit_when_mapped)
    app.run()
    return 0
