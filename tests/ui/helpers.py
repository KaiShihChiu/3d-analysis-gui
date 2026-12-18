"""Shared test helpers (not a test module)."""
import os
import shutil
import tempfile
import time


def pump(manager, cond, timeout=15.0, budget_ms=8.0):
    """Call manager.poll until cond() is true; returns whether it became true."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        manager.poll(budget_ms)
        if cond():
            return True
        time.sleep(0.005)
    manager.poll(budget_ms)
    return bool(cond())


CHART_RESIZE_WAIT_S = 0.04      # semlab.plot's RESIZE_DEBOUNCE_MS (30) and a margin: its timer is not one App waits on


def _resize_pending(root):
    """Whether a chart under `root` has its resize debounce (semlab.plot `_resize_job`) still to run. A walk of the
    Python widget dicts (no Tk call): about 1 ms for the App's widgets."""
    todo = [root]
    while todo:
        w = todo.pop()
        if getattr(w, "_resize_job", None) is not None:
            return True
        todo.extend(getattr(w, "children", {}).values())
    return False


def wait_charts(app, timeout=CHART_RESIZE_WAIT_S * 5):
    """Pump Tk until no chart waits on its resize debounce (at most `timeout`)."""
    end = time.perf_counter() + timeout
    app.root.update()
    while _resize_pending(app.root) and time.perf_counter() < end:
        time.sleep(0.004)
        app.root.update()


def settle(app, rounds=2, timeout=240):
    """Until the App and its charts are still: each round pumps Tk, waits while a chart's resize debounce is pending
    and waits for the App to be idle (jobs, events, debounces). E-503: it replaces loops of fixed 0.1-0.15 s sleeps,
    then (W7-ui-layout-rest) a fixed 40 ms per round by a wait on the charts' own timers."""
    for _ in range(rounds):
        wait_charts(app)
        if not app.wait_idle(timeout):
            return False
    wait_charts(app)
    return True


def background_root(size="1000x700"):
    """Every test's Tk root (decision D-18): mapped (Tk paints and times only a mapped window) but
    outside the virtual screen, no taskbar button, unable to activate (semlab.ui.background)."""
    import tkinter as tk
    from semlab.ui.background import make_background
    root = tk.Tk()
    make_background(root, size)
    return root


offscreen_root = background_root


def background_subprocess_kwargs(env=None):
    """subprocess.run/Popen arguments for starting `python -m semlab` (or a driver) in the background:
    SEMLAB_BACKGROUND=1 in its environment and, on Windows, a STARTUPINFO asking SW_SHOWNOACTIVATE."""
    import subprocess
    import sys
    e = dict(os.environ if env is None else env)
    e["SEMLAB_BACKGROUND"] = "1"
    kw = {"env": e}
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 4          # SW_SHOWNOACTIVATE
        kw["startupinfo"] = si
    return kw


# The quiet-machine rule (R-1, W4-ui-budgets): the CPU limit and the CPU reading are those of
# tests/_timing.py (one place for every package: scaled to the core count, 20.5 % on 16 CPUs). Only the
# Tk-loop half of the baseline is ours, since only a window can take it.
from tests import _timing                       # noqa: E402

IDLE_P95_LOADED_MS = 15.0     # an idle Tk loop on a quiet machine: p95 about 6-7 ms (timer granularity)
CPU_LOADED_PCT = _timing.CPU_LOADED_PCT          # read from tests/_timing.py, never set here


def idle_lateness(root, seconds=0.5):
    """Stall report of an idle Tk loop (no jobs of ours): how loaded the machine is right now. Also
    `cpu_pct`, the whole machine's CPU use meanwhile (W3: other programs held it at 45-70 % while the
    idle Tk loop still looked quiet, and a repaint budget then failed as if the code were slow), read
    as tests/_timing.py reads it (NaN where it cannot be read, which counts as loaded)."""
    from semlab.runtime import StallMonitor
    mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
    t0 = _timing._system_times()
    mon.start()
    root.after(int(seconds * 1000), root.quit)
    root.mainloop()
    mon.stop()
    t1 = _timing._system_times()
    rep = mon.report()
    rep["cpu_pct"] = float("nan")
    if t0 and t1 and t1[1] > t0[1]:
        rep["cpu_pct"] = 100.0 * (1.0 - (t1[0] - t0[0]) / float(t1[1] - t0[1]))
    return rep


def is_loaded(baseline):
    """True when an idle-Tk baseline does not show a quiet machine: the Tk loop late (p95 over
    IDLE_P95_LOADED_MS) or the machine's CPU not under tests/_timing.py's limit (NaN counts as loaded)."""
    cpu = baseline.get("cpu_pct", float("nan"))
    return baseline["p95_ms"] > IDLE_P95_LOADED_MS or not (cpu <= _timing.CPU_LOADED_PCT)


def baseline_text(baselines):
    """'idle Tk loop p95 6.1/7.0 ms (quiet under 15), CPU 12/14 % (quiet under 20.5)'."""
    return "idle Tk loop p95 %s ms (quiet under %.0f), CPU %s %% (quiet under %.1f)" % (
        "/".join("%.1f" % b["p95_ms"] for b in baselines), IDLE_P95_LOADED_MS,
        "/".join("%.0f" % b.get("cpu_pct", float("nan")) for b in baselines), _timing.CPU_LOADED_PCT)


def _budget_log(testcase, verdict, what, text):
    """With SEMLAB_BUDGET_LOG set, every verdict of check_budget is appended to that file, met ones too: the role
    check keeps the last 25 lines of the run only, and a proof of three runs quotes what each measured
    (W6-ui-after-scope)."""
    path = os.environ.get("SEMLAB_BUDGET_LOG")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("%s [%s] %s; %s\n" % (testcase.id(), verdict, what, text))
    except OSError:
        pass


def _quiet_for_timing(baselines):
    """Our idle-Tk baselines in tests/_timing.py's form (CPU and a lateness p95), for `judge_reading`."""
    return [{"cpu_pct": b.get("cpu_pct", float("nan")), "late_p95_ms": b["p95_ms"]} for b in baselines]


def check_budget(testcase, ok, what, baselines, readings=None):
    """A met budget passes. A miss on a loaded machine is a budget not shown: skipped with the measured
    load named (a failure under SEMLAB_E2E_STRICT, as in tests/_timing.py). A miss on a quiet machine is
    judged by the owner's rule of 2026-12-17 (`tests/_timing.judge_reading`) when `readings` names the
    measured numbers, [(stable key, value, budget), ...] with the key fixed from run to run
    ("ui.stall_real_jobs.p99"): over the budget but inside median + 5 sd of that key's own quiet readings
    (or with fewer than 5 of them) it is noted and the test passes; beyond, it fails as an outlier. Without
    `readings` a quiet miss fails. Quiet readings within the budget are recorded too, so the history holds
    the ordinary values. The verdict and the baselines are printed either way, so no outcome is silent."""
    text = baseline_text(baselines)
    loaded = any(is_loaded(b) for b in baselines)
    if loaded or not readings:              # quiet with readings: judge_reading logs each number itself
        _budget_log(testcase, "met" if ok else ("not shown" if loaded else "missed"), what, text)
    if readings and not loaded:
        tb = _quiet_for_timing(baselines)
        verdicts = []
        for key, value, budget in readings:
            if ok and value > budget:       # a strict "<" met at the limit: nothing to judge
                value = budget
            verdicts.append(_timing.judge_reading(testcase, key, float(value), float(budget),
                                                  "%s = %.4g (budget %g): %s; %s" % (key, value, budget, what, text),
                                                  tb))
        if not ok:
            print("\n  [budget noted] %s; %s (%s)" % (what, text, ", ".join(
                "%s %s" % (r[0], v) for r, v in zip(readings, verdicts))), end="")
            return
    if ok:
        print("\n  [budget met] %s; %s" % (what, text), end="")
        return
    if loaded:
        print("\n  [budget not shown] %s; %s" % (what, text), end="")
        _timing._skip("budget not shown: %s missed on a loaded machine (%s)" % (what, text))
    testcase.fail("%s missed on a quiet machine (%s)" % (what, text))


def split_at_switches(timed, windows, after_s=0.03):
    """(lateness of the ticks whose gap touches a tab switch, lateness of the others), from
    StallMonitor.timed_samples() and the switches' (start, end) perf_counter times. `after_s` past each
    switch belongs to it (Windows paints the newly shown widgets after Tk's idle tasks)."""
    inside, outside = [], []
    for due, late in timed:
        end = due + late / 1000.0
        hit = any(due <= t1 + after_s and end >= t0 for t0, t1 in windows)
        (inside if hit else outside).append(late)
    return inside, outside


class TempHome(object):
    """Points SEMLAB_HOME at a fresh folder so no test touches the user's ~/.semlab."""

    def __enter__(self):
        self.path = tempfile.mkdtemp(prefix="semlab-ui-test-")
        self._old = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(self.path, "home")
        return self.path

    def __exit__(self, *exc):
        if self._old is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = self._old
        shutil.rmtree(self.path, ignore_errors=True)
        return False
