"""Tests check what somebody thought of; the defects of a window are what nobody thought of: a
column too narrow, a row of controls crowded at the small size, a panel that jumps when the data
arrives. The walk drives the application through every tab and state at every window size and dpi,
unseen, and leaves for each step a picture and its measurements in one HTML report.

    python tools/walk/walk.py                       # steps from tools/walk/steps.py -> report/index.html
    python tools/walk/walk.py --quick               # the first size and dpi only
    python tools/walk/walk.py --no-capture          # layout and chart rules only (no pictures)
    python tools/walk/walk.py --steps my_steps.py --out out/report --sizes 1280x775,2048x1152 --dpi 96,120

The steps file is plain Python: `make_app(root) -> app`, `STEPS` (a list of dicts) and, optionally,
`SIZES`, `DPIS`, `ALLOW` (names of probe widgets that may change) and `TITLE`.

A step is a dict; its keys are done in this order:
    "tab": name          select the tab (app.select(name))
    "set": {key: value}  set context values (app.set_context(key, value))
    "call": name         call a named action: app.<name>(*args, **kwargs); dotted names reach
                         into the app ("data_tab.load_sample"); a callable is called with the app
    "args", "kwargs"     ... its arguments
    "wait": True         wait until the app is idle (the default after any action); a number is
                         milliseconds to pump; a callable(app) is waited for
    "timeout": 30        seconds the wait may take
    "expect": {key: v}   the values the state must show, compared with `app.test_state()` before
                         the capture ("table.rows": 3 reaches into nested dicts; without
                         test_state the key is an attribute path of the app); each is a row of the
                         report with what was expected and what was read. A callable(app) instead:
                         False or a text means the state asked was not reached
    "state": name        record the step under this state name: capture, layout, charts, stall
    "allow": [names]     probe widgets that may differ from the tab's first state in this step
    "may_repeat": True   this step's picture may equal another's (not counted as identical)

What the walk asks of the application (each optional but `select`; all duck-typed):
    app.select(name), app.current_tab() -> name       the view is checked before every capture
    app.set_context(key, value), app.is_idle() -> bool, app.close()
    app.probe_widgets() -> {name: widget}             the containers whose geometry must not move
    app.charts() -> {name: chart}                     objects with layout(); checked with
                                                      tkkit.plot.rules.check_chart when importable
    app.monitor                                       a stall monitor with start() and stop() -> report

Per step it records: the capture (PNG, size, sha256), the layout snapshot and its differences from
the first state of the same tab, children outside their parent, texts cut, the charts' rule check,
the Tk thread's lateness (with the number of samples and the monitor that read them), and every
exception raised inside a Tk callback during the step. The lateness is the step's own: the monitor
runs from the step's first action until its wait is over, and stops before the layout is read and
the picture taken; the painting a capture leaves behind is waited out (`settle`, the step's
"settled_ms") before the next step is measured. Then, per size and dpi: captures that are
byte-identical (the view did not change between two steps). Exit code 0 when nothing failed, 1
otherwise.

A capture is taken only after the step's preconditions held: the tab asked is the one shown, a
probe widget is on the window, every expected value was read back. A picture of the wrong view is
worse than none, so a step that fails them has no capture and says why.

Captures are evidence and are never overwritten: each run writes into a folder of its own,
`<out>/captures/<run id>/`, with the size, dpi, step number, tab and state in each file name, and
no earlier folder is removed. Delete old run folders by hand when they are no longer wanted.
"""
import sys

sys.dont_write_bytecode = True      # before the kit and the steps are imported: a walk leaves no __pycache__

import argparse  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402

ROOT =os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tkkit.testing import capture as capture_mod  # noqa: E402
from tkkit.testing import harness, layout, report, runner  # noqa: E402

DEFAULT_SIZES = ((1280, 775), (2048, 1152))
DEFAULT_DPIS = (96, 120)
STEP_KEYS = ("tab", "set", "call", "args", "kwargs", "wait", "timeout", "expect", "state", "allow",
             "may_repeat")


class Step(dict):
    """A step of a walk as an object: `Step(tab="Data", call="load", state="loaded")`. The same
    keys as the dict form; an unknown key is an error at once, not a step that silently does less."""

    def __init__(self, **keys):
        unknown = sorted(k for k in keys if k not in STEP_KEYS)
        if unknown:
            raise KeyError("unknown step key(s) %s; the keys are %s" % (unknown, ", ".join(STEP_KEYS)))
        dict.__init__(self, **keys)


# ---- the application, duck-typed ------------------------------------------------------------------

def _first(obj, *names):
    for name in names:
        target = obj
        for part in name.split("."):
            target = getattr(target, part, None)
            if target is None:
                break
        if target is not None:
            return target
    return None


def _select(app, name):
    fn = _first(app, "select", "select_tab", "shell.select")
    if fn is None:
        raise AttributeError("the app has no select(name)")
    fn(name)


def _current(app):
    fn = _first(app, "current_tab", "current", "shell.current_tab", "shell.current")
    if fn is None:
        return None
    try:
        got = fn() if callable(fn) else fn
    except Exception:  # noqa: BLE001
        return None
    return got if isinstance(got, str) else getattr(got, "name", None)


def _set_context(app, values):
    fn = _first(app, "set_context", "shell.set_context")
    if fn is None:
        raise AttributeError("the app has no set_context(key, value)")
    for key, value in values.items():
        fn(key, value)


def _call(app, name, args, kwargs):
    if callable(name):
        return name(app, *args, **kwargs)
    actions = getattr(app, "actions", None)
    if callable(actions):
        table = actions()
        if name in table:
            return table[name](*args, **kwargs)
    fn = _first(app, name)
    if not callable(fn):
        raise AttributeError("the app has no action %r" % name)
    return fn(*args, **kwargs)


def _is_idle(app):
    fn = _first(app, "is_idle", "idle", "shell.is_idle")
    if not callable(fn):
        return None
    return bool(fn())


def _probe_widgets(app):
    fn = _first(app, "probe_widgets")
    if not callable(fn):
        return {}
    return dict(fn() or {})


def _charts(app, widgets):
    fn = _first(app, "charts")
    if callable(fn):
        got = fn() or {}
        if not isinstance(got, dict):
            got = dict(("chart %d" % (i + 1), c) for i, c in enumerate(got))
        return got
    return dict((n, w) for n, w in widgets.items() if callable(getattr(w, "layout", None)))


_MISSING = "<nothing by this name>"


def _read(app, state, key):
    """The value a key of `expect` names: in `app.test_state()` (dots reach into nested dicts and
    lists), else an attribute path of the app (called when it is a method)."""
    if state is not None:
        got = state
        for part in str(key).split("."):
            if isinstance(got, dict) and part in got:
                got = got[part]
            elif isinstance(got, (list, tuple)) and part.lstrip("-").isdigit() and -len(got) <= int(part) < len(got):
                got = got[int(part)]
            else:
                got = _MISSING
                break
        if got is not _MISSING:
            return got
    got = _first(app, str(key))
    if got is None:
        return _MISSING
    return got() if callable(got) else got


def check_expected(app, expect):
    """The rows of a step's expected values: [{"key", "expected", "got", "ok"}], read from the
    application now. Tuples and lists compare as lists; values are given as texts (repr) so the
    report shows exactly what was compared."""
    fn = _first(app, "test_state")
    try:
        state = fn() if callable(fn) else None
    except Exception as e:  # noqa: BLE001
        return [{"key": "test_state()", "expected": "a dict", "got": "%s: %s" % (type(e).__name__, e),
                 "ok": False}]
    rows = []
    for key in sorted(expect, key=str):
        want = expect[key]
        try:
            got = _read(app, state, key)
        except Exception as e:  # noqa: BLE001
            got = "%s: %s" % (type(e).__name__, e)

        def plain(v):
            return list(v) if isinstance(v, tuple) else v
        ok = got is not _MISSING and (want(got) if callable(want) else plain(got) == plain(want))
        rows.append({"key": str(key), "ok": bool(ok),
                     "expected": getattr(want, "__name__", "a condition") if callable(want) else repr(want),
                     "got": got if got is _MISSING else repr(got)})
    return rows


def new_run_id(out_dir):
    """A name for this run's capture folder that no folder under `<out_dir>/captures` has: the
    time to the second, and a counter when two runs start within one."""
    base = time.strftime("%Y%m%d-%H%M%S")
    name, k = base, 2
    while os.path.exists(os.path.join(out_dir, "captures", name)):
        name, k = "%s-%d" % (base, k), k + 1
    return name


# ---- chart rules ------------------------------------------------------------------------------------

def _rect(obj):
    r = layout._rect_xywh(obj)
    return None if r is None else (r[0], r[1], r[0] + r[2], r[1] + r[3])


def _overlap(a, b, tol=1):
    return min(a[2], b[2]) - max(a[0], b[0]) > tol and min(a[3], b[3]) - max(a[1], b[1]) > tol


def basic_chart_check(chart):
    """The rule check used when `tkkit.plot.rules` is not importable, from `chart.layout()` alone:
    the legend and the colour bar lie outside the plot, tick labels of one axis do not overlap,
    no band reaches outside the canvas. Returns the violations as texts."""
    lay = chart.layout()
    out = []
    if getattr(lay, "too_small", False):
        return out
    plot = _rect(getattr(lay, "plot", None))
    try:
        size = (int(chart.winfo_width()), int(chart.winfo_height()))
    except Exception:  # noqa: BLE001
        size = getattr(lay, "size", None)
    for name in ("legend", "colorbar", "title", "caption", "x_axis", "y_axis"):
        r = _rect(getattr(lay, name, None))
        if r is None:
            continue
        if plot is not None and name in ("legend", "colorbar", "title", "caption") and _overlap(r, plot):
            out.append("%s lies over the plot area: %s on %s" % (name, r, plot))
        if size and (r[0] < -1 or r[1] < -1 or r[2] > size[0] + 1 or r[3] > size[1] + 1):
            out.append("%s reaches outside the canvas: %s of %s" % (name, r, tuple(size)))
    ticks = []
    for t in getattr(lay, "tick_labels", None) or []:
        if isinstance(t, dict):
            text, bbox, axis = t.get("text"), t.get("bbox"), t.get("axis", "")
        elif hasattr(t, "bbox"):
            text, bbox, axis = getattr(t, "text", ""), t.bbox, getattr(t, "axis", "")
        else:
            text, bbox, axis = t[0], t[1], ""
        box = _rect(bbox)
        if box is not None:
            ticks.append((axis, text, box))
    for i in range(len(ticks)):
        for j in range(i + 1, len(ticks)):
            if ticks[i][0] == ticks[j][0] and _overlap(ticks[i][2], ticks[j][2], 0):
                out.append("tick labels %r and %r overlap" % (ticks[i][1], ticks[j][1]))
    return out


def check_charts(charts):
    """[{"name", "violations", "left_out", "too_small", "note"}] for the charts that are on the
    window: through `tkkit.plot.rules.check_chart` for a chart whose `layout()` is the kit's
    ChartLayout, else through `basic_chart_check` (the row's note says which)."""
    try:
        from tkkit.plot.core import ChartLayout
        from tkkit.plot.rules import check_chart as kit_check
    except Exception:  # noqa: BLE001 - the plot package is not in this project
        ChartLayout = kit_check = None
    rows = []
    for name, chart in charts.items():
        note = ""
        try:
            if hasattr(chart, "winfo_viewable") and not chart.winfo_viewable():
                continue
            lay = chart.layout()
            if kit_check is not None and isinstance(lay, ChartLayout):
                check_chart = kit_check
            else:
                check_chart = basic_chart_check
                note = "basic check (%s)" % ("tkkit.plot.rules is not importable" if kit_check is None
                                             else "its layout() is not the kit's ChartLayout")
            vio = [str(v) for v in check_chart(chart)]
            rows.append({"name": name, "violations": vio,
                         "left_out": [str(v) for v in (getattr(lay, "left_out", None) or [])],
                         "too_small": bool(getattr(lay, "too_small", False)), "note": note})
        except Exception as e:  # noqa: BLE001 - reported in the step, the walk goes on
            rows.append({"name": name, "violations": ["the chart check failed: %s: %s" % (type(e).__name__, e)],
                         "left_out": [], "too_small": False, "note": note})
    return rows


# ---- one walk ---------------------------------------------------------------------------------------

_PRIVATE = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]|/Users/|/home/|AppData|/tmp/|[\\/]Temp[\\/]", re.I)


def _strings(value, depth=0):
    if isinstance(value, str):
        yield value
    elif depth < 6 and isinstance(value, dict):
        for v in value.values():
            for t in _strings(v, depth + 1):
                yield t
    elif depth < 6 and isinstance(value, (list, tuple)):
        for v in value[:200]:
            for t in _strings(v, depth + 1):
                yield t


def window_texts(root):
    """Every text the window draws: the `text` of its widgets and of the text items of its canvases."""
    out, todo = [], [root]
    while todo:
        w = todo.pop()
        todo.extend(w.winfo_children())
        try:
            out.append(str(w.cget("text")))
        except Exception:  # noqa: BLE001
            pass
        if w.winfo_class() == "Canvas":
            try:
                for item in w.find_all():
                    if w.type(item) == "text":
                        out.append(str(w.itemcget(item, "text")))
            except Exception:  # noqa: BLE001
                pass
    return out


def private_paths(app, root):
    """The texts of the window and the strings of the app's `test_state()` that hold a path of the
    machine's user (the home folder, the temp folder, a drive's Users folder): a capture or a report
    must read the same on every machine, so a step names a folder that does not exist by a neutral
    relative name. Returns the offending texts, cut to 80 characters."""
    found = []
    homes = [h.lower() for h in (os.path.expanduser("~"), tempfile.gettempdir()) if len(h) > 3]
    texts = window_texts(root)
    fn = _first(app, "test_state")
    try:
        texts += list(_strings(fn() if callable(fn) else {}))
    except Exception:  # noqa: BLE001
        pass
    for text in texts:
        if _PRIVATE.search(text) or any(h in text.lower() for h in homes):
            found.append(text[:80])
    return sorted(set(found))


def _slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "-", str(text)).strip("-").lower() or "x"


def _describe(step):
    parts = []
    if step.get("tab") is not None:
        parts.append("select tab %s" % step["tab"])
    for k, v in (step.get("set") or {}).items():
        parts.append("set %s = %r" % (k, v))
    if step.get("call") is not None:
        call = step["call"]
        parts.append("call %s" % (call if isinstance(call, str) else getattr(call, "__name__", "a function")))
    wait = step.get("wait", True)
    if callable(wait):
        parts.append("wait for a condition")
    elif wait is True:
        parts.append("wait until idle")
    elif wait:
        parts.append("wait %s ms" % wait)
    return "; ".join(parts)


def _wait(root, app, step, settle_ms):
    """Pump until the step's wait is over. Returns an error text, or None."""
    wait = step.get("wait", True)
    timeout = float(step.get("timeout", 30.0))
    if callable(wait):
        if not harness.wait_for(root, lambda: bool(wait(app)), timeout):
            return "the condition waited for did not come within %.0f s" % timeout
    elif wait is True:
        harness.pump(root, settle_ms)
        if _is_idle(app) is not None and not harness.wait_for(root, lambda: _is_idle(app), timeout):
            return "the app was not idle within %.0f s" % timeout
    elif wait:
        harness.pump(root, int(wait))
    harness.pump(root, settle_ms)           # what the results scheduled: draws, idle layout
    root.update_idletasks()
    return None


SETTLE_TURN_MS = 10         # one turn of the loop while it settles
SETTLE_LATE_MS = 20.0       # a turn later than this was busy (a timer of Windows is up to 16 ms late)
SETTLE_QUIET_TURNS = 3      # this many turns on time in a row: nothing is left to paint
SETTLE_LIMIT_S = 2.0        # a window that never settles does not hold the walk


def settle(root, limit_s=SETTLE_LIMIT_S):
    """Pump the loop until it answers on time again; returns the milliseconds that took. Reading
    a step's layout and taking its capture leave work for the Tk thread (the window is painted
    for the picture, and Tk then redisplays what the paint touched). That work belongs to no
    step: it is paid here, before the next step's stall monitor starts, so that a step's reading
    is what its own action cost."""
    t0 = time.perf_counter()
    quiet = 0
    while quiet < SETTLE_QUIET_TURNS and time.perf_counter() - t0 < limit_s:
        a = time.perf_counter()
        harness.pump(root, SETTLE_TURN_MS)
        root.update_idletasks()
        late = (time.perf_counter() - a) * 1000.0 - SETTLE_TURN_MS
        quiet = quiet + 1 if late < SETTLE_LATE_MS else 0
    return (time.perf_counter() - t0) * 1000.0


def walk_once(make_app, steps, size, dpi, out_dir, number=1, captures=True, allow=(), settle_ms=60,
              say=None, run_id=None):
    """One pass through the steps at one window size and dpi. Returns the walk's record (see
    `tkkit.testing.report`): label, size, dpi, steps, errors, identical. Captures go to
    `<out_dir>/captures/<run_id>/` (a new run id when none is given)."""
    say = say or (lambda s: None)
    label = "%d x %d at %d dpi (scale %.2f)" % (size[0], size[1], dpi, dpi / 96.0)
    walk = {"label": label, "size": list(size), "dpi": dpi, "steps": [], "errors": [], "identical": []}
    tag = "%dx%d@%d" % (size[0], size[1], dpi)
    run_id = run_id or new_run_id(out_dir)
    cap_dir = os.path.join(out_dir, "captures", run_id)
    root = harness.make_root(size, dpi, title="tkkit walk")
    raised = harness.callback_errors(root)      # exceptions inside Tk callbacks; a live list
    seen_raised = 0
    app = None
    try:
        try:
            app = make_app(root)
            harness.pump(root, settle_ms)
            settle(root)                    # the window's first painting is not the first step's
        except Exception:  # noqa: BLE001
            walk["errors"].append("make_app failed: " + traceback.format_exc().strip().splitlines()[-1])
            say("FAIL %s make_app: %s" % (tag, walk["errors"][-1]))
            return walk
        probes, tab, n, repeatable = {}, None, 0, set()
        base_allow = list(allow) + list(getattr(app, "layout_allow", lambda: ())() or ())
        for raw in steps:
            step = dict(raw)
            unknown = sorted(k for k in step if k not in STEP_KEYS)
            errors = ["unknown step key %r (ignored)" % k for k in unknown]
            t0 = time.perf_counter()
            monitor = getattr(app, "monitor", None)
            if not (callable(getattr(monitor, "start", None)) and callable(getattr(monitor, "stop", None))):
                monitor = harness.TickSampler(root)
            try:
                monitor.start()
            except Exception:  # noqa: BLE001
                monitor = None
            try:
                if step.get("tab") is not None:
                    tab = step["tab"]
                    _select(app, tab)
                if step.get("set"):
                    _set_context(app, step["set"])
                if step.get("call") is not None:
                    _call(app, step["call"], list(step.get("args", ())), dict(step.get("kwargs", {})))
                late = _wait(root, app, step, settle_ms)
                if late:
                    errors.append(late)
            except Exception:  # noqa: BLE001 - the step is reported, the walk goes on
                errors.append("the step raised: " + traceback.format_exc().strip().splitlines()[-1])
                harness.pump(root, settle_ms)
            stall = None
            if monitor is not None:
                try:
                    stall = monitor.stop()
                    if not isinstance(stall, dict) and callable(getattr(monitor, "report", None)):
                        stall = monitor.report()
                    if isinstance(stall, dict):         # a reading says who read it
                        stall = dict(stall)
                        stall.setdefault("source", "app.monitor (%s)" % type(monitor).__name__)
                except Exception:  # noqa: BLE001
                    stall = None
            errors += ["an exception inside a Tk callback: " + e for e in raised[seen_raised:]]
            seen_raised = len(raised)
            if step.get("state") is None:
                if errors:
                    walk["errors"] += ["step without a state (%s): %s" % (_describe(step), e) for e in errors]
                continue
            n += 1
            shown = _current(app)
            name = tab if tab is not None else (shown or "window")
            sid = "w%d-s%02d" % (number, n)
            rec = {"id": sid, "n": n, "tab": name, "state": step["state"], "actions": _describe(step),
                   "errors": errors, "capture": None, "capture_note": "", "layout": [], "overflow": [],
                   "cut": [], "charts": [], "expected": [],
                   "stall": stall if isinstance(stall, dict) else None}
            right_view = True
            if tab is not None and shown is not None and shown != tab:
                right_view = False
                errors.append("the view is not the one asked for: asked %r, the app shows %r" % (tab, shown))
            expect = step.get("expect")
            if isinstance(expect, dict):
                rec["expected"] = check_expected(app, expect)
                for row in rec["expected"]:
                    if not row["ok"]:
                        right_view = False
                        errors.append("expected %s = %s before the capture, the app has %s" % (
                            row["key"], row["expected"], row["got"]))
            elif callable(expect):
                try:
                    got = expect(app)
                except Exception as e:  # noqa: BLE001
                    got = "%s: %s" % (type(e).__name__, e)
                if got is False or isinstance(got, str):
                    right_view = False
                    errors.append("the state %r was not reached%s" % (
                        step["state"], ": " + got if isinstance(got, str) else ""))
            try:
                widgets = _probe_widgets(app)
            except Exception as e:  # noqa: BLE001
                widgets = {}
                errors.append("probe_widgets failed: %s: %s" % (type(e).__name__, e))
            if widgets:
                if not any(layout.box(w)[4] for w in widgets.values() if not layout._is_rect(w)):
                    right_view = False
                    errors.append("none of the probe widgets is on the window: the view did not switch")
                probe = probes.setdefault(name, layout.LayoutProbe(root))
                state_key, k = str(step["state"]), 2
                while state_key in probe.states:
                    state_key, k = "%s #%d" % (step["state"], k), k + 1
                try:
                    probe.record(state_key, widgets)
                except layout.ProbeError as e:      # said in the step: a state nobody measured
                    errors.append("the layout probe could not read this state: %s" % e)
                else:
                    rec["layout"] = probe.table(state_key, base_allow + list(step.get("allow", ())))
                rec["overflow"] = layout.overflow(widgets)
                rec["cut"] = layout.cut_texts(widgets)
            errors += ["a path of this machine's user is shown: %r" % t for t in private_paths(app, root)]
            rec["charts"] = check_charts(_charts(app, widgets))
            if not captures:
                rec["capture_note"] = "captures were not asked for (--no-capture)"
            elif not right_view:
                rec["capture_note"] = "not taken: the view or the state is not the one asked for"
            else:
                if not os.path.isdir(cap_dir):
                    os.makedirs(cap_dir)
                stem = "%s-%02d-%s-%s" % (_slug(tag), n, _slug(name), _slug(step["state"]))
                fname, k = stem + ".png", 2
                while os.path.exists(os.path.join(cap_dir, fname)):     # never over an older picture
                    fname, k = "%s-%d.png" % (stem, k), k + 1
                try:
                    info = capture_mod.capture(root, os.path.join(cap_dir, fname))
                    rec["capture"] = {"file": "captures/%s/%s" % (run_id, fname), "size": list(info["size"]),
                                      "sha256": info["sha256"], "uniform": info["uniform"]}
                    if info["uniform"]:
                        errors.append("the capture is one flat colour: nothing was painted")
                    if step.get("may_repeat"):
                        repeatable.add(sid)
                except capture_mod.CaptureUnavailable as e:
                    rec["capture_note"] = "not available here: %s" % e
            # the monitor is stopped; what the probe and the capture left is paid before the next
            # step starts its own
            rec["settled_ms"] = round(settle(root), 1)
            rec["seconds"] = round(time.perf_counter() - t0, 3)
            walk["steps"].append(rec)
            bad = report.step_problems(rec)
            say("%s %s %02d %s/%s: %s; layout %d widget(s), %d moved; charts %d, %d violation(s)%s%s" % (
                "FAIL" if bad else "OK  ", tag, n, name, step["state"],
                ("capture " + rec["capture"]["sha256"][:8]) if rec["capture"] else "no capture",
                len(rec["layout"]), sum(1 for r in rec["layout"] if r["status"] == "moved"),
                len(rec["charts"]), sum(len(c["violations"]) for c in rec["charts"]),
                "; stall p99 %.1f ms" % rec["stall"]["p99"] if rec["stall"] and "p99" in rec["stall"] else "",
                "".join("\n       " + e for e in errors)))
        by_file = dict((os.path.join(out_dir, s["capture"]["file"]), s["id"]) for s in walk["steps"]
                       if s["capture"] and s["id"] not in repeatable)
        for group in capture_mod.same_images(sorted(by_file)):
            ids = [by_file[p] for p in group]
            walk["identical"].append(ids)
            say("FAIL %s identical captures: %s (the view did not change between these steps)"
                % (tag, ", ".join(ids)))
    finally:
        try:
            closer = getattr(app, "close", None)
            if callable(closer):
                closer()
        except Exception:  # noqa: BLE001
            walk["errors"].append("app.close failed: " + traceback.format_exc().strip().splitlines()[-1])
        harness.close(root)
    return walk


def run_walk(make_app, steps, sizes=DEFAULT_SIZES, dpis=DEFAULT_DPIS, out_dir="report", captures=True,
             allow=(), title=None, settle_ms=60, say=None, write=True):
    """Walk the steps at every size and dpi and return the results ({"title", "walks": [...]}, the
    data of `tkkit.testing.report`). With `write` it also writes `<out_dir>/index.html`,
    `<out_dir>/results.json` and `<out_dir>/walk.json` (the latest run's; they point at its
    captures). The captures go to a new folder `<out_dir>/captures/<run id>/`: the pictures of
    earlier runs are never overwritten and never removed. `results["run"]` is the run id."""
    run_id = new_run_id(out_dir)
    results = {"title": title or "Walk-through report", "walks": [], "run": run_id,
               "generated": time.strftime("%Y-%m-%d %H:%M"),
               "interpreter": "Python %s" % sys.version.split()[0]}
    number = 0
    for size in sizes:
        for dpi in dpis:
            number += 1
            results["walks"].append(walk_once(make_app, steps, tuple(size), int(dpi), out_dir, number,
                                              captures, allow, settle_ms, say, run_id))
    if write:
        if not os.path.isdir(out_dir):
            os.makedirs(out_dir)
        with open(os.path.join(out_dir, "walk.json"), "w", encoding="utf-8", newline="\n") as fh:
            json.dump(results, fh, indent=1, sort_keys=True, default=str)
        results["report"] = report.build_report(results, out_dir)
    return results


# ---- command line -----------------------------------------------------------------------------------

def load_steps(path):
    """Import a steps file by path; it must define `make_app` and `STEPS`."""
    folder = os.path.dirname(os.path.abspath(path))
    spec = importlib.util.spec_from_file_location("walk_steps", path)
    module = importlib.util.module_from_spec(spec)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    spec.loader.exec_module(module)
    for name in ("make_app", "STEPS"):
        if not hasattr(module, name):
            raise AttributeError("%s defines no %s" % (path, name))
    return module


def _sizes(text):
    return [tuple(int(v) for v in part.lower().split("x")) for part in text.split(",") if part.strip()]


def main(argv=None):
    """The command line; returns the exit code."""
    p = argparse.ArgumentParser(prog="python tools/walk/walk.py",
                                description="Walk the application through its steps, unseen, and "
                                            "write the HTML report.")
    p.add_argument("--steps", default=os.path.join(ROOT, "tools", "walk", "steps.py"),
                   help="the steps file (default tools/walk/steps.py)")
    p.add_argument("--out", default="report", help="the report folder (default report)")
    p.add_argument("--sizes", help='window sizes, e.g. "1280x775,2048x1152" (default: the steps file\'s SIZES)')
    p.add_argument("--dpi", help='dpi values, e.g. "96,120" (default: the steps file\'s DPIS)')
    p.add_argument("--quick", action="store_true", help="the first size and dpi only")
    p.add_argument("--no-capture", action="store_true", help="layout and chart rules only")
    a = p.parse_args(argv)
    here = os.getcwd()
    if here not in sys.path:
        sys.path.insert(0, here)
    module = load_steps(a.steps)
    sizes = _sizes(a.sizes) if a.sizes else list(getattr(module, "SIZES", DEFAULT_SIZES))
    dpis = [int(v) for v in a.dpi.split(",")] if a.dpi else list(getattr(module, "DPIS", DEFAULT_DPIS))
    if a.quick:
        sizes, dpis = sizes[:1], dpis[:1]
    print("python: %s (%s)" % (sys.executable, sys.version.split()[0]), flush=True)
    t0 = time.perf_counter()
    with runner.RunLock(here, "walk") as lock:
        for run in lock.beside:
            print("BESIDE another check runs on this project: %s. This walk's stall readings are "
                  "taken on a machine that is not quiet." % runner.describe_run(run), flush=True)
        results = run_walk(module.make_app, module.STEPS, sizes, dpis, a.out, not a.no_capture,
                           tuple(getattr(module, "ALLOW", ())), getattr(module, "TITLE", None),
                           say=lambda s: print(s, flush=True))
    c = report.summarize(results)
    print("layout: %d step(s), %d widget(s) moved, %d outside their parent, %d text(s) cut, "
          "%d chart rule violation(s), %d identical capture(s), %d error(s) in %.1f s" % (
              c["steps"], c["moved"], c["overflow"], c["cut"], c["chart_violations"], c["identical"],
              c["step_errors"], time.perf_counter() - t0))
    if c["captures"]:
        folder = os.path.join(os.path.abspath(a.out), "captures")
        print("captures: %s (%d picture(s); %d run folder(s) kept under captures/)" % (
            os.path.join(folder, results["run"]), c["captures"],
            len([d for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d))])))
    print("report: %s" % os.path.abspath(results["report"]))
    print("OK (walk)" if c["ok"] else "FAIL (walk)")
    return 0 if c["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
