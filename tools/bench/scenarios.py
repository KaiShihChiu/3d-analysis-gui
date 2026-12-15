"""The scenarios G1 to G7. Each is a function `(ctx) -> list of Line`; a Line is ok, fail, skip or
invalid (over budget while the idle baseline showed a loaded machine)."""
import gc
import importlib
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

from tools.bench import BUDGETS_MS, IDLE_P95_LOADED_MS, IDLE_SECONDS

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class Line(object):
    def __init__(self, scenario, status, text):
        self.scenario, self.status, self.text = scenario, status, text

    def __str__(self):
        mark = {"ok": "OK  ", "fail": "FAIL", "skip": "--  ", "invalid": "N/V ", "info": "    "}[self.status]
        return "%s %-4s %s" % (mark, self.scenario, self.text)


def idle_baseline(seconds=IDLE_SECONDS):
    """Stall report of an idle Tk loop (no jobs of ours): how loaded the machine is right now. The same
    measurement as tests/ui/helpers.idle_lateness. None when semlab.runtime is missing."""
    try:
        runtime = need("semlab.runtime", "StallMonitor")
    except Missing:
        return None
    try:
        root = _tk("400x300")
    except Missing:
        return None
    try:
        mon = runtime.StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        mon.start()
        root.after(int(seconds * 1000), root.quit)
        root.mainloop()
        mon.stop()
        return mon.report()
    finally:
        root.destroy()


def judge(lines, baselines):
    """Mark the over-budget lines of a scenario 'invalid' when a baseline taken around it was loaded."""
    loaded = [b for b in baselines if b is not None and b["p95_ms"] > IDLE_P95_LOADED_MS]
    if not loaded:
        return lines
    out = []
    for l in lines:
        if l.status == "fail":
            l = Line(l.scenario, "invalid", "%s  -- not valid: the machine was loaded (idle Tk p95 %.1f ms, quiet "
                     "is under %.0f ms)" % (l.text, loaded[0]["p95_ms"], IDLE_P95_LOADED_MS))
        out.append(l)
    return out


class Missing(Exception):
    pass


def need(module, *names):
    try:
        mod = importlib.import_module(module)
    except Exception as e:
        raise Missing("%s (%s)" % (module, type(e).__name__))
    for n in names:
        if not hasattr(mod, n):
            raise Missing("%s.%s" % (module, n))
    return mod


def stub(scenario, what, package):
    return Line(scenario, "skip", "%s: not measured yet: needs %s" % (what, package))


def within(scenario, what, value_ms, budget_ms, extra=""):
    status = "ok" if value_ms <= budget_ms else "fail"
    return Line(scenario, status, "%s: %.1f ms (budget %.0f ms)%s" % (what, value_ms, budget_ms, extra))


class Context(object):
    def __init__(self, preset="real", png_dir=None):
        self.preset = preset
        self._fixture = None
        self._tmp = tempfile.mkdtemp(prefix="semlab-bench-")
        self.png_dir = png_dir
        self._frames = {}

    def pngs(self):
        """The folder the G7 PNGs go to; it outlives the run, for the main session to look at."""
        if self.png_dir is None:
            self.png_dir = tempfile.mkdtemp(prefix="semlab-bench-png-")
        elif not os.path.isdir(self.png_dir):
            os.makedirs(self.png_dir)
        return self.png_dir

    def sem_frame(self, data, files):
        """SEM files of the fixture, care area LE500, with local coordinates (cached per run)."""
        import pandas as pd
        key = tuple(files)
        if key not in self._frames:
            root, _ = self.fixture()
            tables = [data.load_sem_csv(os.path.join(root, f)) for f in files]
            df = pd.concat([t.df for t in tables], ignore_index=True)
            df, features = data.expand_careareas(df, tables[0].features, mode="filter", carearea="LE500")
            df, _ = data.add_local_coords(df)
            self._frames[key] = (df, features)
        return self._frames[key]

    def fixture(self):
        if self._fixture is None:
            from tools.synth import make_fixtures
            root = os.path.join(self._tmp, self.preset)
            self._fixture = (root, make_fixtures(root, preset=self.preset))
        return self._fixture

    def tmp(self, name):
        p = os.path.join(self._tmp, name)
        if not os.path.isdir(p):
            os.makedirs(p)
        return p


def _tk(size="800x600"):
    """A Tk root in the background (decision D-18): mapped and painting at `size`, cloaked (or, when
    the cloak fails, outside the virtual screen) and unable to activate. Raises Missing without
    semlab.ui.background: the bench never shows a window on the screen."""
    bg = need("semlab.ui.background", "make_background")
    import tkinter
    root = tkinter.Tk()  # desktop-ok: the bench's background helper; make_background runs before the first update
    bg.make_background(root, size)
    root.update()
    return root


def _resize(root, size):
    """A new size only: the position make_background chose (cloaked inside the screen, or the
    off-screen fallback) stays."""
    root.geometry(size.split("+", 1)[0].split("-", 1)[0])


CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def background_kwargs():
    """subprocess arguments for a child of the bench (decision D-18): SEMLAB_BACKGROUND=1,
    SW_SHOWNOACTIVATE and no console window."""
    env = dict(os.environ)
    env["SEMLAB_BACKGROUND"] = "1"
    kw = {"env": env}
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 4          # SW_SHOWNOACTIVATE
        kw["startupinfo"] = si
        kw["creationflags"] = CREATE_NO_WINDOW
    return kw


# ---- G1 -----------------------------------------------------------------------------------------

def g1_startup(ctx):
    try:
        need("semlab.ui.app", "main")
    except Missing as m:
        return [stub("G1", "startup to window mapped", m)]
    t0 = time.perf_counter()
    subprocess.run([sys.executable, "-c", "pass"], check=True, **background_kwargs())
    interpreter_ms = (time.perf_counter() - t0) * 1000.0
    try:
        r = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "tools", "bench", "app_driver.py"),
                            ctx.tmp("ws_g1"), "1.5"], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=60, **background_kwargs())
    except subprocess.TimeoutExpired:
        return [Line("G1", "fail", "startup: the application did not exit within 60 s of being closed")]
    mapped = [l.split()[1] for l in r.stdout.splitlines() if l.startswith("E2E_MAPPED")]
    if not mapped or mapped[0] == "none":
        return [Line("G1", "fail", "startup: the window was never mapped (exit %d)" % r.returncode)]
    total = interpreter_ms + float(mapped[0]) * 1000.0
    return [within("G1", "startup to window mapped", total, BUDGETS_MS["startup"],
                   "  (interpreter %.0f ms + script %.0f ms)" % (interpreter_ms, float(mapped[0]) * 1000.0))]


# ---- G2, G3: need the application ---------------------------------------------------------------

def g2_stall_during_work(ctx):
    return [stub("G2", "Tk lateness while a 200,000-row csv loads, 5,000 files scan, thumbnails and a "
                       "three-scheme validation run", "semlab.ui (an App test hook)")]


def g3_tab_switching(ctx):
    return [stub("G3", "30 tab switches during G2, paint time and job ids unchanged",
                 "semlab.ui (an App test hook)")]


# ---- G4 -----------------------------------------------------------------------------------------

def g4_drawing(ctx):
    lines = []
    try:
        plot = need("semlab.plot", "ScatterChart")
        root = _tk("800x600")
    except Missing as m:
        lines.append(stub("G4", "chart draw for 5,000 and 200,000 points", m))
    else:
        try:
            rng = np.random.RandomState(0)
            for n, key in ((5000, "chart_5k"), (200000, "chart_200k")):
                chart = plot.ScatterChart(root, width=640, height=480)
                chart.pack(fill="both", expand=True)
                root.update()
                x, y = rng.normal(size=n), rng.normal(size=n)
                t0 = time.perf_counter()
                chart.set_data(x, y)
                root.update()
                draw = (time.perf_counter() - t0) * 1000.0
                lines.append(within("G4", "scatter %d points, draw" % n, draw, BUDGETS_MS[key]))
                t0 = time.perf_counter()
                _resize(root, "700x560")
                root.update()
                chart.redraw()
                root.update()
                lines.append(within("G4", "scatter %d points, redraw on resize" % n,
                                    (time.perf_counter() - t0) * 1000.0, BUDGETS_MS[key]))
                chart.destroy()
                _resize(root, "800x600")
        finally:
            root.destroy()
    lines.append(stub("G4", "VirtualTable repaint at 1,000,000 rows", "semlab.ui.widgets (VirtualTable)"))
    lines.append(stub("G4", "filter keystroke lateness over 10,000 rows", "semlab.ui.widgets (VirtualTable)"))
    return lines


# ---- G5 -----------------------------------------------------------------------------------------

def _sem_files(truth, tem_name):
    sem = truth["tem_files"][tem_name].get("sem", "sem/*.csv")
    return sorted(truth["sem_files"]) if sem == "sem/*.csv" else [sem]


def _tem(data, root, info):
    path = os.path.join(root, info["path"])
    mapping = data.sniff_tem_csv(path).mapping
    if not info.get("has_lot_wafer", True):
        mapping.default_lot, mapping.default_wafer = info["default_lot"], info["default_wafer"]
    return data.load_tem_csv(path, mapping)


def g5_alignment(ctx):
    """Alignment search on every TEM file of the preset, and the modelling table of the largest one."""
    try:
        data = need("semlab.data", "load_sem_csv", "expand_careareas", "add_local_coords", "feature_points",
                    "position_grid", "sniff_tem_csv", "load_tem_csv", "search_alignment", "build_model_table",
                    "location_groups", "AlignmentSpec")
    except Missing as m:
        return [stub("G5", "alignment search, one feature, all dies with TEM", m)]
    root, truth = ctx.fixture()
    lines, largest = [], None
    for name in sorted(truth["tem_files"]):
        info = truth["tem_files"][name]
        df, features = ctx.sem_frame(data, _sem_files(truth, name))
        tem = _tem(data, root, info)
        worst = name == "line_full"
        times, res = [], None
        for _ in range(1 if worst else 3):
            t0 = time.perf_counter()
            points, grid = data.position_grid(data.feature_points(df, "GLR_FSW_L0"))
            res = data.search_alignment(points, tem, grid, feature="GLR_FSW_L0")
            times.append((time.perf_counter() - t0) * 1000.0)
        n_dies = tem[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates().shape[0]
        lines.append(within("G5", "alignment search %s (%s, %d dies with TEM, %d values, %d candidates), %s"
                            % (name, ctx.preset, n_dies, len(tem), int(getattr(res, "n_candidates", -1)),
                               "one run" if worst else "median of 3"),
                            float(np.median(times)), BUDGETS_MS["alignment_worst" if worst else "alignment"]))
        if largest is None or info["model_rows"] > largest[1]["model_rows"]:
            largest = (name, info, df, features, tem)
    name, info, df, features, tem = largest
    e = info["expected"]
    spec = data.AlignmentSpec(kind=e["kind"], axis=e["axis"], index=e["index"], reverse=e["reverse"],
                              offset=e["offset"])
    t0 = time.perf_counter()
    al = {}
    for g in data.location_groups(df, features):
        al[g.key] = spec if "GLR_FSW_L0" in g.features else data.AlignmentSpec(kind="die")
    mt = data.build_model_table(df, features, tem, al)
    dt = (time.perf_counter() - t0) * 1000.0
    lines.append(within("G5", "modelling table of %s: %d rows by %d features" % (name, len(mt.df), len(mt.features)),
                        dt, BUDGETS_MS["model_table"]))
    ctx._frames.clear()     # the SEM frames are not needed after G5; the later scenarios start lighter
    return lines


# ---- G7 -----------------------------------------------------------------------------------------

def _timed_draw(root, make, fill, n=3):
    """Draw a new chart `n` times; the last one is kept (for its PNG). Returns (chart, times in ms).
    One sample of a few tens of ms is at the mercy of the scheduler on a machine where other work
    runs, so the line reports the median of `n` and the worst."""
    times, chart = [], None
    for k in range(n):
        if chart is not None:
            chart.destroy()
        chart = make()
        chart.pack(fill="both", expand=True)
        root.update()
        gc.collect()    # a collection of the bench's own G5 frames must not land inside the widget's draw
        t0 = time.perf_counter()
        fill(chart)
        root.update()
        times.append((time.perf_counter() - t0) * 1000.0)
    return chart, times


def _drawn(what, times, budget):
    return within("G7", "%s, median of %d" % (what, len(times)), float(np.median(times)), budget,
                  "  (each %s ms)" % ", ".join("%.0f" % t for t in times))


def g7_scale(ctx):
    """The owner's scale on the widgets: 600 points in one die, 50 dies of 600 positions, 30,000 points
    in the parity plot. Each is drawn on a mapped window, timed, and saved as a PNG."""
    try:
        plot = need("semlab.plot", "DieMap", "LineChart", "LineSeries", "ScatterChart")
        root = _tk("900x640")
    except Missing as m:
        return [stub("G7", "position diagram 600 points, Across structures 50 x 600, parity 30,000", m)]
    rng = np.random.RandomState(7)
    rows, cols = np.divmod(np.arange(600), 20)           # the real grid: 30 rows by 20 columns
    x, y = 0.5 + 0.45 * cols, 0.5 + 0.35 * rows
    pngs = ctx.pngs()
    lines = []
    try:
        values = rng.normal(size=600)
        chart, ms = _timed_draw(root, lambda: plot.DieMap(root, width=880, height=620),
                                lambda c: c.set_points(x, y, row=rows, col=cols, values=values, unit="nm"))
        chart.export_png(os.path.join(pngs, "g7_diemap_600.png"))
        lines.append(_drawn("position diagram, 600 points with row and column guides", ms, BUDGETS_MS["diemap_600"]))
        chart.destroy()
        cats = ["P%d" % i for i in range(600)]
        base = np.cumsum(rng.normal(size=600)) * 0.1
        series = [plot.LineSeries(name="die %d" % d, y=base + rng.normal(0, 0.5) + rng.normal(0, 0.2, 600),
                                  emphasis=(d == 0)) for d in range(50)]
        chart, ms = _timed_draw(root, lambda: plot.LineChart(root, width=880, height=620),
                                lambda c: c.set_series(series, categories=cats))
        chart.export_png(os.path.join(pngs, "g7_across_50x600.png"))
        lines.append(_drawn("Across structures, 50 dies of 600 positions", ms, BUDGETS_MS["across_50x600"]))
        chart.destroy()
        t = rng.normal(size=30000)
        p = t + rng.normal(0, 0.3, 30000)
        chart, ms = _timed_draw(root, lambda: plot.ScatterChart(root, width=880, height=620),
                                lambda c: c.set_data(t, p, identity=True))
        chart.export_png(os.path.join(pngs, "g7_parity_30k.png"))
        lines.append(_drawn("parity plot, 30,000 points", ms, BUDGETS_MS["scatter_30k"]))
        chart.destroy()
    finally:
        root.destroy()
    lines.append(Line("G7", "info", "PNGs to look at (label overlap is judged by eye): %s" % pngs))
    return lines


# ---- G6 -----------------------------------------------------------------------------------------

def _work(ctx, i):
    time.sleep(0.03)
    return i


def g6_supersede(ctx):
    try:
        runtime = need("semlab.runtime", "JobManager", "StallMonitor")
    except Missing as m:
        return [stub("G6", "20 context changes 10 ms apart give one result, the last", m)]
    try:
        root = _tk("800x600")
    except Missing as m:
        return [stub("G6", "20 context changes 10 ms apart give one result, the last", m)]
    jm = runtime.JobManager(io_threads=4, cpu_processes=1)
    monitor = runtime.StallMonitor(root.after, 10, cancel=root.after_cancel)
    results, state = [], {"fired": 0, "end": None, "pending": None}

    def poll():
        jm.poll(8.0)
        state["pending"] = root.after(15, poll) if state["end"] is None else None

    def fire():
        i = state["fired"]
        jm.submit(_work, i, name="bench view %d" % i, key="bench.view", on_done=results.append)
        state["fired"] += 1
        if state["fired"] < 20:
            root.after(10, fire)

    try:
        monitor.start()
        state["pending"] = root.after(15, poll)
        root.after(10, fire)
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 10.0:
            root.update()
            if state["fired"] == 20 and not any(j.active for j in jm.jobs()):
                break
            time.sleep(0.002)
        for _ in range(5):
            jm.poll(8.0)
            root.update()
        state["end"] = time.perf_counter()
        monitor.stop()
        rep = monitor.report()
    finally:
        state["end"] = state["end"] or time.perf_counter()
        if state["pending"] is not None:
            root.after_cancel(state["pending"])    # else Tk runs the poll after the root is gone
        jm.shutdown(wait=False)
        root.destroy()
    lines = [Line("G6", "ok" if results == [19] else "fail",
                  "supersede: 20 submits 10 ms apart -> results %s (want [19])" % results)]
    lines.append(Line("G6", "ok" if rep.get("p99_ms", 1e9) < BUDGETS_MS["stall_p99"]
                      and rep.get("max_ms", 1e9) < BUDGETS_MS["stall_max"] else "fail",
                      "Tk lateness meanwhile: p99 %.1f ms, max %.1f ms over %d ticks (budget p99 < %.0f, max < %.0f)"
                      % (rep.get("p99_ms", float("nan")), rep.get("max_ms", float("nan")), int(rep.get("n", 0)),
                         BUDGETS_MS["stall_p99"], BUDGETS_MS["stall_max"])))
    return lines


SCENARIOS = [("G1", g1_startup), ("G2", g2_stall_during_work), ("G3", g3_tab_switching),
             ("G4", g4_drawing), ("G5", g5_alignment), ("G6", g6_supersede), ("G7", g7_scale)]
