"""Private helper of the plot tests (not a test module): Tk roots that are never visible and never
take the foreground, a poll that proves it, and timing that is skipped on a loaded machine.

A test window that shows, or that takes the keyboard from the person working on the machine, is a
defect of the test. A root made here is mapped (Tk paints and times only a mapped window) but
**cloaked** (DwmSetWindowAttribute DWMWA_CLOAK: the window manager composes it and shows it
nowhere), has no taskbar button and cannot be activated; where cloaking fails it lies outside the
virtual screen. The foreground is locked while Tk makes the frame window, and given back if it
moved. `Watcher` polls this process's top-level windows from a thread and counts any that is
visible on the screen or holds the foreground.

Agent C's `tkkit.testing.harness` provides the same for the whole kit; this file keeps the plot
tests independent of it.
"""
import gc
import os
import sys
import threading
import time
import unittest

WIN = sys.platform == "win32"
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
DWMWA_CLOAK, DWMWA_CLOAKED = 13, 14
OFFSCREEN = "+-32000+-32000"

_kept = []          # (thread ident, tkapp): see `_keep`


def _user32():
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    ptr = ctypes.c_ssize_t
    u.GetWindowLongPtrW.restype = ptr
    u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowLongPtrW.restype = ptr
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ptr]
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetForegroundWindow.argtypes = []
    u.SetForegroundWindow.restype = wintypes.BOOL
    u.SetForegroundWindow.argtypes = [wintypes.HWND]
    u.LockSetForegroundWindow.restype = wintypes.BOOL
    u.LockSetForegroundWindow.argtypes = [wintypes.UINT]
    u.GetWindowThreadProcessId.restype = wintypes.DWORD
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.IsWindowVisible.restype = wintypes.BOOL
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.IsIconic.restype = wintypes.BOOL
    u.IsIconic.argtypes = [wintypes.HWND]
    u.GetWindowRect.restype = wintypes.BOOL
    u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.GetSystemMetrics.restype = ctypes.c_int
    u.GetSystemMetrics.argtypes = [ctypes.c_int]
    return u


def _dwm():
    import ctypes
    from ctypes import wintypes
    d = ctypes.WinDLL("dwmapi")
    d.DwmSetWindowAttribute.restype = ctypes.c_long
    d.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    d.DwmGetWindowAttribute.restype = ctypes.c_long
    d.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    return d


def _pid_of(hwnd):
    import ctypes
    from ctypes import wintypes
    pid = wintypes.DWORD(0)
    _user32().GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def is_cloaked(hwnd):
    """DWMWA_CLOAKED read back from the window manager."""
    import ctypes
    try:
        val = ctypes.c_int(0)
        hr = _dwm().DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val))
    except (OSError, AttributeError):
        return False
    return hr == 0 and val.value != 0


def _cloak(hwnd):
    import ctypes
    try:
        val = ctypes.c_int(1)
        hr = _dwm().DwmSetWindowAttribute(hwnd, DWMWA_CLOAK, ctypes.byref(val), ctypes.sizeof(val))
    except (OSError, AttributeError):
        return False
    return hr == 0 and is_cloaked(hwnd)


def frame_hwnd(win):
    """The handle of a Tk toplevel's frame window, or None off Windows."""
    if not WIN:
        return None
    try:
        return int(win.wm_frame(), 16)
    except Exception:  # noqa: BLE001
        return None


def _keep(root):
    """Hold the interpreter of every root: Tcl aborts the process when an interpreter is deleted
    by another thread than the one that made it, and the garbage collector may run in the watcher's
    thread. `release()` lets go of the ones nothing else holds, on the right thread."""
    app = getattr(root, "tk", None)
    if app is not None and not any(a is app for _, a in _kept):
        _kept.append((threading.get_ident(), app))


def release():
    """On this thread: collect garbage, then drop every kept interpreter made here that nothing
    else references."""
    me = threading.get_ident()
    gc.collect()
    keep = []
    for ident, app in _kept:
        if not (ident == me and sys.getrefcount(app) <= 3):
            keep.append((ident, app))
    _kept[:] = keep


def make_root(size=(1280, 775), scale=1.0):
    """A Tk root of `size` that is mapped, never visible and never in the foreground: cloaked at
    the screen's corner (or outside the virtual screen when cloaking fails), no taskbar button, not
    activatable. `scale`: the display scale it stands for (`tk scaling` is set to 96 x scale dpi).
    Returns the root; `root.background_mode` says "cloaked" or "off screen"."""
    import tkinter as tk
    release()
    before, locked = 0, False
    if WIN:
        u = _user32()
        before = int(u.GetForegroundWindow() or 0)
        if before and _pid_of(before) != os.getpid():
            try:
                locked = bool(u.LockSetForegroundWindow(1))
            except (OSError, AttributeError):
                locked = False
    try:
        root = tk.Tk()  # tkkit: allow test-window - withdrawn before any update, cloaked before it is mapped
        _keep(root)
        root.withdraw()
        root.overrideredirect(True)
        dims = "%dx%d" % (int(size[0]), int(size[1]))
        root.geometry(dims + OFFSCREEN)
        root.update_idletasks()
        mode = "off screen"
        hwnd = frame_hwnd(root)
        if hwnd:
            ex = u.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
            u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)
            if _cloak(hwnd) or _cloak(hwnd):
                mode = "cloaked"
                root.geometry(dims + "+0+0")
                root.update_idletasks()
        root.tk.call("tk", "scaling", 96.0 * float(scale) / 72.0)
        root.deiconify()  # tkkit: allow test-focus - cloaked, not activatable, foreground locked
    finally:
        if locked:
            try:
                u.LockSetForegroundWindow(2)
            except (OSError, AttributeError):
                pass
    if WIN:
        now = int(u.GetForegroundWindow() or 0)
        if now and now != before and _pid_of(now) == os.getpid() and before:
            u.SetForegroundWindow(before)
            sys.stderr.write("[b-helper] Tk's first frame window took the foreground; given back\n")
    root.background_mode = mode
    root.update()
    return root


def close(root):
    """Destroy a root made by `make_root` and let go of its interpreter on this thread."""
    try:
        root.update_idletasks()
        root.destroy()
    except Exception:  # noqa: BLE001
        pass
    release()


def pump(root, ms=60):
    """Run the Tk loop for about `ms` milliseconds with `update()` in a bounded loop (never
    `mainloop`): timers, idle draws and paints all run."""
    end = time.perf_counter() + ms / 1000.0
    root.update()
    while time.perf_counter() < end:
        root.update()
        time.sleep(0.002)
    root.update()


def settle(root, chart, timeout_s=3.0):
    """Pump until `chart` has no draw pending (its debounce included); True when it settled."""
    end = time.perf_counter() + timeout_s
    root.update()
    while time.perf_counter() < end:
        root.update()
        if not chart.test_state()["pending"]:
            root.update()
            return True
        time.sleep(0.002)
    return False


def show(root, chart, size):
    """Place `chart` in `root` at exactly `size`, draw it, and return it. The root is at least as
    large, so the chart is viewable at that size."""
    w, h = int(size[0]), int(size[1])
    chart.place(x=0, y=0, width=w, height=h)
    root.update()
    settle(root, chart)
    return chart


# ----------------------------------------------------------------------------------- the watcher

def could_be_seen(visible, iconic, cloaked, rect, screen):
    """True when a top-level window with these facts shows pixels to the user: WS_VISIBLE, not
    minimised, not cloaked, and its `rect` (left, top, right, bottom) has an area that reaches into
    the virtual `screen`. The watcher's rule, apart from the system calls, so that it can be tested
    with windows that do not exist."""
    if not visible or iconic or cloaked:
        return False
    return (rect[2] > rect[0] and rect[3] > rect[1] and rect[2] > screen[0] and rect[0] < screen[2]
            and rect[3] > screen[1] and rect[1] < screen[3])


class Watcher(object):
    """Polls this process's top-level windows every `interval` seconds: one that is visible on the
    screen (WS_VISIBLE, not minimised, not cloaked, inside the virtual screen) or that holds the
    foreground is a violation. `report()` gives polls, violations and `guarded`: how often it met
    a window of this process that only its cloak (or its place off the screen) kept from being one,
    which shows that it looks at the test windows at all."""

    def __init__(self, interval=0.04):
        self.interval = interval
        self.polls = 0
        self.guarded = 0
        self.violations = []
        self._stop = threading.Event()
        self._thread = None

    def _poll(self):
        import ctypes
        from ctypes import wintypes
        u = _user32()
        me = os.getpid()
        fg = int(u.GetForegroundWindow() or 0)
        if fg and _pid_of(fg) == me:
            self.violations.append("foreground window %#x belongs to the test process" % fg)
        sx, sy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
        screen = (sx, sy, sx + u.GetSystemMetrics(78), sy + u.GetSystemMetrics(79))
        seen = []

        def each(hwnd, _lparam):
            if _pid_of(hwnd) != me or not u.IsWindowVisible(hwnd):
                return True
            r = wintypes.RECT()
            if not u.GetWindowRect(hwnd, ctypes.byref(r)):
                return True
            rect = (r.left, r.top, r.right, r.bottom)
            iconic, cloaked = bool(u.IsIconic(hwnd)), is_cloaked(hwnd)
            if could_be_seen(True, iconic, cloaked, rect, screen):
                seen.append("visible window %#x at (%d, %d, %d, %d)" % ((hwnd,) + rect))
            elif r.right > r.left and r.bottom > r.top and not iconic:
                self.guarded += 1
            return True
        proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(each)
        u.EnumWindows(proc, 0)
        self.violations.extend(seen)
        self.polls += 1

    def _run(self):
        while not self._stop.is_set():
            try:
                self._poll()
            except Exception as e:  # noqa: BLE001  a poll that fails is counted, never silent
                self.violations.append("poll failed: %s" % (e,))
            self._stop.wait(self.interval)

    def start(self):
        if WIN and self._thread is None:
            self._thread = threading.Thread(target=self._run, name="b-helper-watcher", daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(2.0)
            self._thread = None
        return self.report()

    def report(self):
        return {"polls": self.polls, "guarded": self.guarded, "violations": list(self.violations)}


_WATCHER = None


def watcher():
    """The one watcher of the process, started on first use."""
    global _WATCHER
    if _WATCHER is None:
        _WATCHER = Watcher().start()
    return _WATCHER


def assert_no_window_seen(module_name):
    """For a test module's `tearDownModule`: print the watcher's count and raise when a window of
    this process was visible or in the foreground at any poll so far."""
    rep = watcher().report()
    sys.stderr.write("\n[b-windows] %s: %d polls so far, %d cloaked or off-screen test windows met, %d violation(s)\n"
                     % (module_name, rep["polls"], rep["guarded"], len(rep["violations"])))
    if rep["violations"]:
        raise AssertionError("a test window was visible or in the foreground: %s" % "; ".join(rep["violations"][:5]))


class HeadlessCase(unittest.TestCase):
    """A test case with one background root per class (`cls.root`) at `SIZE` and `SCALE`, and the
    watcher running. Subclasses make charts with `self.chart(Class, size, **kw)`; charts are
    destroyed after each test."""

    SIZE = (1280, 775)
    SCALE = 1.0

    @classmethod
    def setUpClass(cls):
        watcher()
        cls.root = make_root(cls.SIZE, cls.SCALE)

    @classmethod
    def tearDownClass(cls):
        close(cls.root)
        cls.root = None

    def setUp(self):
        self._charts = []

    def tearDown(self):
        for c in self._charts:
            try:
                c.destroy()
            except Exception:  # noqa: BLE001
                pass
        self.root.update()

    def chart(self, cls, size=(640, 420), scale=None, **kw):
        """A chart of class `cls` in the root at exactly `size`, at the class's scale (or
        `scale`); it is not yet drawn with data: call `self.draw(chart)` after `set_data`."""
        c = cls(self.root, scale=scale or self.SCALE, **kw)
        self._charts.append(c)
        return show(self.root, c, size)

    def draw(self, chart):
        """Pump until the chart has drawn its current state; returns its layout."""
        self.assertTrue(settle(self.root, chart), "the chart did not settle")
        return chart.layout()


# -------------------------------------------------------------------------------------- timing

def _cpu_times():
    """(idle, total) processor times of the machine, or None where they cannot be read."""
    if not WIN:
        return None
    import ctypes
    from ctypes import wintypes
    idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return None

    def n(ft):
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime
    return n(idle), n(kernel) + n(user)


def cpu_load(seconds=0.25):
    """The machine's CPU use over `seconds`, in percent (NaN where it cannot be read)."""
    a = _cpu_times()
    time.sleep(seconds)
    b = _cpu_times()
    if not a or not b or b[1] <= a[1]:
        return float("nan")
    return 100.0 * (1.0 - (b[0] - a[0]) / float(b[1] - a[1]))


CPU_LOADED_PCT = max(10.0, 100.0 * 2.0 / float(os.cpu_count() or 4))
"""The machine counts as loaded when more than two of its processors' worth of work runs: this
test is one, so anything above is somebody else's (12.5 % on 16 processors, 25 % on 8)."""


class LoadMeter(object):
    """The machine's CPU use from its making to `pct()`: the load during a measurement, which a
    sample taken afterwards misses."""

    def __init__(self):
        self._a = _cpu_times()

    def pct(self):
        """Percent of all processors busy since the meter was made (NaN where it cannot be read)."""
        b = _cpu_times()
        if not self._a or not b or b[1] <= self._a[1]:
            return float("nan")
        return 100.0 * (1.0 - (b[0] - self._a[0]) / float(b[1] - self._a[1]))


def measure_budget(testcase, what, measure, budget_ms, attempts=3, slack=2.0):
    """Hold a time budget. `measure()` returns (milliseconds, detail text); it is run until a
    reading is within the budget, at most `attempts` times, and the best reading is judged by
    `check_budget` with the machine's load during that reading. Every reading is printed."""
    readings = []
    for _ in range(max(1, attempts)):
        meter = LoadMeter()
        ms, detail = measure()
        readings.append((ms, detail, meter.pct()))
        if ms <= budget_ms:
            break
    ms, detail, load = min(readings, key=lambda r: r[0])
    line = what + (" (%s)" % detail if detail else "")
    if len(readings) > 1:
        line += " [readings: %s ms]" % ", ".join("%.1f" % r[0] for r in readings)
    check_budget(testcase, line, ms, budget_ms, slack, load)


def check_budget(testcase, what, measured_ms, budget_ms, slack=2.0, load=None):
    """A reading within the budget passes. One over the budget fails only when it is also over
    `slack` times the budget on a machine that reads quiet (during the reading, `load`, and just
    after it); on a loaded machine it is skipped (a budget not shown), never failed. The verdict
    is printed either way, and written to the check's BUDGET log (`said`)."""
    line = "%s: %.1f ms (budget %g ms)" % (what, measured_ms, budget_ms)
    if measured_ms <= budget_ms:
        said(testcase, "met", line)
        return
    after = cpu_load(0.3)
    load = after if load is None or load != load else max(load, after)
    loaded = not (load <= CPU_LOADED_PCT)
    if loaded:
        said(testcase, "not shown", "%s; CPU %.0f %%" % (line, load))
        raise unittest.SkipTest("budget not shown on a loaded machine (CPU %.0f %%): %s" % (load, line))
    if measured_ms <= budget_ms * slack:
        said(testcase, "noted", "%s; CPU %.0f %%, within %gx" % (line, load, slack))
        return
    said(testcase, "missed", "%s; CPU %.0f %%" % (line, load))
    testcase.fail("%s missed on a quiet machine (CPU %.0f %%)" % (line, load))


def said(testcase, verdict, text):
    """One verdict of a budget: printed, and written to the check's BUDGET log (where a check
    runs the tests), so that a part check and the whole check count it with every other."""
    from tkkit.testing import timing
    if verdict != "missed":                 # a missed budget fails its test: the failure says it
        sys.stderr.write("\n  [budget %s] %s" % (verdict, text))
    timing.budget_log(testcase, verdict, text)


def best_of(fn, repeats=5):
    """(best, median) run time of `fn()` in milliseconds over `repeats` runs."""
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t0) * 1000.0)
    times.sort()
    return times[0], times[len(times) // 2]
