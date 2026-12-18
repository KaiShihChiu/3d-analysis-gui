"""Tests that promise to stay unseen are believed until somebody loses their typing to a test
window. The watcher does not believe: while a test process runs it polls the desktop, and a window
of that process (or of anything it started) that is visible on the screen, or that is the
foreground window, is a violation with its title and the time it was seen.

    watcher = Watcher(proc.pid).start()
    out, _ = proc.communicate()
    lines = watcher.stop()              # [] when nothing was seen
    print("[background] %d window poll(s), %d violation(s)" % (watcher.polls, len(lines)))

A cloaked window (DwmSetWindowAttribute DWMWA_CLOAK) is not visible: it is how a test window gets
real pixels without being seen. A window outside the virtual screen, a minimised window and a
console window are not violations either. The decision is `violations(windows, pids, foreground,
screen)`, a pure function over the window list, so it is tested without showing anything.

The watcher polls every 40 ms: a take of the foreground that is given back within a few ms can pass
between two polls. The harness writes a `[background] ... took the foreground` line to stderr when
it gave one back; `foreground_lines(output)` finds those and the check counts them too.

On a platform other than Windows the watcher sees nothing (`polls` stays 0 and the check says so).
Standard library only.
"""
import sys
import threading
import time

_WIN = sys.platform == "win32"
IGNORED_CLASSES = ("ConsoleWindowClass", "PseudoConsoleWindow")
CREATE_NO_WINDOW = 0x08000000 if _WIN else 0

if _WIN:
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _u32 = ctypes.WinDLL("user32", use_last_error=True)

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.Process32FirstW.restype = wintypes.BOOL
    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _k32.Process32NextW.restype = wintypes.BOOL
    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _k32.CloseHandle.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.GetProcessTimes.restype = wintypes.BOOL
    _k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4

    _u32.GetForegroundWindow.restype = wintypes.HWND
    _u32.GetForegroundWindow.argtypes = []
    _u32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _u32.IsWindowVisible.restype = wintypes.BOOL
    _u32.IsWindowVisible.argtypes = [wintypes.HWND]
    _u32.IsIconic.restype = wintypes.BOOL
    _u32.IsIconic.argtypes = [wintypes.HWND]
    _u32.GetWindowRect.restype = wintypes.BOOL
    _u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _u32.GetWindowTextW.restype = ctypes.c_int
    _u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u32.GetClassNameW.restype = ctypes.c_int
    _u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _u32.GetSystemMetrics.restype = ctypes.c_int
    _u32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _u32.EnumWindows.restype = wintypes.BOOL
    _u32.EnumWindows.argtypes = [_ENUMPROC, wintypes.LPARAM]

    _INVALID = ctypes.c_void_p(-1).value

    try:
        _dwm = ctypes.WinDLL("dwmapi")
        _dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        _dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p,
                                               wintypes.DWORD]
    except OSError:
        _dwm = None

    def _cloaked(hwnd):
        if _dwm is None:
            return False
        val = ctypes.c_int(0)
        hr = _dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val))
        return hr == 0 and val.value != 0

    def _snapshot():
        """pid -> (parent pid, executable name) for every process, from one snapshot."""
        out = {}
        snap = _k32.CreateToolhelp32Snapshot(0x00000002, 0)
        if not snap or snap == _INVALID:
            return out
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            ok = _k32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                out[int(entry.th32ProcessID)] = (int(entry.th32ParentProcessID), entry.szExeFile)
                ok = _k32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            _k32.CloseHandle(snap)
        return out

    def _parents():
        """pid -> parent pid for every process."""
        return dict((pid, v[0]) for pid, v in _snapshot().items())

    _k32.GetExitCodeProcess.restype = wintypes.BOOL
    _k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]

    def _running(pid):
        handle = _k32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return False
        try:
            code = wintypes.DWORD(0)
            return bool(_k32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
        finally:
            _k32.CloseHandle(handle)

    def _created(pid):
        """When the process was created, as a FILETIME integer; None when it cannot be asked."""
        handle = _k32.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            made, ended, kern, user = (wintypes.FILETIME() for _ in range(4))
            if not _k32.GetProcessTimes(handle, ctypes.byref(made), ctypes.byref(ended),
                                        ctypes.byref(kern), ctypes.byref(user)):
                return None
            return (int(made.dwHighDateTime) << 32) | int(made.dwLowDateTime)
        finally:
            _k32.CloseHandle(handle)

    def _pid_of(hwnd):
        pid = wintypes.DWORD(0)
        _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)

    def _text(fn, hwnd):
        buf = ctypes.create_unicode_buffer(256)
        fn(hwnd, buf, 256)
        return buf.value

    def _rect(hwnd):
        r = wintypes.RECT()
        if not _u32.GetWindowRect(hwnd, ctypes.byref(r)):
            return None
        return (int(r.left), int(r.top), int(r.right), int(r.bottom))


class TreeCpu(object):
    """The CPU seconds a process and every process it started have used: what a measurement of a
    process pool costs, apart from what other programs do on the machine. Each process found is
    held open, so the time of one that has ended since still counts. `find()` looks for processes
    started since (one snapshot of the process list, a few milliseconds); `seconds()` is cheap.
    Off Windows only the calling process is read."""

    def __init__(self, pid=None):
        import os
        self.pid = int(pid if pid is not None else os.getpid())
        self._own = self.pid == os.getpid()
        self._handles = {}              # pid -> (handle, created)
        if _WIN:
            self._open(self.pid)
            self.find()

    def _open(self, pid, not_before=None):
        handle = _k32.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        times = self._times(handle)
        if times is None or (not_before is not None and times[0] < not_before):
            _k32.CloseHandle(handle)    # older than its "parent": a child of whoever had that id before
            return False
        self._handles[int(pid)] = (handle, times[0])
        return True

    @staticmethod
    def _times(handle):
        made, ended, kern, user = (wintypes.FILETIME() for _ in range(4))
        if not _k32.GetProcessTimes(handle, ctypes.byref(made), ctypes.byref(ended), ctypes.byref(kern),
                                    ctypes.byref(user)):
            return None

        def v(f):
            return (int(f.dwHighDateTime) << 32) | int(f.dwLowDateTime)
        return v(made), v(kern) + v(user)

    def find(self):
        """Take in the processes started since the last look. Returns how many are held."""
        if not _WIN or self.pid not in self._handles:
            return len(self._handles)
        parents = _parents()
        grew = True
        while grew:
            grew = False
            for pid, ppid in parents.items():
                if pid and pid not in self._handles and ppid in self._handles and self._runs(ppid):
                    grew = self._open(pid, not_before=self._handles[ppid][1]) or grew
        return len(self._handles)

    def _runs(self, pid):
        """Whether the process held under this id still runs: one that has ended may have given
        its id to a program that is not ours, whose children are not ours either."""
        code = wintypes.DWORD(0)
        return bool(_k32.GetExitCodeProcess(self._handles[pid][0], ctypes.byref(code))) and code.value == 259

    def seconds(self):
        """CPU seconds (kernel and user) used so far by the tree."""
        if not _WIN or not self._handles:
            return time.process_time() if self._own else 0.0
        total = 0
        for handle, _made in self._handles.values():
            times = self._times(handle)
            total += times[1] if times else 0
        return total / 1e7

    def close(self):
        for handle, _made in self._handles.values():
            _k32.CloseHandle(handle)
        self._handles = {}


def created(pid):
    """When a process was created, as an integer that differs between two processes that were
    given the same id one after the other; None when it cannot be asked (ended, or off Windows)."""
    return _created(pid) if _WIN else None


def alive(pid, made=None):
    """Whether a process with this id runs now; with `made` (from `created`), whether it is that
    same process and not a later one that was given its id."""
    if not _WIN:
        import os
        try:
            os.kill(int(pid), 0)
        except (OSError, ValueError):
            return False
        return True
    if not _running(pid):
        return False
    return made is None or _created(pid) == made


def screen_rect():
    """(left, top, right, bottom) of the virtual screen (every monitor); None off Windows."""
    if not _WIN:
        return None
    x = _u32.GetSystemMetrics(76)
    y = _u32.GetSystemMetrics(77)
    return (x, y, x + _u32.GetSystemMetrics(78), y + _u32.GetSystemMetrics(79))


def foreground_window():
    """The handle of the foreground window (0 when there is none, or off Windows)."""
    if not _WIN:
        return 0
    return int(_u32.GetForegroundWindow() or 0)


def window_list(pids=None):
    """Every top-level window of the desktop (of `pids` only when given) as a dict: hwnd, pid,
    visible, iconic, cloaked, rect, title, cls. [] off Windows."""
    if not _WIN:
        return []
    found = []

    def each(hwnd, _lparam):
        pid = _pid_of(hwnd)
        if pids is None or pid in pids:
            visible = bool(_u32.IsWindowVisible(hwnd))
            found.append({"hwnd": int(hwnd), "pid": pid, "visible": visible,
                          "iconic": bool(_u32.IsIconic(hwnd)),
                          "cloaked": _cloaked(hwnd) if visible else False, "rect": _rect(hwnd),
                          "title": _text(_u32.GetWindowTextW, hwnd),
                          "cls": _text(_u32.GetClassNameW, hwnd)})
        return True

    _u32.EnumWindows(_ENUMPROC(each), 0)
    return found


def on_screen(rect, screen):
    """Whether more than a pixel line of `rect` lies inside `screen` (both left, top, right, bottom)."""
    if rect is None or screen is None:
        return False
    w = min(rect[2], screen[2]) - max(rect[0], screen[0])
    h = min(rect[3], screen[3]) - max(rect[1], screen[1])
    return w > 1 and h > 1


def violations(windows, pids, foreground, screen):
    """The decision, over a window list: [(kind, window), ...] for each window of `pids` that is
    the foreground window ("took the foreground") or is visible, not minimised, not cloaked and on
    the screen ("visible on the screen"). Console windows have no say."""
    out = []
    for w in windows:
        if w["pid"] not in pids or w.get("cls") in IGNORED_CLASSES:
            continue
        if foreground and w["hwnd"] == foreground:
            out.append(("took the foreground", w))
        if (w.get("visible") and not w.get("iconic") and not w.get("cloaked")
                and on_screen(w.get("rect"), screen)):
            out.append(("visible on the screen", w))
    return out


def describe(kind, window, seconds=None):
    """One line for a violation: what, the window's title, class, place, process and time."""
    line = "%s: window %r (class %s) at %s, pid %d" % (
        kind, window.get("title", ""), window.get("cls", "?"), window.get("rect"), window["pid"])
    if seconds is not None:
        line += ", %.2f s into the run" % seconds
    return line


class Watcher(object):
    """Polls the desktop for windows of `root_pid` and of every process it started. `start()`
    begins (a daemon thread), `stop()` ends and returns the violations as lines; `polls` counts the
    polls made, so a run can say how often it looked."""

    def __init__(self, root_pid, interval=0.04):
        self.root_pid = int(root_pid)
        self.interval = interval
        self._tree = set([self.root_pid])
        self._found = {}          # (kind, hwnd) -> line
        self._stop = threading.Event()
        self._thread = None
        self._t0 = time.perf_counter()
        self.polls = 0
        self._not_ours = set()    # pids looked at and found older than the root
        self._root_made = _created(self.root_pid) if _WIN else None
        self._made = {}           # pid -> creation time, of every process taken into the tree

    def _ours(self, pid):
        """A process of the tree was created after the tree's root. Windows reuses process ids and
        a process keeps its parent's id for ever: a long-running program whose parent ended days
        ago looks like a child of ours once a worker is given that id."""
        if pid in self._not_ours:
            return False
        made = _created(pid)
        if made is None:
            return self._root_made is None      # ended since the snapshot, or not ours to open
        if self._root_made is not None and made < self._root_made:
            self._not_ours.add(pid)
            return False
        self._made[pid] = made
        return True

    def leftover(self, wait=2.0):
        """The processes the root started that still run, as [(pid, executable name), ...]: asked
        after the root ended, waiting up to `wait` seconds for them to end by themselves. A worker
        left behind holds files and CPU and spoils the next run's timings. Only a process that a
        poll saw is known: one that lived shorter than a poll interval is not."""
        if not _WIN:
            return []
        end = time.perf_counter() + wait
        while True:
            still = [pid for pid, made in sorted(self._made.items())
                     if pid != self.root_pid and alive(pid, made)]
            if not still or time.perf_counter() >= end:
                names = _snapshot() if still else {}
                return [(pid, names.get(pid, (0, "?"))[1]) for pid in still]
            time.sleep(0.1)

    def _drop_reused(self):
        """Take out of the tree every id that now names another process. One of ours ended and
        Windows gave its id to a program that is not ours: its windows are not our violations, and
        its children are not ours to end (`leftover` ends by pid what the tree holds)."""
        for pid in list(self._tree):
            if pid == self.root_pid:
                continue
            made = self._made.get(pid)
            now = _created(pid)
            if made is not None and now is not None and now != made:
                self._tree.discard(pid)
                self._made.pop(pid, None)
                self._not_ours.add(pid)

    def _grow(self):
        self._drop_reused()
        parents = _parents()
        root_gone = self._root_made is not None and _created(self.root_pid) not in (None, self._root_made)
        grew = True
        while grew:
            grew = False
            for pid, ppid in parents.items():
                if ppid not in self._tree or pid in self._tree or pid == 0:
                    continue
                if ppid == self.root_pid and root_gone:
                    continue                # the root's id names another program now
                if not self._ours(pid):
                    continue
                parent_made = self._root_made if ppid == self.root_pid else self._made.get(ppid)
                child_made = self._made.get(pid)
                if parent_made is not None and child_made is not None and child_made < parent_made:
                    # older than the process we know under its parent's id: a child of whoever
                    # had that id before
                    self._made.pop(pid, None)
                    self._not_ours.add(pid)
                    continue
                self._tree.add(pid)
                grew = True

    def poll(self):
        """Look once, now. Returns the number of new violations (0 off Windows)."""
        if not _WIN:
            return 0
        self._grow()
        self.polls += 1
        new = 0
        seconds = time.perf_counter() - self._t0
        for kind, w in violations(window_list(self._tree), self._tree, foreground_window(), screen_rect()):
            key = (kind, w["hwnd"])
            if key not in self._found:
                self._found[key] = describe(kind, w, seconds)
                new += 1
        return new

    def _run(self):
        while not self._stop.is_set():
            try:
                self.poll()
            except Exception:       # noqa: BLE001 - the watcher must never break a check by itself
                pass
            self._stop.wait(self.interval)

    def start(self):
        """Begin polling in a daemon thread; returns self."""
        self._t0 = time.perf_counter()
        if not _WIN:
            return self
        self._thread = threading.Thread(target=self._run, name="window-watcher", daemon=True)
        self._thread.start()
        return self

    def stop(self):
        """Stop polling and return the violations, one line each (sorted)."""
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=2.0)
            self._thread = None
        return sorted(self._found.values())

    @property
    def lines(self):
        """The violations found so far, one line each."""
        return sorted(self._found.values())


def begin():
    """Start watching this process itself: for a test module's `setUpModule`, so the module proves
    by its own count that none of its windows was seen. Returns the watcher for `end`."""
    import os
    return Watcher(os.getpid()).start()


def end(watcher, label=""):
    """Stop a watcher started with `begin`, write `[background] <label>: N window poll(s), M
    violation(s)` to stderr, and raise AssertionError naming each window that was seen (in a
    `tearDownModule` that fails the module)."""
    lines = watcher.stop()
    sys.stderr.write("[background] %s: %d window poll(s), %d violation(s)\n" % (
        label or "tests", watcher.polls, len(lines)))
    if lines:
        raise AssertionError("a window was visible or took the foreground:\n  " + "\n  ".join(lines))


def foreground_lines(output):
    """The `[background] ... took the foreground` lines of a run's output: takes that were given
    back faster than the watcher polls."""
    return [ln[ln.index("[background]"):] for ln in output.splitlines()     # also behind "test_x ... "
            if "[background]" in ln and "took the foreground" in ln]


def background_env(base):
    """The environment a check runs its child in: windows stay in the background
    (TKKIT_BACKGROUND=1), numeric libraries use one thread, output is unbuffered."""
    env = dict(base)
    env["TKKIT_BACKGROUND"] = "1"
    env.setdefault("OPENBLAS_NUM_THREADS", "1")
    env.setdefault("OMP_NUM_THREADS", "1")
    env.setdefault("MKL_NUM_THREADS", "1")
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"       # a child that prints a non-ASCII name must not fail on it
    return env


def callback_lines(output):
    """The `[callback] ...` lines of a run's output: exceptions inside Tk callbacks, which tkinter
    prints and survives (the harness's recorder writes the line)."""
    return [ln[ln.index("[callback] "):] for ln in output.splitlines() if "[callback] " in ln]


# ---- the watcher, proved ----------------------------------------------------------------------------
# A watcher that reports 0 violations has proved nothing until it was seen to report one. The
# probe below is the one place in the kit that puts a window on the screen on purpose: 4 x 4
# pixels at the screen's corner, at the bottom of the window stack, one part in 255 opaque,
# click-through, never activated, for about half a second.

PROBE_SHOWN = "tkkit watcher probe (shown)"
PROBE_FAR = "tkkit watcher probe (off screen)"
PROBE_CLOAKED = "tkkit watcher probe (cloaked)"


def _probe_child(seconds):
    """The child of `self_check`: three windows for `seconds`. One is on the screen (see above),
    one lies outside every monitor, one is a harness root (cloaked)."""
    from tkkit.testing import harness
    made = []
    if _WIN:
        _u32.CreateWindowExW.restype = wintypes.HWND
        _u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                         ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                         wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        _u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, wintypes.UINT]
        _u32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_byte, wintypes.DWORD]
        _u32.DestroyWindow.argtypes = [wintypes.HWND]
        ex = 0x00080000 | 0x00000020 | 0x00000080 | 0x08000000   # layered, click-through, tool, no activate
        for title, x in ((PROBE_SHOWN, 0), (PROBE_FAR, -32000)):
            hwnd = _u32.CreateWindowExW(ex, "Static", title, 0x80000000, x, x, 4, 4, None, None, None, None)
            _u32.SetLayeredWindowAttributes(hwnd, 0, 1, 2)                     # alpha 1 of 255
            _u32.SetWindowPos(hwnd, 1, x, x, 4, 4, 0x0010 | 0x0040)           # bottom, no activate, show
            made.append(hwnd)
    root = harness.make_root((200, 120), title=PROBE_CLOAKED)
    try:
        harness.pump(root, int(seconds * 1000))
    finally:
        harness.close(root)
        for hwnd in made:
            _u32.DestroyWindow(hwnd)


def self_check(seconds=0.6):
    """Prove the watcher on this machine: a child process shows three windows and the watcher must
    report exactly the one that is on the screen, and neither the one outside every monitor nor
    the harness's cloaked root. Returns {"ok" (None off Windows), "polls", "seen" (the lines),
    "why"}. `python -m tkkit.testing.watch` prints it."""
    import os
    import subprocess
    if not _WIN:
        return {"ok": None, "polls": 0, "seen": [], "why": "the watcher sees nothing on this platform"}
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    proc = subprocess.Popen([sys.executable, "-B", "-m", "tkkit.testing.watch", "--child", str(seconds)],
                            cwd=root, env=background_env(os.environ), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW)
    watcher = Watcher(proc.pid, interval=0.02).start()
    try:
        out, _ = proc.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
    seen = watcher.stop()
    shown = [ln for ln in seen if PROBE_SHOWN in ln and "visible on the screen" in ln]
    other = [ln for ln in seen if ln not in shown]
    why = ""
    if proc.returncode != 0:
        why = "the probe's child failed: %s" % (out or b"").decode("utf-8", "replace").strip()[-300:]
    elif len(shown) != 1:
        why = "the window on the screen was not reported"
    elif other:
        why = "a window that is not on the screen was reported"
    return {"ok": not why, "polls": watcher.polls, "seen": seen, "why": why}


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--child":
        _probe_child(float(sys.argv[2]))
        sys.exit(0)
    _got = self_check()
    for _line in _got["seen"]:
        print("seen: " + _line)
    print("%s: %d window poll(s); %s" % (
        {True: "OK", False: "FAIL", None: "NOT CHECKED"}[_got["ok"]], _got["polls"],
        _got["why"] or "the watcher reported the window on the screen and no other"))
    sys.exit(1 if _got["ok"] is False else 0)
