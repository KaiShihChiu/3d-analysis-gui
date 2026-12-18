"""An image as the main object of a window goes wrong in four ways: it is drawn as one canvas item
per pixel or per mark and a 2,000 x 2,000 picture with 5,000 points takes seconds to pan; a mark
drawn in screen coordinates drifts off its pixel when the picture is zoomed; a message or a read-out
changes the picture's room; and nobody can say where on the picture the pointer is. An ImageView
keeps one picture area of a fixed size, draws the part of the image that is in view as ONE image
(through the kit's raster path), keeps every mark in image coordinates, and has its states in the
same room.

    view = ImageView(parent, variant="profiles")
    view.grid(row=0, column=0, sticky="nsew")
    view.set_state("busy", "Reading the image...")
    view.set_image(array)                              # 2-D (grey), (h, w, 3) colour, a PIL image
    view.set_points([(120, 80, "found"), (300, 44, "not found"), (45, 60, "chosen")])
    view.set_rois({"top": (10, 10, 200, 120)})         # a named rectangle
    view.set_lines([(0, 0, 100, 100)])
    view.set_peaks(x=[120, 300], y=[80])               # ticks on the profile strips
    view.set_tool("roi", on_roi=self.new_roi)          # the user draws rectangles

Image coordinates: the pixel (x, y) is the one at column x and row y of the array. A point at
(x, y) is the CENTRE of that pixel; a rectangle (x0, y0, x1, y1) covers the slice [y0:y1, x0:x1]
(the edges lie between pixels), as numpy writes it; a line is drawn between two points. Marks are
kept in these coordinates and placed again on every change of the view, so they stay on their pixel
under any zoom and pan (`to_canvas`, `to_image`).

The view. Zoom 1 is "fit": the whole image with its aspect kept, centred. The wheel zooms about the
pointer (up to 64 screen pixels per image pixel), a drag pans, Return-free keys do the same (+ - 0
and the arrows). Every change asks for one draw at the next idle moment, so a burst of wheel events
is one draw; a draw costs by the size of the picture area, not by the size of the image or the
number of marks (`last_draw_ms` in `test_state()`; 2,000 x 2,000 pixels and 5,000 points draw in
a few tens of milliseconds).

How it draws. With numpy the part in view is sampled out of an 8-bit copy of the image, the points
are stamped into it with the kit's marker shapes (`tkkit.plot.raster.marker_offsets`) and it is
shown as one photo (`photo_from_rgb`: Pillow when installed, Tk's own PPM reader otherwise). Without
numpy but with Pillow the sample is Pillow's own (an affine transform with nearest sampling) and
the points are canvas items (at most `ITEM_POINTS` of those in view; the rest are left out and
`test_state()["points_shown"]` says so). Without either, a 2-D list of numbers is sampled at no more
than `PURE_SAMPLES` places and shown enlarged (blocks of `sample_step` screen pixels: a mark may then
lie that many pixels off its pixel), only grey, the profiles are made from a sample of the
rows, and the image is read through `prepare` which is meant for a job. What is lost without numpy
is speed and sharpness, never correctness of the marks' coordinates.

`prepare(image)` makes everything that costs (the 8-bit copy, the profiles) from any thread with no
Tk: above about a million pixels call it in a job and give the result to `set_image`.

Strips (variant "profiles"): the mean of the image along x under the picture and along y beside it,
as steps one source pixel wide, aligned to the picture's pixels at any zoom, with a tick for each
position of `set_peaks`. Their room exists in the variant from the start.

States, all in the same room: "empty" (no image: words over the picture area), "busy" (words over
it while nothing is loaded; over a loaded image only the read-out says so), "loaded", "error" (the
words in the error colour). `set_state` and `set_image` change the box of nothing.

Variants: "plain" (the picture and its read-out line), "profiles" (with the two strips).
"""
import math
import time
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.widgets.emptystate import EmptyState
from tkkit.widgets.fixedlabel import FixedLabel

STATES = ("empty", "busy", "loaded", "error")
POINT_STATES = ("found", "not found", "chosen")
TOOLS = ("pan", "roi")
MAX_SCALE = 64.0           # the most screen pixels one image pixel is shown with
ZOOM_STEP = 1.25           # one wheel notch
ITEM_POINTS = 800          # points drawn as canvas items (without numpy) in view, at most
MAX_ITEMS = 2000           # lines and rectangles drawn, at most
PURE_SAMPLES = 90000       # places sampled for a draw without numpy and without Pillow
PURE_CELLS = 250000        # cells read for a profile without numpy
DRAG_PX = 3                # a press that moved less than this is a click
SHAPES = {"found": "circle", "not found": "cross", "chosen": "ringed"}
BG = "header"              # the colour of the picture area behind the image


# ------------------------------------------------------------------------- what may be missing

def _numpy():
    """numpy, or None when it is not installed (the kit's switch `tkkit.plot._num.FORCE_PURE` is read)."""
    try:
        from tkkit.plot import _num
        return _num.numpy_or_none()
    except ImportError:
        pass
    try:
        import numpy
        return numpy
    except Exception:  # noqa: BLE001 - a broken install counts as none
        return None


def _pillow():
    """(PIL.Image, PIL.ImageDraw, PIL.ImageTk), or None when Pillow is not installed."""
    try:
        from tkkit.plot import _num
        return _num.pillow_or_none()
    except ImportError:
        pass
    try:
        from PIL import Image, ImageDraw, ImageTk
        return Image, ImageDraw, ImageTk
    except Exception:  # noqa: BLE001
        return None


def _offsets(shape, r):
    """The pixel offsets a marker covers: the kit's `marker_offsets`, and a plain disc or cross
    when the charts are not importable."""
    try:
        from tkkit.plot.raster import marker_offsets
        return marker_offsets(shape, r)
    except ImportError:
        R = int(math.ceil(r))
        out = [(dx, dy) for dy in range(-R, R + 1) for dx in range(-R, R + 1)
               if (shape != "cross" and dx * dx + dy * dy <= r * r + 0.35) or
               (shape == "cross" and (abs(dx) == abs(dy)) and abs(dx) <= r)]
        return out or [(0, 0)]


def _photo(widget, w, h, data):
    """A Tk photo of RGB bytes: the kit's `photo_from_rgb`, else Tk's own PPM reader."""
    try:
        from tkkit.plot.raster import photo_from_rgb
        return photo_from_rgb(widget, w, h, data)
    except ImportError:
        return tk.PhotoImage(master=widget, data=b"P6 %d %d 255\n" % (int(w), int(h)) + data, format="ppm")


def _rgb(color):
    h = color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _fmt(v):
    """A value as the read-out says it: whole numbers with thousands separated, others to four digits."""
    if hasattr(v, "tolist"):
        v = v.tolist()
    if isinstance(v, (tuple, list)):
        return ", ".join(_fmt(x) for x in v)
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if f != f:
        return "nan"
    return "{:,}".format(int(f)) if f == int(f) and abs(f) < 1e15 else "%.4g" % f


# ------------------------------------------------------------------------------------ the image

class Prepared(object):
    """An image made ready to show: the 8-bit copy the view samples, the mean along x and along y,
    and the way to read a value. Plain data, no Tk: made in a job and pickled back if need be.

    `kind` is "numpy", "pillow" or "pure" (what it was made with); `exact_profiles` is False when
    the profiles come from a sample of the pixels (pure) or from 8-bit values (pillow)."""

    def __init__(self, kind, width, height, channels, lo, hi, data, raw, mean_x, mean_y, exact_profiles):
        self.kind, self.width, self.height, self.channels = kind, int(width), int(height), int(channels)
        self.lo, self.hi = lo, hi
        self.data = data
        self.raw = raw
        self.mean_x, self.mean_y = mean_x, mean_y
        self.exact_profiles = bool(exact_profiles)

    @property
    def pixels(self):
        return self.width * self.height

    def value_text(self, x, y):
        """The value at pixel (x, y) as the read-out says it; "" outside the image."""
        if not (0 <= x < self.width and 0 <= y < self.height):
            return ""
        if self.kind == "pillow":
            return _fmt(self.raw.getpixel((int(x), int(y))))
        if self.kind == "pure":
            return _fmt(self.raw[int(y)][int(x)])
        return _fmt(self.raw[int(y), int(x)])


def prepare(image, vmin=None, vmax=None):
    """Everything an ImageView needs from `image`, made once and from any thread: a 2-D array or
    nested sequence (grey, scaled from `vmin` to `vmax`, by default the least and the greatest
    value), an (h, w, 3 or 4) array or a Pillow image (colour). NaN shows as the least. Raises
    ValueError for what is no image."""
    np = _numpy()
    pil = _pillow()
    is_pil = pil is not None and isinstance(image, pil[0].Image)
    if np is not None:
        return _prepare_numpy(np, image, is_pil, vmin, vmax)
    if is_pil:
        return _prepare_pillow(image, vmin, vmax)
    return _prepare_pure(image, vmin, vmax)


def _span(lo, hi):
    lo, hi = float(lo), float(hi)
    if not (hi > lo):
        hi = lo + 1.0
    return lo, hi


def _prepare_numpy(np, image, is_pil, vmin, vmax):
    if is_pil:
        image = np.asarray(image.convert("L" if image.mode in ("L", "1", "P") else "RGB"))
    arr = np.asarray(image)
    if arr.ndim == 3 and arr.shape[2] == 1:
        arr = arr[:, :, 0]
    if arr.ndim not in (2, 3) or (arr.ndim == 3 and arr.shape[2] not in (3, 4)) or arr.size == 0:
        raise ValueError("an image is a 2-D array or an (h, w, 3 or 4) array, not shape %r" % (arr.shape,))
    h, w = arr.shape[:2]
    colour = arr.ndim == 3
    body = arr[:, :, :3] if colour else arr
    if body.dtype == np.uint8 and vmin is None and vmax is None:
        lo, hi, data = 0.0, 255.0, body
    else:
        if vmin is None or vmax is None:
            finite = body if body.dtype.kind in "biu" else body[np.isfinite(body)]
            if not finite.size:
                lo, hi = _span(0.0, 1.0)
            else:
                lo, hi = _span(finite.min() if vmin is None else vmin, finite.max() if vmax is None else vmax)
        else:
            lo, hi = _span(vmin, vmax)
        scaled = (np.nan_to_num(body.astype(np.float32), nan=lo) - np.float32(lo)) * np.float32(255.0 / (hi - lo))
        data = np.clip(scaled, 0, 255).astype(np.uint8)
    data = np.ascontiguousarray(data)
    if colour:
        mean_x = body.mean(axis=(0, 2), dtype=np.float64)
        mean_y = body.mean(axis=(1, 2), dtype=np.float64)
    elif body.dtype.kind == "f":
        mean_x, mean_y = np.nanmean(body, axis=0), np.nanmean(body, axis=1)
    else:
        mean_x, mean_y = body.mean(axis=0, dtype=np.float64), body.mean(axis=1, dtype=np.float64)
    return Prepared("numpy", w, h, 3 if colour else 1, lo, hi, data, body,
                    np.nan_to_num(np.asarray(mean_x, dtype=np.float64)),
                    np.nan_to_num(np.asarray(mean_y, dtype=np.float64)), True)


def _prepare_pillow(img, vmin, vmax):
    mode = "L" if img.mode in ("L", "1", "P") else "RGB"
    img = img.convert(mode)
    w, h = img.size
    grey = img if mode == "L" else img.convert("L")
    Image = _pillow()[0]
    box = getattr(Image, "BOX", None) or Image.Resampling.BOX
    mean_x = list(grey.resize((w, 1), box).tobytes())
    mean_y = list(grey.resize((1, h), box).tobytes())
    return Prepared("pillow", w, h, 1 if mode == "L" else 3, 0.0, 255.0, img, img,
                    [float(v) for v in mean_x], [float(v) for v in mean_y], False)


def _prepare_pure(image, vmin, vmax):
    try:
        rows = [r if isinstance(r, (list, tuple)) else list(r) for r in image]
        h = len(rows)
        w = len(rows[0]) if h else 0
        if not h or not w or any(len(r) != w for r in rows) or isinstance(rows[0][0], (list, tuple)):
            raise ValueError
        lo_all, hi_all = min(map(min, rows)), max(map(max, rows))
    except (TypeError, ValueError):
        raise ValueError("without numpy an image is a 2-D list of equal rows of numbers (colour needs "
                         "numpy or a Pillow image)")
    lo, hi = _span(lo_all if vmin is None else vmin, hi_all if vmax is None else vmax)
    sr = max(1, int(math.ceil(math.sqrt(w * h / float(PURE_CELLS)))))      # a sample of rows and columns
    sc = sr
    srows = rows[::sr]
    mean_x = []
    for j in range(w):
        col = [r[j] for r in srows]
        mean_x.append(sum(col) / float(len(col)))
    mean_y = [sum(r[::sc]) / float(len(r[::sc])) for r in rows]
    return Prepared("pure", w, h, 1, lo, hi, rows, rows, mean_x, mean_y, sr == 1)


# ------------------------------------------------------------------------------------ the widget

class ImageView(ttk.Frame):
    """A picture area of fixed size with the image in view, marks in image coordinates, optional
    profile strips, a pointer read-out and the four states in one room.

    Guarantee: `set_state`, `set_image`, `set_points`, zoom and pan change the box of no widget (the
    picture area, the strips and the read-out keep their place and size); every mark is placed from
    its image coordinates on every draw, so it is where its pixel is under any zoom and pan; a draw
    is one image and costs by the area, not by the marks.

    Variants: "plain", "profiles".
    """

    VARIANTS = ("plain", "profiles")
    STATES = STATES

    def __init__(self, parent, variant="plain", size=None, tool="pan", on_roi=None, on=None, **kw):
        if variant not in self.VARIANTS:
            raise ValueError("ImageView variant %r is not one of %s" % (variant, ", ".join(self.VARIANTS)))
        self._on = on if on is not None else theme.surface_of(parent)
        kw.setdefault("style", theme.frame_style(self._on))
        super(ImageView, self).__init__(parent, **kw)
        t = theme
        self.variant = variant
        self.on_roi = on_roi
        self.state_name = "empty"
        self.state_text = ""
        self.keep_frame = False                 # a test keeps the last picture (`last_frame`)
        self.last_frame = None
        self.draw_count = 0
        self.last_draw_ms = 0.0
        self.sample_step = 1
        self.prepare_ms = 0.0
        self._stamp_count = 0
        self._prep = None
        self._zoom = 1.0
        self._center = (0.0, 0.0)
        self._view = (0.0, 0.0, 1.0)            # canvas x and y of the image's corner, and the scale
        self._fit = 1.0
        self._photo = None
        self._photo_item = None
        self._pending = None
        self._drag = None
        self._points = ([], [], [])
        self._rois = []                         # (name, (x0, y0, x1, y1))
        self._lines = []                        # (x0, y0, x1, y1, kind)
        self._peaks = ((), ())
        self._items = 0
        self._shown_points = 0
        self._readout = ""
        self._tool = "pan"
        self._ask = (t.P(size[0] if size else t.SIZE["image_w"]), t.P(size[1] if size else t.SIZE["image_h"]))
        strip = t.P(t.SIZE["strip"]) if variant == "profiles" else 0

        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        # the picture area has no ring of its own (Tk would shift every item by it): a frame behind
        # it, one border wide, shows the focus
        border = t.P(t.SIZE["border"])
        self.ring = tk.Frame(self, background=t.COLOR["border"], bd=0, highlightthickness=0)
        self.ring.grid(row=0, column=0, sticky="nsew")
        self.ring.columnconfigure(0, weight=1)
        self.ring.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self.ring, width=self._ask[0], height=self._ask[1], highlightthickness=0,
                                bd=0, background=t.COLOR[BG], takefocus=1)
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=border, pady=border)
        self.strip_x = self.strip_y = None
        if variant == "profiles":
            self.strip_x = tk.Canvas(self, height=strip, width=1, highlightthickness=0, bd=0,
                                     background=t.COLOR["panel"])
            self.strip_x.grid(row=1, column=0, sticky="ew", padx=border)
            self.strip_y = tk.Canvas(self, width=strip, height=1, highlightthickness=0, bd=0,
                                     background=t.COLOR["panel"])
            self.strip_y.grid(row=0, column=1, sticky="ns", pady=border)
        self.readout = FixedLabel(self, t.SIZE["readout_chars"], kind="muted", on=self._on)
        self.readout.grid(row=2, column=0, sticky="w", pady=(t.S("s"), 0))
        self.zoom_label = FixedLabel(self, 9, kind="muted", on=self._on, anchor="e")
        self.zoom_label.grid(row=2, column=1, sticky="e", pady=(t.S("s"), 0))
        self.empty = EmptyState(self.canvas, "No image yet", on="bg")
        self.empty.show("No image yet", "", "muted")
        c = self.canvas
        c.bind("<FocusIn>", lambda e: self.ring.configure(background=theme.COLOR["accent"]), add="+")
        c.bind("<FocusOut>", lambda e: self.ring.configure(background=theme.COLOR["border"]), add="+")
        c.bind("<Configure>", lambda e: self.schedule(), add="+")
        c.bind("<Motion>", self._motion, add="+")
        c.bind("<Leave>", self._leave, add="+")
        c.bind("<MouseWheel>", self._wheel, add="+")
        c.bind("<Button-4>", lambda e: self.zoom_at(ZOOM_STEP, e.x, e.y), add="+")
        c.bind("<Button-5>", lambda e: self.zoom_at(1.0 / ZOOM_STEP, e.x, e.y), add="+")
        for press, motion, release, force in (("<ButtonPress-1>", "<B1-Motion>", "<ButtonRelease-1>", None),
                                              ("<ButtonPress-2>", "<B2-Motion>", "<ButtonRelease-2>", "pan"),
                                              ("<ButtonPress-3>", "<B3-Motion>", "<ButtonRelease-3>", "pan")):
            c.bind(press, lambda e, f=force: self._press(e, f), add="+")
            c.bind(motion, self._dragged, add="+")
            c.bind(release, self._released, add="+")
        for seq, dx, dy in (("<Left>", -1, 0), ("<Right>", 1, 0), ("<Up>", 0, -1), ("<Down>", 0, 1)):
            c.bind(seq, lambda e, a=dx, b=dy: self.pan_by(a * self._ask[0] // 10, b * self._ask[1] // 10), add="+")
        for seq in ("<plus>", "<equal>", "<KP_Add>"):
            c.bind(seq, lambda e: self.zoom_at(ZOOM_STEP), add="+")
        for seq in ("<minus>", "<KP_Subtract>"):
            c.bind(seq, lambda e: self.zoom_at(1.0 / ZOOM_STEP), add="+")
        c.bind("<Key-0>", lambda e: self.reset_view(), add="+")
        self.set_tool(tool, on_roi)
        self._set_zoom_text()

    # ------------------------------------------------------------------ state

    def set_state(self, state, text=None):
        """Show one of `STATES`; nothing moves. "empty" drops the image; "error" lies over it (a later
        "loaded" shows it again); "busy" says its words over the picture area while there is no
        image, and in the read-out line while there is one."""
        if state not in STATES:
            raise ValueError("ImageView state %r is not one of %s" % (state, ", ".join(STATES)))
        self.state_name, self.state_text = state, text or ""
        if state == "empty":
            self._prep = None
            self._points = ([], [], [])
        self._say("")
        self._cover()
        self.schedule()

    def _cover(self):
        state, text = self.state_name, self.state_text
        if state == "error":
            self.empty.show(text or "Could not show the image", "", "error")
        elif state == "empty" or self._prep is None:
            self.empty.show(text or ("Loading..." if state == "busy" else "No image yet"), "",
                            "muted")
        elif state == "busy":
            self.empty.hide()
            self._say(text or "Updating...", "busy")
        else:
            self.empty.hide()

    def _say(self, text, kind="muted"):
        self._readout = text
        self.readout.set(text, kind=kind)

    # ------------------------------------------------------------------ the image

    def set_image(self, image, vmin=None, vmax=None):
        """Show an image (see `prepare`), or a `Prepared` made in a job. The view is reset to fit.
        The state becomes "loaded"."""
        t0 = time.perf_counter()
        prep = image if isinstance(image, Prepared) else prepare(image, vmin, vmax)
        self.prepare_ms = (time.perf_counter() - t0) * 1000.0
        self._prep = prep
        self._zoom = 1.0
        self._center = (prep.width / 2.0, prep.height / 2.0)
        self.state_name, self.state_text = "loaded", ""
        self._cover()
        self._say("")
        self.schedule()
        return prep

    @property
    def image_size(self):
        """(width, height) of the image shown, or None."""
        return None if self._prep is None else (self._prep.width, self._prep.height)

    @property
    def zoom(self):
        """1.0 is fit; 4.0 shows four times larger."""
        return self._zoom

    def reset_view(self):
        """Back to fit."""
        self._zoom = 1.0
        if self._prep is not None:
            self._center = (self._prep.width / 2.0, self._prep.height / 2.0)
        self.schedule()

    # ------------------------------------------------------------------ marks

    def set_points(self, points):
        """The points: (x, y) or (x, y, state) with the state one of `POINT_STATES` (default
        "found"). Colour and shape tell the state: found is a green dot, not found a red cross,
        chosen an accent ring."""
        xs, ys, st = [], [], []
        for p in points:
            state = p[2] if len(p) > 2 else "found"
            if state not in POINT_STATES:
                raise ValueError("a point's state is one of %s, not %r" % (", ".join(POINT_STATES), state))
            xs.append(float(p[0]))
            ys.append(float(p[1]))
            st.append(POINT_STATES.index(state))
        np = _numpy()
        self._points = (np.asarray(xs, dtype=np.float64), np.asarray(ys, dtype=np.float64),
                        np.asarray(st, dtype=np.uint8)) if np is not None else (xs, ys, st)
        self.schedule()

    def set_rois(self, rois):
        """The named rectangles: {name: (x0, y0, x1, y1)} or [(name, box)]; a box covers the slice
        [y0:y1, x0:x1]."""
        items = rois.items() if hasattr(rois, "items") else rois
        self._rois = [(str(n), tuple(float(v) for v in box)) for n, box in items]
        self.schedule()

    def add_roi(self, name, box):
        """Add or replace one named rectangle."""
        self._rois = [r for r in self._rois if r[0] != name] + [(str(name), tuple(float(v) for v in box))]
        self.schedule()

    def remove_roi(self, name):
        self._rois = [r for r in self._rois if r[0] != name]
        self.schedule()

    @property
    def rois(self):
        """[(name, (x0, y0, x1, y1))]"""
        return list(self._rois)

    def set_lines(self, lines):
        """Lines between two points: (x0, y0, x1, y1) or (x0, y0, x1, y1, kind) with the kind a
        message kind (the colour): info, ok, warn, error, busy."""
        self._lines = [tuple(float(v) for v in ln[:4]) + ((ln[4] if len(ln) > 4 else "busy"),) for ln in lines]
        self.schedule()

    def set_peaks(self, x=(), y=()):
        """Ticks on the profile strips at these positions (image coordinates: x along the picture's
        width, y along its height). Kept in the plain variant too, and not drawn."""
        self._peaks = (tuple(float(v) for v in x), tuple(float(v) for v in y))
        self.schedule()

    def clear_overlays(self):
        """Take every mark away."""
        self._points = ([], [], [])
        self._rois, self._lines, self._peaks = [], [], ((), ())
        self.schedule()

    # ------------------------------------------------------------------ the tool and the pointer

    def set_tool(self, tool, on_roi=None):
        """"pan" (a drag moves the picture) or "roi" (a drag draws a rectangle: `on_roi(name, box)`
        is called and the rectangle is kept unless it returns False). The middle and right buttons
        always pan."""
        if tool not in TOOLS:
            raise ValueError("a tool is one of %s, not %r" % (", ".join(TOOLS), tool))
        self._tool = tool
        if on_roi is not None:
            self.on_roi = on_roi
        self.canvas.configure(cursor="crosshair" if tool == "roi" else "fleur")

    @property
    def tool(self):
        return self._tool

    def to_canvas(self, x, y):
        """The picture-area pixel of the centre of image pixel (x, y)."""
        x0, y0, s = self._view
        return x0 + (x + 0.5) * s, y0 + (y + 0.5) * s

    def to_image(self, cx, cy):
        """The image position (pixel centres at whole numbers) under a picture-area pixel."""
        x0, y0, s = self._view
        return (cx - x0) / s - 0.5, (cy - y0) / s - 0.5

    def pixel_at(self, cx, cy):
        """(column, row) of the image pixel under a picture-area pixel, or None outside the image."""
        if self._prep is None:
            return None
        x0, y0, s = self._view
        ix, iy = int(math.floor((cx - x0) / s)), int(math.floor((cy - y0) / s))
        if 0 <= ix < self._prep.width and 0 <= iy < self._prep.height:
            return ix, iy
        return None

    def readout_for(self, cx, cy):
        """The text the read-out shows for a pointer at a picture-area pixel."""
        at = self.pixel_at(cx, cy)
        if at is None:
            return ""
        value = self._prep.value_text(*at)
        return "x %s  y %s  value %s" % ("{:,}".format(at[0]), "{:,}".format(at[1]), value)

    def point_at(self, cx, cy, tolerance=None):
        """Index of the nearest point within `tolerance` screen pixels of a picture-area pixel
        (default: the marker's radius), or None."""
        xs, ys, _st = self._points
        if not len(xs):
            return None
        tol = tolerance if tolerance is not None else theme.P(theme.SIZE["marker"]) + 1
        x0, y0, s = self._view
        best, at = tol * tol + 1.0, None
        np = _numpy()
        if np is not None and hasattr(xs, "dtype"):
            d = (x0 + (xs + 0.5) * s - cx) ** 2 + (y0 + (ys + 0.5) * s - cy) ** 2
            k = int(d.argmin())
            return k if d[k] <= tol * tol else None
        for k in range(len(xs)):
            d = (x0 + (xs[k] + 0.5) * s - cx) ** 2 + (y0 + (ys[k] + 0.5) * s - cy) ** 2
            if d < best:
                best, at = d, k
        return at if best <= tol * tol else None

    def _motion(self, event):
        text = self.readout_for(event.x, event.y)
        if text != self._readout and self.state_name != "busy":
            self._say(text)

    def _leave(self, event=None):
        if self.state_name != "busy" and self._readout:
            self._say("")

    def _wheel(self, event):
        steps = event.delta / 120.0
        self.zoom_at(ZOOM_STEP ** steps, event.x, event.y)

    def _press(self, event, force=None):
        self.canvas.focus_set()
        tool = force or self._tool
        self._drag = {"tool": tool, "x": event.x, "y": event.y, "center": self._center, "moved": 0,
                      "box": None}

    def _dragged(self, event):
        d = self._drag
        if d is None or self._prep is None:
            return
        d["moved"] = max(d["moved"], abs(event.x - d["x"]), abs(event.y - d["y"]))
        s = self._view[2]
        if d["tool"] == "pan":
            self._center = (d["center"][0] - (event.x - d["x"]) / s, d["center"][1] - (event.y - d["y"]) / s)
            self.schedule()
        elif d["moved"] >= DRAG_PX:
            d["box"] = self._roi_box(d["x"], d["y"], event.x, event.y)
            self.schedule()

    def _released(self, event):
        d, self._drag = self._drag, None
        if d is None or d["tool"] != "roi" or d["moved"] < DRAG_PX or self._prep is None:
            return
        self.draw_roi(d["x"], d["y"], event.x, event.y)

    def _roi_box(self, ax, ay, bx, by):
        x0, y0, s = self._view
        w, h = self._prep.width, self._prep.height
        u0, u1 = sorted(((ax - x0) / s, (bx - x0) / s))
        v0, v1 = sorted(((ay - y0) / s, (by - y0) / s))
        return (max(0, int(round(u0))), max(0, int(round(v0))), min(w, int(round(u1))), min(h, int(round(v1))))

    def draw_roi(self, ax, ay, bx, by):
        """What a drag from one picture-area pixel to another does in the "roi" tool: a rectangle on
        the pixel edges, named "ROI n", given to `on_roi(name, box)`. Returns (name, box), or None
        when it has no area or `on_roi` returned False."""
        if self._prep is None:
            return None
        box = self._roi_box(ax, ay, bx, by)
        if box[2] <= box[0] or box[3] <= box[1]:
            return None
        n, names = 1, set(r[0] for r in self._rois)
        while "ROI %d" % n in names:
            n += 1
        name = "ROI %d" % n
        if self.on_roi is not None and self.on_roi(name, box) is False:
            self.schedule()
            return None
        self._rois.append((name, tuple(float(v) for v in box)))
        self.schedule()
        return name, box

    # ------------------------------------------------------------------ zoom and pan

    def zoom_at(self, factor, cx=None, cy=None):
        """Zoom by `factor` about a picture-area pixel (default: the middle); the image point under
        it stays under it. Zoom stays between 1 (fit) and `MAX_SCALE` screen pixels per image pixel."""
        if self._prep is None:
            return self._zoom
        self._apply_view()
        cw, ch = self._area()
        cx = cw / 2.0 if cx is None else cx
        cy = ch / 2.0 if cy is None else cy
        x0, y0, s = self._view
        u, v = (cx - x0) / s, (cy - y0) / s
        top = max(1.0, MAX_SCALE / self._fit)
        zoom = min(top, max(1.0, self._zoom * factor))
        s2 = self._fit * zoom
        self._zoom = zoom
        self._center = (u - (cx - cw / 2.0) / s2, v - (cy - ch / 2.0) / s2)
        self.schedule()
        return zoom

    def pan_by(self, dx, dy):
        """Move the picture by screen pixels (the image follows the pointer: positive dx shows more
        of the image's right side)."""
        if self._prep is None:
            return
        s = self._view[2]
        self._center = (self._center[0] + dx / s, self._center[1] + dy / s)
        self.schedule()

    def _area(self):
        """The picture area's size in pixels (what it asks, until it is laid out)."""
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w <= 1 or h <= 1:
            return self._ask[0], self._ask[1]
        return w, h

    def _apply_view(self):
        """Fit, clamp the centre and set the view (corner and scale) for the area now."""
        prep = self._prep
        cw, ch = self._area()
        iw, ih = prep.width, prep.height
        self._fit = fit = min(cw / float(iw), ch / float(ih))
        zoom = min(max(1.0, self._zoom), max(1.0, MAX_SCALE / fit))
        self._zoom = zoom
        s = fit * zoom
        cx, cy = self._center
        hw, hh = cw / (2.0 * s), ch / (2.0 * s)
        cx = iw / 2.0 if iw <= 2 * hw else min(max(cx, hw), iw - hw)
        cy = ih / 2.0 if ih <= 2 * hh else min(max(cy, hh), ih - hh)
        self._center = (cx, cy)
        self._view = (cw / 2.0 - cx * s, ch / 2.0 - cy * s, s)

    # ------------------------------------------------------------------ drawing

    def schedule(self):
        """Draw once at the next idle moment, however often this is called before."""
        if self._pending is None:
            self._pending = self.after_idle(self._idle)

    def _idle(self):
        self._pending = None
        self.redraw()

    def redraw(self):
        """Draw now; returns the time it took in ms."""
        t0 = time.perf_counter()
        c = self.canvas
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except (tk.TclError, ValueError):
                pass
            self._pending = None
        c.delete("all")
        self._photo, self._photo_item, self._items, self._shown_points = None, None, 0, 0
        for strip in (self.strip_x, self.strip_y):
            if strip is not None:
                strip.delete("all")
        self._set_zoom_text()
        if self._prep is not None and self.state_name != "error":
            self._apply_view()
            self._draw_image()
            self._draw_marks()
            self._draw_strips()
        self.draw_count += 1
        self.last_draw_ms = (time.perf_counter() - t0) * 1000.0
        return self.last_draw_ms

    def _set_zoom_text(self):
        text = "" if self._prep is None else ("fit" if self._zoom <= 1.0001 else "x%.3g" % self._zoom)
        if text != getattr(self, "_zoom_text", None):
            self._zoom_text = text
            self.zoom_label.set(text)

    def _box(self):
        """The part of the picture area the image covers, in picture-area pixels: (x0, x1, y0, y1)."""
        x0, y0, s = self._view
        cw, ch = self._area()
        prep = self._prep
        return (max(0, int(math.floor(x0 + 1e-6))), min(cw, int(math.ceil(x0 + prep.width * s - 1e-6))),
                max(0, int(math.floor(y0 + 1e-6))), min(ch, int(math.ceil(y0 + prep.height * s - 1e-6))))

    def _draw_image(self):
        prep = self._prep
        x0, y0, s = self._view
        bx0, bx1, by0, by1 = self._box()
        bw, bh = bx1 - bx0, by1 - by0
        if bw <= 0 or bh <= 0:
            return
        self.sample_step = 1
        np = _numpy()
        if np is not None and prep.kind == "numpy":
            data = self._sample_numpy(np, prep, x0, y0, s, bx0, bx1, by0, by1)
            photo = _photo(self.canvas, bw, bh, data)
            self._shown_points = self._stamp_count
        elif prep.kind in ("numpy", "pillow") and _pillow() is not None:
            photo, data = self._sample_pillow(prep, x0, y0, s, bx0, by0, bw, bh)
        else:
            photo, data = self._sample_pure(prep, x0, y0, s, bx0, bx1, by0, by1)
        self._photo = photo
        if self.keep_frame:
            self.last_frame = {"rgb": data, "size": (bw, bh), "origin": (bx0, by0), "step": self.sample_step}
        self._photo_item = self.canvas.create_image(bx0, by0, image=photo, anchor="nw")

    def _sample_numpy(self, np, prep, x0, y0, s, bx0, bx1, by0, by1):
        bw, bh = bx1 - bx0, by1 - by0
        ix = np.clip(np.floor((np.arange(bx0, bx1) + 0.5 - x0) / s).astype(np.int64), 0, prep.width - 1)
        iy = np.clip(np.floor((np.arange(by0, by1) + 0.5 - y0) / s).astype(np.int64), 0, prep.height - 1)
        sub = prep.data[iy[:, None], ix[None, :]]
        if sub.ndim == 2:
            rgb = np.empty((bh, bw, 3), dtype=np.uint8)
            rgb[...] = sub[:, :, None]
        else:
            rgb = np.ascontiguousarray(sub)
        self._stamp_count = self._stamp(np, rgb, x0, y0, s, bx0, by0)
        return rgb.tobytes()

    def _stamp(self, np, rgb, x0, y0, s, bx0, by0):
        """The points, stamped into the picture; returns how many are in view."""
        xs, ys, st = self._points
        if not len(xs):
            return 0
        bh, bw = rgb.shape[:2]
        r = theme.P(theme.SIZE["marker"])
        px = np.rint(x0 + (xs + 0.5) * s - bx0).astype(np.int64)
        py = np.rint(y0 + (ys + 0.5) * s - by0).astype(np.int64)
        inside = (px >= -r - 1) & (px < bw + r + 1) & (py >= -r - 1) & (py < bh + r + 1)
        for code, state in enumerate(POINT_STATES):
            sel = inside & (st == code)
            if not sel.any():
                continue
            qx, qy = px[sel], py[sel]
            colour = np.asarray(_rgb(theme.COLOR[STYLE[state][0]]), dtype=np.uint8)
            for dx, dy in _offsets(SHAPES[state], r * STYLE[state][1]):
                ax, ay = qx + dx, qy + dy
                ok = (ax >= 0) & (ax < bw) & (ay >= 0) & (ay < bh)
                rgb[ay[ok], ax[ok]] = colour
        return int(inside.sum())

    def _sample_pillow(self, prep, x0, y0, s, bx0, by0, bw, bh):
        Image = _pillow()[0]
        img = prep.data if prep.kind == "pillow" else Image.fromarray(prep.data)
        affine = getattr(Image, "AFFINE", None) or Image.Transform.AFFINE
        nearest = getattr(Image, "NEAREST", None) or Image.Resampling.NEAREST
        out = img.transform((bw, bh), affine, (1.0 / s, 0, (bx0 - x0) / s, 0, 1.0 / s, (by0 - y0) / s),
                            nearest).convert("RGB")
        data = out.tobytes()
        return _photo(self.canvas, bw, bh, data), data

    def _sample_pure(self, prep, x0, y0, s, bx0, bx1, by0, by1):
        bw, bh = bx1 - bx0, by1 - by0
        k = max(1, int(math.ceil(math.sqrt(bw * bh / float(PURE_SAMPLES)))))
        self.sample_step = k
        gw, gh = int(math.ceil(bw / float(k))), int(math.ceil(bh / float(k)))
        xs = [min(prep.width - 1, max(0, int(math.floor((bx0 + i * k + k / 2.0 - x0) / s)))) for i in range(gw)]
        ys = [min(prep.height - 1, max(0, int(math.floor((by0 + j * k + k / 2.0 - y0) / s)))) for j in range(gh)]
        lo, mul = prep.lo, 255.0 / (prep.hi - prep.lo)
        pick = None
        if len(xs) > 1:
            from operator import itemgetter
            pick = itemgetter(*xs)
        out = bytearray()
        for j in ys:
            row = prep.data[j]
            vals = pick(row) if pick is not None else (row[xs[0]],)
            out += bytes([0 if v <= lo else (255 if v >= prep.hi else int((v - lo) * mul)) for v in vals])
        data = b"P5 %d %d 255\n" % (gw, gh) + bytes(out)
        photo = tk.PhotoImage(master=self.canvas, data=data, format="ppm")
        if k > 1:
            photo = photo.zoom(k, k)
        return photo, bytes(out)

    def _draw_marks(self):
        c = self.canvas
        t = theme
        x0, y0, s = self._view
        w = t.P(t.SIZE["overlay_w"])
        count = 0
        if _numpy() is None or self._prep.kind != "numpy":
            count += self._draw_point_items(c, x0, y0, s)
        gap = t.S("xs")
        for name, (a, b, e, f) in self._rois[:MAX_ITEMS]:
            ax, ay, bx, by = x0 + a * s, y0 + b * s, x0 + e * s, y0 + f * s
            c.create_rectangle(ax, ay, bx, by, outline=t.COLOR["warn"], width=w)
            count += 1
            label_w = theme.measure(name, "small") + 2 * gap
            if label_w <= bx - ax:                   # a name that does not fit the rectangle is left out
                c.create_rectangle(ax, ay, ax + label_w, ay + t.line_h("small") + gap, fill=t.COLOR["warn"],
                                   outline="")
                c.create_text(ax + gap, ay + gap // 2, text=name, anchor="nw", fill=t.COLOR["accent_text"],
                              font=t.FONT["small"])
                count += 2
        if self._drag is not None and self._drag.get("box"):
            a, b, e, f = self._drag["box"]
            c.create_rectangle(x0 + a * s, y0 + b * s, x0 + e * s, y0 + f * s, outline=t.COLOR["accent"],
                               width=w, dash=(4, 3))
            count += 1
        for ln in self._lines[:MAX_ITEMS]:
            color = t.COLOR[ln[4]] if ln[4] in t.COLOR else t.kind_color(ln[4])
            c.create_line(x0 + (ln[0] + 0.5) * s, y0 + (ln[1] + 0.5) * s, x0 + (ln[2] + 0.5) * s,
                          y0 + (ln[3] + 0.5) * s, fill=color, width=w)
            count += 1
        self._items = count

    def _draw_point_items(self, c, x0, y0, s):
        """Without numpy: the points in view as canvas items, at most ITEM_POINTS of them."""
        xs, ys, st = self._points
        cw, ch = self._area()
        r = theme.P(theme.SIZE["marker"])
        view = []
        for k in range(len(xs)):
            px, py = x0 + (xs[k] + 0.5) * s, y0 + (ys[k] + 0.5) * s
            if -r <= px <= cw + r and -r <= py <= ch + r:
                view.append((px, py, st[k]))
        self._shown_points = len(view)
        if len(view) > ITEM_POINTS:
            step = int(math.ceil(len(view) / float(ITEM_POINTS)))
            view = view[::step]
        w = theme.P(theme.SIZE["overlay_w"])
        for px, py, code in view:
            state = POINT_STATES[code]
            color = theme.COLOR[STYLE[state][0]]
            rr = r * STYLE[state][1]
            if state == "found":
                c.create_oval(px - rr, py - rr, px + rr, py + rr, fill=color, outline="")
            elif state == "not found":
                c.create_line(px - rr, py - rr, px + rr, py + rr, fill=color, width=w)
                c.create_line(px - rr, py + rr, px + rr, py - rr, fill=color, width=w)
            else:
                c.create_oval(px - rr, py - rr, px + rr, py + rr, outline=color, width=w)
        return len(view) * 2

    # ------------------------------------------------------------------ the strips

    def _draw_strips(self):
        if self.strip_x is None:
            return
        prep = self._prep
        x0, y0, s = self._view
        t = theme
        bx0, bx1, by0, by1 = self._box()
        line = t.COLOR["accent"]
        w = 2 * t.P(t.SIZE["border"])
        m = t.S("s")
        sx, sy = self.strip_x, self.strip_y
        # along x, under the picture: one step per source column in view
        h = sx.winfo_height() if sx.winfo_height() > 1 else int(sx.cget("height"))
        ja, jb = max(0, int(math.floor((bx0 - x0) / s))), min(prep.width, int(math.ceil((bx1 - x0) / s)))
        pts = self._profile(prep.mean_x, ja, jb, x0, s, bx0, bx1)
        if pts:
            vals = [p[1] for p in pts]
            lo, hi = min(vals), max(vals)
            flat = []
            for px, v in pts:
                flat += [px, h - m - ((v - lo) / (hi - lo) if hi > lo else 0.5) * (h - 2 * m)]
            if len(flat) >= 4:
                sx.create_line(*flat, fill=line, width=w)
        for p in self._peaks[0]:
            px = x0 + (p + 0.5) * s
            if bx0 <= px <= bx1:
                sx.create_line(px, 0, px, h // 2, fill=t.COLOR["error"], width=w)
        # along y, beside it
        wd = sy.winfo_width() if sy.winfo_width() > 1 else int(sy.cget("width"))
        ia, ib = max(0, int(math.floor((by0 - y0) / s))), min(prep.height, int(math.ceil((by1 - y0) / s)))
        pts = self._profile(prep.mean_y, ia, ib, y0, s, by0, by1)
        if pts:
            vals = [p[1] for p in pts]
            lo, hi = min(vals), max(vals)
            flat = []
            for py, v in pts:
                flat += [m + ((v - lo) / (hi - lo) if hi > lo else 0.5) * (wd - 2 * m), py]
            if len(flat) >= 4:
                sy.create_line(*flat, fill=line, width=w)
        for p in self._peaks[1]:
            py = y0 + (p + 0.5) * s
            if by0 <= py <= by1:
                sy.create_line(0, py, wd // 2, py, fill=t.COLOR["error"], width=w)

    def _profile(self, values, a, b, origin, s, lo_px, hi_px):
        """The profile as [(canvas position, value)] over source indices [a, b): steps one source
        pixel wide when a pixel is at least one screen pixel, else one point per screen pixel."""
        if b <= a:
            return []
        out = []
        if s >= 1.0:
            for j in range(a, b):
                left = max(lo_px, origin + j * s)
                right = min(hi_px, origin + (j + 1) * s)
                v = float(values[j])
                out.append((left, v))
                out.append((right, v))
            return out
        np = _numpy()
        if np is not None and hasattr(values, "dtype"):
            cs = np.concatenate(([0.0], np.cumsum(values)))
            k = np.arange(lo_px, hi_px)
            ia = np.clip(np.floor((k - origin) / s).astype(np.int64), 0, len(values) - 1)
            ib = np.clip(np.floor((k + 1 - origin) / s).astype(np.int64), 0, len(values))
            n = np.maximum(ib - ia, 1)
            means = (cs[np.minimum(ia + n, len(values))] - cs[ia]) / n
            return [(float(p) + 0.5, float(v)) for p, v in zip(k, means)]
        for p in range(int(lo_px), int(hi_px)):
            j = min(len(values) - 1, max(0, int(math.floor((p + 0.5 - origin) / s))))
            out.append((p + 0.5, float(values[j])))
        return out

    # ------------------------------------------------------------------ for tests

    def item_boxes(self):
        """The canvas boxes of every item of the picture area, [(type, coords)], for a test of where
        the marks lie (the image's own item included)."""
        c = self.canvas
        return [(c.type(i), tuple(c.coords(i))) for i in c.find_all()]

    def destroy(self):
        """Cancel the pending draw, then destroy the widget."""
        if self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except (tk.TclError, ValueError):
                pass
            self._pending = None
        super(ImageView, self).destroy()

    def test_state(self):
        """{"variant", "state", "text", "image" (width, height or None), "backend", "zoom", "scale"
        (screen pixels per image pixel), "corner" (the picture-area pixel of the image's top left),
        "center", "tool", "points", "points_shown" (in view), "rois" (names), "lines", "peaks"
        (x count, y count), "draw_count", "last_draw_ms", "sample_step", "exact_profiles",
        "readout", "empty_shown", "area" (the picture area's size), "req_size"}. Constant cost."""
        prep = self._prep
        return {
            "variant": self.variant,
            "state": self.state_name,
            "text": self.state_text,
            "image": None if prep is None else (prep.width, prep.height),
            "backend": None if prep is None else prep.kind,
            "zoom": self._zoom,
            "scale": self._view[2],
            "corner": (self._view[0], self._view[1]),
            "center": self._center,
            "tool": self._tool,
            "points": len(self._points[0]),
            "points_shown": self._shown_points,
            "rois": [n for n, _b in self._rois],
            "lines": len(self._lines),
            "peaks": (len(self._peaks[0]), len(self._peaks[1])),
            "draw_count": self.draw_count,
            "last_draw_ms": self.last_draw_ms,
            "sample_step": self.sample_step,
            "exact_profiles": None if prep is None else prep.exact_profiles,
            "readout": self._readout,
            "empty_shown": self.empty.shown,
            "area": (self.canvas.winfo_width(), self.canvas.winfo_height()),
            "req_size": (self.winfo_reqwidth(), self.winfo_reqheight()),
        }

    def probe_widgets(self):
        """picture, strips (profiles), readout, zoom, the view itself."""
        out = {"view": self, "picture": self.canvas, "readout": self.readout, "zoom_label": self.zoom_label}
        if self.strip_x is not None:
            out["strip_x"], out["strip_y"] = self.strip_x, self.strip_y
        return out


# (colour token, size factor) of each state of a point
STYLE = {"found": ("ok", 1.0), "not found": ("error", 1.0), "chosen": ("accent", 1.4)}
