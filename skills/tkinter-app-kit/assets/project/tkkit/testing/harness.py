"""A test window that appears on the screen, or takes the keyboard, interrupts whoever works at the
machine; a window hidden the usual way (withdrawn, or moved off the screen) is not painted, so a
test of it proves nothing. The roots made here are mapped and painted but shown nowhere.

    root = make_root((1280, 775), dpi=120)      # never visible, never the foreground window
    app = build(root)
    pump(root, 50)                              # run the event loop for 50 ms, then return
    ok = wait_for(root, lambda: app.ready, 5)   # ... or until a condition, bounded
    close(root)                                 # no window and no after-callback left

How (Windows): the frame is made while the window is withdrawn, gets WS_EX_NOACTIVATE and
WS_EX_TOOLWINDOW (no activation, no taskbar button) and is **cloaked** (DwmSetWindowAttribute
DWMWA_CLOAK): the window manager composes and paints it, so Tk lays it out and its pixels can be
read, but it is shown nowhere and no click reaches it. It then lies at the primary screen's corner,
inside the screen, because Windows paints only the part of a window that is on a screen. When
cloaking fails the window goes outside the virtual screen instead (painted black; `capture`
refuses). On other platforms the window is override-redirect and placed outside the screen.

Tk replaces a toplevel's frame window (dropping the cloak and flashing the content at 0,0) when
`transient`, `resizable`, `overrideredirect` or `attributes` change on a mapped window. Those calls
are routed through a withdrawn state (`_guard`), and `transient(master)` only records the master.

Tk activates the first frame window a thread creates. It reaches the real foreground only when
Windows grants this process the right at that moment; the foreground is locked while the frame is
made and, if it moved to this process anyway, given back with one `[background]` line on stderr
(the check counts those lines as violations).

The size asked is the client's (the window without a menu bar), in real pixels: the process is
made dpi-aware before its first root. The dpi asked is set as Tk's scaling, so
`root.winfo_fpixels("1i")` reads it and a theme that scales by it gives 1.0 at 96 and 1.25 at 120,
whatever the display of the machine is.

Never `mainloop()` in a test: `pump` and `wait_for` return. Nothing here calls focus_force, lift,
-topmost or grab_set. Standard library only; tkinter is imported inside the functions.
"""
import gc
import os
import sys
import threading
import time
import unittest

ENV = "TKKIT_BACKGROUND"
QUICK_ENV = "TKKIT_QUICK"
OFFSCREEN = "+-32000+-32000"
INSIDE = "+0+0"                 # the primary screen's corner: the largest window still fully painted
ATTR = "_tkkit_background"      # set on a treated window: CLOAKED or OFF_SCREEN

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
DWMWA_CLOAK = 13
DWMWA_CLOAKED = 14
LSFW_LOCK, LSFW_UNLOCK = 1, 2
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

CLOAKED = "cloaked"
OFF_SCREEN = "off screen"

IDLE_P95_LOADED_MS = 15.0       # an idle Tk loop on a quiet machine reads about 6-7 ms (timer tick)


def requested():
    """True when the process was asked (TKKIT_BACKGROUND=1) to keep its windows in the background."""
    return os.environ.get(ENV, "") not in ("", "0")


def quick():
    """True under `check.py --quick` (TKKIT_QUICK=1): a test may leave out its slow cases."""
    return os.environ.get(QUICK_ENV, "") not in ("", "0")


# ---- the interpreter is freed on the thread that made it -----------------------------------------
# Tcl aborts the process when an interpreter is deleted from another thread than its own. After a
# root is destroyed its last reference often sits in a garbage cycle, and the cyclic collector runs
# in whatever thread allocates next (a job thread, the window watcher). So every root's interpreter
# is held here until `_release`, on the thread that made it, finds it free.

_kept = []          # [(thread ident, tkapp)]
_kept_lock = threading.Lock()


def _keep(root):
    app = getattr(root, "tk", None)
    if app is None:
        return
    with _kept_lock:
        if not any(a is app for _, a in _kept):
            _kept.append((threading.get_ident(), app))


def _release():
    """Collect garbage on this thread, then let go of each kept interpreter made here that nothing
    else holds: it is deleted now, on the right thread. Returns how many were let go."""
    me = threading.get_ident()
    gc.collect()
    freed = 0
    with _kept_lock:
        still = []
        for ident, app in _kept:
            # three references: the list's tuple, the loop name and getrefcount's argument
            if ident == me and sys.getrefcount(app) <= 3:
                freed += 1
            else:
                still.append((ident, app))
        _kept[:] = still
        app = None
    return freed


# ---- Windows calls ---------------------------------------------------------------------------------

_aware_done = []


def _dpi_aware():
    """Ask Windows, once and before the first root, for real pixels: a window of 2048x1152 is then
    2048x1152 pixels of the screen and a capture is not a stretched bitmap."""
    if _aware_done or sys.platform != "win32":
        return
    _aware_done.append(1)
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001 - already set for the process, or an older Windows
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass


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
    u.GetWindowThreadProcessId.restype = wintypes.DWORD
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.SetForegroundWindow.restype = wintypes.BOOL
    u.SetForegroundWindow.argtypes = [wintypes.HWND]
    u.LockSetForegroundWindow.restype = wintypes.BOOL
    u.LockSetForegroundWindow.argtypes = [wintypes.UINT]
    u.IsWindow.restype = wintypes.BOOL
    u.IsWindow.argtypes = [wintypes.HWND]
    u.IsWindowVisible.restype = wintypes.BOOL
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    return u


def _dwmapi():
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


def _foreground():
    if sys.platform != "win32":
        return 0
    try:
        return int(_user32().GetForegroundWindow() or 0)
    except (OSError, AttributeError):
        return 0


def _give_back_foreground(before, now=None, pid_of=None, set_fg=None, log=None):
    """When the foreground window moved to a window of this process while a background window was
    made, give it back to the window that had it and say so on stderr. Returns whether it had moved.
    The arguments after `before` are stubs for the test."""
    if sys.platform != "win32" and set_fg is None:
        return False
    now = _foreground() if now is None else now
    pid_of = pid_of or _pid_of
    if not now or now == before or pid_of(now) != os.getpid():
        return False
    if before and pid_of(before) == os.getpid():
        return False                     # this process had it already: nothing was taken
    ok = bool(before) and bool((set_fg or _user32().SetForegroundWindow)(before))
    (log or sys.stderr).write("[background] Tk's first frame window took the foreground from window "
                              "%#x; given back: %s\n" % (before or 0, "yes" if ok else "no"))
    return True


def _lock_foreground(before, lock=None, pid_of=None, log=None):
    """Stop the take itself. LockSetForegroundWindow succeeds only for a process that may set the
    foreground, which is the same right that lets Tk's first activation reach it; while the lock
    stands no activation moves the foreground. Returns whether it locked (one stderr line then)."""
    if sys.platform != "win32" and lock is None:
        return False
    pid_of = pid_of or _pid_of
    if not before or pid_of(before) == os.getpid():
        return False
    try:
        ok = bool((lock or _user32().LockSetForegroundWindow)(LSFW_LOCK))
    except (OSError, AttributeError):
        return False
    if ok:
        (log or sys.stderr).write("[background] this process could take the foreground from window "
                                  "%#x when its window was made: locked it meanwhile\n" % before)
    return ok


def _unlock_foreground(locked, lock=None):
    if not locked:
        return
    try:
        (lock or _user32().LockSetForegroundWindow)(LSFW_UNLOCK)
    except (OSError, AttributeError):
        pass


def frame_hwnd(win):
    """The Windows handle of a Tk toplevel's frame (the window the window manager sees); None
    elsewhere."""
    if sys.platform != "win32":
        return None
    try:
        return int(win.wm_frame(), 16)
    except Exception:  # noqa: BLE001
        return None


def is_cloaked_hwnd(hwnd):
    """DWMWA_CLOAKED read back from the window manager."""
    import ctypes
    try:
        val = ctypes.c_int(0)
        hr = _dwmapi().DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val))
    except (OSError, AttributeError):
        return False
    return hr == 0 and val.value != 0


def _cloak(hwnd):
    import ctypes
    try:
        val = ctypes.c_int(1)
        hr = _dwmapi().DwmSetWindowAttribute(hwnd, DWMWA_CLOAK, ctypes.byref(val), ctypes.sizeof(val))
    except (OSError, AttributeError):
        return False
    return hr == 0 and is_cloaked_hwnd(hwnd)


def _styles_ok(hwnd):
    ex = _user32().GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    return bool(ex & WS_EX_NOACTIVATE) and bool(ex & WS_EX_TOOLWINDOW)


def _treat(win):
    """Styles and cloak on the window's current (withdrawn) frame; CLOAKED or OFF_SCREEN."""
    hwnd = frame_hwnd(win)
    if not hwnd:
        return OFF_SCREEN
    u = _user32()
    ex = u.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)
    return CLOAKED if (_cloak(hwnd) or _cloak(hwnd)) else OFF_SCREEN      # one retry


def _dims(size):
    """'WxH' from (w, h) or from 'WxH+x+y'."""
    if isinstance(size, (tuple, list)):
        return "%dx%d" % (int(size[0]), int(size[1]))
    return str(size).split("+", 1)[0].split("-", 1)[0]


# ---- background windows ----------------------------------------------------------------------------

def make_background(win, size=(1000, 700)):
    """Make a Tk root or Toplevel a background window: mapped and painted, never shown on the
    screen, never activated. Call it right after creating the window, before its first `update`.
    `size` is (w, h) or "WxH"."""
    import tkinter
    if isinstance(win, tkinter.Tk):
        _release()
        _keep(win)
    dims = _dims(size)
    before = _foreground()               # read before the frame window exists
    locked = _lock_foreground(before)
    master = ""
    try:
        master = str(tkinter.Wm.wm_transient(win) or "")
        if master:
            tkinter.Wm.wm_transient(win, "")     # a real transient gets a new, uncloaked frame later
        tkinter.Wm.wm_withdraw(win)
        tkinter.Wm.wm_overrideredirect(win, True)
        win.geometry(dims + OFFSCREEN)
        win.update_idletasks()               # the frame window is made here, withdrawn
        mode = _treat(win)
        if mode == CLOAKED:
            win.geometry(dims + INSIDE)
            win.update_idletasks()
        tkinter.Wm.wm_deiconify(win)         # cloaked inside the screen, or outside every monitor
    finally:
        _unlock_foreground(locked)
    _give_back_foreground(before)            # the last line of defence
    setattr(win, ATTR, mode)
    _guard(win)
    if master:
        win._tkkit_master = master


_FRAME_CALLS = ("resizable", "overrideredirect", "attributes")


def _guard(win):
    """Route the window's frame-replacing calls through a withdrawn state: withdraw, the call, the
    treatment again on the new frame, then map it again. A query (no value given) passes through."""
    import tkinter
    if getattr(win, "_tkkit_guarded", False):
        return
    win._tkkit_guarded = True
    win._tkkit_master = ""

    def transient(master=None):
        if master is None:
            return win._tkkit_master
        win._tkkit_master = str(master)
        return ""
    win.transient = transient
    win.wm_transient = transient
    for name in _FRAME_CALLS:
        orig = getattr(tkinter.Wm, "wm_" + name)
        queries = 1 if name == "attributes" else 0     # attributes("-alpha") asks, ("-alpha", 1) sets

        def call(*args, _orig=orig, _queries=queries, **kw):
            if len(args) <= _queries and not kw:
                return _orig(win, *args)
            shown = tkinter.Wm.wm_state(win) != "withdrawn"
            if shown:
                tkinter.Wm.wm_withdraw(win)
            try:
                return _orig(win, *args, **kw)
            finally:
                win.update_idletasks()
                mode = _treat(win)
                if mode != CLOAKED and win.winfo_rootx() > -10000:
                    win.geometry(OFFSCREEN)
                    win.update_idletasks()
                setattr(win, ATTR, mode)
                if shown:
                    tkinter.Wm.wm_deiconify(win)
        setattr(win, name, call)
        setattr(win, "wm_" + name, call)


def mode_of(win):
    """CLOAKED, OFF_SCREEN, or None for a window that was not made a background window."""
    return getattr(win, ATTR, None) or None


def is_background(win):
    """What a background window guarantees, read from the window itself and not from a flag: its
    current frame cannot be activated, has no taskbar button, and is cloaked or lies outside the
    virtual screen. Off Windows: it lies outside the screen."""
    hwnd = frame_hwnd(win)
    if not hwnd:
        try:
            return win.winfo_rootx() < -10000
        except Exception:  # noqa: BLE001
            return False
    if not _styles_ok(hwnd):
        return False
    return is_cloaked_hwnd(hwnd) or win.winfo_rootx() < -10000


def foreground_is(win):
    """Whether this window is the foreground window (a background window must never be)."""
    hwnd = frame_hwnd(win)
    if not hwnd:
        return False
    fg = _user32().GetForegroundWindow()
    return bool(fg) and int(fg) == hwnd


def window_exists(hwnd):
    """Whether the operating system still has a window with this handle (Windows; False elsewhere)."""
    if sys.platform != "win32" or not hwnd:
        return False
    return bool(_user32().IsWindow(hwnd))


_TK_FONTS = ("TkDefaultFont", "TkTextFont", "TkFixedFont", "TkMenuFont", "TkHeadingFont",
             "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont")


def _system_dpi():
    try:
        import ctypes
        return float(ctypes.windll.user32.GetDpiForSystem())
    except Exception:  # noqa: BLE001 - before Windows 10 1607
        return 96.0


def _system_font_points(root, made_at):
    """On Windows Tk gives its standard fonts a point size worked out from the system font's
    pixels and the scaling in force when the interpreter was made, and that scaling is the one the
    process's previous root left behind: the same test would get another default font after a
    root of another dpi. Each standard font is set back to the system's own point size, so text
    not styled by a theme has the size the dpi asked gives, in any order of tests."""
    if sys.platform != "win32":
        return
    system = _system_dpi()
    for name in _TK_FONTS:
        try:
            points = int(root.tk.call("font", "configure", name, "-size"))
            if points > 0:
                true = int(round(points * made_at * 72.0 / system))
                root.tk.call("font", "configure", name, "-size", max(1, true))
        except Exception:  # noqa: BLE001 - a font this Tk does not have
            pass


def make_root(size=(1280, 775), dpi=96, title="tkkit test"):
    """A Tk root that is never visible and never the foreground window, with a client area of
    exactly `size` real pixels and Tk's scaling set for `dpi` (96 is scale 1.0, 120 is 1.25):
    `root.winfo_fpixels("1i")` reads `dpi`. It is mapped, so Tk lays out, paints and times it."""
    import tkinter
    _dpi_aware()
    root = tkinter.Tk()
    root.title(title)
    made_at = float(root.tk.call("tk", "scaling"))
    root.tk.call("tk", "scaling", float(dpi) / 72.0)
    _system_font_points(root, made_at)
    # Tk keeps the screen's size in whole millimetres, so its own answer would be 96.05 or 120.06;
    # the root gives the dpi asked exactly, and a theme that reads it gets 1.0 or 1.25
    tk_fpixels = root.winfo_fpixels
    root.winfo_fpixels = lambda number: float(dpi) if str(number) == "1i" else tk_fpixels(number)
    make_background(root, size)
    record_callback_errors(root)
    root._tkkit_scaling_before = made_at
    root._tkkit_dpi = float(dpi)
    root._tkkit_size = tuple(int(v) for v in _dims(size).split("x"))
    root.update()
    return root


def make_toplevel(master, size=(480, 320), title="tkkit test"):
    """A Toplevel of `master` (a dialog under test) that is a background window as well."""
    import tkinter
    top = tkinter.Toplevel(master)
    top.title(title)
    make_background(top, size)
    top.transient(master.winfo_toplevel())     # recorded only: see _guard
    top.update()
    return top


def resize(root, size):
    """A new client size only: the place the background mode chose stays."""
    root.geometry(_dims(size))
    root.update()
    root._tkkit_size = tuple(int(v) for v in _dims(size).split("x"))


def scale_of(root):
    """The scale the window was made for: 1.0 at 96 dpi, 1.25 at 120."""
    return float(root.winfo_fpixels("1i")) / 96.0


# ---- exceptions inside Tk callbacks ----------------------------------------------------------------

def record_callback_errors(root):
    """tkinter prints an exception raised inside a callback (a command, a binding, an `after`) and
    goes on: the test that caused it passes. This installs a recorder on the root: each exception
    is kept as text in the list returned (also `callback_errors(root)`), with the file and line
    that raised, and written to stderr as one `[callback] ...` line, which the check counts."""
    import traceback
    errors = []

    def report(exc, value, tb):
        where = traceback.extract_tb(tb)[-1] if tb is not None else None
        text = "%s: %s" % (getattr(exc, "__name__", exc), value)
        if where is not None:
            text += " (%s:%d in %s)" % (os.path.basename(where.filename), where.lineno, where.name)
        errors.append(text)
        sys.stderr.write("[callback] an exception inside a Tk callback: %s\n" % text)
    root.report_callback_exception = report
    root._tkkit_callback_errors = errors
    return errors


def callback_errors(root):
    """The exceptions raised inside Tk callbacks of a harness root so far, as texts (a live list;
    [] for a root without a recorder)."""
    return getattr(root, "_tkkit_callback_errors", [])


# ---- a home of its own ------------------------------------------------------------------------------

class ScratchHome(object):
    """A test that runs the application must not read or write the settings of whoever works at
    the machine, nor the state another test left. As a context manager (or `start()` / `stop()`)
    this makes a fresh folder and points the environment variables in `names` at it (the
    variable the application reads for its home or workspace); with `user_dirs` also HOME,
    USERPROFILE, APPDATA, LOCALAPPDATA and XDG_CONFIG_HOME. `stop()` puts every variable back and
    removes the folder. `path` is the folder."""

    USER_DIRS = ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME")

    def __init__(self, names=("TKKIT_HOME",), user_dirs=False, prefix="tkkit-home-"):
        self.names = tuple(names) + (self.USER_DIRS if user_dirs else ())
        self.prefix, self.path, self._old = prefix, None, {}

    def start(self):
        """Make the folder and point the variables at it; returns the folder's path."""
        import tempfile
        self.path = tempfile.mkdtemp(prefix=self.prefix)
        for name in self.names:
            self._old[name] = os.environ.get(name)
            os.environ[name] = self.path
        return self.path

    def stop(self):
        """Put the variables back and remove the folder."""
        import shutil
        for name, old in self._old.items():
            if old is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = old
        self._old = {}
        if self.path:
            shutil.rmtree(self.path, ignore_errors=True)

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        return False


# ---- the event loop, bounded -----------------------------------------------------------------------

def _alive(root):
    try:
        return bool(root.winfo_exists())
    except Exception:  # noqa: BLE001 - "application has been destroyed"
        return False


def pump(root, ms=50):
    """Run the root's event loop for `ms` milliseconds and return (also at once when the root is
    destroyed meanwhile). Timers fire as they would under `mainloop`, which is never called. A
    callback that itself blocks is not interrupted: only the waiting is bounded."""
    if not _alive(root):
        return
    done = []
    ident = root.after(max(0, int(ms)), done.append, 1)
    hard = time.perf_counter() + ms / 1000.0 + 0.5
    try:
        while not done and _alive(root):
            root.tk.dooneevent(0)            # waits for the next event; the timer above bounds it
            if time.perf_counter() > hard:
                break
    finally:
        if not done and _alive(root):
            try:
                root.after_cancel(ident)
            except Exception:  # noqa: BLE001
                pass


def wait_for(root, predicate, timeout_s=5.0, step_ms=5):
    """Pump until `predicate()` is true or `timeout_s` passed; returns whether it became true."""
    end = time.perf_counter() + float(timeout_s)
    while True:
        if predicate():
            return True
        if time.perf_counter() >= end or not _alive(root):
            return bool(predicate())
        pump(root, step_ms)


def pending_after(root):
    """The ids of the `after` callbacks still scheduled on the root's interpreter ([] when it is
    gone)."""
    try:
        return list(root.tk.splitlist(root.tk.call("after", "info")))
    except Exception:  # noqa: BLE001
        return []


def close(root):
    """Cancel every `after` callback of the interpreter, destroy the root with all its windows, and
    release the interpreter on this thread. The screen's scaling is put back to what it was before
    `make_root`, so a root made later by other code starts as if this one had not been. Safe to
    call twice."""
    if _alive(root):
        for ident in pending_after(root):
            try:
                root.after_cancel(ident)
            except Exception:  # noqa: BLE001
                pass
        before = getattr(root, "_tkkit_scaling_before", None)
        if before:
            try:
                root.tk.call("tk", "scaling", before)
            except Exception:  # noqa: BLE001
                pass
        try:
            root.destroy()
        except Exception:  # noqa: BLE001
            pass
    _release()


# ---- stall readings -------------------------------------------------------------------------------

def stall_report(lates, worst=5):
    """The report of a list of (seconds since start, lateness in ms) ticks: n, p50, p95, p99, max
    (ms), over_50, over_100 and the worst ticks as [(seconds, ms), ...]."""
    v = sorted(max(0.0, l) for _, l in lates)
    n = len(v)

    def pct(p):
        return v[int(p * (n - 1))] if n else float("nan")
    top = sorted(lates, key=lambda t: -t[1])[:worst]
    return {"n": n, "p50": pct(0.50), "p95": pct(0.95), "p99": pct(0.99),
            "max": v[-1] if n else float("nan"),
            "over_50": sum(1 for x in v if x > 50.0), "over_100": sum(1 for x in v if x > 100.0),
            "worst": [(round(t, 3), round(max(0.0, l), 2)) for t, l in top]}


class TickSampler(object):
    """How late the Tk thread answers: a tick every `interval_ms` records how long after its due
    time it ran. Works on any root; `stop()` returns `stall_report`. The loop must be pumped."""

    def __init__(self, root, interval_ms=10):
        self.root, self.interval_ms = root, int(interval_ms)
        self._late, self._id, self._t0, self._due = [], None, 0.0, 0.0
        self.source = "tkkit.testing.harness.TickSampler, a tick every %d ms" % self.interval_ms

    def start(self):
        """Begin sampling; returns self."""
        self._late = []
        self._t0 = time.perf_counter()
        self._due = self._t0 + self.interval_ms / 1000.0
        self._id = self.root.after(self.interval_ms, self._tick)
        return self

    def _tick(self):
        now = time.perf_counter()
        self._late.append((self._due - self._t0, (now - self._due) * 1000.0))
        self._due = now + self.interval_ms / 1000.0
        self._id = self.root.after(self.interval_ms, self._tick)

    def stop(self):
        """Stop sampling (its callback is cancelled) and return the report."""
        if self._id is not None:
            try:
                self.root.after_cancel(self._id)
            except Exception:  # noqa: BLE001
                pass
            self._id = None
        rep = stall_report(self._late)
        rep["source"] = self.source        # a report says what it read; "n" is how many samples
        return rep


def idle_lateness(root, seconds=0.5, interval_ms=10):
    """How loaded the machine is right now, as an idle Tk loop sees it: the stall report of
    `seconds` with nothing of ours running, plus `cpu_pct` (the whole machine's CPU use meanwhile)
    and `tk_p95_ms` / `late_p95_ms`, the form `timing.is_loaded` and `judge_reading` take."""
    from tkkit.testing import timing
    t0 = timing._system_times()
    sampler = TickSampler(root, interval_ms).start()
    pump(root, int(seconds * 1000))
    rep = sampler.stop()
    t1 = timing._system_times()
    rep["cpu_pct"] = float("nan")
    if t0 and t1 and t1[1] > t0[1]:
        rep["cpu_pct"] = 100.0 * (1.0 - (t1[0] - t0[0]) / float(t1[1] - t0[1]))
    rep["tk_p95_ms"] = rep["p95"]
    rep["late_p95_ms"] = rep["p95"]
    return rep


class StackSampler(object):
    """Where the Tk thread is while a scenario runs: a thread reads the Tk thread's stack every
    `interval_ms`. `stop()` returns [(count, "file:line function"), ...], most frequent first; the
    fix for a stall goes where the long ticks were, not where one guesses."""

    def __init__(self, interval_ms=5, depth=3, thread_id=None):
        self.interval, self.depth = interval_ms / 1000.0, int(depth)
        self.thread_id = thread_id or threading.get_ident()
        self._counts, self._stop, self._thread = {}, threading.Event(), None
        self.samples, self.errors = 0, 0

    def start(self):
        """Begin sampling the thread that made the sampler (or `thread_id`); returns self."""
        self._thread = threading.Thread(target=self._run, name="stack-sampler", daemon=True)
        self._thread.start()
        return self

    def _run(self):
        while not self._stop.wait(self.interval):
            try:                            # a sampler that ends at its first sample reads nothing
                frame = sys._current_frames().get(self.thread_id)
                parts, depth = [], 0
                while frame is not None and depth < self.depth:
                    code = frame.f_code
                    parts.append("%s:%d %s" % (os.path.basename(code.co_filename), frame.f_lineno,
                                               code.co_name))
                    frame = frame.f_back
                    depth += 1
                key = " < ".join(parts)
                self._counts[key] = self._counts.get(key, 0) + 1
                self.samples += 1
            except Exception:  # noqa: BLE001
                self.errors += 1

    def stop(self):
        """Stop and return the sampled places, most frequent first."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        return sorted(((n, k) for k, n in self._counts.items()), reverse=True)

    def describe(self):
        """One line to print with the result: how many samples were taken, of which thread, how
        many failed. A run with the sampler on is scheduled differently from a plain run (its
        stalls read shorter): it shows where the time went and never judges a budget."""
        return ("stack sampler: %d sample(s) of thread %d every %.0f ms, %d error(s); a run with "
                "the sampler on does not judge a budget" % (self.samples, self.thread_id,
                                                            self.interval * 1000.0, self.errors))


class ConfigureCounter(object):
    """A layout that never settles (a scroll bar that shows and hides, a label that resizes its
    own parent) hangs in `update()` and no stack dump names it. This counts the `<Configure>`
    events per widget while the loop is pumped; `stop()` returns [(count, widget path), ...],
    most first: the widgets at the top of a long list are the loop."""

    def __init__(self, root):
        self.root, self._counts, self._bind = root, {}, None

    def start(self):
        """Begin counting; returns self."""
        self._bind = self.root.bind_all("<Configure>", self._seen, add="+")
        return self

    def _seen(self, event):
        key = str(event.widget)
        self._counts[key] = self._counts.get(key, 0) + 1

    def stop(self):
        """Stop counting and return the counts, most first. (Removes every `bind_all` of
        `<Configure>`: a probe for a test root, not for a running product.)"""
        try:
            self.root.unbind_all("<Configure>")
        except Exception:  # noqa: BLE001
            pass
        return sorted(((n, k) for k, n in self._counts.items()), reverse=True)


# ---- unittest ---------------------------------------------------------------------------------------

class HeadlessCase(unittest.TestCase):
    """A TestCase with `self.root`, a background root of `SIZE` at `DPI`, made in `setUp` and
    closed after the test. The test fails at its end when the root was visible or the foreground
    window then, and when an exception was raised inside a Tk callback (tkinter only prints it).
    `self.home` is a scratch folder of this one test that the variables in `HOME_ENV` point at, so
    the application under test reads and writes no settings of the person at the machine.
    A subclass that defines `setUp` calls `super().setUp()` first."""

    SIZE = (1280, 775)
    DPI = 96
    HOME_ENV = ("TKKIT_HOME",)      # the variables pointed at `self.home`; () for no scratch home

    def setUp(self):
        self.home = None
        if self.HOME_ENV:
            scratch = ScratchHome(self.HOME_ENV)
            self.home = scratch.start()
            self.addCleanup(scratch.stop)
        self.root = make_root(self.SIZE, self.DPI)
        self.addCleanup(self._close_root)

    def _close_root(self):
        root, self.root = self.root, None
        if root is None:
            return
        unseen = (not _alive(root)) or (is_background(root) and not foreground_is(root))
        errors = list(callback_errors(root))
        close(root)
        if not unseen:
            self.fail("the test's root was visible or the foreground window at its end")
        if errors:
            self.fail("%d exception(s) inside Tk callbacks during the test:\n  %s"
                      % (len(errors), "\n  ".join(errors)))

    def callback_errors(self):
        """The exceptions raised inside Tk callbacks so far (the test fails at its end when there
        are any; a test that expects one empties the list: `del self.callback_errors()[:]`)."""
        return callback_errors(self.root)

    def pump(self, ms=50):
        """Run the event loop for `ms` milliseconds."""
        pump(self.root, ms)

    def wait_for(self, predicate, timeout_s=5.0):
        """Pump until the predicate holds; returns whether it did within `timeout_s`."""
        return wait_for(self.root, predicate, timeout_s)

    def assert_unseen(self, win=None):
        """The window (default: the root) is a background window and not the foreground window."""
        win = win or self.root
        self.assertTrue(is_background(win), "the window is not in the background (mode %r)" % mode_of(win))
        self.assertFalse(foreground_is(win), "the window is the foreground window")


def background_subprocess_kwargs(env=None):
    """subprocess.Popen/run arguments for a child that must stay unseen: TKKIT_BACKGROUND=1 in its
    environment and, on Windows, no console window and a start that does not activate."""
    import subprocess
    e = dict(os.environ if env is None else env)
    e[ENV] = "1"
    e["PYTHONUNBUFFERED"] = "1"
    kw = {"env": e}
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 4          # SW_SHOWNOACTIVATE
        kw["startupinfo"] = si
        kw["creationflags"] = CREATE_NO_WINDOW
    return kw


# ---- the premise, probed ----------------------------------------------------------------------------

def window_state(win):
    """The state of a window read back from the operating system, not from what was asked: mode,
    mapped, place, size, and on Windows the handle, whether Windows calls it visible, cloaked,
    unable to activate, without a taskbar button, and whether it is the foreground window."""
    state = {"mode": mode_of(win), "mapped": bool(win.winfo_viewable()),
             "at": (win.winfo_rootx(), win.winfo_rooty()),
             "size": (win.winfo_width(), win.winfo_height()),
             "background": is_background(win), "foreground": foreground_is(win)}
    hwnd = frame_hwnd(win)
    if hwnd:
        ex = _user32().GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        state.update({"hwnd": hwnd, "visible_flag": bool(_user32().IsWindowVisible(hwnd)),
                      "cloaked": is_cloaked_hwnd(hwnd), "no_activate": bool(ex & WS_EX_NOACTIVATE),
                      "tool_window": bool(ex & WS_EX_TOOLWINDOW)})
    return state


def premise(size=(640, 400), dpi=96):
    """Before a remedy is trusted its premise is probed on the machine at hand: this makes one
    background root and reads everything back. Returns {"state" (`window_state`), "watcher" (the
    violation lines of a watcher on this process: [] is good), "polls", "capture" (text: the
    pixels read, or why not), "ok"}. `python -m tkkit.testing.harness` prints it."""
    from tkkit.testing import capture, watch
    watcher = watch.Watcher(os.getpid())
    watcher.poll()
    root = make_root(size, dpi, title="tkkit premise probe")
    try:
        import tkinter
        tkinter.Label(root, text="premise probe").pack()
        for _ in range(5):
            pump(root, 20)
            watcher.poll()
        state = window_state(root)
        try:
            import tempfile
            fd, path = tempfile.mkstemp(suffix=".png")
            os.close(fd)
            info = capture.capture(root, path)
            os.remove(path)
            shot = "%dx%d px read, %d colour(s)%s" % (
                info["size"][0], info["size"][1], info["colors"],
                ", one flat colour: NOT painted" if info["uniform"] else "")
            painted = not info["uniform"]
        except capture.CaptureUnavailable as e:
            shot, painted = "unavailable: %s" % e, None
    finally:
        close(root)
    lines = watcher.stop()
    ok = state["background"] and not state["foreground"] and not lines and painted is not False
    return {"state": state, "watcher": lines, "polls": watcher.polls, "capture": shot, "ok": bool(ok)}


def _main():
    got = premise()
    print("python %s on %s" % (sys.version.split()[0], sys.platform))
    for key in sorted(got["state"]):
        print("  %-12s %s" % (key, got["state"][key]))
    print("  %-12s %d poll(s), %d violation(s)%s" % ("watcher", got["polls"], len(got["watcher"]),
                                                    "".join("\n    " + ln for ln in got["watcher"])))
    print("  %-12s %s" % ("capture", got["capture"]))
    print("OK: a test window is painted and not seen here" if got["ok"]
          else "FAIL: the background mode does not hold on this machine")
    return 0 if got["ok"] else 1


if __name__ == "__main__":
    sys.exit(_main())
