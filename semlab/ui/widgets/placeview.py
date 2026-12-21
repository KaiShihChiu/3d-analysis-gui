"""The views of the image placement (W8-ui-image-positions; decisions D-50, D-52, D-53, D-47).

- `marked_image_class()`: semlab.plot's `ImageView` with marks drawn on their pixels (`set_layers`): the markers are
  drawn into the image's own raster (one canvas image however many there are: 600 markers cost one item), so zoom
  and pan keep them on their pixels; a hover names the mark; modes "pan" (the default: drag pans, a click picks a
  mark or names a pixel), "drag" (a drag moves the marks: `on_drag`), "roi" (a drag draws a box: `on_roi`). Nothing
  but the marks and the box the user drew lies over the image (D-47); the hover tip is the chart's own.
- `marked_diemap_class()`: semlab.plot's `DieMap` whose point can be marked from outside (`mark`): the viewer's die
  map and the csv's position plot.
- `ProfileView`: one mean profile of the image beside it (axis "y", sharing the image's rows) or under it (axis "x",
  sharing its columns): the profile, its peaks, the csv's rows as ticks, the picked peak. It follows the image's
  zoom and pan (`MarkedImage.add_view_hook`).
- `ColorBar`: the colour scale of the markers, outside the image.

semlab.plot is imported inside the factories (tests/ui/test_layering.py: no heavy module at module level).
Pixels are (col, row) of pixel centres as semlab.data.placement has them; ImageView's data unit of pixel i spans
[i, i + 1], so a pixel centre u is drawn at u + 0.5.
"""
import math
import time
import tkinter as tk
from typing import Any, Callable, Dict, List, Optional, Sequence

_CLASSES = {}       # type: Dict[str, Any]

HILITE = "#e8590c"
ROI_COLOR = "#d9b84a"
TICK_ON = "#2b6297"
TICK_OFF = "#c92a2a"
PEAK = "#3c4b5c"
LINE = "#5c6f82"
PICK = "#e8590c"
# W15: the found lines and gaps by status (used, left out by the user, found but not used): (colour, width, dashed). Three
# looks that differ in colour, in width and in the dash.
FOUND_LOOK = {0: ("#2fbf71", 1.0, False), 1: ("#e8297b", 1.0, True), 2: ("#ff922b", 0.8, False)}
# W15 round 6: a row or column the comb PLACES by the grid (no line or gap was measured there): status 3, a blue dashed
# line, never the green of a measured one
GRID_STATUS = 3
FOUND_LOOK[GRID_STATUS] = ("#3b6fd9", 1.6, True)
# W15 J1 / round 4: the short ticks at the image's ends. Round 6 draws nothing over the image unless the user asks, so the
# ticks are gone; the constant stays for the reach of a click on a line drawn (length px at 100 %, width)
FOUND_TICK = (16.0, 2.6)


# W15 I: the profiles (ProfileView, on the page and in the Large view: one drawing code)
PROFILE_SS = 3          # supersampling: drawn at 3x in a Pillow image and reduced
BURST_MS = 120          # a draw within this of the last one is a burst (a drag): a preview now, the fine picture at rest
FINE_MS = 140
CURVE_W = 1.4           # the curve's width in px at 100 %
CURVE = "#2f4a66"
GRID = "#e3e8ed"
BASE = "#9aa7b4"
SHADE = "#eef1f4"       # the range outside the ROI
NUMBER = "#5b6877"


def nice_ticks(lo: float, hi: float, n: int = 5) -> List[float]:
    """About `n` round values between `lo` and `hi` (steps of 1, 2 or 5 times a power of ten)."""
    if not (hi > lo):
        return [lo]
    raw = (hi - lo) / float(max(1, n))
    mag = 10.0 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    first = math.ceil(lo / step) * step
    out = []
    v = first
    while v <= hi + 1e-9 * step:
        out.append(round(v, 10))
        v += step
    return out


def _fmt(v: float, step: float) -> str:
    """A tick's number: whole when the step is, else with the decimals the step needs."""
    if step >= 1:
        return "%d" % int(round(v))
    return "%.*f" % (max(0, 1 - int(math.floor(math.log10(step)))), v)


def _hex(rgb: Sequence[int]) -> str:
    return "#%02x%02x%02x" % (int(rgb[0]), int(rgb[1]), int(rgb[2]))


def _num(v: Any) -> str:
    """A pixel value as a number: whole when it is (48712, not 4.871e+04), else 6 digits; NaN and infinity in words."""
    f = float(v)
    if f != f:
        return "NaN"
    if f in (float("inf"), float("-inf")):
        return "inf" if f > 0 else "-inf"
    if f == round(f) and abs(f) < 1e15:
        return "%d" % int(round(f))
    return "%.6g" % f


def pixel_text(values: Any, shown: Any, ix: int, iy: int) -> str:
    """W15 round 6 (the owner hovered the image and read "value: 255" on a 16-bit file): the readout is the FILE's value at
    pixel (ix, iy) of `values` (its own array), then the value of the picture shown (the stretched 8-bit copy) in brackets
    when it differs: "x 124, y 73" / "value 48712 (display 255)". A NaN says so, a pixel outside the array says so."""
    head = "x %d, y %d" % (ix, iy)
    try:
        shape = values.shape
        if not (0 <= iy < shape[0] and 0 <= ix < shape[1]):
            return "%s\nvalue: outside the file's array (%d x %d)" % (head, shape[1], shape[0])
        v = values[iy, ix]
    except (AttributeError, IndexError, TypeError):
        return "%s\nvalue: outside the file's array" % head
    try:
        d = shown.getpixel((ix, iy)) if shown is not None else None
    except (IndexError, ValueError, TypeError):
        d = None
    colour = hasattr(v, "__len__")
    if colour:                                  # a colour file: its channels
        vs = ", ".join(_num(c) for c in v)
    else:
        vs = _num(v)
        if float(v) != float(v):
            vs = "NaN, no number in the file"
    ds = ", ".join(_num(c) for c in d) if isinstance(d, tuple) else (_num(d) if d is not None else "")
    if not ds or ds == vs:
        return "%s\nvalue %s" % (head, vs)
    return "%s\nvalue %s (display %s)" % (head, vs, ds)


def marked_image_class() -> Any:
    """The MarkedImage class (made once, at the first call: it subclasses semlab.plot's ImageView)."""
    cls = _CLASSES.get("image")
    if cls is not None:
        return cls
    import math

    import numpy as np
    from PIL import Image, ImageDraw

    from semlab.plot import ImageView
    from semlab.plot.core import AXIS
    from semlab.plot.imageview import VIEW_BG

    class MarkedImage(ImageView):
        """An ImageView with layers of marks. A layer: {"px": n x 2 pixels, "rgb": n x 3 colours or one (r, g, b),
        "style": "dot" | "ring" | "square" | "cross", "r": radius in screen px at 100 %, "to": n x 2 pixels a line is
        drawn to (or None), "line": its colour, "hit": hover and click find it (default True), "name": for the tip}."""

        def __init__(self, master: Any, width: int = 480, height: int = 320, **kw: Any) -> None:
            self._layers = []           # type: List[Dict[str, Any]]
            self._roi_box = None        # type: Optional[Sequence[float]]
            self._boxes = []            # type: List[tuple]
            self._mode = "pan"
            self._marked = None         # type: Optional[tuple]
            self._hooks = []            # type: List[Callable[[], None]]
            self._watchers = []         # type: List[Callable[[], None]]
            self._mark_tip = None       # type: Optional[Callable[[int, int], str]]
            self._click_cb = None       # type: Optional[Callable[[float, float], None]]
            self._pick_cb = None        # type: Optional[Callable[[int, int], None]]
            self._drag_cb = None        # type: Optional[Callable[[float, float, bool], None]]
            self._roi_cb = None         # type: Optional[Callable[[tuple], None]]
            self._from = None           # type: Optional[tuple]
            self._values = None         # type: Any   W15 round 6: the file's own array (the pixel readout's number)
            self.drawn_marks = 0        # marks drawn in the last render (tests)
            ImageView.__init__(self, master, width, height, **kw)

        # -------------------------------------------------------------------------------- public
        def watch(self, fn: Callable[[], None]) -> None:
            """`fn()` after the picture, the marks or the boxes were set (the Large view follows the page)."""
            self._watchers.append(fn)

        def unwatch(self, fn: Callable[[], None]) -> None:
            if fn in self._watchers:
                self._watchers.remove(fn)

        def _notify(self) -> None:
            for fn in list(self._watchers):
                fn()

        def set_image(self, image: Any) -> None:
            ImageView.set_image(self, image)
            self._notify()

        def set_values(self, values: Any) -> None:
            """W15 round 6: the file's own array of the picture shown (the shown copy is stretched to 8 bit: the hover reads
            the file's number from here and the shown copy's after it). One pixel is read per hover (O(1)); the array is
            not copied. None: the readout is the picture's own."""
            self._values = values

        def values(self) -> Any:
            return self._values

        def _clear_data(self) -> None:
            ImageView._clear_data(self)
            self._values = None

        def set_layers(self, layers: Sequence[Dict[str, Any]]) -> None:
            self._layers = [dict(x) for x in layers]
            for L in self._layers:
                L["px"] = np.asarray(L.get("px", np.zeros((0, 2))), dtype=np.float64).reshape(-1, 2)
                if L.get("to") is not None:
                    L["to"] = np.asarray(L["to"], dtype=np.float64).reshape(-1, 2)
            if self._marked is not None and (self._marked[0] >= len(self._layers)
                                             or self._marked[1] >= len(self._layers[self._marked[0]]["px"])):
                self._marked = None
            if self._img is not None:
                self._request_redraw()
            self._notify()

        def layers(self) -> List[Dict[str, Any]]:
            return list(self._layers)

        def set_roi_box(self, box: Optional[Sequence[float]]) -> None:
            self._roi_box = None if box is None else tuple(float(v) for v in box)
            self._paint_overlay()
            self._notify()

        def set_boxes(self, boxes: Sequence[tuple]) -> None:
            """Named ROI boxes kept on the picture [(name, (c0, r0, c1, r1) pixel edges, colour)]: outlines only,
            their names in the list beside (nothing but marks and boxes lies over an image). A fourth entry True
            draws the outline dashed (the two ROIs of the lines kind, D-57: two outline styles, named beside)."""
            self._boxes = [(str(x[0]), tuple(float(v) for v in x[1]), str(x[2]), bool(x[3]) if len(x) > 3 else False)
                           for x in boxes]
            self._paint_overlay()
            self._notify()

        def boxes(self) -> List[tuple]:
            return list(getattr(self, "_boxes", []))

        def set_found(self, items: Sequence[Dict[str, Any]]) -> None:
            """W15: the lines (axis "y": a horizontal segment at row `pos` from column `lo` to `hi`) and gaps (axis "x": a
            vertical one at column `pos` from row `lo` to `hi`) the fit found, each with its `status` (0 used, 1 left out by
            the user, 2 found but not used): three looks, `FOUND_LOOK`. Drawn over the image like the ROI outlines."""
            self._found = [dict(d) for d in items]
            self._paint_overlay()
            self._notify()

        def found(self) -> List[Dict[str, Any]]:
            return [dict(d) for d in getattr(self, "_found", [])]

        def set_found_visible(self, on: bool) -> None:
            """W15 round 4: the found lines drawn across the whole image (on) or only as the short ticks at its edges
            (off, the default); the lines stay held and the ticks are drawn either way."""
            on = bool(on)
            if on == getattr(self, "_found_on", False):
                return
            self._found_on = on
            self._paint_overlay()
            self._notify()

        def found_visible(self) -> bool:
            return bool(getattr(self, "_found_on", False))

        def set_mode(self, mode: str) -> None:
            self._mode = mode if mode in ("pan", "drag", "roi") else "pan"
            try:
                self.configure(cursor={"pan": "", "drag": "fleur", "roi": "crosshair"}[self._mode])
            except tk.TclError:
                pass

        def mode(self) -> str:
            return self._mode

        def mark(self, layer: Optional[int], index: Optional[int] = None) -> None:
            """Ring mark `index` of layer `layer` (None: no mark), as a hover of another view asks."""
            self._marked = None if layer is None or index is None else (int(layer), int(index))
            self._paint_overlay()

        def marked(self) -> Optional[tuple]:
            return self._marked

        def on_mark_tip(self, fn: Callable[[int, int], str]) -> None:
            self._mark_tip = fn

        def on_click(self, fn: Callable[[float, float], None]) -> None:
            self._click_cb = fn

        def on_pick(self, fn: Callable[[int, int], None]) -> None:
            self._pick_cb = fn

        def on_drag(self, fn: Callable[[float, float, bool], None]) -> None:
            self._drag_cb = fn

        def on_roi(self, fn: Callable[[tuple], None]) -> None:
            self._roi_cb = fn

        def add_view_hook(self, fn: Callable[[], None]) -> None:
            """`fn()` after every render (the profiles beside the image follow its zoom and pan)."""
            self._hooks.append(fn)

        def view_map(self, axis: str) -> Optional[tuple]:
            """(a, b, lo, hi): a pixel centre u of the image along `axis` ("x": columns, "y": rows) is at canvas
            coordinate a * u + b of this canvas; lo, hi: the pixels in view. None before an image is drawn."""
            tr = self._tr
            if tr is None or self._img is None or self._state != "data":
                return None
            if axis == "y":
                c0, c1 = float(tr.py(0.5)), float(tr.py(1.5))
                lo, hi = tr.ylo - 0.5, tr.yhi - 0.5
                plot = (tr.y0, tr.y1)
            else:
                c0, c1 = float(tr.px(0.5)), float(tr.px(1.5))
                lo, hi = tr.xlo - 0.5, tr.xhi - 0.5
                plot = (tr.x0, tr.x1)
            return c1 - c0, c0, min(lo, hi), max(lo, hi), plot

        def to_canvas(self, px: Any) -> Any:
            p = np.asarray(px, dtype=np.float64).reshape(-1, 2)
            tr = self._tr
            if tr is None:
                return p * np.nan
            return np.column_stack([tr.px(p[:, 0] + 0.5), tr.py(p[:, 1] + 0.5)])

        def to_image(self, x: float, y: float) -> Optional[tuple]:
            tr = self._tr
            if tr is None:
                return None
            return float(tr.dx(x)) - 0.5, float(tr.dy(y)) - 0.5

        def redraw(self) -> None:
            ImageView.redraw(self)
            for fn in list(self._hooks):
                try:
                    fn()
                except tk.TclError:
                    pass

        # -------------------------------------------------------------------------------- drawing
        def _draw_plot(self, p: Any, tr: Any) -> None:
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
            layers = self._layers
            k = p.k
            counted = []

            def fn(scale: float) -> Any:
                size = (max(1, int(round(tw * scale))), max(1, int(round(th * scale))))
                resample = Image.NEAREST if zoom * scale >= 2.0 else Image.BILINEAR
                try:
                    out = img.resize(size, resample, box=(l, t, r, b))
                except TypeError:   # Pillow < 5.2 has no box
                    out = img.crop((int(l), int(t), int(math.ceil(r)), int(math.ceil(b)))).resize(size, resample)
                if layers:
                    out = out.convert("RGB")
                    counted.append(_paint_layers(out, layers, l, t, size[0] / (r - l), size[1] / (b - t),
                                                 k * scale))
                return out
            p.raster(X0, Y0, tw, th, fn)
            if counted and p.is_canvas:
                self.drawn_marks = counted[0]
            p.rect(X0 - p.k, Y0 - p.k, X0 + tw, Y0 + th, outline=AXIS, width=1)

        def _draw_overlay(self, p: Any, tr: Any) -> None:
            k = p.k
            # W15 round 6 (the owner: "remove the lines altogether"): nothing of the fit is drawn over the image unless the
            # user asked for it (the page's "Lines" control); the edge ticks of round 4 went with the lines
            full = bool(getattr(self, "_found_on", False))
            for d in (getattr(self, "_found", []) if full else []):
                col, width, dashed = FOUND_LOOK[int(d["status"])]
                lo, hi, pos = float(d["lo"]), float(d["hi"]), float(d["pos"]) + 0.5
                if d["axis"] == "y":
                    y = tr.py(pos)
                    x0, x1 = sorted((tr.px(lo), tr.px(hi)))
                    x0, x1 = max(x0, tr.x0), min(x1, tr.x1)
                    if tr.y0 <= y <= tr.y1 and x1 > x0:
                        p.line([x0, y, x1, y], col, width, dash=dashed, capstyle="butt")
                else:
                    x = tr.px(pos)
                    y0, y1 = sorted((tr.py(lo), tr.py(hi)))
                    y0, y1 = max(y0, tr.y0), min(y1, tr.y1)
                    if tr.x0 <= x <= tr.x1 and y1 > y0:
                        p.line([x, y0, x, y1], col, width, dash=dashed, capstyle="butt")
            for _n, b, col, dashed in getattr(self, "_boxes", []):
                x0, y0, x1, y1 = tr.px(b[0]), tr.py(b[1]), tr.px(b[2]), tr.py(b[3])
                x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
                if dashed:
                    for seg in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
                        p.line(list(seg), col, 2.0, dash=True, capstyle="butt")
                else:
                    p.rect(x0, y0, x1, y1, outline=col, width=2)
            if self._roi_box is not None:
                x0, y0 = tr.px(self._roi_box[0]), tr.py(self._roi_box[1])
                x1, y1 = tr.px(self._roi_box[2]), tr.py(self._roi_box[3])
                p.rect(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), outline=ROI_COLOR, width=2)
            if self._marked is not None:
                xy = self._mark_xy(("mark",) + tuple(self._marked))
                if xy is not None:
                    p.oval(xy[0], xy[1], 9 * k, outline=HILITE, width=2)

        # -------------------------------------------------------------------------------- hover and pick
        def _hit(self, x: float, y: float) -> Any:
            tr = self._tr
            if tr is None or self._img is None or not tr.inside(x, y):
                return None
            best = None
            for li, L in enumerate(self._layers):
                if not L.get("hit", True) or not len(L["px"]):
                    continue
                c = self.to_canvas(L["px"])
                d2 = (c[:, 0] - x) ** 2 + (c[:, 1] - y) ** 2
                d2[~np.isfinite(d2)] = np.inf
                i = int(np.argmin(d2))
                lim = max(8.0 * self._k, float(L.get("r", 4.0)) * self._k + 2.0)
                if d2[i] <= lim * lim and (best is None or d2[i] < best[0]):
                    best = (float(d2[i]), li, i)
            if best is not None:
                return ("mark", best[1], best[2])
            return ImageView._hit(self, x, y)

        def _mark_xy(self, payload: Any) -> Any:
            if isinstance(payload, tuple) and len(payload) == 3 and payload[0] == "mark":
                L = self._layers[payload[1]] if payload[1] < len(self._layers) else None
                if L is None or payload[2] >= len(L["px"]) or self._tr is None:
                    return None
                c = self.to_canvas(L["px"][payload[2]])[0]
                return (float(c[0]), float(c[1])) if np.isfinite(c).all() else None
            return None

        def _tip_text(self, payload: Any) -> str:
            if isinstance(payload, tuple) and len(payload) == 3 and payload[0] == "mark":
                if self._mark_tip is not None:
                    return self._mark_tip(payload[1], payload[2])
                L = self._layers[payload[1]]
                q = L["px"][payload[2]]
                return "%s %d\nx %.1f, y %.1f px" % (L.get("name", "mark"), payload[2], q[0], q[1])
            if self._values is not None and isinstance(payload, tuple) and len(payload) == 2:
                return pixel_text(self._values, self._src if self._src is not None else self._img,
                                  int(payload[0]), int(payload[1]))
            return ImageView._tip_text(self, payload)

        # -------------------------------------------------------------------------------- modes
        def _on_press(self, event: Any) -> None:
            ImageView._on_press(self, event)
            self._from = self.to_image(event.x, event.y) if self._active() else None

        def _on_drag(self, event: Any) -> None:
            if self._mode == "pan" or self._from is None or self._press is None:
                ImageView._on_drag(self, event)
                return
            dxp, dyp = event.x - self._press[0], event.y - self._press[1]
            if not self._dragged and dxp * dxp + dyp * dyp < 16:
                return
            if not self._dragged:
                self._dragged = True
                self.delete("tip")
                self._hover_payload = None
            q = self.to_image(event.x, event.y)
            if q is None:
                return
            if self._mode == "drag":
                if self._drag_cb is not None:
                    self._drag_cb(q[0] - self._from[0], q[1] - self._from[1], False)
            else:
                self._roi_box = (self._from[0] + 0.5, self._from[1] + 0.5, q[0] + 0.5, q[1] + 0.5)
                self._paint_overlay()

        def _on_release(self, event: Any) -> None:
            press, dragged = self._press, self._dragged
            self._press = None
            self._dragged = False
            start, self._from = self._from, None
            if press is None or not self._active():
                return
            q = self.to_image(event.x, event.y)
            if dragged:
                if self._mode == "drag" and self._drag_cb is not None and start is not None and q is not None:
                    self._drag_cb(q[0] - start[0], q[1] - start[1], True)
                elif self._mode == "roi" and start is not None and q is not None:
                    box = (int(round(min(start[0], q[0]) + 0.5)), int(round(min(start[1], q[1]) + 0.5)),
                           int(round(max(start[0], q[0]) + 0.5)), int(round(max(start[1], q[1]) + 0.5)))
                    self._roi_box = box
                    self._paint_overlay()
                    if self._roi_cb is not None:
                        self._roi_cb(box)
                return
            payload = self._hit(event.x, event.y)
            if isinstance(payload, tuple) and len(payload) == 3 and payload[0] == "mark":
                self._marked = (payload[1], payload[2])
                self._paint_overlay()
                if self._pick_cb is not None:
                    self._pick_cb(payload[1], payload[2])
                return
            if q is not None and self._click_cb is not None:
                self._click_cb(q[0], q[1])

    def _paint_layers(out: Any, layers: Sequence[Dict[str, Any]], l: float, t: float, sx: float, sy: float,
                      k: float) -> int:
        """The marks of `layers` into the resized part of the image `out` (its top-left is image point (l, t), sx
        and sy pixels of `out` per image pixel). Returns how many marks were drawn."""
        d = ImageDraw.Draw(out)
        W, H = out.size
        n = 0
        for L in layers:
            P = L["px"]
            if not len(P):
                continue
            X = (P[:, 0] + 0.5 - l) * sx
            Y = (P[:, 1] + 0.5 - t) * sy
            r = float(L.get("r", 4.0)) * k
            on = np.isfinite(X) & np.isfinite(Y) & (X >= -r) & (X <= W + r) & (Y >= -r) & (Y <= H + r)
            to = L.get("to")
            if to is not None and len(to) == len(P):
                TX = (to[:, 0] + 0.5 - l) * sx
                TY = (to[:, 1] + 0.5 - t) * sy
                lc = L.get("line", "#ffd43b")
                lw = max(1, int(round(k)))
                for i in np.flatnonzero(on & np.isfinite(TX) & np.isfinite(TY)).tolist():
                    d.line([(X[i], Y[i]), (TX[i], TY[i])], fill=lc, width=lw)
            rgb = L.get("rgb", (255, 212, 59))
            many = hasattr(rgb, "shape") and len(getattr(rgb, "shape", ())) == 2
            style = L.get("style", "dot")
            w = max(1, int(round(1.5 * k)))
            for i in np.flatnonzero(on).tolist():
                c = tuple(int(v) for v in (rgb[i] if many else rgb))
                x, y = float(X[i]), float(Y[i])
                if style == "ring":
                    d.ellipse([x - r, y - r, x + r, y + r], outline=c, width=w)
                elif style == "square":
                    d.rectangle([x - r, y - r, x + r, y + r], outline=c, width=w)
                elif style == "cross":
                    d.line([(x - r, y - r), (x + r, y + r)], fill=c, width=w)
                    d.line([(x - r, y + r), (x + r, y - r)], fill=c, width=w)
                else:
                    d.ellipse([x - r, y - r, x + r, y + r], fill=c, outline=(255, 255, 255))
                n += 1
        return n

    _CLASSES["image"] = MarkedImage
    return MarkedImage


def marked_diemap_class() -> Any:
    """The MarkedDieMap class: semlab.plot's DieMap with `mark(index)` (a hover or click of another view)."""
    cls = _CLASSES.get("diemap")
    if cls is not None:
        return cls
    from semlab.plot import DieMap

    class MarkedDieMap(DieMap):
        # False: the map draws no colour bar of its own (the viewer's ColorBar under it is the one scale, named
        # once: part B 2 of W8-ui-position-features)
        own_scale = True

        def _colorbar_shown(self, vmin: Any, vmax: Any) -> bool:
            return bool(self.own_scale) and DieMap._colorbar_shown(self, vmin, vmax)

        def mark(self, index: Optional[int]) -> None:
            self._picked = None if index is None else int(index)
            self._paint_overlay()

        def marked(self) -> Optional[int]:
            return self._picked

        # W15-ui-structure-group: the points the grid read left out (a row or column of one point) stand faint (a white
        # ring, grey outline) among the plot's own; they are not picked, hovered or part of any row or column. Set
        # before `set_points`, whose home view takes them in.
        _faint = ((), ())

        def set_faint(self, x: Sequence[float], y: Sequence[float]) -> None:
            import numpy as np
            xs, ys = np.asarray(x, dtype=float).ravel(), np.asarray(y, dtype=float).ravel()
            n = min(len(xs), len(ys))
            ok = np.isfinite(xs[:n]) & np.isfinite(ys[:n])
            self._faint = (xs[:n][ok], ys[:n][ok])

        def faint_count(self) -> int:
            return len(self._faint[0])

        def _home_view(self) -> tuple:
            import numpy as np
            base = DieMap._home_view(self)
            fx, fy = self._faint
            b = self._pts.bounds()
            if not len(fx) or b is None:
                return base
            lx, hx = min(b[0], float(np.min(fx))), max(b[1], float(np.max(fx)))
            ly, hy = min(b[2], float(np.min(fy))), max(b[3], float(np.max(fy)))
            span = max(hx - lx, hy - ly) or max(abs(lx), abs(ly), 1.0)
            pad = 0.12 * span
            return (min(base[0], lx - pad), max(base[1], hx + pad), min(base[2], ly - pad), max(base[3], hy + pad))

        def _draw_plot(self, p: Any, tr: Any) -> None:
            DieMap._draw_plot(self, p, tr)
            fx, fy = self._faint
            if not len(fx):
                return
            r = max(2.0, float(self._point_r(tr)))
            for x, y in zip(tr.px(fx).tolist(), tr.py(fy).tolist()):
                if tr.inside(x, y, r):
                    p.oval(x, y, r, fill="#ffffff", outline="#9aa5b1", width=1.2)

    _CLASSES["diemap"] = MarkedDieMap
    return MarkedDieMap


class ProfileView(tk.Canvas):
    """A mean profile of the image beside it (`axis` "y": a column at the image's right, the image's rows down it)
    or under it ("x": a row, the image's columns along it), drawn to the image's zoom and pan. One Pillow picture, drawn at 3x
    and reduced (`_paint`); `numbers` (the Large view) adds the value ticks' numbers and the position axis."""
    numbers = False

    def __init__(self, master: Any, axis: str, image_view: Any, on_click: Optional[Callable[[float], None]] = None,
                 thickness: int = 70, **kw: Any) -> None:
        kw.setdefault("background", "#ffffff")
        kw.setdefault("highlightthickness", 0)
        kw.setdefault("borderwidth", 0)
        if axis == "y":
            kw.setdefault("width", thickness)
            kw.setdefault("height", 120)
        else:
            kw.setdefault("height", thickness)
            kw.setdefault("width", 120)
        tk.Canvas.__init__(self, master, **kw)
        self.axis = axis
        self._img_view = image_view
        self._vals = None           # type: Any
        self._start = 0
        self._peaks = []            # type: List[float]
        self._ticks = []            # type: List[float]
        self._tick_off = []         # type: List[bool]
        self._picked = None         # type: Optional[float]
        self._found = []            # type: List[tuple]   W15: (position, status) of the lines / gaps the fit found
        self._found_on = False      # W15 round 4: the lines across the profile drawn (the page's "Lines" check box); the
        #                             peak marks stand either way
        self._note = "No profile yet"
        self._dark = False
        self._marks = None          # type: Any   W13: {"use", "other", "lost": positions, "point": "peak" | "centre"}
        self._marks_drawn = {"use": 0, "other": 0, "lost": 0}      # the marks inside the view at the last draw
        self._click_cb = on_click
        self._watchers = []         # type: List[Callable[[], None]]
        self.draws = 0
        self._fine_id = None        # type: Any
        self._photo = None          # type: Any
        self._t_last = 0.0
        self._scale_drawn = 0
        self.last_ms = 0.0          # the last draw's time
        self.axis_ticks_drawn = 0
        self.number_texts = []      # type: List[str]   the numbers of the last picture
        self.bind("<Configure>", lambda e=None: self.draw(), add="+")
        self.bind("<Destroy>", lambda e=None: self._cancel_fine() if e is None or e.widget is self else None, add="+")
        self.bind("<ButtonRelease-1>", self._released, add="+")
        image_view.add_view_hook(self.draw)

    def watch(self, fn: Callable[[], None]) -> None:
        """`fn()` after anything this view holds was set (the Large view follows the page)."""
        self._watchers.append(fn)

    def unwatch(self, fn: Callable[[], None]) -> None:
        if fn in self._watchers:
            self._watchers.remove(fn)

    def _notify(self) -> None:
        for fn in list(self._watchers):
            fn()

    def copy_from(self, other: "ProfileView") -> None:
        """What `other` holds (the curve, its peaks, ticks, marks, pick, note), drawn here: nothing is computed."""
        self._vals, self._start, self._dark = other._vals, other._start, other._dark
        self._peaks, self._ticks, self._tick_off = list(other._peaks), list(other._ticks), list(other._tick_off)
        self._picked, self._note = other._picked, other._note
        self._marks = None if other._marks is None else dict(other._marks)
        self._found = list(other._found)
        self._found_on = other._found_on
        self.draw()

    def set_profile(self, values: Any, start: int = 0, peaks: Sequence[float] = (), dark: bool = False) -> None:
        self._vals = values
        self._start = int(start)
        self._peaks = [float(v) for v in peaks]
        self._dark = bool(dark)
        self.draw()
        self._notify()

    def set_ticks(self, ticks: Sequence[float], off: Optional[Sequence[bool]] = None) -> None:
        self._ticks = [float(v) for v in ticks]
        self._tick_off = [bool(v) for v in (off if off is not None else [False] * len(self._ticks))]
        self.draw()
        self._notify()

    def set_found(self, items: Sequence[tuple]) -> None:
        """W15: the lines (y) or gaps (x) the fit found, [(position in image pixels, status)]: a line across the profile at
        each, in the look of its status (`FOUND_LOOK`, as on the image)."""
        new = [(float(p), int(s)) for p, s in items]
        if new == self._found:
            return
        self._found = new
        self.draw()
        self._notify()

    def set_found_visible(self, on: bool) -> None:
        on = bool(on)
        if on == self._found_on:
            return
        self._found_on = on
        self.draw()
        self._notify()

    def set_picked(self, px: Optional[float]) -> None:
        self._picked = None if px is None else float(px)
        self.draw()
        self._notify()

    def set_marks(self, marks: Optional[Dict[str, Any]], point: str = "peak", redraw: bool = True) -> None:
        """W13 (D-61): where the lines of the site stand at the point in use (`use`: a dot for the peak top, a square for the
        geometric centre), at the other point (`other`, fainter) and where a line was not found (`lost`, a red cross at its
        csv position). Positions along the profile, in image pixels; None clears them. `redraw` False: the caller draws next
        (a profile set right after)."""
        if marks is None and self._marks is None:
            return
        self._marks = None if marks is None else {
            "use": [float(v) for v in marks["use"]], "other": [float(v) for v in marks["other"]],
            "lost": [float(v) for v in marks["lost"]], "point": point}
        if redraw:
            self.draw()
        self._notify()

    def set_note(self, text: str) -> None:
        self._note = text or ""
        if self._vals is None:
            self.draw()
        self._notify()

    def clear_profile(self, note: str = "No profile yet") -> None:
        self._vals = None
        self._peaks, self._ticks, self._tick_off, self._picked = [], [], [], None
        self._marks = None
        self._note = note
        self.draw()
        self._notify()

    def page_state(self) -> Dict[str, Any]:
        mk = self._marks
        return {"n": 0 if self._vals is None else len(self._vals), "peaks": len(self._peaks),
                "ticks": len(self._ticks), "off": sum(1 for v in self._tick_off if v), "picked": self._picked,
                "found": [sum(1 for _p, s in self._found if s == k) for k in (0, 1, 2)], "found_on": self._found_on,
                "note": self._note if self._vals is None else "",
                "marks": None if mk is None else {"use": len(mk["use"]), "other": len(mk["other"]),
                                                  "lost": len(mk["lost"]), "point": mk["point"],
                                                  "drawn": dict(self._marks_drawn)}}

    def _map(self) -> Optional[tuple]:
        vm = self._img_view.view_map(self.axis)
        if vm is None:
            return None
        a, b, lo, hi, plot = vm
        try:
            if self.axis == "y":
                off = self._img_view.winfo_rooty() - self.winfo_rooty()
            else:
                off = self._img_view.winfo_rootx() - self.winfo_rootx()
        except tk.TclError:
            return None
        return a, b + off, lo, hi, (plot[0] + off, plot[1] + off)

    # ---------------------------------------------------------------------------------------------- drawing (W15 I)
    def flush(self) -> None:
        """Draw the fine picture now when only a preview is on screen (the drag rested; tests and captures call it)."""
        if self._fine_id is not None or self._scale_drawn != PROFILE_SS:
            self._cancel_fine()
            self._draw_now(PROFILE_SS)

    def _cancel_fine(self) -> None:
        if self._fine_id is not None:
            try:
                self.after_cancel(self._fine_id)
            except tk.TclError:
                pass
            self._fine_id = None

    def _fine(self) -> None:
        self._fine_id = None
        self._draw_now(PROFILE_SS)

    def draw(self) -> None:
        """The profile, drawn at once in full when the last draw is old; during a burst (a drag, a resize, the page setting
        a dozen things) a cheap preview (no supersampling) and the fine picture once the burst rests."""
        now = time.perf_counter()
        burst = (now - self._t_last) * 1000.0 < BURST_MS
        self._t_last = now
        self._cancel_fine()
        if not burst:
            self._draw_now(PROFILE_SS)
            return
        self._draw_now(1)
        try:
            self._fine_id = self.after(FINE_MS, self._fine)
        except tk.TclError:
            self._fine_id = None

    def _clear(self) -> None:
        self.delete("all")
        self._photo = None

    def _draw_now(self, scale: int) -> None:
        t0 = time.perf_counter()
        try:
            self._clear()
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        self._scale_drawn = scale
        self.axis_ticks_drawn = 0
        self._marks_drawn = {"use": 0, "other": 0, "lost": 0}
        if w < 4 or h < 4:
            return
        self.draws += 1
        m = self._map() if self._vals is not None else None
        if m is None:
            if self._note:
                if self.axis == "y":
                    self.create_text(w / 2, h / 2, text=self._note, angle=90, fill="#6b7785")
                else:
                    self.create_text(w / 2, h / 2, text=self._note, fill="#6b7785")
            return
        img = self._paint(scale, w, h, m)
        if img is None:
            return
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(img, master=self)
        self.create_image(0, 0, image=self._photo, anchor="nw")
        self.last_ms = (time.perf_counter() - t0) * 1000.0

    def _paint(self, scale: int, w: int, h: int, m: tuple) -> Any:
        """The whole profile as one Pillow image of the canvas's size: drawn at `scale` times and reduced (antialiased).
        Along the image's axis a sample's pixel u is at a * u + b (the image's own mapping, so the curve stays on its
        rows / columns at every zoom and pan); the value runs from the image's side outward (y) or up from the bottom (x)."""
        import numpy as np
        from PIL import Image
        from semlab.plot.core import _PilPainter
        from semlab.ui import profile_save as ps
        from semlab.ui import theme
        a, b, lo, hi, plot = m
        v = np.asarray(self._vals, dtype=np.float64)
        n = len(v)
        u = self._start + np.arange(n, dtype=np.float64)
        keep = (u >= lo - 1) & (u <= hi + 1) & np.isfinite(v)
        k = max(1.0, theme.px(100) / 100.0)
        big = self.numbers
        p = _PilPainter(w, h, scale=scale, bg="#ffffff", k=k)
        S = float(scale)
        horiz = self.axis == "x"                     # an x profile runs along the image's columns: along is the canvas x

        def xy(al: Any, va: Any) -> Any:
            return (al, va) if horiz else (va, al)

        # the value's canvas range: v0 at the minimum, v1 at the maximum
        if horiz:
            v0, v1 = h - (16 * k if big else 4), 14 * k
        else:
            v0, v1 = 14.0, w - (26 * k if big else 4)
        n_vis = int(keep.sum())
        if n_vis:
            vv = v[keep]
            vmin, vmax = float(vv.min()), float(vv.max())
        else:
            vmin, vmax = 0.0, 1.0
        rng = (vmax - vmin) or 1.0

        def V(val: Any) -> Any:
            return v0 + (np.asarray(val, dtype=np.float64) - vmin) / rng * (v1 - v0)

        p0, p1 = min(plot), max(plot)
        d = p.draw
        # the range outside the ROI (the profile covers only the ROI) is shaded
        s0, s1 = a * (self._start - 0.5) + b, a * (self._start + n - 0.5) + b
        s0, s1 = min(s0, s1), max(s0, s1)
        for x0, x1 in ((p0, min(s0, p1)), (max(s1, p0), p1)):
            if x1 > x0:
                bx0, by0 = xy(x0, 0)
                bx1, by1 = xy(x1, h if horiz else w)
                p.rect(bx0, by0, bx1, by1, fill=SHADE)
        # the grid at the value ticks, the baseline at the minimum
        nt = 5 if big else 3
        ticks = nice_ticks(vmin, vmax, nt) if n_vis else []
        step = (ticks[1] - ticks[0]) if len(ticks) > 1 else 1.0
        for t in ticks:
            c = float(V(t))
            x0, y0 = xy(p0, c)
            x1, y1 = xy(p1, c)
            p.line([x0, y0, x1, y1], GRID, 1.0, capstyle="butt")
        bx0, by0 = xy(p0, v0)
        bx1, by1 = xy(p1, v0)
        p.line([bx0, by0, bx1, by1], BASE, 1.0, capstyle="butt")
        # the curve: a polyline through the samples; more samples than pixels: the minimum and maximum of each pixel
        if n_vis >= 2:
            uu, vals = u[keep], v[keep]
            al = a * uu + b
            if a < 0:
                al, vals = al[::-1], vals[::-1]
            if abs(a) < 1.0 and len(al) > 2:
                cell = np.floor(al).astype(np.int64)
                starts = np.concatenate(([0], np.flatnonzero(np.diff(cell)) + 1))
                ends = np.concatenate((starts[1:], [len(al)])) - 1
                mn, mx = np.minimum.reduceat(vals, starts), np.maximum.reduceat(vals, starts)
                rising = vals[ends] >= vals[starts]
                first = np.where(rising, mn, mx)
                last = np.where(rising, mx, mn)
                cx = cell[starts] + 0.5
                al = np.repeat(cx, 2)
                vals = np.column_stack([first, last]).ravel()
            va = V(vals)
            pts = np.column_stack(xy(al * S, va * S)).ravel().tolist()
            wpx = max(1, int(round(CURVE_W * k * S)))
            if len(pts) >= 4:
                d.line(pts, fill=CURVE, width=wpx)
        # the csv's rows (or columns) as ticks on the side of the image
        for c, off in zip(self._ticks, self._tick_off):
            if not lo - 1 <= c <= hi + 1:
                continue
            x0, y0 = xy(a * c + b, 0)
            x1, y1 = xy(a * c + b, 10 * k)
            p.line([x0, y0, x1, y1], TICK_OFF if off else TICK_ON, 2.0, capstyle="butt")
        # what the fit found: a thin line across the profile at each, in the look of its status
        for c, st in (self._found if self._found_on else []):
            if not lo - 1 <= c <= hi + 1:
                continue
            col, wd, dashed = FOUND_LOOK[st]
            x0, y0 = xy(a * c + b, min(v0, v1))
            x1, y1 = xy(a * c + b, max(v0, v1))
            p.line([x0, y0, x1, y1], col, wd, dash=dashed, capstyle="butt")
        # the peaks: a mark on the curve at each top (the status look of the image: used filled, left out / not used hollow)
        if n_vis and self._peaks:
            fc = np.array([c for c, _s in self._found], dtype=np.float64)
            fs = [s for _c, s in self._found]
            for c in self._peaks:
                if not lo - 1 <= c <= hi + 1:
                    continue
                val = float(np.interp(c, u, v))
                x, y = xy(a * c + b, float(V(val)))
                st = None
                if len(fc):
                    j = int(np.argmin(np.abs(fc - c)))
                    if abs(fc[j] - c) <= 1.5:
                        st = fs[j]
                r = 3.6
                if st is None:
                    p.oval(x, y, r, fill=PEAK, outline="#ffffff", width=0.8)
                elif st == 0:
                    p.oval(x, y, r, fill=FOUND_LOOK[0][0], outline="#ffffff", width=0.8)
                else:
                    p.oval(x, y, r, fill="#ffffff", outline=FOUND_LOOK[st][0], width=1.6)
        self._paint_marks(p, u, v, xy, V, lo, hi, a, b, ps)
        if self._picked is not None and lo - 1 <= self._picked <= hi + 1:
            c = a * self._picked + b
            x0, y0 = xy(c, 0)
            x1, y1 = xy(c, h if horiz else w)
            p.line([x0, y0, x1, y1], PICK, 2.0, capstyle="butt")
        self._paint_numbers(p, ticks, step, vmin, vmax, V, v0, v1, w, h, k, lo, hi, a, b, big, n_vis)
        out = p.img
        if scale > 1:
            out = out.reduce(scale)
        return out

    def _paint_marks(self, p: Any, u: Any, v: Any, xy: Any, V: Any, lo: float, hi: float, a: float, b: float,
                     ps: Any) -> None:
        """W13: the lines at the point in use (a dot for the peak top, a square for the geometric centre, the colours of the
        image's markers), at the other point (a larger hollow shape round it) and the lines not found (a cross). Each
        stands on the curve at its position."""
        import numpy as np
        mk = self._marks
        if mk is None:
            return
        point = mk["point"]
        other = "centre" if point == "peak" else "peak"
        for kind, shape, rgb, r in (("other", "ring" if other == "peak" else "sq_ring", ps.POINT_RGB[other], 5),
                                    ("use", "dot" if point == "peak" else "square", ps.POINT_RGB[point], 3.4),
                                    ("lost", "cross", ps.LOST_RGB, 4)):
            col = ps.hex_of(rgb)
            for c in mk[kind]:
                if not lo - 1 <= c <= hi + 1:
                    continue
                x, y = xy(a * c + b, float(V(float(np.interp(c, u, v)))))
                if shape == "ring":
                    p.oval(x, y, r, outline=col, width=1.8)
                elif shape == "sq_ring":
                    p.rect(x - r, y - r, x + r, y + r, outline=col, width=1.8)
                elif shape == "dot":
                    p.oval(x, y, r, fill=col, outline="#ffffff", width=0.8)
                elif shape == "square":
                    p.rect(x - r, y - r, x + r, y + r, fill=col, outline="#ffffff", width=0.8)
                else:
                    p.line([x - r, y - r, x + r, y + r], col, 1.8, capstyle="butt")
                    p.line([x - r, y + r, x + r, y - r], col, 1.8, capstyle="butt")
                self._marks_drawn[kind] += 1

    def _paint_numbers(self, p: Any, ticks: List[float], step: float, vmin: float, vmax: float, V: Any, v0: float,
                       v1: float, w: int, h: int, k: float, lo: float, hi: float, a: float, b: float, big: bool,
                       n_vis: int) -> None:
        """The numbers: the Large view's value ticks (and the position axis in image pixels); the small views' minimum and
        maximum value."""
        if not n_vis:
            return
        horiz = self.axis == "x"
        ink = NUMBER
        self.number_texts = []
        if big:
            size = 9
            for t in ticks:
                c = float(V(t))
                s = _fmt(t, step)
                if horiz:
                    p.line([0, c, 6 * k, c], ink, 1.0, capstyle="butt")
                    p.text(8 * k, c, s, anchor="w", color=ink, size=size)
                else:
                    p.line([c, h - 13 * k, c, h - 8 * k], ink, 1.0, capstyle="butt")
                    p.text(c, h - 1, s, anchor="s", color=ink, size=size)
                self.axis_ticks_drawn += 1
                self.number_texts.append(s)
            # the position axis, in image pixels, on the side away from the image
            pos = nice_ticks(max(0.0, lo), hi, 8)
            pstep = (pos[1] - pos[0]) if len(pos) > 1 else 1.0
            for t in pos:
                c = a * t + b
                s = _fmt(t, pstep)
                if horiz:
                    p.line([c, h - 15 * k, c, h - 11 * k], ink, 1.0, capstyle="butt")
                    p.text(c, h - 1, s, anchor="s", color=ink, size=8)
                else:
                    p.line([w - 24 * k, c, w - 20 * k, c], ink, 1.0, capstyle="butt")
                    p.text(w - 1, c, s, anchor="e", color=ink, size=8)
                self.number_texts.append(s)
            return
        size = 8
        lo_s, hi_s = "%.4g" % vmin, "%.4g" % vmax
        if horiz:
            spots = ((lo_s, 3 * k, h - 2, "sw"), (hi_s, 3 * k, 2, "nw"))
        else:
            spots = ((lo_s, 14 * k, h - 1, "sw"), (hi_s, w - 2, h - 1, "se"))
        for s, x, y, anc in spots:
            self.number_texts.append(s)
            p.text(x, y, s, anchor=anc, color=ink, size=size)

    def _released(self, e: Any = None) -> None:
        if e is None or self._click_cb is None:
            return
        m = self._map()
        if m is None or not m[0]:
            return
        c = e.y if self.axis == "y" else e.x
        self._click_cb((c - m[1]) / m[0])

    def click_at(self, px: float) -> None:
        """A click at image pixel `px` along the axis (tests, the keyboard)."""
        if self._click_cb is not None:
            self._click_cb(float(px))


class MeanLineView(tk.Canvas):
    """The mean line of each kind of line (lines between bars, D-57: the mean strip profile of the lines of one kind,
    pixels along y from the matched place), each with its peak top (solid) and its geometric centre (dashed) marked,
    the one in use drawn heavier. The legend stands in a strip under the plot, outside it. It takes the mean
    structure's place on the Place page's Refine page."""
    KINDS = ("#2b6297", "#2f9e44", "#9c36b5")
    PEAK_COLOR = "#e8590c"
    CENTRE_COLOR = "#5f3dc4"
    LEGEND_H = 18

    def __init__(self, master: Any, **kw: Any) -> None:
        kw.setdefault("background", "#ffffff")
        kw.setdefault("highlightthickness", 0)
        kw.setdefault("borderwidth", 0)
        kw.setdefault("width", 120)
        kw.setdefault("height", 100)
        tk.Canvas.__init__(self, master, **kw)
        self._lines = []            # type: List[Dict[str, Any]]
        self._point = "peak"
        self._note = "The mean line: refine to see it"
        self.draws = 0
        self.drawn = 0
        self.bind("<Configure>", lambda e=None: self.draw(), add="+")

    def set_lines(self, lines: Sequence[Dict[str, Any]], point: str = "peak") -> None:
        self._lines = [dict(m) for m in lines]
        self._point = point if point in ("peak", "centre") else "peak"
        self.draw()

    def set_point(self, point: str) -> None:
        self._point = point if point in ("peak", "centre") else "peak"
        self.draw()

    def clear(self, note: str = "The mean line: refine to see it") -> None:
        self._lines = []
        self._note = note
        self.draw()

    def page_state(self) -> Dict[str, Any]:
        return {"kinds": len(self._lines), "point": self._point, "drawn": self.drawn,
                "peaks": [float(m["peak"]) for m in self._lines], "centres": [float(m["centre"]) for m in self._lines],
                "n": [int(m["n"]) for m in self._lines], "note": "" if self._lines else self._note}

    def draw(self) -> None:
        try:
            self.delete("all")
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        self.drawn = 0
        if w < 30 or h < 30:
            return
        self.draws += 1
        if not self._lines:
            self.create_text(w / 2, h / 2, text=self._note, fill="#6b7785")
            return
        import numpy as np
        pad, leg = 8, self.LEGEND_H
        top, bot = 6, h - leg - 4
        u0 = min(float(np.min(m["u"])) for m in self._lines)
        u1 = max(float(np.max(m["u"])) for m in self._lines)
        v0 = min(float(np.min(m["profile"])) for m in self._lines)
        v1 = max(float(np.max(m["profile"])) for m in self._lines)
        du, dv = (u1 - u0) or 1.0, (v1 - v0) or 1.0

        def X(u: float) -> float:
            return pad + (float(u) - u0) / du * (w - 2 * pad)

        def Y(v: float) -> float:
            return bot - (float(v) - v0) / dv * (bot - top)
        self.create_line(pad, Y(0.0) if v0 < 0 < v1 else bot, w - pad, Y(0.0) if v0 < 0 < v1 else bot, fill="#d0d6dc")
        for i, m in enumerate(self._lines):
            col = self.KINDS[i % len(self.KINDS)]
            pts = []
            for u, v in zip(np.asarray(m["u"], dtype=float), np.asarray(m["profile"], dtype=float)):
                pts.extend((X(u), Y(v)))
            if len(pts) >= 4:
                self.create_line(*pts, fill=col, width=2)
            for key, color, dash in (("peak", self.PEAK_COLOR, None), ("centre", self.CENTRE_COLOR, (4, 3))):
                use = key == self._point
                x = X(float(m[key]))
                kw = {"fill": color, "width": 3 if use else 1}
                if dash:
                    kw["dash"] = dash
                self.create_line(x, top, x, bot, **kw)
            self.drawn += 1
        # the legend, outside the plot: the kinds, the two marks, and the one in use
        x = pad
        y = h - leg / 2.0 - 1
        from tkinter import font as tkfont
        try:
            f = tkfont.nametofont("TkDefaultFont")
        except tk.TclError:
            f = None
        items = [("kind %d (%d)" % (int(m["kind"]), int(m["n"])), self.KINDS[i % len(self.KINDS)], None)
                 for i, m in enumerate(self._lines)]
        items += [("peak top", self.PEAK_COLOR, None), ("centre", self.CENTRE_COLOR, (4, 3))]
        for text, color, dash in items:
            if f is not None and x + 24 + f.measure(text) > w - pad:
                break
            kw = {"fill": color, "width": 3 if text.startswith(("peak", "centre")) and
                  text.split(" ")[0] == ("peak" if self._point == "peak" else "centre") else 2}
            if dash:
                kw["dash"] = dash
            self.create_line(x, y, x + 16, y, **kw)
            t = self.create_text(x + 20, y, text=text, anchor="w", fill="#3c4b5c")
            bb = self.bbox(t)
            x = (bb[2] if bb else x + 60) + 10


class ColorBar(tk.Canvas):
    """The colour scale of the markers (viridis, semlab.plot's), with its ends and the feature's name; outside the
    image (D-47). Its height is fixed: it is there, empty, before a feature is shown (D-55)."""

    def __init__(self, master: Any, height: int = 30, **kw: Any) -> None:
        kw.setdefault("background", "#ffffff")
        kw.setdefault("highlightthickness", 0)
        kw.setdefault("borderwidth", 0)
        tk.Canvas.__init__(self, master, height=height, width=120, **kw)
        self._range = None          # type: Optional[tuple]
        self._title = ""
        self._note = ""
        self.bind("<Configure>", lambda e=None: self.draw(), add="+")

    def set_range(self, title: str, lo: Optional[float], hi: Optional[float], note: str = "") -> None:
        self._title = title or ""
        self._range = None if lo is None or hi is None else (float(lo), float(hi))
        self._note = note or ""
        self.draw()

    def page_state(self) -> Dict[str, Any]:
        return {"title": self._title, "range": self._range, "note": self._note}

    def draw(self) -> None:
        try:
            self.delete("all")
            w, h = self.winfo_width(), self.winfo_height()
        except tk.TclError:
            return
        if w < 20 or h < 8:
            return
        if self._range is None:
            if self._note:
                self.create_text(4, h / 2, text=self._note, anchor="w", fill="#6b7785")
            return
        import numpy as np
        from semlab.plot.palette import sequential_rgb
        n = 48
        x0, x1 = 4, max(40, w // 2)
        cols = sequential_rgb(np.linspace(0.0, 1.0, n), 0.0, 1.0)
        step = (x1 - x0) / float(n)
        for i in range(n):
            self.create_rectangle(x0 + i * step, 3, x0 + (i + 1) * step + 1, h // 2, fill=_hex(cols[i]), width=0)
        lo, hi = self._range
        self.create_text(x0, h // 2 + 1, text="%.4g" % lo, anchor="nw", fill="#3c4b5c")
        self.create_text(x1, h // 2 + 1, text="%.4g" % hi, anchor="ne", fill="#3c4b5c")
        from tkinter import font as tkfont
        room = w - x1 - 10
        text = self._title
        try:
            f = tkfont.nametofont("TkDefaultFont")
            while text and f.measure(text) > room:
                text = text[:-2] + "…" if len(text) > 2 else ""
        except tk.TclError:
            pass
        self.create_text(x1 + 8, h / 2, text=text, anchor="w", fill="#3c4b5c")
