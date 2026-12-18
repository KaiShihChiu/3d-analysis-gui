"""Helpers of the runtime, widget and block tests (not a test module).

A test window must never be seen and never take the keyboard: `make_root` makes every root a
background window (tkkit.runtime.background: cloaked, no activation, no taskbar button), and
`WATCH`, a thread started with the first root, polls the desktop for a window of this process that
is visible on a screen or is the foreground window. `KitCase.tearDown` fails the test that showed
one, and the process prints the number of polls and violations when it ends.

No test calls `mainloop()`: `pump` and `wait_for` call `update()` in a bounded loop.

Timing: `budget(testcase, value_ms, limit_ms, what)` passes within the limit, skips ("budget not
shown") when the machine is loaded, and fails only on a quiet machine. Its verdict is printed and
written to the check's BUDGET log, so a check counts it.
"""
import atexit
import os
import sys
import threading
import time
import unittest

_WIN = sys.platform == "win32"
STATES = ("empty", "busy", "loaded", "error")


# ------------------------------------------------------------------------------- the window watch

class WindowWatch(object):
    """Polls every 30 ms for a window of this process that is on a screen and not cloaked, or that
    is the foreground window. `violations()` lists what it saw; `polls` counts the looks."""

    def __init__(self, interval=0.03):
        self.interval = interval
        self.polls = 0
        self._found = {}
        self._stop = threading.Event()
        self._thread = None
        self._pid = os.getpid()

    def start(self):
        if self._thread is None and _WIN:
            self._setup()
            self._thread = threading.Thread(target=self._run, name="tkkit-test-watch", daemon=True)
            self._thread.start()
        return self

    def _setup(self):
        import ctypes
        from ctypes import wintypes
        u = self._u = ctypes.WinDLL("user32", use_last_error=True)
        u.GetForegroundWindow.restype = wintypes.HWND
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.IsWindowVisible.restype = wintypes.BOOL
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsIconic.restype = wintypes.BOOL
        u.IsIconic.argtypes = [wintypes.HWND]
        u.GetWindowRect.restype = wintypes.BOOL
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetSystemMetrics.restype = ctypes.c_int
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        self._enumproc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.EnumWindows.restype = wintypes.BOOL
        u.EnumWindows.argtypes = [self._enumproc, wintypes.LPARAM]
        try:
            d = self._dwm = ctypes.WinDLL("dwmapi")
            d.DwmGetWindowAttribute.restype = ctypes.c_long
            d.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p,
                                                wintypes.DWORD]
        except OSError:
            self._dwm = None

    def _pid_of(self, hwnd):
        import ctypes
        from ctypes import wintypes
        pid = wintypes.DWORD(0)
        self._u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)

    def _cloaked(self, hwnd):
        import ctypes
        if self._dwm is None:
            return False
        val = ctypes.c_int(0)
        hr = self._dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val))
        return hr == 0 and val.value != 0

    def _text(self, fn, hwnd):
        import ctypes
        buf = ctypes.create_unicode_buffer(256)
        fn(hwnd, buf, 256)
        return buf.value

    def _note(self, kind, hwnd):
        key = (kind, int(hwnd))
        if key in self._found:
            return
        cls = self._text(self._u.GetClassNameW, hwnd)
        if cls in ("ConsoleWindowClass", "PseudoConsoleWindow"):
            return
        self._found[key] = "%s: window %r (class %s)" % (kind, self._text(self._u.GetWindowTextW, hwnd), cls)

    def _poll(self):
        import ctypes
        from ctypes import wintypes
        u = self._u
        self.polls += 1
        fg = u.GetForegroundWindow()
        if fg and self._pid_of(fg) == self._pid:
            self._note("took the foreground", fg)
        sx, sy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
        screen = (sx, sy, sx + u.GetSystemMetrics(78), sy + u.GetSystemMetrics(79))
        hits = []

        def each(hwnd, _lparam):
            if u.IsWindowVisible(hwnd) and not u.IsIconic(hwnd) and self._pid_of(hwnd) == self._pid:
                r = wintypes.RECT()
                if u.GetWindowRect(hwnd, ctypes.byref(r)):
                    w = min(r.right, screen[2]) - max(r.left, screen[0])
                    h = min(r.bottom, screen[3]) - max(r.top, screen[1])
                    if w > 1 and h > 1 and not self._cloaked(hwnd):
                        hits.append(hwnd)
            return True

        u.EnumWindows(self._enumproc(each), 0)
        for hwnd in hits:
            self._note("visible on the screen", hwnd)

    def _run(self):
        while not self._stop.is_set():
            try:
                self._poll()
            except Exception:  # noqa: BLE001 - the watch must never break a test by itself
                pass
            self._stop.wait(self.interval)

    def violations(self):
        return sorted(self._found.values())


WATCH = WindowWatch()


def _say_watch():
    if WATCH.polls:
        sys.stderr.write("\n[window watch] %d polls, %d violations%s\n" % (
            WATCH.polls, len(WATCH.violations()),
            "".join("\n  " + v for v in WATCH.violations())))


atexit.register(_say_watch)


# ------------------------------------------------------------------------------------- the roots

def make_root(size=(1000, 700), scale=1.0):
    """A Tk root that is never visible and never takes the foreground, themed at `scale` (1.0 is
    96 dpi, 1.25 is 120 dpi) whatever the display's own dpi."""
    import tkinter as tk
    from tkkit import theme
    from tkkit.runtime import background
    WATCH.start()
    # tkkit: allow test-window - this is the one place a root is made: hidden before its first update
    root = tk.Tk()
    background.make_background(root, "%dx%d" % (int(size[0]), int(size[1])))
    theme.init(root, scale=scale)
    root.update()
    return root


def pump(root, ms=30):
    """Run the Tk loop for `ms` milliseconds (never `mainloop`)."""
    end = time.perf_counter() + ms / 1000.0
    while True:
        root.update()
        if time.perf_counter() >= end:
            return
        time.sleep(0.001)


def settle(root, turns=3):
    """Let geometry settle: idle tasks and events, a few turns."""
    for _ in range(turns):
        root.update_idletasks()
        root.update()


def wait_for(root, predicate, timeout_s=5.0, jobs=None):
    """Pump until `predicate()` is true; with `jobs`, its `poll` is called too. Returns whether it
    became true."""
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if root is not None:
            root.update()
        if jobs is not None:
            jobs.poll(8.0)
        if predicate():
            return True
        time.sleep(0.002)
    return bool(predicate())


def close(root):
    """Cancel every pending `after`, destroy the root and let its interpreter go on this thread."""
    from tkkit.runtime import tkthread
    try:
        tcl = root.tk
        for after_id in tcl.splitlist(tcl.call("after", "info")):
            try:
                tcl.call("after", "cancel", after_id)
            except Exception:  # noqa: BLE001
                pass
        root.destroy()
    except Exception:  # noqa: BLE001 - already destroyed
        pass
    from tkkit import theme
    theme.forget(root)
    tkthread.release()


# ------------------------------------------------------------------------------------- geometry

def box(widget):
    """(x, y, width, height, mapped) of a widget, in the pixels of its window."""
    top = widget.winfo_toplevel()
    return (widget.winfo_rootx() - top.winfo_rootx(), widget.winfo_rooty() - top.winfo_rooty(),
            widget.winfo_width(), widget.winfo_height(), bool(widget.winfo_ismapped()))


def snapshot(widgets):
    """name -> box(widget) for a dict of widgets."""
    return dict((name, box(w)) for name, w in widgets.items())


def moved(before, after):
    """The names whose box differs between two snapshots, with both boxes: [] when nothing moved."""
    out = []
    for name in sorted(set(before) | set(after)):
        if before.get(name) != after.get(name):
            out.append("%s: %s -> %s" % (name, before.get(name), after.get(name)))
    return out


def ends_outside(widget, parent=None):
    """How many pixels a mapped widget ends right of or below its parent's inner area (0: inside)."""
    parent = parent if parent is not None else widget.master
    over_x = (widget.winfo_rootx() + widget.winfo_width()) - (parent.winfo_rootx() + parent.winfo_width())
    over_y = (widget.winfo_rooty() + widget.winfo_height()) - (parent.winfo_rooty() + parent.winfo_height())
    return max(0, over_x, over_y)


# --------------------------------------------------------------------------------------- timing

def _system_times():
    if not _WIN:
        return None
    import ctypes
    from ctypes import wintypes
    i, k, u = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
        return None

    def v(f):
        return (f.dwHighDateTime << 32) | f.dwLowDateTime
    return v(i), v(k) + v(u)


def machine_load(seconds=0.25):
    """(cpu percent of the whole machine, p95 lateness in ms of 1 ms sleeps) right now."""
    t0 = _system_times()
    late = []
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        a = time.perf_counter()
        time.sleep(0.001)
        late.append((time.perf_counter() - a) * 1000.0 - 1.0)
    t1 = _system_times()
    cpu = float("nan")
    if t0 and t1 and t1[1] > t0[1]:
        cpu = 100.0 * (1.0 - (t1[0] - t0[0]) / float(t1[1] - t0[1]))
    late.sort()
    return cpu, late[int(len(late) * 0.95)] if late else 0.0


def is_loaded(load):
    """Whether a `machine_load` reading shows a machine that is not quiet (other suites run here)."""
    cpu, late = load
    limit = min(30.0, 8.0 + 200.0 / (os.cpu_count() or 1))
    return not (cpu <= limit) or late > 32.0


def said(testcase, verdict, text):
    """One verdict of a budget: printed, and written to the check's BUDGET log (where a check
    runs the tests), so that a part check and the whole check count it with every other."""
    from tkkit.testing import timing
    if verdict != "missed":                 # a missed budget fails its test: the failure says it
        sys.stderr.write("\n  [budget %s] %s" % (verdict, text))
    timing.budget_log(testcase, verdict, text)


def budget(testcase, value_ms, limit_ms, what):
    """A timing assertion: passes within the limit; skipped as "budget not shown" when the limit
    is missed on a loaded machine; fails when it is missed on a quiet one. Prints the verdict and
    writes it to the BUDGET log (`said`)."""
    if value_ms <= limit_ms:
        said(testcase, "met", "%s: %.2f ms (limit %g)" % (what, value_ms, limit_ms))
        return
    load = machine_load()
    text = "%s: %.2f ms (limit %g); machine CPU %.0f %%, sleep lateness p95 %.1f ms" % (
        what, value_ms, limit_ms, load[0], load[1])
    if is_loaded(load):
        said(testcase, "not shown", text)
        raise unittest.SkipTest("budget not shown on a loaded machine: " + text)
    said(testcase, "missed", text)
    testcase.fail("budget missed on a quiet machine: " + text)


# ------------------------------------------------------------------------------------- the case

class KitCase(unittest.TestCase):
    """A test with one background root per test (`self.root`) at `SIZE` and `SCALE`; the root is
    closed after the test and the test fails if any window of the process was seen meanwhile."""

    SIZE = (1000, 700)
    SCALE = 1.0

    def setUp(self):
        from tkkit.runtime import errors
        self.root = make_root(self.SIZE, self.SCALE)
        # an exception in a Tk callback fails the test instead of being printed and lost; a test
        # that raises on purpose reads self.callback_errors.errors and calls .clear()
        self.callback_errors = errors.record(self.root)
        self.addCleanup(self._close_root)

    def _close_root(self):
        raised = list(self.callback_errors.errors)
        self.callback_errors.uninstall()
        close(self.root)
        self.root = None
        self.assertEqual(WATCH.violations(), [], "a test window was visible or took the foreground")
        self.assertEqual(raised, [], "an exception was raised in a Tk callback")

    def pump(self, ms=30):
        pump(self.root, ms)

    def settle(self, turns=3):
        settle(self.root, turns)

    def wait_for(self, predicate, timeout_s=5.0, jobs=None):
        return wait_for(self.root, predicate, timeout_s, jobs)

    def assert_no_move(self, before, after, what=""):
        """Fails naming every widget whose box differs between two snapshots."""
        self.assertEqual(moved(before, after), [], what)

    def assert_inside(self, widget, parent=None, what=""):
        """Fails when a widget ends outside its parent's area."""
        self.assertEqual(ends_outside(widget, parent), 0,
                         "%s ends outside its parent (%s)" % (what or widget, box(widget)))
