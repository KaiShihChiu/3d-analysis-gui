"""`ImageView`: zoom and pan over a Pillow image; only the visible part is resampled."""
import math

import numpy as np
from PIL import Image

from .core import AXIS, BG, KIND_NOTE, MUTED, OUT_NOTE, SMALL_PX, Chart, drawing, fmt_value

VIEW_BG = "#eef0f2"
MAX_ZOOM = 32.0


def to_display(image):
    """`image` in a mode a Tk photo shows quickly ('L' or 'RGB'): 16-bit and float images are scaled
    from their minimum to their maximum; transparency is composited onto white."""
    if image is None:
        return None
    mode = image.mode
    if mode in ("L", "RGB"):
        return image
    if mode in ("RGBA", "LA") or (mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        base = Image.new("RGB", rgba.size, BG)
        base.paste(rgba, (0, 0), rgba)
        return base
    if mode in ("1", "P", "CMYK", "YCbCr", "HSV", "LAB"):
        return image.convert("RGB" if mode != "1" else "L")
    a = np.asarray(image, dtype=np.float64)
    if a.ndim == 3:
        a = a.mean(axis=2)
    f = a[np.isfinite(a)]
    lo, hi = (float(f.min()), float(f.max())) if f.size else (0.0, 1.0)
    span = (hi - lo) or 1.0
    out = np.clip((np.nan_to_num(a, nan=lo) - lo) * (255.0 / span), 0, 255).astype(np.uint8)
    return Image.fromarray(out, "L")


class ImageView(Chart):
    _equal_aspect = True
    _y_down = True
    _has_axes = False

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        self._img = None
        self._src = None
        Chart.__init__(self, master, width, height, **kw)

    # ------------------------------------------------------------------------------- public API

    def set_image(self, image) -> None:
        if image is None:
            self.clear()
            return
        self._src = image
        self._img = to_display(image)
        self._view = None
        self._state = "data"
        self.redraw()

    def fit(self) -> None:
        self.reset_view()

    def actual_size(self) -> None:
        if self._img is None or self._tr is None:
            return
        tr = self._tr
        pw, ph = tr.x1 - tr.x0, tr.y1 - tr.y0
        cx, cy = (tr.xlo + tr.xhi) / 2, (tr.ylo + tr.yhi) / 2
        self._view = (cx - pw / 2, cx + pw / 2, cy - ph / 2, cy + ph / 2)
        self.redraw()

    # ------------------------------------------------------------------------------------ hooks

    def _has_data(self):
        return self._img is not None

    def _clear_data(self):
        self._img = None
        self._src = None

    def _home_view(self):
        if self._img is None:
            return 0.0, 1.0, 0.0, 1.0
        w, h = self._img.size
        return 0.0, float(w), 0.0, float(h)

    def _zoom_ok(self, view, tr):
        pw = tr.x1 - tr.x0
        return pw / max(1e-9, view[1] - view[0]) <= MAX_ZOOM

    def _title_full(self):
        """The title and the zoom ("W01   150%") while an image is drawn; cut by `_title_display`."""
        if self._img is None or self._tr is None or self._state != "data":
            return self._title_text
        z = "%d%%" % int(round(self._tr.sx * 100)) if self._tr.sx >= 0.01 else "%.2g%%" % (self._tr.sx * 100)
        return "%s   %s" % (self._title_text, z)

    # Without a title the zoom stands in a row of its own above the image (D-47: never over it);
    # that row gives way first when the image would not fit.
    def _give_way_own(self):
        return () if self._title_text else (OUT_NOTE,)

    def _zoom_row(self, p):
        return 0 if self._title_text or self._gave(OUT_NOTE) else p.text_height(SMALL_PX) + 4 * p.k

    def _margins_extra(self, p, w, h):
        return 0, self._zoom_row(p), 0, 0

    def _render(self, p, w, h):
        tr = Chart._render(self, p, w, h)
        if tr is not None and self._zoom_row(p):
            with drawing(p, KIND_NOTE):
                p.text(w - 10 * p.k, 8 * p.k, "%d%%" % int(round(tr.sx * 100)), anchor="ne", color=MUTED,
                       size=SMALL_PX)
            if p.is_canvas:      # `_render` set `shown` before this note: add it
                self._out_now.append(OUT_NOTE)
                self._shown = self._shown._replace(outside=self._shown.outside + (OUT_NOTE,))
        return tr

    def _draw_plot(self, p, tr):
        p.rect(tr.x0, tr.y0, tr.x1, tr.y1, fill=VIEW_BG)
        img = self._img
        W, H = img.size
        l, r = max(0.0, tr.xlo), min(float(W), tr.xhi)
        t, b = max(0.0, tr.ylo), min(float(H), tr.yhi)
        if r <= l or b <= t:
            return
        X0, X1 = tr.px(l), tr.px(r)
        Y0, Y1 = tr.py(t), tr.py(b)
        tw, th = int(round(X1 - X0)), int(round(Y1 - Y0))
        if tw < 1 or th < 1:
            return
        zoom = tr.sx

        def fn(scale):
            size = (max(1, int(round(tw * scale))), max(1, int(round(th * scale))))
            resample = Image.NEAREST if zoom * scale >= 2.0 else Image.BILINEAR
            try:
                out = img.resize(size, resample, box=(l, t, r, b))
            except TypeError:  # Pillow < 5.2 has no box
                out = img.crop((int(l), int(t), int(math.ceil(r)), int(math.ceil(b)))).resize(size, resample)
            return out
        p.raster(X0, Y0, tw, th, fn)
        p.rect(X0 - p.k, Y0 - p.k, X0 + tw, Y0 + th, outline=AXIS, width=1)

    def _hit(self, x, y):
        tr = self._tr
        if tr is None or self._img is None or not tr.inside(x, y):
            return None
        ix, iy = int(math.floor(tr.dx(x))), int(math.floor(tr.dy(y)))
        W, H = self._img.size
        if 0 <= ix < W and 0 <= iy < H:
            return ix, iy
        return None

    def _tip_text(self, payload):
        ix, iy = payload
        src = self._src if self._src is not None else self._img
        try:
            v = src.getpixel((ix, iy))
        except (IndexError, ValueError):
            v = None
        if isinstance(v, tuple):
            vs = ", ".join(fmt_value(c) for c in v)
        else:
            vs = fmt_value(v) if v is not None else ""
        return "x %d, y %d\nvalue: %s" % (ix, iy, vs)
