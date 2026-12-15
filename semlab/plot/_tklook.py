"""`TkLookPainter`: draws lines and ovals into an image with the GDI calls Tk makes for its canvas
items on Windows, so a set of items can become one canvas image and the screen shows the same pixels.

Used by `core.PointLayer._draw_point_image` (W3-plot-diemap-paint, inbox E-229): the 600 points of a
die map and the guides under them become one canvas image, because Tk repaints every item of a
canvas when it is exposed (a tab switch), and 600 ovals cost about 15 ms of it; one image about 1.

What Tk 8.6 does on Windows (tkWinDraw.c), and what this does the same way; checked against captures
of a cloaked Tk canvas: 0 differing pixels for 200 filled ovals and 33 solid and dashed polylines of
width 1 to 5, 8 of about 3,000 for 60 outlined ovals (the probe is in W3-plot-diemap-paint's handoff):
- Every canvas coordinate is rounded to a whole pixel, half away from zero (Tk_CanvasDrawableCoords).
- A line of `width` w gets a pen `int(w + 0.5)` pixels wide: cosmetic (CreatePen) under 2, else
  geometric (ExtCreatePen) with round caps and joins, drawn with Polyline.
- A dash list (a, b) is not followed: the pen gets PS_DOT when a <= 4 x the pen width, else PS_DASH
  (GDI's own patterns: 3 on 3 off and 18 on 6 off at width 1; w on w off and 3w on w off wider).
  The gaps are transparent (background mode TRANSPARENT): a grid line under a dashed one shows.
- A filled oval of rounded box (x1, y1, x2, y2) is Pie(x1, y1, x2 + 1, y2 + 1) with both radial
  points at angle 0, a 1-pixel pen of the fill colour and a brush of it; an outline is Arc() over
  the same box with a PS_SOLID pen of the outline's pen width.

Windows only (ctypes, gdi32); `core.TK_LOOK` says when it is used. Elsewhere Tk follows the dash
list, and `core` draws the image with `_PilPainter` (the PNG's drawing) instead.

Failures (W3-plot-image-fallback): no device context or bitmap (GDI handles used up, an image too
large, a session without them) raises OSError from `__init__`; a pen or brush that cannot be made,
or a Pie, Arc or Polyline that returns 0, raises OSError from the drawing call. A failed pen or
brush is neither selected nor cached; `_free` (idempotent, safe at any point of `__init__`) frees
every object made up to the failure. The caller (`core.PointLayer._draw_point_image`) frees the
painter in a `finally` and draws the points as canvas items instead.
"""
import ctypes
from typing import Dict

import numpy as np
from PIL import Image

from .palette import hex_to_rgb

PS_SOLID, PS_DASH, PS_DOT = 0, 1, 2
PS_GEOMETRIC = 0x10000
PS_ENDCAP_ROUND, PS_ENDCAP_FLAT = 0x0, 0x200
PS_JOIN_ROUND = 0x0
NULL_PEN, NULL_BRUSH = 8, 5
TRANSPARENT = 1

_GDI = None


class _BMI(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


class _LOGBRUSH(ctypes.Structure):
    _fields_ = [("lbStyle", ctypes.c_uint), ("lbColor", ctypes.c_uint32), ("lbHatch", ctypes.c_size_t)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def _gdi():
    global _GDI
    if _GDI is None:
        from ctypes import wintypes
        g = ctypes.WinDLL("gdi32")
        i = ctypes.c_int
        for name, res, args in (
                ("CreateCompatibleDC", wintypes.HDC, [wintypes.HDC]),
                ("CreateDIBSection", wintypes.HBITMAP, [wintypes.HDC, ctypes.c_void_p, ctypes.c_uint,
                                                         ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE,
                                                         wintypes.DWORD]),
                ("SelectObject", wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]),
                ("DeleteObject", wintypes.BOOL, [wintypes.HGDIOBJ]),
                ("DeleteDC", wintypes.BOOL, [wintypes.HDC]),
                ("GdiFlush", wintypes.BOOL, []),
                ("GetStockObject", wintypes.HGDIOBJ, [i]),
                ("SetBkMode", i, [wintypes.HDC, i]),
                ("CreateSolidBrush", wintypes.HBRUSH, [ctypes.c_uint32]),
                ("CreatePen", wintypes.HPEN, [i, i, ctypes.c_uint32]),
                ("ExtCreatePen", wintypes.HPEN, [wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                                 ctypes.c_void_p]),
                ("Pie", wintypes.BOOL, [wintypes.HDC] + [i] * 8),
                ("Arc", wintypes.BOOL, [wintypes.HDC] + [i] * 8),
                ("Polyline", wintypes.BOOL, [wintypes.HDC, ctypes.c_void_p, i])):
            f = getattr(g, name)
            f.restype = res
            f.argtypes = args
        _GDI = g
    return _GDI


def tk_round(v):
    """Tk_CanvasDrawableCoords: half away from zero, to whole pixels."""
    v = np.asarray(v, dtype=float)
    return np.where(v >= 0, np.floor(v + 0.5), np.ceil(v - 0.5)).astype(np.int64)


def _colorref(color) -> int:
    r, g, b = hex_to_rgb(color) if isinstance(color, str) else color
    return int(r) | (int(g) << 8) | (int(b) << 16)


class TkLookPainter:
    """An opaque RGB image of `w` by `h` pixels whose pixel (0, 0) is canvas pixel (ox, oy) (whole
    numbers), drawn with Tk's GDI calls. Takes canvas coordinates like `core._CanvasPainter`: `line`,
    `oval`, `ovals`, `rect`; `k` is the chart's factor. `image()` ends the drawing and returns the
    image (the GDI objects are freed then). No text, arrows or polygons."""
    is_canvas = False
    scale = 1

    def __init__(self, w: int, h: int, ox: int, oy: int, k: float, bg: str = "#ffffff"):
        self.w, self.h = max(1, int(w)), max(1, int(h))
        self.ox, self.oy = int(ox), int(oy)
        self.k = float(k)
        self.grid_px = ((), ())
        g = self._g = _gdi()
        self._dc = g.CreateCompatibleDC(None)
        bits = ctypes.c_void_p()
        hdr = _BMI(ctypes.sizeof(_BMI), self.w, -self.h, 1, 32, 0, 0, 0, 0, 0, 0)
        self._bmp = g.CreateDIBSection(self._dc, ctypes.byref(hdr), 0, ctypes.byref(bits), None, 0)
        if not self._dc or not self._bmp or not bits.value:
            self._free()
            raise OSError("GDI: no device context or bitmap for a %d x %d image" % (self.w, self.h))
        self._old_bmp = g.SelectObject(self._dc, self._bmp)
        if not self._old_bmp:
            self._free()
            raise OSError("GDI: the bitmap could not be selected")
        g.SetBkMode(self._dc, TRANSPARENT)       # the gaps of a dashed 1-pixel pen show what is under them
        self._old_pen = g.SelectObject(self._dc, g.GetStockObject(NULL_PEN))
        self._old_brush = g.SelectObject(self._dc, g.GetStockObject(NULL_BRUSH))
        self._px = np.ctypeslib.as_array(ctypes.cast(bits, ctypes.POINTER(ctypes.c_uint32)), shape=(self.h, self.w))
        r, gg, b = hex_to_rgb(bg)
        self._px[:] = (r << 16) | (gg << 8) | b          # a DIB pixel is 0x00RRGGBB
        self._brushes: Dict[int, int] = {}
        self._pens: Dict[tuple, int] = {}

    # ------------------------------------------------------------------------------- objects
    def _brush(self, cref):
        b = self._brushes.get(cref)
        if b is None:
            b = self._g.CreateSolidBrush(cref)
            if not b:       # never selected, never cached as 0
                raise OSError("GDI: CreateSolidBrush failed")
            self._brushes[cref] = b
        return b

    def _pen(self, cref, w, style=PS_SOLID, cap=PS_ENDCAP_ROUND, geometric=None):
        key = (cref, w, style, cap, geometric)
        p = self._pens.get(key)
        if p is None:
            if geometric or (geometric is None and w >= 2):
                lb = _LOGBRUSH(0, cref, 0)
                p = self._g.ExtCreatePen(PS_GEOMETRIC | style | cap | PS_JOIN_ROUND, w, ctypes.byref(lb), 0, None)
                if not p:
                    raise OSError("GDI: ExtCreatePen failed")
            else:
                p = self._g.CreatePen(style, w, cref)
                if not p:
                    raise OSError("GDI: CreatePen failed")
            self._pens[key] = p
        return p

    def _free(self):
        """Frees what was made, in any state: called from `__init__` before `_old_bmp`, `_pens` and
        `_brushes` exist, after a failed drawing call (our pen and brush still selected: the stock
        ones go back first), from `image()`, and again (a no-op)."""
        g = self._g
        if getattr(self, "_old_bmp", None):
            for name in ("_old_pen", "_old_brush"):
                old = getattr(self, name, None)
                if old:
                    g.SelectObject(self._dc, old)
            g.SelectObject(self._dc, self._old_bmp)
            self._old_bmp = None
        for o in list(getattr(self, "_pens", {}).values()) + list(getattr(self, "_brushes", {}).values()):
            g.DeleteObject(o)
        self._pens, self._brushes = {}, {}
        if getattr(self, "_bmp", None):
            g.DeleteObject(self._bmp)
            self._bmp = None
        if getattr(self, "_dc", None):
            g.DeleteDC(self._dc)
            self._dc = None

    def __del__(self):
        try:
            self._free()
        except Exception:  # noqa: BLE001  interpreter shutdown
            pass

    def image(self) -> Image.Image:
        self._g.GdiFlush()
        img = Image.frombuffer("RGB", (self.w, self.h), self._px.tobytes(), "raw", "BGRX", 0, 1)
        self._px = None
        self._free()
        return img

    # ------------------------------------------------------------------------------- drawing
    def line(self, coords, color, width=1.0, dash=False, arrow=False, capstyle="round"):
        if len(coords) < 4:
            return
        k = self.k
        w = max(1, int(width * k + 0.5))
        style = PS_SOLID
        if dash:
            a = max(1, int(round(4 * k)))
            style = PS_DOT if a <= 4 * w else PS_DASH
        cap = PS_ENDCAP_ROUND if capstyle == "round" else PS_ENDCAP_FLAT
        q = tk_round(coords)
        n = len(q) // 2
        pts = (_POINT * n)()
        xs = (q[0::2] - self.ox).tolist()
        ys = (q[1::2] - self.oy).tolist()
        for i in range(n):
            pts[i].x, pts[i].y = xs[i], ys[i]
        g, dc = self._g, self._dc
        g.SelectObject(dc, self._pen(_colorref(color), w, style, cap))
        ok = g.Polyline(dc, pts, n)
        g.SelectObject(dc, g.GetStockObject(NULL_PEN))
        if not ok:
            raise OSError("GDI: Polyline failed")

    def ovals(self, xs, ys, r, fills, outline="", width=1.0):
        xs = np.asarray(xs, dtype=float)
        ys = np.asarray(ys, dtype=float)
        if not len(xs):
            return
        x1 = (tk_round(xs - r) - self.ox).tolist()
        y1 = (tk_round(ys - r) - self.oy).tolist()
        x2 = (tk_round(xs + r) - self.ox).tolist()
        y2 = (tk_round(ys + r) - self.oy).tolist()
        g, dc = self._g, self._dc
        wo = max(1, int(width * self.k + 0.5)) if outline else 0
        open_ = self._pen(_colorref(outline), wo, geometric=False) if outline else None
        null_brush = g.GetStockObject(NULL_BRUSH)
        select, pie, arc, pen, brush = g.SelectObject, g.Pie, g.Arc, self._pen, self._brush
        crefs = {}
        for i, f in enumerate(fills):
            a, b, c, d = x1[i], y1[i], x2[i], y2[i]
            if c <= a:
                c = a + 1
            if d <= b:
                d = b + 1
            ys0 = int(b + (d - b) / 2.0 + 0.5)    # the point at angle 0 (Tk's xstart, ystart): (c, ys0)
            if f:
                cref = crefs.get(f)
                if cref is None:
                    cref = crefs[f] = _colorref(f)
                select(dc, pen(cref, 1, geometric=False))
                select(dc, brush(cref))
                if not pie(dc, a, b, c + 1, d + 1, c, ys0, c, ys0):
                    raise OSError("GDI: Pie failed")
            if open_:
                select(dc, open_)
                select(dc, null_brush)
                if not arc(dc, a, b, c + 1, d + 1, c, ys0, c, ys0):
                    raise OSError("GDI: Arc failed")
        g.SelectObject(dc, g.GetStockObject(NULL_PEN))
        g.SelectObject(dc, null_brush)

    def oval(self, cx, cy, r, fill="", outline="", width=1.0):
        self.ovals([cx], [cy], r, [fill], outline, width)

    def rect(self, x0, y0, x1, y1, fill="", outline="", width=1.0):
        """A filled rectangle (XFillRectangle: the pixels from the rounded corner, x1 - x0 by y1 - y0)."""
        if not fill:
            return
        a, b = tk_round([min(x0, x1), min(y0, y1)]).tolist()
        c, d = tk_round([max(x0, x1), max(y0, y1)]).tolist()
        a, c = max(0, a - self.ox), min(self.w, c - self.ox)
        b, d = max(0, b - self.oy), min(self.h, d - self.oy)
        if c > a and d > b:
            self._g.GdiFlush()
            rr, gg, bb = hex_to_rgb(fill)
            self._px[b:d, a:c] = (rr << 16) | (gg << 8) | bb
