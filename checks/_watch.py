"""Decision D-18: a test never shows a window on the owner's screen and never takes the foreground.

`Watcher(pid)` polls, while a check's test process runs, the foreground window and the visible
top-level windows of that process and of everything it started. A window of the tests that is the
foreground window, or that is visible and lies on the screen, is a violation; the check fails and
names it. A cloaked window (DwmSetWindowAttribute DWMWA_CLOAK) is not visible: it is how a test
window gets real pixels without being seen. On a platform other than Windows the watcher does
nothing."""
import sys
import threading
import time

_WIN = sys.platform == "win32"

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
    _IGNORED_CLASSES = ("ConsoleWindowClass", "PseudoConsoleWindow")

    try:
        _dwm = ctypes.WinDLL("dwmapi")
        _dwm.DwmGetWindowAttribute.restype = ctypes.c_long
        _dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    except OSError:
        _dwm = None

    def _cloaked(hwnd):
        """True when the window manager keeps the window off the screen (DWMWA_CLOAKED): it is
        composed and painted, so its pixels can be read, but nobody sees it and no click reaches it."""
        if _dwm is None:
            return False
        val = ctypes.c_int(0)
        hr = _dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val))
        return hr == 0 and val.value != 0

    def _parents():
        """pid -> parent pid for every process, from one snapshot."""
        out = {}
        snap = _k32.CreateToolhelp32Snapshot(0x00000002, 0)
        if not snap or snap == _INVALID:
            return out
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            ok = _k32.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                out[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
                ok = _k32.Process32NextW(snap, ctypes.byref(entry))
        finally:
            _k32.CloseHandle(snap)
        return out

    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.GetProcessTimes.restype = wintypes.BOOL
    _k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4

    def _created(pid):
        """When the process was created, as a FILETIME integer; None when it cannot be asked
        (ended, or not ours to open)."""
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

    def _screen():
        x = _u32.GetSystemMetrics(76)
        y = _u32.GetSystemMetrics(77)
        return (x, y, x + _u32.GetSystemMetrics(78), y + _u32.GetSystemMetrics(79))

    def _on_screen(rect, screen):
        if rect is None:
            return False
        w = min(rect[2], screen[2]) - max(rect[0], screen[0])
        h = min(rect[3], screen[3]) - max(rect[1], screen[1])
        return w > 1 and h > 1


class Watcher(object):
    def __init__(self, root_pid, interval=0.04):
        self.root_pid = int(root_pid)
        self.interval = interval
        self._tree = set([self.root_pid])
        self._found = {}          # (kind, hwnd) -> line
        self._stop = threading.Event()
        self._thread = None
        self.polls = 0
        self._not_ours = set()    # pids looked at and found older than the root
        self._root_made = _created(self.root_pid) if _WIN else None

    # -- the process tree, kept cumulative so a child of an already ended parent stays known
    def _ours(self, pid):
        """A process of the tree was created after the tree's root. Windows reuses process ids, and a
        process keeps the id of its parent for ever: a long-running program whose parent ended days
        ago looks like a child of ours once one of our workers is given that id (found by builder-ui,
        2026-12-15: the owner's music player was reported as a test window)."""
        if self._root_made is None:
            return True
        if pid in self._not_ours:
            return False
        made = _created(pid)
        if made is None:
            return False            # ended since the snapshot, or not ours to open: it has no say
        if made < self._root_made:
            self._not_ours.add(pid)
            return False
        return True

    def _grow(self):
        parents = _parents()
        grew = True
        while grew:
            grew = False
            for pid, ppid in parents.items():
                if ppid in self._tree and pid not in self._tree and pid != 0 and self._ours(pid):
                    self._tree.add(pid)
                    grew = True

    def _note(self, kind, hwnd):
        key = (kind, int(hwnd))
        if key in self._found:
            return
        cls = _text(_u32.GetClassNameW, hwnd)
        if cls in _IGNORED_CLASSES:
            return
        self._found[key] = "%s: window %r (class %s) at %s, pid %d" % (
            kind, _text(_u32.GetWindowTextW, hwnd), cls, _rect(hwnd), _pid_of(hwnd))

    def _poll(self):
        self._grow()
        self.polls += 1
        fg = _u32.GetForegroundWindow()
        if fg and _pid_of(fg) in self._tree:
            self._note("took the foreground", fg)
        screen = _screen()
        tree = self._tree
        hits = []

        def each(hwnd, _lparam):
            if _u32.IsWindowVisible(hwnd) and not _u32.IsIconic(hwnd) and _pid_of(hwnd) in tree:
                if _on_screen(_rect(hwnd), screen) and not _cloaked(hwnd):
                    hits.append(hwnd)
            return True

        _u32.EnumWindows(_ENUMPROC(each), 0)
        for hwnd in hits:
            self._note("visible on the screen", hwnd)

    def _run(self):
        while not self._stop.is_set():
            try:
                self._poll()
            except Exception:       # the watcher must never break a check by itself
                pass
            self._stop.wait(self.interval)

    def start(self):
        if not _WIN:
            return self
        self._thread = threading.Thread(target=self._run, name="window-watcher", daemon=True)
        self._thread.start()
        return self

    def stop(self):
        """Stops watching and returns the violations, one line each."""
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=2.0)
        return sorted(self._found.values())


def background_env(base):
    """The environment every check runs its tests in: windows stay in the background, BLAS is
    single-threaded (as in the application), output is unbuffered."""
    env = dict(base)
    env["SEMLAB_BACKGROUND"] = "1"
    env.setdefault("OPENBLAS_NUM_THREADS", "1")
    env.setdefault("OMP_NUM_THREADS", "1")
    env.setdefault("MKL_NUM_THREADS", "1")
    env["PYTHONUNBUFFERED"] = "1"
    # The check reads its children as UTF-8 with replacement (checks/_common.py): a child that
    # printed in the console's code page, or a caller's own PYTHONIOENCODING, once ended the
    # check with a decode error and no verdict.
    env["PYTHONIOENCODING"] = "utf-8:replace"
    return env


CREATE_NO_WINDOW = 0x08000000 if _WIN else 0
