"""A walk-through that cannot be looked at proves only what its assertions thought of, and a
screen grab needs the window on the screen, in front of the person working there. `capture` reads
the pixels of a window that is not visible, and the hashes catch the captures that show nothing new:
three pictures of "three states" were once byte-identical, because the view had not switched before
the shots.

    info = capture(root, "report/captures/data-loaded.png")      # the whole window
    info = capture(tab.chart, "report/captures/chart.png")       # one widget, cropped
    info["size"], info["sha256"], info["colors"], info["uniform"]
    same_images(paths)       # [[a.png, b.png], ...]: groups of byte-identical files; [] is good

How: PrintWindow with PW_RENDERFULLCONTENT on the frame of a cloaked window (harness.make_root),
which the window manager paints although nobody sees it. A window outside the screen is not
painted, so `capture` raises `CaptureUnavailable` there and on platforms without the call: a test
skips with that reason, it does not crash. A window that reaches beyond the screen may come back
unpainted there on some systems; `info["clipped"]` says that it does reach beyond.

The PNG is written with zlib from the standard library: no Pillow, and the same pixels give the
same bytes, so a hash compares pictures.
"""
import hashlib
import struct
import sys
import time
import zlib

PW_RENDERFULLCONTENT = 0x00000002
RDW_INVALIDATE, RDW_ERASE, RDW_ALLCHILDREN, RDW_UPDATENOW = 0x1, 0x4, 0x80, 0x100
DWMWA_CLOAKED = 14


class CaptureUnavailable(OSError):
    """The window's pixels cannot be read here: not Windows, or the window lies outside the screen
    (the fallback when cloaking fails), where nothing is painted."""


def _frame_hwnd(win):
    try:
        return int(win.winfo_toplevel().wm_frame(), 16)
    except Exception:  # noqa: BLE001
        return None


def _user32():
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.PrintWindow.restype = wintypes.BOOL
    u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, ctypes.c_uint]
    u.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
    u.GetWindowRect.restype = wintypes.BOOL
    u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    u.GetDC.restype = wintypes.HDC
    u.GetDC.argtypes = [wintypes.HWND]
    u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    u.GetSystemMetrics.restype = ctypes.c_int
    u.GetSystemMetrics.argtypes = [ctypes.c_int]
    return u


def frame_rect(win):
    """(left, top, right, bottom) of the window's whole frame in screen pixels (Windows)."""
    import ctypes
    from ctypes import wintypes
    r = wintypes.RECT()
    if not _user32().GetWindowRect(_frame_hwnd(win), ctypes.byref(r)):
        raise CaptureUnavailable("GetWindowRect failed")
    return int(r.left), int(r.top), int(r.right), int(r.bottom)


def widget_box(widget):
    """Where a widget lies in the capture of its window: (left, top, right, bottom) in the
    image's pixels."""
    left, top = frame_rect(widget)[:2]
    x, y = widget.winfo_rootx() - left, widget.winfo_rooty() - top
    return x, y, x + widget.winfo_width(), y + widget.winfo_height()


def can_capture(win):
    """True when `capture` can read real pixels of the window: Windows, and its frame lies inside
    the screen (a cloaked window does, unseen)."""
    if sys.platform != "win32":
        return False
    try:
        top = win.winfo_toplevel()
        return bool(_frame_hwnd(top)) and top.winfo_rootx() > -10000 and bool(top.winfo_viewable())
    except Exception:  # noqa: BLE001
        return False


def _print_window(win):
    """(w, h, BGRX bytes) of the window's frame, top row first."""
    import ctypes
    from ctypes import wintypes
    hwnd = _frame_hwnd(win)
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
    g.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, ctypes.c_uint, ctypes.c_uint,
                            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]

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
            raise CaptureUnavailable("PrintWindow failed")
        hdr = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        g.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(hdr), 0)
        return w, h, buf.raw
    finally:
        g.SelectObject(mem, old)
        g.DeleteObject(bmp)
        g.DeleteDC(mem)
        u.ReleaseDC(None, screen)


def _rgb(bgrx):
    out = bytearray(len(bgrx) // 4 * 3)
    out[0::3] = bgrx[2::4]
    out[1::3] = bgrx[1::4]
    out[2::3] = bgrx[0::4]
    return out


def _compositor_pass():
    """Wait for the compositor's next pass. PrintWindow reads the surface the compositor keeps of
    the window, and what Tk painted a moment ago is in it only after that pass."""
    import ctypes
    try:
        ctypes.WinDLL("dwmapi").DwmFlush()
    except (OSError, AttributeError):
        time.sleep(0.02)


def grab(win, tries=4):
    """(w, h, RGB bytes) of the window's whole frame (menu bar included), read while it stays
    unseen, as the window is now: the pixels are read after a pass of the compositor until two
    reads in a row agree (at most `tries` reads; a window that keeps changing gives its last
    read), so a picture taken right after a change is not the picture of the state before it.
    Raises CaptureUnavailable where the pixels cannot be read."""
    top = win.winfo_toplevel()
    if not can_capture(top):
        why = "this platform has no PrintWindow" if sys.platform != "win32" else (
            "the window is not painted inside the screen (at %d,%d)" % (top.winfo_rootx(), top.winfo_rooty()))
        raise CaptureUnavailable("no pixels to read: " + why)
    hwnd = _frame_hwnd(top)
    w = h = 0
    rgb = bytearray()
    before, black = None, False
    for _ in range(max(2, tries)):
        top.update_idletasks()
        top.update()
        if black:
            # a read after a change can come back black: ask for a full repaint and read again
            _user32().RedrawWindow(hwnd, None, None,
                                   RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW)
            top.update()
            time.sleep(0.05)
        _compositor_pass()
        w, h, raw = _print_window(top)
        rgb = _rgb(raw)
        black = rgb.count(0) == len(rgb)
        if not black and rgb == before:
            break
        before = rgb
    return w, h, rgb


def _crop(w, h, rgb, box):
    x0, y0 = max(0, min(w, box[0])), max(0, min(h, box[1]))
    x1, y1 = max(x0, min(w, box[2])), max(y0, min(h, box[3]))
    out = bytearray()
    for y in range(y0, y1):
        out += rgb[(y * w + x0) * 3:(y * w + x1) * 3]
    return x1 - x0, y1 - y0, out


def write_png(path, w, h, rgb):
    """Write RGB bytes (top row first) as a PNG. The same pixels always give the same file."""
    stride = w * 3
    raw = bytearray()
    for y in range(h):
        raw.append(0)                      # filter type 0: the row as it is
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def png_size(path):
    """(width, height) read from a PNG file's header."""
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise ValueError("not a PNG file: %s" % path)
    return struct.unpack(">II", head[16:24])


def count_colors(rgb, most=64):
    """How many different colours a sample of the pixels (every 7th) holds, up to `most`."""
    seen = set(zip(rgb[0::21], rgb[1::21], rgb[2::21]))
    return min(len(seen), most)


def capture(widget_or_root, path, tries=4):
    """Write a PNG of a window (a root or Toplevel: its whole frame) or of one widget (cropped to
    it) without showing it, and return {"path", "size": (w, h), "sha256", "colors", "uniform",
    "clipped"}. `uniform` is True when the picture is one flat colour (nothing was painted);
    `clipped` when the window reaches beyond the screen, where it may not be painted. Raises
    CaptureUnavailable where the pixels cannot be read."""
    w, h, rgb = grab(widget_or_root, tries)
    top = widget_or_root.winfo_toplevel()
    left, topy, right, bottom = frame_rect(top)
    u = _user32()
    sx, sy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
    clipped = (left < sx or topy < sy or right > sx + u.GetSystemMetrics(78)
               or bottom > sy + u.GetSystemMetrics(79))
    if widget_or_root is not top:
        w, h, rgb = _crop(w, h, rgb, widget_box(widget_or_root))
    if w < 1 or h < 1:
        raise CaptureUnavailable("the widget has no pixels on its window (size %dx%d)" % (w, h))
    write_png(path, w, h, rgb)
    colors = count_colors(rgb)
    return {"path": path, "size": (w, h), "sha256": sha256(path), "colors": colors,
            "uniform": colors <= 1, "clipped": bool(clipped)}


def sha256(path):
    """The SHA-256 of a file's bytes, in hex."""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def same_images(paths):
    """Groups of files that are byte-identical, each a list in the order given ([] when every file
    differs). Two steps of a walk that give the same picture mean the view did not change between
    them: the capture, or the step, shows nothing."""
    by_hash = {}
    for p in paths:
        by_hash.setdefault(sha256(p), []).append(p)
    return [group for group in by_hash.values() if len(group) > 1]
