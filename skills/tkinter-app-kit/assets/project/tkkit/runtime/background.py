"""A window made by a test or by an unattended run appears on the screen of whoever works at the
machine and takes the keyboard from them. A background window is painted but shown nowhere.

`make_background(win, size)` is called right after a root or Toplevel is made, before its first
`update`. The window is then **cloaked** (DwmSetWindowAttribute DWMWA_CLOAK): the window manager
composes and paints it, so Tk lays it out, times it and its pixels can be read, but it is shown
nowhere and no click reaches it. It is mapped (Tk paints only a mapped window) and lies inside the
primary screen, because Windows paints only the part of a window that is on a screen. Its frame also
gets WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW (no activation, no taskbar button). When cloaking fails
(no desktop composition) the window goes outside the virtual screen instead. On other platforms the
window is placed outside the screen with override-redirect.

Tk replaces a toplevel's frame window, dropping the cloak and flashing its content at 0,0, when
these change after it was mapped (probed on Tk 8.6): `transient`, `resizable`,
`overrideredirect(False)`, `attributes("-toolwindow")`. So `make_background` routes those calls of
the window through a withdrawn state (`_guard`), and a background window is never really transient:
`transient(master)` only records the master.

Tk activates the first frame window a thread creates, at its creation. It reaches the real
foreground only when Windows grants this process that right at that moment; `make_background` locks
the foreground meanwhile and, if it moved to this process anyway, gives it back and writes one
`[background]` line to stderr.

`follow(top, master, size)` is what every dialog and popup of the kit calls: a Toplevel of a
background window is a background window. The process asks for background windows with the
environment variable TKKIT_BACKGROUND=1 (`requested()`), which the application shell obeys.

Nothing here calls focus_force, lift, -topmost or grab_set.
"""
import os
import sys

ENV = "TKKIT_BACKGROUND"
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

CLOAKED = "cloaked"
OFF_SCREEN = "off screen"


def requested():
    """True when the process was asked (TKKIT_BACKGROUND=1) to keep its windows in the background."""
    return os.environ.get(ENV, "") not in ("", "0")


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
    made, give it back to the window that had it and say so on stderr. Returns whether it did. The
    arguments after `before` are stubs for a test; by default the real foreground is read and set."""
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
    """Stop the take itself, before Tk makes the frame window. LockSetForegroundWindow succeeds only
    for a process that may set the foreground: the same right that would let Tk's first activation
    reach the real foreground. Returns whether it locked (one stderr line then)."""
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


def make_background(win, size="1000x700"):
    """Make a Tk root or Toplevel a background window: never shown on a screen, never activated.
    Call it right after creating the window, before the first `update`. `size` is "WxH" (a position
    in it is ignored). Returns the mode: CLOAKED or OFF_SCREEN."""
    import tkinter
    if isinstance(win, tkinter.Tk):
        from tkkit.runtime import tkthread
        tkthread.release()               # earlier roots of this thread that nothing holds any more
        tkthread.keep(win)               # its interpreter is never deleted from another thread
    # Tk creates the frame window when the toplevel is first mapped; withdrawn, `update_idletasks`
    # creates it without showing it. It is made off screen; the styles and the cloak are set; only
    # a cloaked frame moves inside the screen; then it is mapped.
    dims = size.split("+", 1)[0].split("-", 1)[0]
    before = _foreground()               # read before the frame window exists
    locked = _lock_foreground(before)
    master = ""
    try:
        master = str(tkinter.Wm.wm_transient(win) or "")
        if master:
            tkinter.Wm.wm_transient(win, "")     # a real transient would get a new, uncloaked frame
        tkinter.Wm.wm_withdraw(win)
        tkinter.Wm.wm_overrideredirect(win, True)
        win.geometry(dims + OFFSCREEN)
        win.update_idletasks()
        mode = _treat(win)
        if mode == CLOAKED:
            win.geometry(dims + INSIDE)
            win.update_idletasks()
        tkinter.Wm.wm_deiconify(win)     # cloaked inside the screen, or outside every monitor
    finally:
        _unlock_foreground(locked)
    _give_back_foreground(before)        # the last line of defence
    setattr(win, ATTR, mode)
    _guard(win)
    if master:
        win._tkkit_master = master
    return mode


# Tk replaces the frame window when one of these changes on a mapped window (see the module text).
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
        # stacking and ownership mean nothing for a window nobody sees: the master is only recorded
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
    """CLOAKED, OFF_SCREEN, or None for a window that `make_background` did not treat."""
    return getattr(win, ATTR, None) or None


def is_background(win):
    """What a background window guarantees, read from the window itself (not from a flag): its frame
    has WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW and is cloaked, or lies outside the virtual screen.
    Off Windows: the window lies outside the screen."""
    hwnd = frame_hwnd(win)
    if not hwnd:
        try:
            return win.winfo_rootx() < -10000
        except Exception:  # noqa: BLE001
            return False
    if win.winfo_rootx() < -10000:
        return True
    return _styles_ok(hwnd) and is_cloaked_hwnd(hwnd)


def in_background(widget):
    """Whether the window a widget stands in is a background window, or the process asked for
    background windows. What a popup asks before it shows anything."""
    if requested():
        return True
    try:
        top = widget.winfo_toplevel()
    except Exception:  # noqa: BLE001
        return False
    if mode_of(top):
        return True
    try:
        return is_background(top)
    except Exception:  # noqa: BLE001
        return False


def follow(top, master, size=""):
    """A new Toplevel (dialog, details box, popup) goes to the background when its master's window
    is there or the process asked for it; else it is made transient to its master and given `size`.
    Returns whether it is in the background. Call it right after making the Toplevel."""
    owner = master.winfo_toplevel()
    if in_background(owner):
        make_background(top, size or "400x300")
        top.transient(owner)           # recorded only: see _guard
        return True
    top.transient(owner)
    if size:
        top.geometry(size)
    return False


def foreground_is(win):
    """Whether this window is the foreground window (a background window must never be)."""
    hwnd = frame_hwnd(win)
    if not hwnd:
        return False
    fg = _user32().GetForegroundWindow()
    return bool(fg) and int(fg) == hwnd
