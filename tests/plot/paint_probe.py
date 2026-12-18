"""The paint of a tab switch with a DieMap shown (W3-plot-diemap-paint, inbox E-229).

Not a test (no `test_` name): a probe the role runs by hand and logs.

    .venv/Scripts/python.exe -m tests.plot.paint_probe --size 700x500 --switches 40 --log <file>

A ttk.Notebook holds the DieMap of 600 points (the gallery's grid or line layout, with its aligned
TEM series) on one tab and an empty frame on the other. One switch selects the other tab, lets Tk
settle, then selects the DieMap's tab again and times, on the Tk thread, the select and the updates
that follow (Tk maps the tab's window, Windows asks for its paint, the canvas repaints every item):
that is the switch paint. No render runs in it (rule 3 of plot-code-map); a test asserts so here.

The points are drawn both ways in one process, alternated in rounds so a load hits both alike:
"ovals" (`DieMap.POINTS_IMAGE_MAX = 0`, the drawing before W3-plot-diemap-paint) and "image" (the
default). An "empty" DieMap (no data) gives the floor. Each batch has the machine's CPU baseline
(`tests._timing.quiet_baseline`) before and after it.

The window is a background window made here with ctypes, not through semlab.ui (the probe is the
plot package's own): frame withdrawn and off screen, WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW, cloaked
(DWMWA_CLOAK), then moved inside the screen and mapped; the foreground is read before the frame is
made and after, and a take is given back and written as one "[background] ... took the foreground"
line. `--capture DIR` saves the DieMap's own pixels (PrintWindow) per drawing.
"""
import argparse
import os
import sys
import time

import numpy as np

_WIN = sys.platform == "win32"
DWMWA_CLOAK, DWMWA_CLOAKED = 13, 14
GWL_EXSTYLE = -20
WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = 0x08000000, 0x00000080, 0x00040000
PW_RENDERFULLCONTENT = 2


def _user32():
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    u.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    u.GetForegroundWindow.restype = wintypes.HWND
    u.SetForegroundWindow.argtypes = [wintypes.HWND]
    u.LockSetForegroundWindow.argtypes = [wintypes.UINT]
    u.GetWindowThreadProcessId.restype = wintypes.DWORD
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_uint]
    u.GetDC.restype = wintypes.HDC
    u.GetDC.argtypes = [wintypes.HWND]
    u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    return u


def _fg():
    return int(_user32().GetForegroundWindow() or 0) if _WIN else 0


def _pid_of(hwnd):
    import ctypes
    from ctypes import wintypes
    pid = wintypes.DWORD(0)
    _user32().GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _cloak(hwnd):
    import ctypes
    from ctypes import wintypes
    d = ctypes.WinDLL("dwmapi")
    d.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    d.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    one = ctypes.c_int(1)
    d.DwmSetWindowAttribute(hwnd, DWMWA_CLOAK, ctypes.byref(one), 4)
    got = ctypes.c_int(0)
    hr = d.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(got), 4)
    return hr == 0 and got.value != 0


def background_root(size, log):
    """A Tk root, mapped and cloaked inside the screen; raises when it cannot be cloaked (the probe
    then refuses to run rather than show a window)."""
    import tkinter as tk
    before = _fg()
    # Tk activates the first frame window of a thread when it is made; a process that holds the
    # right to the foreground would take it then: lock the foreground meanwhile (only such a
    # process can, and its lock stops its own take as well; D-18, semlab.ui.background's rule)
    locked = False
    if _WIN and before and _pid_of(before) != os.getpid():
        locked = bool(_user32().LockSetForegroundWindow(1))
        if locked:
            log("[background] the probe could take the foreground from window %#x: locked it meanwhile" % before)
    try:
        root, hwnd = _make_root(tk, size)
    finally:
        if locked:
            _user32().LockSetForegroundWindow(2)
    now = _fg()
    if _WIN and now and now != before and _pid_of(now) == os.getpid():
        ok = bool(before) and bool(_user32().SetForegroundWindow(before))
        log("[background] the probe's window took the foreground from window %#x; given back: %s"
            % (before or 0, "yes" if ok else "no"))
    return root, hwnd


def _make_root(tk, size):
    root = tk.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.geometry(size + "+-32000+-32000")
    root.update_idletasks()
    hwnd = int(root.wm_frame(), 16) if _WIN else 0
    if _WIN:
        u = _user32()
        ex = u.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)
        if not (_cloak(hwnd) or _cloak(hwnd)):
            root.destroy()
            raise SystemExit("could not cloak the window: not run (it would be seen)")
    root.geometry(size + "+0+0")
    root.update_idletasks()
    root.deiconify()
    root.update()
    return root, hwnd


class CaptureFault(AssertionError):
    """No capture of this window's drawn frame within the tries; `case` says why: "not drawn",
    "wrong size" or "other window". A test that meets it fails, but not as a fault of the painter."""

    def __init__(self, case, detail, tries, saved):
        self.case, self.detail, self.tries, self.saved = case, detail, tries, saved
        AssertionError.__init__(self, "capture: %s after %d tries (%s); the last capture: %s"
                                % (case, tries, detail, saved or "not saved"))


CAPTURE_TRIES = 8


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb[:3])


def _rgb_of(widget, colour):
    return tuple(v // 257 for v in widget.winfo_rgb(colour))


def capture(widget, hwnd, tries=CAPTURE_TRIES):
    """The widget's own pixels, read from its frame with PrintWindow while it stays cloaked.

    A capture is read from the compositor, which can lag behind Tk on a busy desktop (E-494): the
    first read after a draw then holds the frame before the draw (the toplevel's own background where
    the widget should be). So each try lets Tk draw, waits for a composed frame (DwmFlush), reads
    twice and keeps a read only when it is this window's drawn frame:
      - its size: the frame is the toplevel's size and the widget lies inside it;
      - drawn and settled: two reads in a row are the same, and not one flat colour of black or the
        toplevel's background;
      - this window: the widget's four corner pixels are its own background colour (a canvas
        here: every caller leaves its corners empty).
    Nothing here compares the widget's content, so a wrong pixel of a painter is never retried away.
    After `tries` reads that fail, raises `CaptureFault` naming the case of the last one and the
    file the last read was saved to. The image's `info["tries"]` says how many tries it took."""
    import tempfile
    import numpy as np
    top = widget.winfo_toplevel()
    want_bg = _rgb_of(widget, widget.cget("background"))
    top_bg = _rgb_of(top, top.cget("background"))
    case = detail = ""
    img = None
    for i in range(tries):
        widget.update_idletasks()
        widget.update()
        if i:
            # a repaint of the whole window, then a pause that grows: the compositor catches up
            _user32().RedrawWindow(hwnd, None, None, RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW)
            widget.update()
            time.sleep(0.02 * i)
        _dwm_flush()
        ok1, first, size1 = _print_window(hwnd)
        _dwm_flush()
        ok2, img, size2 = _print_window(hwnd)
        if not (ok1 and ok2):
            case, detail = "not drawn", "PrintWindow failed"
            continue
        want = (top.winfo_width(), top.winfo_height())
        x, y = widget.winfo_rootx() - top.winfo_rootx(), widget.winfo_rooty() - top.winfo_rooty()
        ww, wh = widget.winfo_width(), widget.winfo_height()
        if size1 != want or size2 != want or x < 0 or y < 0 or x + ww > want[0] or y + wh > want[1]:
            case, detail = "wrong size", "frame %s then %s, toplevel %s, widget %dx%d at %d,%d" % (
                size1, size2, want, ww, wh, x, y)
            continue
        a = np.asarray(img)[y:y + wh, x:x + ww]
        b = np.asarray(first)[y:y + wh, x:x + ww]
        flat = (a == a[0, 0]).all()
        if flat and (not a[0, 0].any() or tuple(a[0, 0]) == top_bg):
            case, detail = "not drawn", "one flat colour %s (black: an empty surface; %s: the toplevel's " \
                                        "background)" % (_hex(a[0, 0]), _hex(top_bg))
            continue
        if not (a == b).all():
            case, detail = "not drawn", "the frame still changed between two reads (%d pixels)" % int(
                (a != b).any(axis=2).sum())
            continue
        corners = [a[0, 0], a[0, -1], a[-1, 0], a[-1, -1]]
        bad = [_hex(c) for c in corners if tuple(c) != want_bg]
        if bad and all(tuple(c) == top_bg or not c.any() for c in corners if tuple(c) != want_bg):
            case, detail = "not drawn", "corner pixels %s: the toplevel's background or black where the " \
                                        "widget's %s should be" % ("/".join(bad), _hex(want_bg))
            continue
        if bad:
            case, detail = "other window", "corner pixels %s, not the widget's background %s" % (
                "/".join(bad), _hex(want_bg))
            continue
        out = img.crop((x, y, x + ww, y + wh))
        out.info["tries"] = i + 1
        return out
    saved = ""
    if img is not None:
        fd, saved = tempfile.mkstemp(prefix="capture_fault_", suffix=".png")
        os.close(fd)
        img.save(saved)
    raise CaptureFault(case, detail, tries, saved)


RDW_INVALIDATE, RDW_ERASE, RDW_ALLCHILDREN, RDW_UPDATENOW = 0x0001, 0x0004, 0x0080, 0x0100


def _dwm_flush():
    """Wait for the compositor's next frame (returns at once where composition is off)."""
    import ctypes
    try:
        ctypes.WinDLL("dwmapi").DwmFlush()
    except OSError:
        pass


def _print_window(hwnd):
    """(PrintWindow succeeded, the whole frame as an RGB image, its (w, h) from GetWindowRect)."""
    import ctypes
    from ctypes import wintypes
    from PIL import Image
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

    class BMI(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                    ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                    ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                    ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                    ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]
    r = wintypes.RECT()
    if not u.GetWindowRect(hwnd, ctypes.byref(r)):
        return False, None, None
    w, h = max(1, r.right - r.left), max(1, r.bottom - r.top)
    screen = u.GetDC(None)
    mem = g.CreateCompatibleDC(screen)
    bmp = g.CreateCompatibleBitmap(screen, w, h)
    if not (screen and mem and bmp):
        for obj, free in ((bmp, g.DeleteObject), (mem, g.DeleteDC)):
            if obj:
                free(obj)
        if screen:
            u.ReleaseDC(None, screen)
        return False, None, (w, h)
    old = g.SelectObject(mem, bmp)
    try:
        ok = bool(u.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT))
        hdr = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        ok = ok and g.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(hdr), 0) == h
        img = Image.frombuffer("RGB", (w, h), buf.raw, "raw", "BGRX", 0, 1)
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(None, screen)
    return ok, img, (w, h)


def pct(v, q):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", default="700x500", help="the DieMap's size")
    ap.add_argument("--scale", type=float, default=1.0, help="the plot size factor (set_plot_scale)")
    ap.add_argument("--display", type=float, default=0.0, help="tk scaling as a display factor (0: as is)")
    ap.add_argument("--dpi", choices=("aware", "plain"), default="aware")
    ap.add_argument("--layout", choices=("grid", "line"), default="grid")
    ap.add_argument("--points", type=int, default=0, help="only the first N of the 600 points")
    ap.add_argument("--zoom", type=int, default=0, help="wheel steps in before the switches")
    ap.add_argument("--switches", type=int, default=40)
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--modes", default="ovals,image,empty")
    ap.add_argument("--hide", default="", help="hide every item of these kinds (oval,line,...): profile by kind")
    ap.add_argument("--capture", default="")
    ap.add_argument("--log", default="")
    a = ap.parse_args(argv)
    out = open(a.log, "a") if a.log else None

    def log(s):
        print(s)
        sys.stdout.flush()
        if out:
            out.write(s + "\n")
            out.flush()

    if _WIN and a.dpi == "aware":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001
            ctypes.windll.user32.SetProcessDPIAware()
    from tkinter import ttk
    import tkinter as tk
    from tests._timing import quiet_baseline
    from semlab.plot import DieMap, set_auto_scale, set_plot_scale
    from semlab.plot.gallery import scale_grid_layout, scale_line_layout

    W, H = [int(v) for v in a.size.split("x")]
    root, hwnd = background_root("%dx%d" % (W + 40, H + 60), log)
    if a.display:
        root.tk.call("tk", "scaling", a.display * 96.0 / 72.0)
    set_plot_scale(a.scale)
    set_auto_scale(True)
    nb = ttk.Notebook(root)
    nb.pack(fill="both", expand=True)
    tab = ttk.Frame(nb)
    other = ttk.Frame(nb)
    nb.add(tab, text="Alignment")
    nb.add(other, text="Other")
    c = DieMap(tab, width=W, height=H)
    c.pack(fill="both", expand=True)
    root.update()
    if a.layout == "grid":
        x, y, r, col, v = scale_grid_layout()
        sel = np.nonzero((r == 7) & (col >= 3) & (col <= 26))[0]
    else:
        x, y, r, col, v = scale_line_layout()
        sel = np.arange(200, 280)
    if a.points:            # fewer points: the first N (a smaller die)
        x, y, r, col, v = x[:a.points], y[:a.points], r[:a.points], col[:a.points], v[:a.points]
        sel = sel[sel < a.points]
    labels = ["T%d" % (k + 1) for k in range(len(sel))]
    renders = {"n": 0}
    orig = c._render

    def counted(*args, **kw):
        renders["n"] += 1
        return orig(*args, **kw)
    c._render = counted
    has_flag = hasattr(DieMap, "POINTS_IMAGE_MAX")
    default_max = getattr(DieMap, "POINTS_IMAGE_MAX", None)
    log("probe: size %s, display %.2f (%s), plot scale %.2f, layout %s, hidden kinds %s, image switch %s"
        % (a.size, c._display, a.dpi, a.scale, a.layout, a.hide or "none",
           "present" if has_flag else "absent (code before)"))

    def show(mode):
        if has_flag:
            DieMap.POINTS_IMAGE_MAX = 0 if mode == "ovals" else default_max
        if mode == "empty":
            c.clear()
        else:
            with c.batch():
                c.set_points(x, y, row=r, col=col, values=v, unit="nm")
                c.set_alignment(x[sel], y[sel], labels)
        if a.zoom and mode != "empty":       # wheel steps in about a point of the aligned series
            import types
            tr = c._tr
            j = int(sel[len(sel) // 2]) if len(sel) else 0
            for _ in range(a.zoom):
                c._on_wheel(types.SimpleNamespace(x=tr.px(x[j]) + 40, y=tr.py(y[j]) + 25, delta=120))
            c.redraw()
        hide = set(s for s in a.hide.split(",") if s)
        for i in c.find_all():
            if c.type(i) in hide:
                c.itemconfigure(i, state="hidden")
        root.update()

    def switch():
        nb.select(other)
        root.update()
        time.sleep(0.03)        # let Windows finish with the hidden tab
        root.update()
        t0 = time.perf_counter()
        nb.select(tab)
        root.update_idletasks()
        root.update()
        return (time.perf_counter() - t0) * 1000.0

    modes = [m for m in a.modes.split(",") if m]
    if not has_flag:
        modes = [m for m in modes if m != "image"]
    times = {m: [] for m in modes}
    items = {}
    base = {m: [] for m in modes}
    per = max(1, a.switches // a.rounds)
    for rnd in range(a.rounds):
        for m in modes:
            show(m)
            items[m] = (len(c.find_all()), sorted(set(c.type(i) for i in c.find_all())),
                        bool(getattr(c._pts, "rastered", False)), c._k)
            if a.capture and rnd == 0 and m != "empty":
                os.makedirs(a.capture, exist_ok=True)
                name = "diemap_%s%s%s_%s_d%s_s%s_%s.png" % (
                    a.layout, a.points or "", "_z%d" % a.zoom if a.zoom else "", a.size, ("%.2f" % c._display).replace(".", ""),
                    ("%.2f" % a.scale).replace(".", ""), m)
                capture(c, hwnd).save(os.path.join(a.capture, name))
            switch()            # one switch unmeasured after a draw
            base[m].append(quiet_baseline(0.3))
            n0 = renders["n"]
            for _ in range(per):
                times[m].append(switch())
            assert renders["n"] == n0, "a switch rendered"
            base[m].append(quiet_baseline(0.3))
    for m in modes:
        t = times[m]
        n, kinds, rast, k = items[m]
        b = base[m]
        log("switch paint %-5s: median %6.2f ms, p95 %6.2f ms, min %6.2f, max %6.2f over %d switches; "
            "%d items (%s), rastered %s, k %.2f; baseline CPU %s %%, sleep late p95 %s ms"
            % (m, pct(t, 0.5), pct(t, 0.95), min(t), max(t), len(t), n, "/".join(kinds), rast, k,
               "/".join("%.0f" % q["cpu_pct"] for q in b), "/".join("%.1f" % q["late_p95_ms"] for q in b)))
    if "ovals" in times and "image" in times:
        log("gain (ovals - image): median %.2f ms, p95 %.2f ms"
            % (pct(times["ovals"], 0.5) - pct(times["image"], 0.5), pct(times["ovals"], 0.95) - pct(times["image"], 0.95)))
    root.withdraw()
    root.update_idletasks()
    root.destroy()
    if out:
        out.close()


if __name__ == "__main__":
    main()
