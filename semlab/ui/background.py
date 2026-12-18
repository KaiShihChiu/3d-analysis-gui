"""Windows that run in the background (decision D-18): every test window, and the application when
`SEMLAB_BACKGROUND=1` or `App(test_mode=True)`.

A background window is **cloaked** (DwmSetWindowAttribute DWMWA_CLOAK): the window manager composes
and paints it but shows it nowhere, and no click reaches it. It is mapped (Tk paints and times only a
mapped window) and lies **inside** the primary screen, because Windows paints only the part of a
window that is on a screen: a window outside it gives black pixels. Its frame also gets
WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW (no activation, no taskbar button). All of it is set on the
withdrawn frame, before the window is first shown. When cloaking fails (its call returns an error, or
there is no desktop composition) the window goes outside the virtual screen instead, as the first
build did, and `capture` refuses (`CaptureUnavailable`).

Tk replaces a toplevel's frame window, dropping the cloak and the styles and flashing its client at
0,0 for a moment, when these change after the window was mapped (probed on Tk 8.6.12):
`transient` (even again with the same master), `resizable`, `overrideredirect(False)`,
`attributes("-toolwindow")`; `attributes("-alpha")` drops WS_EX_TOOLWINDOW. A Toplevel made
transient before its master was first mapped also gets a new frame later, when the master maps.
Made while the window is withdrawn, these calls show nothing. So `make_background` routes
`resizable`, `overrideredirect` and `attributes` of the window through `_guard` (withdraw, the call,
the treatment again on the new frame, map again), and a background window is never really transient:
`transient(master)` only records the master (stacking means nothing for a window nobody sees). A
menu bar, a title and `minsize` keep the frame. Nothing here calls focus_force, lift, -topmost or
grab_set.

Tk activates the first frame window a thread creates, at its creation, before any of this is on it
(probed; `-disabled` does not stop it). It reaches the real foreground only when Windows grants this
process the right at that moment (four probes of W3-ui-align-large; not when the process was started
by the foreground process, nor by the foreground lock timeout: see W3-ui-train-facts' handoff).
`make_background` locks the foreground (LockSetForegroundWindow, allowed only to a process that holds
the right) while the frame is made, and releases it after (`_lock_foreground`); it reads the
foreground window first and, if it moved to this process anyway, gives it back and writes one
`[background]` line to stderr (`_give_back_foreground`).

`capture(win)` reads the pixels of the whole frame (menu bar included) without showing it
(PrintWindow).
"""
import os
import sys
from typing import Any, Optional, Tuple

ENV = "SEMLAB_BACKGROUND"
OFFSCREEN = "+-32000+-32000"
INSIDE = "+0+0"                 # the primary screen's corner: the largest window still fully painted

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
DWMWA_CLOAK = 13
DWMWA_CLOAKED = 14
PW_RENDERFULLCONTENT = 0x00000002
RDW_INVALIDATE, RDW_ERASE, RDW_ALLCHILDREN, RDW_UPDATENOW = 0x1, 0x4, 0x80, 0x100

CLOAKED = "cloaked"
OFF_SCREEN = "off screen"


class CaptureUnavailable(OSError):
    """The window could not be cloaked and lies outside the screen: Windows paints nothing of it."""


def requested() -> bool:
    """True when the process was asked to keep its windows in the background."""
    return os.environ.get(ENV, "") not in ("", "0")


def _user32() -> Any:
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    ptr = ctypes.c_ssize_t
    u.GetWindowLongPtrW.restype = ptr
    u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowLongPtrW.restype = ptr
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ptr]
    u.GetForegroundWindow.restype = wintypes.HWND
    u.GetAncestor.restype = wintypes.HWND
    u.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
    u.PrintWindow.restype = wintypes.BOOL
    u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_uint]
    u.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
    u.GetWindowRect.restype = wintypes.BOOL
    u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.GetDC.restype = wintypes.HDC
    u.GetDC.argtypes = [wintypes.HWND]
    u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    u.GetWindowThreadProcessId.restype = wintypes.DWORD
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.SetForegroundWindow.restype = wintypes.BOOL
    u.SetForegroundWindow.argtypes = [wintypes.HWND]
    u.LockSetForegroundWindow.restype = wintypes.BOOL
    u.LockSetForegroundWindow.argtypes = [wintypes.UINT]
    return u


def _pid_of(hwnd: int) -> int:
    import ctypes
    from ctypes import wintypes
    pid = wintypes.DWORD(0)
    _user32().GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _foreground() -> int:
    if sys.platform != "win32":
        return 0
    try:
        return int(_user32().GetForegroundWindow() or 0)
    except (OSError, AttributeError):
        return 0


def _give_back_foreground(before: int, now: Optional[int] = None, pid_of: Any = None, set_fg: Any = None,
                          log: Any = None) -> bool:
    """Tk activates the first frame window a thread creates (tkWinWm.c UpdateWrapper: `if
    (tsdPtr->firstWindow) SetActiveWindow(wrapper)`), at its creation, before the styles and the cloak
    are on it (probed: the thread's active window is that frame right after the withdrawn root's first
    `update_idletasks`, even with `-disabled 1`; a second root is not activated). It reaches the real
    foreground only when Windows grants this process the right at that moment. When the foreground
    window moved to a window of this process while a background window was made, give it back to the
    window that had it and say so on stderr. Returns whether it did. The arguments after `before`
    are for the test (stubs); by default they read and set the real foreground."""
    if sys.platform != "win32" and set_fg is None:
        return False
    now = _foreground() if now is None else now
    pid_of = pid_of or _pid_of
    if not now or now == before or pid_of(now) != os.getpid():
        return False
    if before and pid_of(before) == os.getpid():
        return False                     # this process had it already: nothing was taken
    ok = bool(before) and bool((set_fg or _user32().SetForegroundWindow)(before))
    (log or sys.stderr).write("[background] Tk's first frame window took the foreground from window %#x; "
                              "given back: %s\n" % (before or 0, "yes" if ok else "no"))
    return True


LSFW_LOCK, LSFW_UNLOCK = 1, 2


def _lock_foreground(before: int, lock: Any = None, pid_of: Any = None, log: Any = None) -> bool:
    """Stop the take itself, before Tk makes the frame window (W3-ui-train-facts). Windows lets
    LockSetForegroundWindow(LSFW_LOCK) succeed only for a process that may set the foreground: the
    same right that lets Tk's first activation reach the real foreground. So the call fails, and
    changes nothing, in the usual case (no right); when this process holds the right, the lock
    succeeds and, while it stands, no SetForegroundWindow and no activation that would move the
    foreground succeeds, ours included (documented: "disable calls to SetForegroundWindow"). The
    caller releases it right after the frame is made (`_unlock_foreground`); Windows also releases
    it by itself on the owner's next ALT or click. Returns whether it locked, and says so on stderr
    (one line, so a run can count the launches that held the right). Not when the foreground is
    this process's already or there is none: nothing could be taken from anybody."""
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
        (log or sys.stderr).write("[background] this process could take the foreground from window %#x "
                                  "when its window was made: locked it meanwhile\n" % before)
    return ok


def _unlock_foreground(locked: bool, lock: Any = None) -> None:
    if not locked:
        return
    try:
        (lock or _user32().LockSetForegroundWindow)(LSFW_UNLOCK)
    except (OSError, AttributeError):
        pass


def _dwmapi() -> Any:
    import ctypes
    from ctypes import wintypes
    d = ctypes.WinDLL("dwmapi")
    d.DwmSetWindowAttribute.restype = ctypes.c_long
    d.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    d.DwmGetWindowAttribute.restype = ctypes.c_long
    d.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    return d


def frame_hwnd(win: Any) -> Optional[int]:
    """The Windows handle of a Tk toplevel's frame (the window the window manager sees)."""
    if sys.platform != "win32":
        return None
    try:
        return int(win.wm_frame(), 16)
    except Exception:  # noqa: BLE001
        return None


def _cloak(hwnd: int) -> bool:
    """Cloak the window; False when the call fails (no composition, an old system)."""
    import ctypes
    try:
        val = ctypes.c_int(1)
        hr = _dwmapi().DwmSetWindowAttribute(hwnd, DWMWA_CLOAK, ctypes.byref(val), ctypes.sizeof(val))
    except (OSError, AttributeError):
        return False
    return hr == 0 and is_cloaked_hwnd(hwnd)


def is_cloaked_hwnd(hwnd: int) -> bool:
    """DWMWA_CLOAKED read back from the window manager."""
    import ctypes
    try:
        val = ctypes.c_int(0)
        hr = _dwmapi().DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val))
    except (OSError, AttributeError):
        return False
    return hr == 0 and val.value != 0


def _styles_ok(hwnd: int) -> bool:
    ex = _user32().GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    return bool(ex & WS_EX_NOACTIVATE) and bool(ex & WS_EX_TOOLWINDOW)


def make_background(win: Any, size: str = "1000x700") -> None:
    """Make a Tk root or Toplevel a background window. Call it right after creating the window,
    before the first `update`, so it is never shown on screen nor activated. `size` is "WxH" (a
    position in it is ignored)."""
    import tkinter
    if isinstance(win, tkinter.Tk):
        from semlab.ui import tkthread
        tkthread.release()               # earlier roots of this thread that nothing holds any more
        tkthread.keep(win)               # its interpreter is never deleted by a cycle in another thread
    # Tk creates the frame window when the toplevel is first mapped; withdrawn, `update_idletasks`
    # creates it without showing it. It is made off screen; the styles and the cloak are set; only a
    # cloaked frame moves inside the screen; then it is mapped.
    dims = size.split("+", 1)[0].split("-", 1)[0]
    before = _foreground()               # read before the frame window exists: see _give_back_foreground
    locked = _lock_foreground(before)    # stops the take when this process holds the right
    try:
        master = str(tkinter.Wm.wm_transient(win) or "")
        if master:
            tkinter.Wm.wm_transient(win, "")     # a real transient would get a new, uncloaked frame later
        tkinter.Wm.wm_withdraw(win)
        tkinter.Wm.wm_overrideredirect(win, True)
        win.geometry(dims + OFFSCREEN)
        win.update_idletasks()
        mode = _treat(win)
        if mode == CLOAKED:
            win.geometry(dims + INSIDE)
            win.update_idletasks()
        tkinter.Wm.wm_deiconify(win)   # cloaked inside the screen (or, without a cloak, outside every monitor)
    finally:
        _unlock_foreground(locked)
    _give_back_foreground(before)        # the last line of defence
    win._semlab_background = mode
    _guard(win)
    if master:
        win._semlab_master = master


def _treat(win: Any) -> str:
    """Styles and cloak on the window's current (withdrawn) frame; CLOAKED or OFF_SCREEN."""
    hwnd = frame_hwnd(win)
    if not hwnd:
        return OFF_SCREEN
    u = _user32()
    ex = u.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)
    return CLOAKED if (_cloak(hwnd) or _cloak(hwnd)) else OFF_SCREEN      # one retry


# Tk replaces the frame window when one of these changes on a mapped window (see the module text).
_FRAME_CALLS = ("transient", "resizable", "overrideredirect", "attributes")


def _guard(win: Any) -> None:
    """Route the window's frame-replacing calls through a withdrawn state: withdraw, the call, the
    treatment again on the new frame, then map it again. A query (no value given) passes through."""
    import tkinter
    if getattr(win, "_semlab_guarded", False):
        return
    win._semlab_guarded = True
    win._semlab_master = ""

    def transient(master: Any = None) -> Any:
        # A transient toplevel gets a new frame from Tk when it is set on a mapped window, and again
        # later when it was set before its master was first mapped (probed: the new frame came up
        # uncloaked at the screen's corner). Stacking and ownership mean nothing for a window nobody
        # sees, so a background window only records its master.
        if master is None:
            return win._semlab_master
        win._semlab_master = str(master)
        return ""
    win.transient = transient
    win.wm_transient = transient
    for name in _FRAME_CALLS:
        if name == "transient":
            continue
        orig = getattr(tkinter.Wm, "wm_" + name)
        queries = 1 if name == "attributes" else 0     # attributes("-alpha") asks, ("-alpha", 1) sets

        def call(*args: Any, _orig: Any = orig, _queries: int = queries, **kw: Any) -> Any:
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
                win._semlab_background = mode
                if shown:
                    tkinter.Wm.wm_deiconify(win)
        setattr(win, name, call)
        setattr(win, "wm_" + name, call)


def mode_of(win: Any) -> Optional[str]:
    """CLOAKED, OFF_SCREEN, or None for a window that `make_background` did not treat."""
    return getattr(win, "_semlab_background", None) or None


def follow(top: Any, master: Any, size: str) -> bool:
    """A new Toplevel (dialog, details box) goes to the background when its master's window is
    there or the process was asked for it; else it gets `size`. Returns whether it is in the
    background. The Toplevel is made transient to its master here, before it is treated: `transient`
    on a mapped background window would replace its frame and drop the cloak."""
    owner = master.winfo_toplevel()
    if requested() or mode_of(owner):
        make_background(top, size)
        top.transient(owner)           # recorded only: see _guard
        return True
    top.transient(owner)
    if size:
        top.geometry(size)
    return False


def is_background(win: Any) -> bool:
    """What a background window guarantees, read from the window itself (not from a flag): its
    current frame has WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW, and it is either cloaked
    (DWMWA_CLOAKED, wherever it lies; normally inside the screen) or, the fallback, outside the
    virtual screen. True off Windows (there is no frame to read)."""
    hwnd = frame_hwnd(win)
    if not hwnd:
        return True
    if not _styles_ok(hwnd):
        return False
    return is_cloaked_hwnd(hwnd) or win.winfo_rootx() < -10000


def foreground_is(win: Any) -> bool:
    """Whether this window is the foreground window (it must never be, in the background)."""
    hwnd = frame_hwnd(win)
    if not hwnd:
        return False
    u = _user32()
    fg = u.GetForegroundWindow()
    return bool(fg) and int(fg) == hwnd


def frame_rect(win: Any) -> Tuple[int, int, int, int]:
    """(left, top, right, bottom) of the whole frame window in screen pixels."""
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    if not _user32().GetWindowRect(frame_hwnd(win), ctypes.byref(r)):
        raise OSError("GetWindowRect failed")
    return int(r.left), int(r.top), int(r.right), int(r.bottom)


def widget_box(win: Any, widget: Any) -> Tuple[int, int, int, int]:
    """Where `widget` lies in `capture(win)`: (left, top, right, bottom) in the image's pixels."""
    left, top = frame_rect(win)[:2]
    x, y = widget.winfo_rootx() - left, widget.winfo_rooty() - top
    return x, y, x + widget.winfo_width(), y + widget.winfo_height()


def can_capture(win: Any) -> bool:
    """True when `capture` can read real pixels: a cloaked frame lying inside the screen."""
    hwnd = frame_hwnd(win)
    return bool(hwnd) and is_cloaked_hwnd(hwnd) and win.winfo_rootx() > -10000


class CaptureFault(AssertionError):
    """No read of this window's drawn frame within the tries. `case` says why: "not drawn" (black, the
    toplevel's own background, or a frame still changing) or "wrong size" (the read is not the frame's
    size); `saved` is the file the last read went to. A test that meets it fails, not as a fault of
    what it compares."""

    def __init__(self, case: str, detail: str, tries: int, saved: str) -> None:
        self.case, self.detail, self.tries, self.saved = case, detail, tries, saved
        AssertionError.__init__(self, "capture: %s after %d tries (%s); the last read: %s"
                                % (case, tries, detail, saved or "not saved"))


def _dwm_flush() -> None:
    """Wait for the compositor's next frame (returns at once where composition is off)."""
    import ctypes
    try:
        ctypes.WinDLL("dwmapi").DwmFlush()
    except (OSError, AttributeError):
        pass


def capture(win: Any, tries: int = 8) -> Any:
    """A PIL image of the window's own pixels, its whole frame (menu bar included), read with
    PrintWindow while it stays cloaked. Raises CaptureUnavailable for a window outside the screen
    (the fallback without a cloak): Windows paints nothing there, the image would be black.

    The compositor can lag behind Tk on a busy desktop (E-502): a read taken too early holds black, the
    toplevel's own background or an earlier frame. So each try lets Tk draw, waits for a composed frame
    (DwmFlush) and reads twice; a read is kept only when both are the frame's size (GetWindowRect), are
    the same, and are not one flat colour of black or of the toplevel's background. Nothing compares
    the content, so a real difference in pixels is never retried away. After `tries` failed reads it
    raises `CaptureFault` naming the case ("not drawn" / "wrong size") and the file of the last read.
    The image's `info["tries"]` says how many tries it took."""
    import os
    import tempfile
    import time
    if not can_capture(win):
        raise CaptureUnavailable("the window is not cloaked inside the screen (at %d,%d): no pixels to read"
                                 % (win.winfo_rootx(), win.winfo_rooty()))
    hwnd = frame_hwnd(win)
    top = win.winfo_toplevel()
    top_bg = tuple(v // 257 for v in top.winfo_rgb(top.cget("background")))
    case = detail = ""
    img = None
    for i in range(tries):
        win.update_idletasks()
        win.update()
        if i:
            # a full repaint, then a pause that grows: the compositor catches up
            _user32().RedrawWindow(hwnd, None, None, RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW)
            win.update()
            time.sleep(0.02 * i)
        left, top_y, right, bottom = frame_rect(win)
        want = (max(1, right - left), max(1, bottom - top_y))
        try:
            _dwm_flush()
            first = _print_window(win)
            _dwm_flush()
            img = _print_window(win)
        except OSError as e:
            case, detail = "not drawn", str(e)
            continue
        if first.size != want or img.size != want or frame_rect(win) != (left, top_y, right, bottom):
            case, detail = "wrong size", "reads %s then %s, the frame %dx%d" % (first.size, img.size, want[0], want[1])
            continue
        colours = img.getcolors(2)
        if colours is not None and len(colours) == 1:
            c = tuple(colours[0][1][:3])
            if c == (0, 0, 0) or c == top_bg:
                case, detail = "not drawn", "one flat colour #%02x%02x%02x (black: an empty surface; the " \
                                            "toplevel's background #%02x%02x%02x)" % (c + top_bg)
                continue
        if first.tobytes() != img.tobytes():
            case, detail = "not drawn", "the frame still changed between two reads"
            continue
        img.info["tries"] = i + 1
        return img
    saved = ""
    if img is not None:
        fd, saved = tempfile.mkstemp(prefix="semlab_capture_fault_", suffix=".png")
        os.close(fd)
        img.save(saved)
    raise CaptureFault(case, detail, tries, saved)


def _print_window(win: Any) -> Any:
    import ctypes
    from ctypes import wintypes
    from PIL import Image
    win.update_idletasks()
    hwnd = frame_hwnd(win)
    left, top, right, bottom = frame_rect(win)
    w, h = max(1, right - left), max(1, bottom - top)
    u = _user32()
    g = ctypes.WinDLL("gdi32")
    g.CreateCompatibleDC.restype = wintypes.HDC
    g.CreateCompatibleDC.argtypes = [wintypes.HDC]
    g.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    g.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    g.SelectObject.restype = wintypes.HGDIOBJ
    g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    g.DeleteDC.argtypes = [wintypes.HDC]
    g.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p,
                            ctypes.c_void_p, ctypes.c_uint]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                    ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                    ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                    ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                    ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]
    screen = u.GetDC(None)
    mem = g.CreateCompatibleDC(screen)
    bmp = g.CreateCompatibleBitmap(screen, w, h)
    old = g.SelectObject(mem, bmp)
    try:
        if not u.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT):
            raise OSError("PrintWindow failed")
        hdr = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        g.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(hdr), 0)
        return Image.frombuffer("RGB", (w, h), buf.raw, "raw", "BGRX", 0, 1)
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(None, screen)
