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


IDLE_P95_LOADED_MS = 15.0     # an idle Tk loop on a quiet machine: p95 about 6-7 ms (timer granularity)


CPU_LOADED_PCT = 30.0         # whole-machine CPU use over this during the baseline: not quiet


def _system_times():
    """(idle, total) CPU time of the machine, Windows only; None elsewhere."""
    import sys
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    i, k, u = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
        return None
    v = lambda f: (f.dwHighDateTime << 32) | f.dwLowDateTime  # noqa: E731
    return v(i), v(k) + v(u)


def idle_lateness(root, seconds=0.5):
    """Stall report of an idle Tk loop (no jobs of ours): how loaded the machine is right now. Also
    `cpu_pct`, the whole machine's CPU use meanwhile (W3: other programs held it at 45-70 % while the
    idle Tk loop still looked quiet, and a repaint budget then failed as if the code were slow)."""
    from semlab.runtime import StallMonitor
    mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
    t0 = _system_times()
    mon.start()
    root.after(int(seconds * 1000), root.quit)
    root.mainloop()
    mon.stop()
    t1 = _system_times()
    rep = mon.report()
    rep["cpu_pct"] = float("nan")
    if t0 and t1 and t1[1] > t0[1]:
        rep["cpu_pct"] = 100.0 * (1.0 - (t1[0] - t0[0]) / float(t1[1] - t0[1]))
    return rep


def check_budget(testcase, ok, what, baselines):
    """Fail when a timing budget is missed on a quiet machine; skip, naming the load, when the idle
    baseline taken around the measurement shows the machine was busy with other work (a late idle
    Tk loop, or the machine's CPU over CPU_LOADED_PCT)."""
    if ok:
        return
    loaded = [b for b in baselines if b["p95_ms"] > IDLE_P95_LOADED_MS]
    if loaded:
        testcase.skipTest("%s missed, but the machine was loaded by other work (idle Tk loop p95 %.1f ms, "
                          "quiet is under %.0f ms): measurement not valid" % (what, loaded[0]["p95_ms"],
                                                                             IDLE_P95_LOADED_MS))
    busy = [b for b in baselines if b.get("cpu_pct", 0.0) > CPU_LOADED_PCT]
    if busy:
        testcase.skipTest("%s missed, but other programs held the machine's CPU at %.0f %% (quiet is under "
                          "%.0f %%): measurement not valid" % (what, busy[0]["cpu_pct"], CPU_LOADED_PCT))
    testcase.fail("%s missed on a quiet machine (idle p95 %s ms)"
                  % (what, ", ".join("%.1f" % b["p95_ms"] for b in baselines)))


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
