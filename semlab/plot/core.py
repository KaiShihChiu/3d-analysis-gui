"""`Chart`, the base of every widget: layout, axes, ticks, the empty, message and busy states, zoom,
pan, hover, select, debounced resize and PNG export.

Every widget draws through a *painter*: `_CanvasPainter` makes canvas items, `_PilPainter` draws the
same marks with Pillow at `scale` times the size, so `export_png` shows exactly what the screen shows
without a screenshot. Coordinates given to a painter are always canvas pixels.
"""
import collections
import contextlib
import math
import sys
import tkinter as tk
import tkinter.font as tkfont
from typing import Any, Callable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageTk

from ._tklook import TkLookPainter
from .palette import rgb_rows_to_hex, scale_stops
from .ticks import format_tick, nice_ticks, tick_step, whole_ticks

BG = "#ffffff"
TEXT = "#262626"
MUTED = "#6b6b6b"
AXIS = "#8c8c8c"
GRID = "#ebebeb"
ACCENT = "#0072B2"
HILITE = "#111111"
ERROR = "#b3261e"

TITLE_PX = 14
LABEL_PX = 12
TICK_PX = 11
MIN_PLOT = 40     # reference pixels: a plot narrower or lower than this says "Too small"
TOO_SMALL_TEXT = "Too small"
COLORBAR_TITLE_MAX = 120    # reference pixels the colour bar's title may take of the layout
SMALL_PX = 11

# What a chart's last render showed on its canvas (`Chart.shown`, E-317): one of these in `what`.
SHOWN_NONE = "none"            # nothing rendered yet (before the first render)
SHOWN_DATA = "data"            # the plot with its marks
SHOWN_TOO_SMALL = "too small"  # "Too small" in place of the plot
SHOWN_EMPTY = "empty"          # the empty text (`set_empty_message`, "No data"; may be "")
SHOWN_MESSAGE = "message"      # `show_message(text, "info")`
SHOWN_ERROR = "error"          # `show_message(text, "error")`
# ... and one of these in `title`
TITLE_NONE = ""                # no title set
TITLE_WHOLE = "whole"          # drawn whole
TITLE_CUT = "cut"              # drawn, cut at a word with "..." (`truncate_words`)
TITLE_LEFT_OUT = "left out"    # set, but not drawn: no room for its first word

# What a chart draws outside its plot rectangle (`Shown.outside`) or leaves out for lack of room
# (`Shown.left_out`), W5-plot-outside (D-47): the plot area holds the data only.
OUT_LEGEND = "legend"              # the legend (right of the plot, or under it on a narrow canvas)
OUT_LEGEND_ENTRIES = "legend entries"   # left out: some entries ("+N more") or the names cut short
OUT_CAPTION = "caption"            # a statistics line under the plot (the annotation of a scatter)
OUT_COLORBAR = "colour bar"
OUT_LABELS = "labels"              # names that point at places: rows, columns, structures (TEM)
OUT_MARKER = "marker label"        # the text of a histogram's marker line, above the frame
OUT_NOTE = "note"                  # a note: the image view's zoom, the "1-12 of 30" scroll hint

Shown = collections.namedtuple("Shown", "what text title size k pending outside left_out")
Shown.__doc__ = """What a chart's last render showed (`Chart.shown`).
what: SHOWN_DATA, SHOWN_TOO_SMALL, SHOWN_EMPTY, SHOWN_MESSAGE, SHOWN_ERROR or SHOWN_NONE.
text: the centre text drawn ("Too small", the empty text, the message); "" with data.
title: TITLE_WHOLE, TITLE_CUT, TITLE_LEFT_OUT, or TITLE_NONE when no title is set.
size: (w, h) of the canvas it rendered at; k: the factor it drew at (`drawn_scale()`).
pending: a render is asked for and has not run yet (inside `batch()`, the resize debounce, the
first idle draw, a factor change waiting for the chart to be shown): the rest is the last render's.
outside: what was drawn outside the plot rectangle, a tuple of OUT_* names in drawing order
(OUT_LEGEND, OUT_CAPTION, OUT_COLORBAR, OUT_LABELS, OUT_MARKER, OUT_NOTE); () without a plot.
left_out: what was not drawn for lack of room, a tuple of OUT_* names: OUT_LEGEND_ENTRIES (some
entries as "+N more", or the legend made narrower or one row), OUT_LEGEND, OUT_CAPTION,
OUT_LABELS (the structure names of an aligned series), OUT_MARKER, OUT_NOTE. With "Too small" it
names everything that gave way before the chart said so."""

# The kind of every canvas item, as a tag "kind:<name>" (W5-plot-outside): a test asks the tags
# which items lie inside the plot rectangle. Inside it only `PLOT_KINDS` may lie.
KIND_DATA = "data"          # the marks of the data (points, bars, lines, cells, an image)
KIND_GRID = "grid"          # grid lines, and the die map's row and column guides with their leaders
KIND_AXIS = "axis"          # axis lines, ticks, tick labels, axis titles, a zero line
KIND_RESULT = "result"      # a line that is itself a result: a fit, the identity line, a marker
KIND_SELECT = "select"      # the mark of the current selection (tag 'overlay')
KIND_VALUE = "value"        # a mark's own value written on it or at its end (a bar, a cell, a die)
KIND_MASK = "mask"          # the background rectangles that hide what marks drew past the plot
KIND_TITLE = "title"
KIND_LEGEND = "legend"
KIND_CAPTION = "caption"
KIND_COLORBAR = "colorbar"
KIND_LABEL = "label"        # names at the frame: rows, columns, structures; a marker's text
KIND_NOTE = "note"          # scroll hints, the zoom of the image view, the share column
KIND_MESSAGE = "message"    # the centre text: "Too small", the empty text, a message
KIND_BUSY = "busy"
KIND_TIP = "tip"
KIND_DECOR = "decor"        # anything else a widget draws in `_draw_decor` (outside the plot)
PLOT_KINDS = (KIND_DATA, KIND_GRID, KIND_AXIS, KIND_RESULT, KIND_SELECT, KIND_VALUE)
"""The kinds an item inside the plot rectangle may have (contracts 3.1, D-47); the hover tip and a
drag band are drawn over the plot while the user points or drags, and are not part of a render."""


@contextlib.contextmanager
def drawing(p, kind: str):
    """A block in which painter `p` gives its canvas items the kind `kind` (a painter without kinds,
    such as the point image's, draws as it is)."""
    set_kind = getattr(p, "set_kind", None)
    if set_kind is None:
        yield p
        return
    old = p.kind
    set_kind(kind)
    try:
        yield p
    finally:
        set_kind(old)

MARKERS = ("circle", "diamond", "ring")
"""The point shapes (`ScatterChart.set_data(marker=)`), by code: 0 a filled disc, 1 a hollow diamond,
2 a hollow ring, both in the point's colour."""
DIAMOND_SIZE = 1.35
"""A diamond's half diagonal per disc radius: a hollow diamond of the disc's radius reads smaller."""
MARK_STROKE = 1.3
"""The outline of a hollow mark, reference pixels (times the factor)."""
_DRAW_ORDER = (0, 2, 1)     # discs first, the hollow marks over them, so a ring or diamond stays seen


RASTER_ABOVE = 4000
"""A widget that would create more marks than this draws them into one Pillow image."""

POINTS_VECTOR_MAX = 1000
"""Point marks are canvas ovals up to this many visible points and one raster above. Lower than
`RASTER_ABOVE` on purpose: Tk *paints* an outlined oval in about 0.034 ms and a plain one in about
0.016 ms, so 3,900 outlined ovals cost 134 ms on screen (224 ms with a line across them) against 27 ms
for a raster of 5,000 points. 1,500 outlined ovals took 133 ms under the load of four other agents
(W2b): the limit went down to 1,000 and outlines to `OUTLINE_MAX`."""

OUTLINE_MAX = 300
"""Ovals get a white outline (which separates touching points) only up to this many."""

SUPERSAMPLE_BELOW = 30000
"""A raster of fewer visible points is drawn at twice the size and reduced, so its discs are smooth."""

STAMP_BUDGET = 3000000
"""Points x disc area (pixels stamped) a raster may cost; caps the disc radius of very many points at
large factors (200,000 points: 2.2 px). The reference size and the 900 by 600 timing size stay below."""

TK_LOOK = sys.platform == "win32"
"""A canvas image that stands for canvas items draws them as Tk draws them on Windows (`_tklook`):
Tk there turns a dash list into one of two GDI styles, which `_PilPainter` (the PNG's drawing)
does not imitate. Elsewhere Tk draws dashes as asked, and `_PilPainter` draws the image."""

_GDI_FAILURE_SAID = False
"""A point image that GDI could not draw is said once per process on stderr (`_say_gdi_failure`)."""


def _say_gdi_failure(err) -> None:
    global _GDI_FAILURE_SAID
    if _GDI_FAILURE_SAID:
        return
    _GDI_FAILURE_SAID = True
    try:
        sys.stderr.write("semlab.plot: the points' image could not be drawn with GDI (%s); the points are "
                         "drawn as canvas ovals instead (same look, slower tab switch). Each render tries "
                         "GDI again; this is said once.\n" % (err,))
    except Exception:  # noqa: BLE001  no stderr (pythonw): the chart still draws
        pass

HIT_PX = 8.0
MIN_SIZE = 40
RESIZE_DEBOUNCE_MS = 30


# ------------------------------------------------------------------- the size of what is drawn (D-17)
# Every size below that is not data geometry (fonts, radii, widths, offsets, margins) is written for
# a chart at REFERENCE_SIZE and multiplied by the chart's factor `_k` when it is drawn. Painters apply
# it to text sizes and line widths themselves; widgets multiply their offsets and radii by `p.k`.

REFERENCE_SIZE = (480, 320)
SCALE_STEPS = (0.8, 0.9, 1.0, 1.15, 1.3, 1.5, 1.75, 2.0, 2.5)
AUTO_MAX = 1.8
USER_MIN, USER_MAX = 0.5, 3.0
COMBINED_MAX = 2.5     # user x auto stops here unless the user factor alone is larger

_SCALE = {"user": 1.0, "auto": True}
_CHARTS = []    # weak references to every Chart, for a change of the process setting


def round_factor(f: float) -> float:
    """`f` rounded to a step of 0.05 (and never below 0.05)."""
    return max(0.05, round(float(f) * 20.0) / 20.0)


def auto_factor(width: int, height: int) -> float:
    """clamp(sqrt(min(w / 480, h / 320)), 1.0, 1.8): 1.0 at the reference size, 1.73 at 1,440 by 960."""
    rw, rh = REFERENCE_SIZE
    m = min(max(0.0, float(width)) / rw, max(0.0, float(height)) / rh)
    return min(AUTO_MAX, max(1.0, math.sqrt(m)))


def combined_factor(user: float, auto: float) -> float:
    """min(user x auto, max(user, COMBINED_MAX)): auto never pushes past 2.5 on its own (contracts 3.1)."""
    return min(user * auto, max(user, COMBINED_MAX))


def set_plot_scale(factor: float) -> None:
    """The user's factor for every chart of the process (0.5 to 3.0); mapped charts redraw."""
    f = float(factor)
    if not math.isfinite(f):
        return
    _SCALE["user"] = min(USER_MAX, max(USER_MIN, f))
    _notify_charts()


def get_plot_scale() -> float:
    return _SCALE["user"]


def set_auto_scale(enabled: bool) -> None:
    """Charts grow what they draw with their own size (default True); mapped charts redraw."""
    _SCALE["auto"] = bool(enabled)
    _notify_charts()


def get_auto_scale() -> bool:
    return _SCALE["auto"]


def _notify_charts():
    alive = []
    for ref in _CHARTS:
        c = ref()
        if c is None:
            continue
        alive.append(ref)
        try:
            c._scale_changed()
        except tk.TclError:
            pass
    _CHARTS[:] = alive


def fmt_value(v, digits: int = 4) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if not math.isfinite(f):
        return "NaN" if f != f else ("inf" if f > 0 else "-inf")
    s = ("{:.%dg}" % digits).format(f)
    if s == "-0":
        s = "0"
    return s


def pad_range(lo: float, hi: float, frac: float = 0.05) -> Tuple[float, float]:
    lo, hi = float(lo), float(hi)
    if not (math.isfinite(lo) and math.isfinite(hi)):
        return 0.0, 1.0
    if hi < lo:
        lo, hi = hi, lo
    span = hi - lo
    if span <= 0:
        d = abs(lo) * 0.1 or 1.0
        return lo - d, hi + d
    return lo - span * frac, hi + span * frac


def _outside_parens(head: str) -> str:
    """`head` without an unclosed parenthesis at its end: "TEM (rig" -> "TEM"; a cut text never
    ends inside a parenthesis, where "(rig..." reads as a word of its own."""
    depth, cut = 0, None
    for i, ch in enumerate(head):
        if ch == "(":
            if depth == 0:
                cut = i
            depth += 1
        elif ch == ")" and depth:
            depth -= 1
    if depth:
        head = head[:cut]
    return head.rstrip(" ,;:(-")


def truncate_text(p, s: str, max_w: float, size: int = TICK_PX, bold: bool = False) -> str:
    """`s` cut at its end with an ellipsis so that it fits `max_w` pixels (tick and legend names);
    never inside a parenthesis ("die 7..." rather than "die 7 (cu...")."""
    if max_w <= 0:
        return ""
    if p.text_width(s, size, bold) <= max_w:
        return s
    lo, hi = 0, len(s)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if p.text_width(s[:mid] + "...", size, bold) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    head = s[:lo]
    if head.count("(") > head.count(")"):
        head = _outside_parens(head)
    return head + "..." if head else ""


def truncate_middle(p, s: str, max_w: float, size: int = TICK_PX) -> str:
    """`s` cut in the middle ("IMG_Topogr...homogeneity") so that it fits `max_w` pixels: feature
    names and wafer names share their beginnings and differ at the end, so both ends are kept (a
    third of the kept characters from the start, two thirds from the end). The one middle cut:
    heat map column names (R-30) and legend names (W7-plot-lines-markers, the whole in a tooltip);
    never a title."""
    if max_w <= 0:
        return ""
    if p.text_width(s, size) <= max_w:
        return s
    lo, hi = 0, len(s) - 1
    best = ""
    while lo <= hi:                       # binary search on the number of kept characters
        keep = (lo + hi) // 2
        head = keep // 3
        cand = s[:head] + "..." + s[len(s) - (keep - head):] if keep > 0 else "..."
        if p.text_width(cand, size) <= max_w:
            best, lo = cand, keep + 1
        else:
            hi = keep - 1
    return best


def truncate_words(p, s: str, max_w: float, size: int = TICK_PX, bold: bool = False) -> str:
    """The one rule for titles (the chart title, both axis titles, the colour bar's title): `s`
    whole when it fits `max_w` pixels, else cut at a word end with an ellipsis ("Predicted..." for
    "Predicted (nm)", "Predicted against TEM..." rather than "Predicted against TEM (S..."), else,
    when not even its first word fits, nothing. Never cut inside a word or a parenthesis, never in
    the middle (contracts 3.3)."""
    if max_w <= 0:
        return ""
    if p.text_width(s, size, bold) <= max_w:
        return s
    words = s.split(" ")
    for n in range(len(words) - 1, 0, -1):
        head = " ".join(words[:n]).rstrip(" ,;:(-")
        if head.count("(") > head.count(")"):
            continue        # never end inside a parenthesis: "(S..." reads as a word of its own
        if head and p.text_width(head + "...", size, bold) <= max_w:
            return head + "..."
    return ""


def annotation_fields(text: str) -> List[str]:
    """The fields of an annotation line: parts set apart by two or more spaces or a " | "."""
    import re
    return [f for f in re.split(r"\s{2,}|\s+\|\s+", str(text).strip()) if f]


def fit_annotation(p, text: str, max_w: float) -> List[str]:
    """The lines of an annotation that fit `max_w` pixels: each line keeps its leading fields and
    drops the last ones until it fits (fields joined again by three spaces); a line whose first
    field alone does not fit is left out. Nothing is cut inside a field."""
    out = []
    for line in str(text).split("\n"):
        if p.text_width(line, LABEL_PX) <= max_w:
            out.append(line)
            continue
        fields = annotation_fields(line)
        while fields and p.text_width("   ".join(fields), LABEL_PX) > max_w:
            fields.pop()
        if fields:
            out.append("   ".join(fields))
    return out


def natural_key(s: str):
    import re
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(s))]


# --------------------------------------------------------------------------------------------- fonts

_PIL_FONTS = {}
_UI_FAMILY = {}

UI_FAMILIES = ("Segoe UI", "Arial", "DejaVu Sans", "Liberation Sans", "Helvetica")
"""The interface family (Segoe UI on Windows, as semlab.ui.theme) and its fallbacks, in order; the
Pillow export loads the same faces (`_pil_font`)."""


def one_value(values, vmin=None, vmax=None) -> bool:
    """True when `values` hold exactly one distinct finite value and no colour limits were given: a
    colour bar would show a single tick and say nothing."""
    if vmin is not None or vmax is not None:
        return False
    a = np.asarray(values, dtype=float).ravel()
    f = a[np.isfinite(a)]
    return bool(len(f)) and float(f.min()) == float(f.max())


def ui_family(widget) -> str:
    """The family chart text is drawn in: the first of `UI_FAMILIES` Tk has installed, else the family
    TkDefaultFont resolves to. Always a real installed family: a name Tk cannot resolve (a named font
    such as "TkDefaultFont" given as a family) silently falls back to a serif face on Windows."""
    interp = str(widget.tk)
    fam = _UI_FAMILY.get(interp)
    if fam is None:
        try:
            installed = set(tkfont.families(widget))
        except tk.TclError:
            installed = set()
        fam = next((f for f in UI_FAMILIES if f in installed), None)
        if fam is None:
            try:
                fam = tkfont.Font(root=widget, name="TkDefaultFont", exists=True).actual("family")
            except tk.TclError:
                fam = "Helvetica"
        _UI_FAMILY[interp] = fam
    return fam


def _pil_font(px: int, bold: bool):
    key = (px, bold)
    f = _PIL_FONTS.get(key)
    if f is not None:
        return f
    names = (["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"] if bold
             else ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"])
    for name in names:
        try:
            f = ImageFont.truetype(name, px)
            break
        except (OSError, IOError):
            f = None
    if f is None:
        try:
            f = ImageFont.load_default(size=px)  # Pillow >= 10.1
        except TypeError:
            f = ImageFont.load_default()
    _PIL_FONTS[key] = f
    return f


# ------------------------------------------------------------------------------------------ painters

class _Painter:
    """Coordinates are canvas pixels. `k` is the chart's size factor: the painter applies it to text
    sizes, line and outline widths, dashes and arrow heads; radii and offsets are the caller's."""
    is_canvas = False
    scale = 1
    k = 1.0
    kind = KIND_DATA
    grid_px = ((), ())  # pixel columns and rows of the grid, for opaque rasters to paint in

    def set_kind(self, kind: str) -> None:
        """The kind of what is drawn next (`drawing`); the canvas painter tags its items with it."""
        self.kind = kind

    def fs(self, size) -> int:
        """The font pixel size of a reference size."""
        return max(1, int(round(size * self.k)))

    def text_width(self, s: str, size: int = TICK_PX, bold: bool = False) -> float:
        raise NotImplementedError

    def text_height(self, size: int = TICK_PX) -> float:
        return self.fs(size) * 1.35

    def hollow(self, xs, ys, r, colors: Sequence[str], shape: str, width: float = MARK_STROKE):
        """Hollow marks in their own colours: "ring" (radius `r`) or "diamond" (half diagonal
        `r` x DIAMOND_SIZE); `width` is a reference width (times k)."""
        d = r * DIAMOND_SIZE
        for x, y, c in zip(xs, ys, colors):
            if shape == "ring":
                self.oval(x, y, r, fill="", outline=c, width=width)
            else:
                self.line([x, y - d, x + d, y, x, y + d, x - d, y, x, y - d], c, width, capstyle="round")


    def marks(self, xs, ys, shape, r, color, filled=True, edge=BG, stroke=1.6):
        """Symbols of half extent `r` (pixels, already times k) at (xs, ys): `shape` in SYMBOLS.
        Filled ones carry a thin `edge` outline so marks lying on one another stay apart; hollow
        ones are a `stroke` (reference width, times k) outline in `color`; a cross is two strokes."""
        for x, y in zip(xs, ys):
            if shape == "cross":
                d = r * 0.9
                self.line([x - d, y - d, x + d, y + d], color, stroke * 1.15, capstyle="butt")
                self.line([x - d, y + d, x + d, y - d], color, stroke * 1.15, capstyle="butt")
            elif shape == "square":
                if filled:
                    self.rect(x - r, y - r, x + r, y + r, fill=color, outline=edge, width=0.8)
                else:
                    self.rect(x - r, y - r, x + r, y + r, fill="", outline=color, width=stroke)
            elif shape == "diamond":
                d = r * 1.25
                if filled:
                    self.polygon([x, y - d, x + d, y, x, y + d, x - d, y], color, edge)
                else:
                    self.line([x, y - d, x + d, y, x, y + d, x - d, y, x, y - d], color, stroke,
                              capstyle="round")
            elif filled:
                self.oval(x, y, r, fill=color, outline=edge, width=0.8)
            else:
                self.oval(x, y, r, fill="", outline=color, width=stroke)


SYMBOLS = ("circle", "square", "cross", "diamond")   # the `marker` kinds of a line series


class _CanvasPainter(_Painter):
    """Draws onto a `Chart` as canvas items, all carrying `tag` when given."""
    is_canvas = True

    def __init__(self, canvas: "Chart", tag: str = "content", kind: str = KIND_DATA):
        self.c = canvas
        self.k = canvas._k
        self._call = canvas.tk.call
        self._path = canvas._w
        self._base = tag
        self.set_kind(kind)

    def set_kind(self, kind):
        # every item carries the painter's tag ('content', 'overlay', 'tip', 'busy') and its kind
        self.kind = kind
        self.tag = (self._base, "kind:" + kind)
        self._tagstr = self._base + " kind:" + kind

    def text_width(self, s, size=TICK_PX, bold=False):
        return self.c._text_width(s, self.fs(size), bold)

    def text_height(self, size=TICK_PX):
        return self.c._text_height(self.fs(size))

    def line(self, coords, color, width=1.0, dash=False, arrow=False, capstyle="round"):
        if len(coords) < 4:
            return
        k = self.k
        kw = {"fill": color, "width": width * k, "tags": self.tag, "capstyle": capstyle}
        if dash:
            kw["dash"] = (max(1, int(round(4 * k))), max(1, int(round(3 * k))))
        if arrow:
            kw["arrow"] = "last"
            kw["arrowshape"] = (10 * k, 12 * k, 4 * k)
        self.c.create_line(*coords, **kw)

    def rect(self, x0, y0, x1, y1, fill="", outline="", width=1.0):
        self.c.create_rectangle(x0, y0, x1, y1, fill=fill, outline=outline,
                                width=width * self.k if outline else 0, tags=self.tag)

    def oval(self, cx, cy, r, fill="", outline="", width=1.0):
        self.c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fill, outline=outline,
                           width=width * self.k if outline else 0, tags=self.tag)

    def ovals(self, xs, ys, r, fills: Sequence[str], outline="", width=1.0):
        call, path, tag = self._call, self._path, self._tagstr
        w = width * self.k if outline else 0
        for x, y, f in zip(xs, ys, fills):
            call(path, "create", "oval", x - r, y - r, x + r, y + r, "-fill", f, "-outline", outline,
                 "-width", w, "-tags", tag)

    def rects(self, boxes, fills: Sequence[str], outline="", width=1.0):
        call, path, tag = self._call, self._path, self._tagstr
        w = width * self.k if outline else 0
        for (x0, y0, x1, y1), f in zip(boxes, fills):
            call(path, "create", "rectangle", x0, y0, x1, y1, "-fill", f, "-outline", outline,
                 "-width", w, "-tags", tag)

    def hollow(self, xs, ys, r, colors, shape, width=MARK_STROKE):
        call, path, tag = self._call, self._path, self._tagstr
        w = width * self.k
        if shape == "ring":
            for x, y, c in zip(xs, ys, colors):
                call(path, "create", "oval", x - r, y - r, x + r, y + r, "-fill", "", "-outline", c,
                     "-width", w, "-tags", tag)
            return
        d = r * DIAMOND_SIZE
        for x, y, c in zip(xs, ys, colors):
            call(path, "create", "polygon", x, y - d, x + d, y, x, y + d, x - d, y, "-fill", "",
                 "-outline", c, "-width", w, "-joinstyle", "miter", "-tags", tag)

    def polygon(self, coords, fill, outline=""):
        if len(coords) < 6:
            return
        self.c.create_polygon(*coords, fill=fill, outline=outline, tags=self.tag)

    def text(self, x, y, s, anchor="nw", color=TEXT, size=TICK_PX, bold=False, angle=0, wrap=None,
             justify="left"):
        kw = {"text": s, "anchor": anchor, "fill": color, "font": self.c._font(self.fs(size), bold),
              "tags": self.tag, "justify": justify}
        if angle:
            kw["angle"] = angle
        if wrap:
            kw["width"] = wrap
        return self.c.create_text(x, y, **kw)

    def raster(self, x0, y0, w, h, fn):
        img = fn(1)
        if img is None:
            return
        photo = ImageTk.PhotoImage(img, master=self.c)
        self.c._photos.append(photo)
        self.c.create_image(x0, y0, image=photo, anchor="nw", tags=self.tag)


class _PilPainter(_Painter):
    """Draws the same marks into a Pillow image at `scale` times the canvas size."""

    def __init__(self, width: int, height: int, scale: int = 2, bg: str = BG, k: float = 1.0):
        self.scale = max(1, int(scale))
        self.k = float(k)
        self.img = Image.new("RGB", (int(width * self.scale), int(height * self.scale)), bg)
        self.draw = ImageDraw.Draw(self.img)

    def _f(self, size, bold):
        return _pil_font(int(round(self.fs(size) * self.scale)), bold)

    def _raw_width(self, s, font):
        try:
            return self.draw.textlength(s, font=font)
        except AttributeError:  # Pillow < 8
            return font.getsize(s)[0]

    def text_width(self, s, size=TICK_PX, bold=False):
        return self._raw_width(s, self._f(size, bold)) / self.scale

    def text_height(self, size=TICK_PX):
        try:
            a, d = self._f(size, False).getmetrics()
            return (a + d) / self.scale
        except AttributeError:
            return self.fs(size) * 1.35

    def _xy(self, coords):
        s = self.scale
        return [float(v) * s for v in coords]

    def line(self, coords, color, width=1.0, dash=False, arrow=False, capstyle="round"):
        if len(coords) < 4:
            return
        s = self.scale
        k = self.k
        # never lighter than the canvas: Tk draws a pen of int(w k + 0.5) screen pixels (at least 1),
        # so a width Tk rounds up (1.5 at k 1.1: 2 px) is not rounded down by the export (3 of 6)
        wpx = max(1, int(round(width * k * s)), s * max(1, int(width * k + 0.5)))
        pts = self._xy(coords)
        if dash:
            segs = _dash_segments(pts, max(1, round(4 * k)) * s, max(1, round(3 * k)) * s)
            for seg in segs:
                self.draw.line(seg, fill=color, width=wpx)
        else:
            try:
                self.draw.line(pts, fill=color, width=wpx, joint="curve" if wpx > 2 else None)
            except TypeError:
                self.draw.line(pts, fill=color, width=wpx)
        if arrow:
            x1, y1, x0, y0 = pts[-2], pts[-1], pts[-4], pts[-3]
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy) or 1.0
            ux, uy = dx / ln, dy / ln
            back, half = 12 * k * s, 4.5 * k * s
            bx, by = x1 - ux * back, y1 - uy * back
            self.draw.polygon([(x1, y1), (bx - uy * half, by + ux * half), (bx + uy * half, by - ux * half)],
                              fill=color)

    def rect(self, x0, y0, x1, y1, fill="", outline="", width=1.0):
        s = self.scale
        a = [x0 * s, y0 * s, x1 * s, y1 * s]
        if a[2] < a[0]:
            a[0], a[2] = a[2], a[0]
        if a[3] < a[1]:
            a[1], a[3] = a[3], a[1]
        wpx = max(1, int(round(width * self.k * s)))
        self.draw.rectangle(a, fill=fill or None, outline=outline or None,
                            width=wpx if outline else 0)

    def oval(self, cx, cy, r, fill="", outline="", width=1.0):
        s = self.scale
        wpx = max(1, int(round(width * self.k * s)))
        self.draw.ellipse([(cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s], fill=fill or None,
                          outline=outline or None, width=wpx if outline else 0)

    def ovals(self, xs, ys, r, fills, outline="", width=1.0):
        for x, y, f in zip(xs, ys, fills):
            self.oval(x, y, r, f, outline, width)

    def rects(self, boxes, fills, outline="", width=1.0):
        for (x0, y0, x1, y1), f in zip(boxes, fills):
            self.rect(x0, y0, x1, y1, f, outline, width)

    def polygon(self, coords, fill, outline=""):
        if len(coords) < 6:
            return
        pts = self._xy(coords)
        self.draw.polygon(list(zip(pts[0::2], pts[1::2])), fill=fill, outline=outline or None)

    def text(self, x, y, s, anchor="nw", color=TEXT, size=TICK_PX, bold=False, angle=0, wrap=None,
             justify="left"):
        if not s:
            return
        font = self._f(size, bold)
        lines = str(s).split("\n")
        if wrap:
            lines = _wrap_lines(lines, lambda t: self._raw_width(t, font), wrap * self.scale)
        try:
            a, d = font.getmetrics()
            lh = a + d
        except AttributeError:
            lh = size * self.scale * 1.3
        tw = max(self._raw_width(t, font) for t in lines)
        th = lh * len(lines)
        if angle:
            # Tk rotates text about its positioning point: find where the anchor point of the
            # unrotated text lands in the rotated mask and put that point at (x, y)
            mask = Image.new("L", (int(math.ceil(tw)) + 2, int(math.ceil(th)) + 2), 0)
            md = ImageDraw.Draw(mask)
            for i, t in enumerate(lines):
                md.text((1, 1 + i * lh), t, fill=255, font=font)
            W, H = mask.size
            ox, oy = _anchor_offset(anchor, tw, th)
            rx, ry = 1 - ox - W / 2.0, 1 - oy - H / 2.0
            mask = mask.rotate(angle, expand=True, resample=Image.BICUBIC)
            a = math.radians(angle)
            u = mask.size[0] / 2.0 + rx * math.cos(a) + ry * math.sin(a)
            v = mask.size[1] / 2.0 - rx * math.sin(a) + ry * math.cos(a)
            cx, cy = x * self.scale, y * self.scale
            solid = Image.new("RGB", mask.size, color)
            self.img.paste(solid, (int(round(cx - u)), int(round(cy - v))), mask)
            return
        ox, oy = _anchor_offset(anchor, tw, th)
        X, Y = x * self.scale + ox, y * self.scale + oy
        for i, t in enumerate(lines):
            lw = self._raw_width(t, font)
            dx = 0.0
            if justify == "center":
                dx = (tw - lw) / 2
            elif justify == "right":
                dx = tw - lw
            self.draw.text((X + dx, Y + i * lh), t, fill=color, font=font)

    def raster(self, x0, y0, w, h, fn):
        img = fn(self.scale)
        if img is None:
            return
        pos = (int(round(x0 * self.scale)), int(round(y0 * self.scale)))
        if img.mode == "RGBA":
            self.img.paste(img, pos, img)
        else:
            self.img.paste(img.convert("RGB"), pos)


class _ShiftedPainter(_Painter):
    """Draws lines, ovals and rectangles through another painter with every coordinate moved by
    (-ox, -oy): canvas coordinates into an image that starts at (ox, oy) of the canvas."""

    def __init__(self, inner: _Painter, ox: float, oy: float):
        self.inner = inner
        self.ox, self.oy = ox, oy
        self.k = inner.k
        self.scale = inner.scale

    def text_width(self, s, size=TICK_PX, bold=False):
        return self.inner.text_width(s, size, bold)

    def line(self, coords, color, width=1.0, dash=False, arrow=False, capstyle="round"):
        ox, oy = self.ox, self.oy
        self.inner.line([v - (oy if i % 2 else ox) for i, v in enumerate(coords)], color, width, dash, arrow,
                        capstyle)

    def oval(self, cx, cy, r, fill="", outline="", width=1.0):
        self.inner.oval(cx - self.ox, cy - self.oy, r, fill, outline, width)

    def ovals(self, xs, ys, r, fills, outline="", width=1.0):
        self.inner.ovals([x - self.ox for x in xs], [y - self.oy for y in ys], r, fills, outline, width)

    def rect(self, x0, y0, x1, y1, fill="", outline="", width=1.0):
        self.inner.rect(x0 - self.ox, y0 - self.oy, x1 - self.ox, y1 - self.oy, fill, outline, width)


def _anchor_offset(anchor: str, w: float, h: float) -> Tuple[float, float]:
    ox = 0.0
    oy = 0.0
    if anchor in ("n", "s", "center"):
        ox = -w / 2
    elif "e" in anchor:
        ox = -w
    if anchor in ("w", "e", "center"):
        oy = -h / 2
    elif "s" in anchor:
        oy = -h
    return ox, oy


def _wrap_lines(lines, width_of, max_w):
    out = []
    for line in lines:
        words = line.split(" ")
        cur = ""
        for wd in words:
            t = wd if not cur else cur + " " + wd
            if width_of(t) <= max_w or not cur:
                cur = t
            else:
                out.append(cur)
                cur = wd
        out.append(cur)
    return out


def _dash_segments(pts, on, off):
    segs = []
    carry_on = True
    left = on
    for i in range(0, len(pts) - 2, 2):
        x0, y0, x1, y1 = pts[i], pts[i + 1], pts[i + 2], pts[i + 3]
        ln = math.hypot(x1 - x0, y1 - y0)
        pos = 0.0
        while pos < ln:
            step = min(left, ln - pos)
            if carry_on:
                t0, t1 = pos / ln, (pos + step) / ln
                segs.append([x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0, x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1])
            pos += step
            left -= step
            if left <= 1e-9:
                carry_on = not carry_on
                left = on if carry_on else off
    return segs


# ----------------------------------------------------------------------------------------- transform

class Transform:
    """Maps data coordinates to canvas pixels inside the plot rectangle."""

    def __init__(self, rect, view, y_down: bool = False):
        self.x0, self.y0, self.x1, self.y1 = [float(v) for v in rect]
        self.xlo, self.xhi, self.ylo, self.yhi = [float(v) for v in view]
        self.y_down = y_down
        self.sx = (self.x1 - self.x0) / ((self.xhi - self.xlo) or 1.0)
        self.sy = (self.y1 - self.y0) / ((self.yhi - self.ylo) or 1.0)

    @property
    def rect(self):
        return self.x0, self.y0, self.x1, self.y1

    @property
    def view(self):
        return self.xlo, self.xhi, self.ylo, self.yhi

    def px(self, x):
        return self.x0 + (x - self.xlo) * self.sx

    def py(self, y):
        if self.y_down:
            return self.y0 + (y - self.ylo) * self.sy
        return self.y1 - (y - self.ylo) * self.sy

    def dx(self, px):
        return self.xlo + (px - self.x0) / self.sx

    def dy(self, py):
        if self.y_down:
            return self.ylo + (py - self.y0) / self.sy
        return self.ylo + (self.y1 - py) / self.sy

    def inside(self, px, py, pad: float = 0.0) -> bool:
        return (self.x0 - pad <= px <= self.x1 + pad) and (self.y0 - pad <= py <= self.y1 + pad)


def square_rect(rect, align=(0.5, 0.0)):
    """The largest square in `rect` (x0, y0, x1, y1); `align` = the fractions of the free space put
    left of it and above it (0.5 centres it in the free direction)."""
    x0, y0, x1, y1 = rect
    side = min(x1 - x0, y1 - y0)
    fx = (x1 - x0 - side) * align[0]
    fy = (y1 - y0 - side) * align[1]
    return x0 + fx, y0 + fy, x0 + fx + side, y0 + fy + side


def title_shift(rect, full):
    """(dx, dy): how far the plot `rect` stands right of the left edge and above the bottom edge of
    the `full` rectangle the layout gave (both 0 when the plot fills it): the axis titles, placed for
    the full rectangle, move by these to stay beside their own axes."""
    if full is None:
        return 0.0, 0.0
    return max(0.0, rect[0] - full[0]), max(0.0, full[3] - rect[3])


def fit_equal_aspect(view, rect):
    """`view` widened on one axis so that one data unit is the same number of pixels on both."""
    xlo, xhi, ylo, yhi = view
    pw = max(1.0, rect[2] - rect[0])
    ph = max(1.0, rect[3] - rect[1])
    ux = (xhi - xlo) / pw
    uy = (yhi - ylo) / ph
    u = max(ux, uy)
    if u <= 0:
        return view
    cx, cy = (xlo + xhi) / 2, (ylo + yhi) / 2
    return cx - u * pw / 2, cx + u * pw / 2, cy - u * ph / 2, cy + u * ph / 2


# ------------------------------------------------------------------------------------- point layer

def disc_offsets(r: float) -> List[Tuple[int, int]]:
    R = int(math.ceil(r))
    out = []
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            if dx * dx + dy * dy <= r * r + 0.35:
                out.append((dx, dy))
    return out


def shape_offsets(code: int, r: float, stroke: float = 1.0) -> List[Tuple[int, int]]:
    """The pixel offsets a mark of shape `code` (MARKERS) and radius `r` covers in a raster: a disc,
    or the outline of a ring or a diamond `stroke` pixels wide (at least 1)."""
    if code == 0:
        return disc_offsets(r)
    t = max(1.0, float(stroke))
    if code == 2:
        inner = max(0.0, r - t)
        return [(dx, dy) for dx, dy in disc_offsets(r) if dx * dx + dy * dy > inner * inner - 0.35 or inner <= 0]
    d = r * DIAMOND_SIZE
    inner = d - t * math.sqrt(2.0)
    R = int(math.ceil(d))
    out = []
    for dy in range(-R, R + 1):
        for dx in range(-R, R + 1):
            m = abs(dx) + abs(dy)
            if m <= d + 0.35 and (inner <= 0 or m > inner - 0.35):
                out.append((dx, dy))
    return out


def _rgb32(color) -> int:
    from .palette import hex_to_rgb
    r, g, b = hex_to_rgb(color) if isinstance(color, str) else color
    return int(np.array([r, g, b, 255], dtype=np.uint8).view(np.uint32)[0])


def rasterize_points(w: int, h: int, px, py, rgb, r: float, bg: str = BG, grid_x=(), grid_y=(),
                     grid_color: str = GRID, grid_w: int = 1, shapes=None, stroke: float = 1.0,
                     hollow_r: Optional[float] = None) -> Image.Image:
    """An opaque RGB image `w` by `h`: the background, the grid lines at pixel columns `grid_x` and rows
    `grid_y`, and a filled disc of radius `r` per point (later points on top). `shapes`: a shape code
    per point (MARKERS; hollow marks of radius `hollow_r`, default `r`, `stroke` pixels wide), drawn
    discs first, then rings, then diamonds, each in the points' order.

    Opaque on purpose: Tk builds a clip region for every transparent run of a photo, which takes
    over a second for a sparse RGBA image of a plot, against about a millisecond for RGB."""
    big = max(r, hollow_r or 0.0) * DIAMOND_SIZE if shapes is not None else r
    R = int(math.ceil(big)) + 1
    W2, H2 = w + 2 * R, h + 2 * R
    buf = np.full(W2 * H2, _rgb32(bg), dtype=np.uint32)
    grid = buf.reshape(H2, W2)
    gcol = _rgb32(grid_color)
    for gx in grid_x:
        c = int(round(gx)) + R
        if R <= c < W2 - R:
            grid[R:H2 - R, c:c + grid_w] = gcol
    for gy in grid_y:
        c = int(round(gy)) + R
        if R <= c < H2 - R:
            grid[c:c + grid_w, R:W2 - R] = gcol
    qx = np.round(np.asarray(px, dtype=float)).astype(np.int64) + R
    qy = np.round(np.asarray(py, dtype=float)).astype(np.int64) + R
    keep = (qx >= R) & (qx < W2 - R) & (qy >= R) & (qy < H2 - R)
    if shapes is not None:
        shapes = np.asarray(shapes)
    if not keep.all():
        qx, qy, rgb = qx[keep], qy[keep], rgb[keep]
        if shapes is not None:
            shapes = shapes[keep]
    if len(qx):
        rgba = np.empty((len(qx), 4), dtype=np.uint8)
        rgba[:, :3] = rgb
        rgba[:, 3] = 255
        col = rgba.view(np.uint32).ravel()
        flat = qy * W2 + qx
        if shapes is None:
            for dx, dy in disc_offsets(r):
                buf[flat + (dy * W2 + dx)] = col
        else:
            for code in _DRAW_ORDER:
                sel = np.nonzero(shapes == code)[0]
                if not len(sel):
                    continue
                f, c = flat[sel], col[sel]
                for dx, dy in shape_offsets(code, r if code == 0 or hollow_r is None else hollow_r, stroke):
                    buf[f + (dy * W2 + dx)] = c
    arr = buf.view(np.uint8).reshape(H2, W2, 4)[R:R + h, R:R + w, :3]
    return Image.fromarray(np.ascontiguousarray(arr), "RGB")


def density_shade(px, py, rgb, w: float, h: float, cell: float = 4.0):
    """(colours, drawing order) for a raster of points at pixels (px, py) in a w by h area: each point's
    colour is shaded by how many points lie around it (a count over `cell`-pixel bins, smoothed over the
    3 by 3 neighbourhood): lighter when alone, darker where many overlap, in its own hue, so a dense
    cloud shows its structure instead of a solid mass. The order draws the densest last. With no
    overlap at all the colours come back unchanged and the order is None."""
    n = len(px)
    if n == 0:
        return rgb, None
    gw = max(1, int(math.ceil(w / cell)) + 1)
    gh = max(1, int(math.ceil(h / cell)) + 1)
    gx = np.clip((np.asarray(px) / cell).astype(np.int64), 0, gw - 1)
    gy = np.clip((np.asarray(py) / cell).astype(np.int64), 0, gh - 1)
    counts = np.bincount(gy * gw + gx, minlength=gw * gh).reshape(gh, gw)
    pad = np.pad(counts, 1)
    smooth = np.zeros_like(counts)
    for dy in (0, 1, 2):
        for dx in (0, 1, 2):
            smooth += pad[dy:dy + gh, dx:dx + gw]
    d = smooth[gy, gx]
    dmax = int(d.max())
    if dmax <= 1:
        return rgb, None
    t = (np.log(d) / math.log(dmax))[:, None]
    c = np.asarray(rgb, dtype=np.float32)
    light = c + (255.0 - c) * 0.55
    dark = c * 0.4
    out = np.clip(light * (1.0 - t) + dark * t, 0, 255).astype(np.uint8)
    return out, np.argsort(d, kind="stable")


class PointLayer:
    """Points in data coordinates with one colour each. Draws ovals up to `POINTS_VECTOR_MAX` visible
    points and one raster image above; finds the nearest point to a pixel in both cases."""

    def __init__(self):
        self.set(np.zeros(0), np.zeros(0), np.zeros((0, 3), np.uint8), np.zeros(0, np.int64))

    def set(self, x, y, rgb, index, shape=None):
        """`shape`: None (every point a filled disc) or a code per point (MARKERS)."""
        self.x = np.asarray(x, dtype=float)
        self.y = np.asarray(y, dtype=float)
        self.rgb = np.asarray(rgb, dtype=np.uint8).reshape(-1, 3)
        self.index = np.asarray(index, dtype=np.int64)
        self.shape = None
        if shape is not None:
            s = np.asarray(shape, dtype=np.uint8).ravel()
            self.shape = s if len(s) == len(self.x) and s.any() else None
        n_orig = int(self.index.max()) + 1 if len(self.index) else 0
        self.pos_of = np.full(n_orig, -1, dtype=np.int64)
        if n_orig:
            self.pos_of[self.index] = np.arange(len(self.index))
        self._vis = np.zeros(0, np.int64)
        self._px = np.zeros(0)
        self._py = np.zeros(0)
        self._k = 1.0
        self._r = 3.5
        self.rastered = False
        self.imaged = False

    def __len__(self):
        return len(self.x)

    def bounds(self):
        if not len(self.x):
            return None
        return float(self.x.min()), float(self.x.max()), float(self.y.min()), float(self.y.max())

    def visible(self, tr: Transform, pad: float):
        px = tr.px(self.x)
        py = tr.py(self.y)
        vis = np.nonzero((px >= tr.x0 - pad) & (px <= tr.x1 + pad) & (py >= tr.y0 - pad) & (py <= tr.y1 + pad))[0]
        return vis, px[vis], py[vis]

    def draw(self, p: _Painter, tr: Transform, r: float = 3.5, outline: str = BG, raster_r: float = 2.0,
             subset=None, shade: bool = False, r_max: Optional[float] = None,
             underlay: Optional[Callable[[_Painter], None]] = None, image_max: int = 0,
             underlay_box: Optional[Tuple[float, float, float, float]] = None):
        """`r` and `raster_r` are reference sizes, drawn times the painter's factor `p.k` (a rastered
        point covers round(k) pixels squared or more); `r_max` caps the drawn radius in pixels (half
        the distance between neighbours). `shade`: a raster shades by density (`density_shade`). Only
        for colours that name a group; never for colours that encode a value against a colour bar,
        which shading would falsify.

        `underlay(painter)` draws what lies under the points (lines only: `line`, `oval`, `rect`),
        before them; `underlay_box` (canvas x0, y0, x1, y1) holds all it draws, None: anywhere in
        the plot. `image_max`: on the canvas, up to this many visible points (and at most
        `POINTS_VECTOR_MAX`) are drawn as they are as ovals, but into one opaque image over the part
        of the plot they and the underlay take (`_draw_point_image`: the grid, the underlay and the
        ovals, at one pixel per canvas pixel) instead of one canvas item each: Tk then paints one
        image when the canvas is exposed (a tab switch) instead of every oval. The export draws
        them as ovals."""
        k = p.k
        r = r * k
        raster_r = max(raster_r * k, 0.5 * round(k))
        if r_max is not None:
            r = min(r, max(1.0, r_max))
            raster_r = min(raster_r, max(1.0, r_max))
        if p.is_canvas:
            self._k = k
            self._r = r
        vis, px, py = self.visible(tr, r)
        if subset is not None:
            keep = np.isin(vis, subset)
            vis, px, py = vis[keep], px[keep], py[keep]
        if p.is_canvas:
            self._vis, self._px, self._py = vis, px, py
            self.imaged = False
        shapes = self.shape[vis] if self.shape is not None else None
        if p.is_canvas and shapes is None and 0 < len(vis) <= min(image_max, POINTS_VECTOR_MAX):
            self.rastered = False
            self.imaged = True
            fills = rgb_rows_to_hex(self.rgb[vis])
            m = r + 2.0 * k + 2.0         # the oval, its outline and a pixel of rounding
            box = (float(px.min()) - m, float(py.min()) - m, float(px.max()) + m, float(py.max()) + m)
            if underlay is not None:
                u = underlay_box or tr.rect
                box = (min(box[0], u[0]), min(box[1], u[1]), max(box[2], u[2]), max(box[3], u[3]))
            if self._draw_point_image(p, tr, px.tolist(), py.tolist(), r, fills,
                                      outline if len(vis) <= OUTLINE_MAX else "", underlay, box):
                return
            # GDI failed (said once on stderr): the same points as canvas ovals, below, as with
            # image_max=0; the same pixels on the screen, only the tab switch paints more items
            self.imaged = False
        if underlay is not None:
            underlay(p)
        if len(vis) > POINTS_VECTOR_MAX:
            if p.is_canvas:
                self.rastered = True
            rgb, order = self.rgb[vis], None
            ss = 2 if len(vis) < SUPERSAMPLE_BELOW else 1
            # the stamping costs points x disc area: at a large factor 200,000 points would take 100
            # passes; a cloud that dense shows nothing more with larger discs, so the area is capped
            # (in screen pixels, the same for an export; the reference size never reaches the cap)
            cap = max(1.0, math.sqrt(STAMP_BUDGET / (math.pi * len(vis))) / ss)
            raster_r = min(raster_r, cap)
            if shade:   # density cells as fine as the discs (at least 3 px)
                rgb, order = density_shade(px - tr.x0, py - tr.y0, rgb, tr.x1 - tr.x0, tr.y1 - tr.y0,
                                           cell=max(3.0, 2.0 * raster_r))
            if order is not None:   # the densest drawn last, so a cluster's core shows
                px, py, rgb = px[order], py[order], rgb[order]
                if shapes is not None:
                    shapes = shapes[order]
            x0, y0 = tr.x0, tr.y0
            w, h = int(round(tr.x1 - tr.x0)), int(round(tr.y1 - tr.y0))
            gx, gy = p.grid_px
            # fewer points: discs as large as the vector ones; many: small, so density shows
            rr = min(r * 0.85, cap) if len(vis) < SUPERSAMPLE_BELOW else raster_r
            # a hollow mark smaller than this reads as a disc: rings and diamonds keep 2.5 k at least
            hr = max(rr, min(r, 2.5 * k))

            def fn(scale):
                m = scale * ss
                img = rasterize_points(int(w * m), int(h * m), (px - x0) * m, (py - y0) * m, rgb, rr * m,
                                       grid_x=[g * m for g in gx], grid_y=[g * m for g in gy],
                                       grid_w=max(1, int(round(scale * k))) * ss, shapes=shapes,
                                       stroke=max(1.0, round(MARK_STROKE * k * scale)) * ss, hollow_r=hr * m)
                if ss > 1:
                    img = img.resize((int(w * scale), int(h * scale)), Image.BOX)
                return img
            p.raster(x0, y0, w, h, fn)
        else:
            if p.is_canvas:
                self.rastered = False
            fills = rgb_rows_to_hex(self.rgb[vis])
            # an outline doubles Tk's paint of an oval: only small sets get one
            ol = outline if len(vis) <= OUTLINE_MAX else ""
            if shapes is None:
                p.ovals(px.tolist(), py.tolist(), r, fills, ol, 1.0)
                return
            for code in _DRAW_ORDER:
                sel = np.nonzero(shapes == code)[0]
                if not len(sel):
                    continue
                xs, ys, fs = px[sel].tolist(), py[sel].tolist(), [fills[i] for i in sel.tolist()]
                if code == 0:
                    p.ovals(xs, ys, r, fs, ol, 1.0)
                else:
                    p.hollow(xs, ys, r, fs, MARKERS[code], MARK_STROKE)

    @staticmethod
    def _draw_point_image(p, tr, xs, ys, r, fills, outline, underlay, box=None):
        """One opaque RGB image over `box` within the plot rectangle (whole pixels around it; the
        margin masks drawn after it cut it to the plot as they cut ovals): the background, the grid
        lines the canvas has under it (`p.grid_px`), `underlay`, then the points as ovals, at the
        canvas' pixel size, so it is as sharp as the canvas at any display or plot factor. On
        Windows drawn with Tk's own GDI calls (`TK_LOOK`, `_tklook`): the same pixels as the canvas
        items. Made once per render; a tab switch only paints it.

        Returns False, having drawn nothing, when the GDI calls fail (OSError: no device context or
        bitmap, a pen, brush, Pie, Arc or Polyline that fails; MemoryError): the caller then draws
        the underlay and the points as canvas items, which Tk draws with the same calls, so the
        screen keeps its look (the Pillow image would not: its dashes differ). The painter's GDI
        objects are freed either way. Said once on stderr; the next render tries GDI again (a
        shortage of handles passes, a size that failed may not come back; a failure in `__init__`
        costs well under a millisecond)."""
        bx0, by0, bx1, by1 = box or tr.rect
        x0, y0 = int(math.floor(max(tr.x0, bx0))), int(math.floor(max(tr.y0, by0)))
        w, h = int(math.ceil(min(tr.x1, bx1))) - x0, int(math.ceil(min(tr.y1, by1))) - y0
        if w <= 0 or h <= 0:
            return True
        gx, gy = p.grid_px
        k = p.k
        failed = []

        def paint(s):
            for g in gx:
                s.line([tr.x0 + g, tr.y0, tr.x0 + g, tr.y1], GRID, 1)
            for g in gy:
                s.line([tr.x0, tr.y0 + g, tr.x1, tr.y0 + g], GRID, 1)
            if underlay is not None:
                underlay(s)
            s.ovals(xs, ys, r, fills, outline, 1.0)

        def fn(scale):
            if TK_LOOK:     # Tk's own look of lines and ovals on Windows (`_tklook`)
                q = None
                try:
                    q = TkLookPainter(w, h, x0, y0, k, BG)
                    paint(q)
                    return q.image()
                except (OSError, MemoryError) as e:
                    failed.append(e)
                    return None         # `raster` draws nothing
                finally:
                    if q is not None:
                        q._free()       # a no-op after image()
            q = _PilPainter(w, h, scale=scale, k=k)
            paint(_ShiftedPainter(q, x0, y0))
            return q.img
        p.raster(x0, y0, w, h, fn)
        if failed:
            _say_gdi_failure(failed[0])
            return False
        return True

    def hit(self, x: float, y: float, maxd: Optional[float] = None) -> Optional[int]:
        """The original index of the point drawn nearest to (x, y) within `maxd` pixels (default:
        `HIT_PX` times the factor of the last drawing, and never less than the drawn radius)."""
        # A vectorised scan of the drawn pixel positions: about 1.2 ms for 200,000 points, so no index
        # is built (a cKDTree costs 22 ms to build, plus 110 ms for the first scipy import).
        n = len(self._px)
        if n == 0:
            return None
        if maxd is None:
            maxd = max(HIT_PX * self._k, self._r + 2.0 * self._k)
        d2 = (self._px - x) ** 2 + (self._py - y) ** 2
        i = int(np.argmin(d2))
        if d2[i] > maxd * maxd:
            return None
        return int(self.index[self._vis[i]])

    def data_of(self, orig: int):
        if orig < 0 or orig >= len(self.pos_of):
            return None
        k = self.pos_of[orig]
        if k < 0:
            return None
        return float(self.x[k]), float(self.y[k])


# ------------------------------------------------------------------------------------------- Chart

class Chart(tk.Canvas):
    """The base canvas: margins, axes, ticks, the states, zoom and pan, hover, select, export."""

    _zoomable = True        # wheel zooms about the pointer, drag pans, double click resets
    _pan_axes = "xy"        # which axes a drag moves
    _wheel_scrolls = False  # the wheel scrolls along the pan axis instead of zooming
    _equal_aspect = False
    _y_down = False
    _has_axes = True

    def __init__(self, master, width: int = 480, height: int = 320, **kw) -> None:
        kw.setdefault("background", BG)
        kw.setdefault("highlightthickness", 0)
        kw.setdefault("borderwidth", 0)
        tk.Canvas.__init__(self, master, width=width, height=height, **kw)
        self._k = 1.0                  # the size factor of the current drawing (D-17)
        self._k_wanted = 1.0           # the factor the settings ask for (effective_scale at the drawing)
        self._layout_memo = None       # the last plot layout measured by `_plot_fits`, reused once
        self._hold = 0                 # depth of `batch()` blocks; redraws wait for the outermost end
        self._held = False             # a redraw was asked for inside a batch
        self._own_scale = None        # set_scale: this chart's user factor, None follows the process
        self._scale_pending = False
        try:
            self._display = float(self.tk.call("tk", "scaling")) * 72.0 / 96.0
        except (tk.TclError, ValueError):
            self._display = 1.0
        import weakref
        _CHARTS.append(weakref.ref(self))
        self._fonts = {}
        self._tw_cache = {}
        self._photos = []
        self._title_text = ""
        self._xlabel = ""
        self._ylabel = ""
        self._empty_text = "No data"
        self._state = "empty"          # 'empty' | 'data' | 'message'
        self._message = ("", "info")
        self._busy_text = None
        # what the last render on the canvas showed (`shown`); set by `_render` alone
        self._shown = Shown(SHOWN_NONE, "", TITLE_NONE, (0, 0), 1.0, False, (), ())
        self._said_too_small = False   # `_render_data` said "Too small" in this render
        self._room = 0                 # how many of `_give_way()` gave way in the drawing (`_fit_scale`)
        self._out_now = []             # OUT_* drawn outside the plot in this canvas render
        self._left_now = []            # OUT_* left out while drawing (legend entries cut)
        self._name_tips = []
        self._title_w = 0.0            # the width of the title as last drawn on the canvas
        self._view = None              # None: the home view
        self._tr = None
        self._select_cb = None
        self._hover_cb = None
        self._hover_payload = None
        self._press = None
        self._press_view = None
        self._dragged = False
        self._resize_job = None
        self._redraw_job = None
        self._last_size = None
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<Motion>", self._on_motion, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<B1-Motion>", self._on_drag, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self.bind("<Double-Button-1>", self._on_double, add="+")
        self.bind("<MouseWheel>", self._on_wheel, add="+")
        self.bind("<Button-4>", self._on_wheel, add="+")
        self.bind("<Button-5>", self._on_wheel, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.bind("<Map>", self._on_map, add="+")
        # the empty state shows even before the first <Configure> (none comes while unmapped)
        self._redraw_job = self.after_idle(self._redraw_idle)

    # ------------------------------------------------------------------ public API (contracts 3.1)

    def set_title(self, text: str) -> None:
        self._title_text = text or ""
        self.redraw()

    def set_axis_labels(self, x: str = "", y: str = "") -> None:
        self._xlabel = x or ""
        self._ylabel = y or ""
        self.redraw()

    def clear(self) -> None:
        self._clear_data()
        self._state = "empty"
        self._view = None
        self.redraw()

    def set_empty_message(self, text: str) -> None:
        self._empty_text = text or ""
        if self._state == "empty" or (self._state == "data" and not self._has_data()):
            self.redraw()

    def show_message(self, text: str, kind: str = "info") -> None:
        self._message = (text or "", kind if kind in ("info", "error") else "info")
        self._state = "message"
        self.redraw()

    @contextlib.contextmanager
    def batch(self):
        """A block whose setters render the chart once, at its end: data, title and axis labels
        changed together cost one render instead of one per call. Blocks nest (the outermost end
        renders); nothing renders when no call inside asked for it; an exception still renders.

            with chart.batch():
                chart.set_title("W01"); chart.set_axis_labels("x", "y"); chart.set_dies(...)
        """
        self._hold += 1
        try:
            yield self
        finally:
            self._hold -= 1
            if self._hold == 0 and self._held:
                self._held = False
                self.redraw()

    def set_busy(self, busy: bool, text: str = "Updating...") -> None:
        self._busy_text = (text or "Updating...") if busy else None
        self._paint_busy()

    def on_select(self, callback: Optional[Callable[[Any], None]]) -> None:
        self._select_cb = callback

    def on_hover(self, callback: Optional[Callable[[Any], None]]) -> None:
        self._hover_cb = callback

    def reset_view(self) -> None:
        self._view = None
        self.redraw()

    def export_png(self, path: str, scale: int = 2) -> None:
        """The chart as the screen shows it (its effective size factor), at `scale` times the pixels."""
        self.render_image(scale).save(path, "PNG")

    def render_image(self, scale: int = 2):
        """The Pillow RGB image `export_png` writes, not encoded and not on disk.

        Call it on the Tk thread: it reads the widget (size, view, data) and renders with Pillow.
        The returned image is a separate object that nothing else touches, so `image.save(path)`
        (the slow PNG encoding) may run in any thread."""
        w, h = self._size()
        w, h = max(w, MIN_SIZE), max(h, MIN_SIZE)
        k_screen, room_screen = self._k, self._room
        # its own fit with Pillow's widths: the factor, and what gives way, as the screen decides it
        self._k = self._fit_scale(w, h, self.effective_scale(),
                                  lambda k: _PilPainter(1, 1, scale, k=k))
        try:
            p = _PilPainter(w, h, scale, k=self._k)
            tr = self._render(p, w, h)
            if tr is not None:
                with drawing(p, KIND_SELECT):
                    self._draw_overlay(p, tr)
        finally:
            self._k, self._room = k_screen, room_screen
        return p.img

    def set_scale(self, factor: Optional[float]) -> None:
        """This chart's own factor in place of the process's user factor; None follows the process."""
        if factor is None:
            self._own_scale = None
        else:
            f = float(factor)
            if not math.isfinite(f):
                return
            self._own_scale = min(USER_MAX, max(USER_MIN, f))
        self._scale_changed()

    def effective_scale(self) -> float:
        """min(user x auto, max(user, 2.5)) x the display's factor, rounded to 0.05: what the next
        redraw uses. Auto never pushes a chart past COMBINED_MAX on its own; a user factor above it
        is kept as set (contracts 3.1)."""
        user = self._own_scale if self._own_scale is not None else _SCALE["user"]
        auto = 1.0
        if _SCALE["auto"]:
            w, h = self._size()
            auto = auto_factor(w, h)
        return round_factor(combined_factor(user, auto) * self._display)

    def drawn_scale(self) -> float:
        """The size factor of the drawing on screen: `effective_scale()` as the chart was last drawn,
        or less when the plot would have been too small at it and the chart fell back (to no less
        than the display's factor, 100 % unscaled) to the largest factor at which it draws."""
        return self._k

    def shown_scale(self) -> float:
        """The plot size the drawing shows, as a user factor (1.15 = "shown at 115 %"): the chart's
        user factor (its own, else the process's) when drawn at it, less when it fell back. The
        chart itself draws nothing to say so; a window may name it beside its size setting."""
        user = self._own_scale if self._own_scale is not None else _SCALE["user"]
        if self._k >= self._k_wanted - 1e-9 or self._k_wanted <= 0:
            return user
        return round_factor(user * self._k / self._k_wanted)

    @property
    def shown(self) -> Shown:
        """What the last render on the canvas showed, read-only (E-317): a `Shown` named tuple
        (what, text, title, size, k, pending). `what` is SHOWN_DATA ("data"), SHOWN_TOO_SMALL
        ("too small"), SHOWN_EMPTY ("empty"), SHOWN_MESSAGE ("message"), SHOWN_ERROR ("error"), or
        SHOWN_NONE ("none") before the first render; `title` is "whole", "cut", "left out", or ""
        when no title is set; `outside` names what was drawn outside the plot rectangle and
        `left_out` what gave way for lack of room (OUT_* names, W5-plot-outside). Set by the
        render that drew it (a resize, `set_scale`, a setter, the
        end of a batch), never recomputed: while `pending` is True a render is asked for and not
        yet run, and the rest still says what the canvas shows. An export does not change it; a
        canvas under MIN_SIZE (40 px) on a side is not rendered and keeps the last drawing, so
        `shown` keeps the last render too (its `size` says which)."""
        pending = bool(self._held or self._redraw_job is not None or self._resize_job is not None
                       or self._scale_pending)
        return self._shown._replace(pending=pending)

    def redraw(self) -> None:
        if self._hold:
            self._held = True      # inside batch(): the outermost end renders once
            return
        for job in ("_resize_job", "_redraw_job"):
            j = getattr(self, job)
            if j is not None:
                try:
                    self.after_cancel(j)
                except tk.TclError:
                    pass
                setattr(self, job, None)
        self._scale_pending = False
        w, h = self._size()
        self._k = self._k_wanted = self.effective_scale()
        if w < MIN_SIZE or h < MIN_SIZE:
            return
        self._k = self._fit_scale(w, h, self._k_wanted)
        self.delete("all")
        self._photos = []
        self._hover_payload = None
        p = _CanvasPainter(self, "content")
        try:
            self._render(p, w, h)
        finally:
            self._layout_memo = None
        self._paint_overlay()
        self._paint_busy()

    # The plot size the user asked for may leave too small a plot: 150 % on a 400 px parity plot read
    # "Too small" under a cut title. The chart then draws at the largest factor that leaves a plot,
    # down to the display's factor (100 % unscaled); below that it says "Too small" at the user's
    # factor. Each try measures the layout only (text widths through the cache), never a render.
    _fit_search = True      # False: a widget without the plot layout (ImageView)

    def _fit_scale(self, w, h, want, painter=None):
        """The factor to draw at: `want` when the plot fits at it, else the largest step of 0.05
        between the display's factor and `want` at which it fits, else `want` (the chart says "Too
        small"). The room left over (`_plot_slack`) shrinks about linearly with the factor, so the
        step is guessed from the two ends and then walked to: 3 to 5 layouts in all. Each new
        factor is new font sizes (a Tk font and its measures), so fewer tries is the cost.
        `painter(k)`: the painter whose text widths decide (default the canvas'; an export
        measures with Pillow, whose widths differ by a pixel or two).

        Also sets `_room`: what is drawn outside the plot (legend, caption, labels) takes room the
        plot had; when the plot does not fit even at the display's factor with all of it, the
        first of `_give_way()` gives way, then the next (W5-plot-outside): no chart says "Too
        small" because its legend moved out. With all given way and still no fit, all stay given
        way and the chart says "Too small" (`shown.left_out` names them)."""
        self._room = 0
        floor = min(want, round_factor(self._display))
        if self._state != "data" or not self._has_data():
            return want
        if not self._fit_search:
            floor = want        # no smaller factor (ImageView); what is outside may still give way
        levels = self._room_levels()
        if want <= floor and levels == 1:
            return want     # nothing to search and nothing that could give way: no layout here
        for room in range(levels):
            self._room = room
            k, ok = self._fit_at(w, h, want, floor, painter, first=room == 0)
            if ok:
                return k
        return want

    def _fit_at(self, w, h, want, floor, painter, first=True):
        """(factor, fits) at the current `_room`: the search of `_fit_scale`. After the first room
        level the floor is tried first, so a level that does not fit costs one layout."""
        keep = self._k
        tried = {}

        def slack(i):     # the room at step i above the floor
            if i not in tried:
                self._k = round_factor(floor + i * 0.05)
                p = _CanvasPainter(self, "content") if painter is None else painter(self._k)
                tried[i] = self._plot_slack(p, w, h)
            return tried[i]
        try:
            steps = int(round((want - floor) * 20))
            if steps <= 0:
                return want, slack(0) >= 0
            if not first and slack(0) < 0:
                return want, False
            sw = slack(steps)
            if sw >= 0:
                return want, True
            sf = slack(0)
            if sf < 0:
                return want, False
            i = min(max(int(steps * sf / (sf - sw)), 0), steps - 1)
            if slack(i) >= 0:
                while i + 1 < steps and slack(i + 1) >= 0:
                    i += 1
            else:
                while i > 0 and slack(i) < 0:
                    i -= 1
            return round_factor(floor + i * 0.05), True
        finally:
            self._k = keep

    # ------------------------------------------------------------ what gives way (W5-plot-outside)

    def _give_way(self) -> Tuple[str, ...]:
        """What gives way, in order, when the plot would not fit with all that is drawn outside it:
        OUT_LEGEND_ENTRIES (the legend narrower, or one row under the plot), then OUT_LEGEND, then
        OUT_CAPTION, then what the widget adds (`_give_way_own`)."""
        out = []
        if self._legend_all():
            out += [OUT_LEGEND_ENTRIES, OUT_LEGEND]
        if self._caption_text():
            out.append(OUT_CAPTION)
        return tuple(out) + tuple(self._give_way_own())

    def _give_way_own(self):
        return ()

    def _room_levels(self) -> int:
        return 1 + len(self._give_way())

    def _gave(self, what: str) -> bool:
        """True when `what` (an OUT_* name) has given way in the drawing being made."""
        return self._room > 0 and what in self._give_way()[:self._room]

    def _said_outside(self, p, what: str) -> None:
        if p.is_canvas and what not in self._out_now:
            self._out_now.append(what)

    def _said_left_out(self, p, what: str) -> None:
        if p.is_canvas and what not in self._left_now:
            self._left_now.append(what)

    def _plot_view_rect(self, p, w, h):
        """(home or current view, the layout's plot rectangle, the plot drawn in it): the layout of
        `_render_data`, measured once per factor (`_layout_memo` keeps the last for the render)."""
        view0 = self._clamp_view(self._view if self._view is not None else self._home_view())
        memo, self._layout_memo = self._layout_memo, None
        if (p.is_canvas and memo is not None and memo[0] == (p.k, self._room) and memo[1] == (w, h)
                and memo[2] == tuple(view0)):
            full = memo[3]
        else:
            full = self._layout_rect(p, w, h, view0)
        rect = square_rect(full, self.SQUARE_ALIGN) if self._square_plot() else full
        return view0, full, rect

    def _plot_slack(self, p, w, h) -> float:
        """Pixels the plot at the painter's factor has beyond `_min_plot` on its tighter side
        (negative: too small)."""
        view0, full, rect = self._plot_view_rect(p, w, h)
        if p.is_canvas:
            self._layout_memo = ((p.k, self._room), (w, h), tuple(view0), full)
        mw, mh = self._min_plot(p)
        return min(rect[2] - rect[0] - mw, rect[3] - rect[1] - mh)

    def _plot_fits(self, p, w, h) -> bool:
        """True when the plot rectangle at the painter's factor is at least `_min_plot`."""
        return self._plot_slack(p, w, h) >= 0

    # ------------------------------------------------------------------------ hooks for subclasses

    def _has_data(self) -> bool:
        return False

    def _clear_data(self) -> None:
        pass

    def _home_view(self):
        """(xlo, xhi, ylo, yhi) showing all the data."""
        return 0.0, 1.0, 0.0, 1.0

    def _fit_view(self, view, rect):
        """The view actually shown for a requested view and a plot rectangle."""
        if self._equal_aspect:
            return fit_equal_aspect(view, rect)
        return view

    def _clamp_view(self, view):
        return view

    # Where a square plot stands in the rectangle the layout offers: fractions of the free space put
    # left of it and above it. Centred across: the y title, the tick labels and the legend move with
    # the plot, so the group stands in the middle. At the top down: the plot stays under the chart
    # title (drawn at the canvas' top left) and level with the plots of charts beside it.
    SQUARE_ALIGN = (0.5, 0.0)

    def _square_plot(self) -> bool:
        """True: the plot rectangle is made square (the parity plot)."""
        return False

    def _margins_extra(self, p, w, h):
        """Extra (left, top, right, bottom) pixels a widget needs (legend, colour bar...)."""
        return 0, 0, 0, 0

    def _min_plot(self, p):
        """(width, height) of the smallest plot whose marks can be read; below it the chart says
        "Too small" instead of drawing marks nobody can read."""
        # grows with k, as the marks and texts in and around it do: a 60 px plot under 27 px tick
        # labels (k 2.25) read as labels, not as a plot. A chart whose plot falls below it at the
        # user's factor draws at a smaller one (`_fit_scale`), so this costs no plot.
        m = MIN_PLOT * p.k
        return m, m

    def _ticks_x(self, p, tr):
        return self._numeric_ticks(p, tr.xlo, tr.xhi, tr.x1 - tr.x0, horizontal=True)

    def _ticks_y(self, p, tr):
        return self._numeric_ticks(p, tr.ylo, tr.yhi, tr.y1 - tr.y0, horizontal=False)

    def _grid_x(self):
        return True

    def _grid_y(self):
        return True

    def _draw_plot(self, p, tr):
        """The marks, inside the plot rectangle (anything outside is masked afterwards)."""

    def _draw_decor(self, p, tr, w, h):
        """Colour bar, labels at the frame, notes: drawn after the mask, outside the plot (D-47:
        the plot rectangle holds the data only). The legend and the caption are the base's
        (`_legend_all`, `_caption_text`)."""

    def _legend_all(self):
        """Every legend entry, (name, colour) or (name, colour, dashed); [] for no legend."""
        return []

    _legend_kind = "dot"     # the swatch: "dot" or "line"
    MAX_LEGEND = 12

    def _legend_pick(self, fit):
        """The `fit` entries listed when not all fit (default: the first ones)."""
        return self._legend_all()[:fit]

    def _legend_x0(self, p, tr):
        """Where a legend right of the plot starts."""
        return tr.x1 + 14 * p.k

    def _caption_text(self) -> str:
        """A statistics line drawn under the plot (fields apart by 3 spaces), or ""."""
        return ""

    def _draw_overlay(self, p, tr):
        """Selection marks; redrawn alone by `_paint_overlay`."""

    def _hit(self, x: float, y: float):
        return None

    def _tip_text(self, payload) -> str:
        return str(payload)

    def _mark_xy(self, payload):
        """The pixel position of a mark, for the hover ring, or None."""
        return None

    def _on_pick(self, payload) -> None:
        """A click selected `payload` (before the select callback is called)."""

    def _draw_hover(self, p, tr, payload) -> None:
        """Extra marks while `payload` is hovered (tag 'tip'), under the ring and the tooltip."""

    # --------------------------------------------------------------------------------- rendering

    def _font(self, size: int, bold: bool = False):
        key = (size, bold)
        f = self._fonts.get(key)
        if f is None:
            f = tkfont.Font(root=self, family=ui_family(self), size=-int(size),
                            weight="bold" if bold else "normal")
            self._fonts[key] = f
        return f

    def _text_width(self, s: str, size: int = TICK_PX, bold: bool = False) -> float:
        """Screen width of `s`. A Tk font measure is a 0.14 ms round trip and labels repeat between
        redraws, so widths are cached; the only place under semlab.plot that measures text."""
        cache = self._tw_cache
        key = (s, size, bold)
        w = cache.get(key)
        if w is None:
            if len(cache) > 20000:
                cache.clear()
            w = cache[key] = self._font(size, bold).measure(s)
        return w

    def _text_height(self, size: int) -> int:
        """The line height of the font of pixel `size` (a Tk round trip, cached like the widths)."""
        cache = self._tw_cache
        key = (None, size, False)
        v = cache.get(key)
        if v is None:
            v = cache[key] = self._font(size, False).metrics("linespace")
        return v

    def _size(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            try:
                w = int(self.winfo_pixels(self.cget("width")))
                h = int(self.winfo_pixels(self.cget("height")))
            except tk.TclError:
                w, h = 0, 0
        return w, h

    def _render(self, p, w, h):
        """Draws the whole chart; returns the transform of the plot, or None when no data is shown."""
        if p.is_canvas is False:
            p.rect(0, 0, w, h, fill=BG)
        tr = None
        if p.is_canvas:
            self._tr = None
            self._out_now, self._left_now = [], []
            self._name_tips = []       # (x0, y0, x1, y1, text): a legend name cut, or "+N more"
        data = False
        if self._state == "message":
            text, kind = self._message
            self._draw_center_text(p, w, h, text, ERROR if kind == "error" else MUTED)
            what = SHOWN_ERROR if kind == "error" else SHOWN_MESSAGE
        elif self._state != "data" or not self._has_data():
            text = self._empty_text
            self._draw_center_text(p, w, h, text, MUTED)
            what = SHOWN_EMPTY
        else:
            data = True
            self._said_too_small = False
            tr = self._render_data(p, w, h)
            what, text = (SHOWN_TOO_SMALL, TOO_SMALL_TEXT) if self._said_too_small else (SHOWN_DATA, "")
        title = TITLE_NONE
        if self._title_text:
            full = self._title_full()
            t = self._title_display(p, w)
            with drawing(p, KIND_TITLE):
                p.text(10 * p.k, 8 * p.k, t, anchor="nw", color=TEXT, size=TITLE_PX, bold=True)
            title = TITLE_WHOLE if t == full else (TITLE_CUT if t else TITLE_LEFT_OUT)
            if p.is_canvas:
                self._title_w = p.text_width(t, TITLE_PX, True) if t else 0.0
        elif p.is_canvas:
            self._title_w = 0.0
        if p.is_canvas:
            left = list(self._give_way()[:self._room]) if data else []
            left += [x for x in self._left_now if x not in left]
            self._shown = Shown(what, text, title, (w, h), p.k, False,
                                tuple(self._out_now) if tr is not None else (), tuple(left))
        return tr

    def _title_full(self) -> str:
        """The title as it is drawn when there is room for it all (`_title_display` cuts it)."""
        return self._title_text

    def _title_display(self, p, w):
        return truncate_words(p, self._title_full(), w - 20 * p.k, TITLE_PX, True)

    def _draw_center_text(self, p, w, h, text, color):
        if not text:
            return
        k = p.k
        top = 30 * k if self._title_text else 0
        with drawing(p, KIND_MESSAGE):
            p.text(w / 2, top + (h - top) / 2, text, anchor="center", color=color, size=13,
                   wrap=max(60 * k, w - 60 * k), justify="center")

    def _layout_rect(self, p, w, h, view):
        """The plot rectangle for a view: margins from the (scaled) tick labels and the extras."""
        k = p.k
        el, et, er, eb = self._margins_extra(p, w, h)
        # what the base draws outside the plot: a legend right of it, a legend and the caption
        # under it (W5-plot-outside)
        plan = self._legend_plan(p, w)
        if plan is not None and plan["place"] == "right":
            er += plan["width"] + 12 * k
        eb += self._under_height(p, w, plan)
        th = p.text_height(TICK_PX)
        top = 12 * k + ((TITLE_PX + 14) * k if self._title_text else 0) + et
        if not self._has_axes:
            return (8 * k + el, top, w - 8 * k - er, h - 8 * k - eb)
        bottom = 6 * k + th + 6 * k + (p.text_height(LABEL_PX) + 4 * k if self._xlabel else 0) + eb
        right = 16 * k + er
        left = 10 * k + el + (p.text_height(LABEL_PX) + 4 * k if self._ylabel else 0)
        rect = (left + 40 * k, top, w - right, h - bottom)
        lw = 0.0
        # The y tick labels depend on the plot they label: a square plot (or an equal-aspect view) gets
        # other ticks than the first guess ("22.5" where the guess had "20"), so the labels are measured
        # again on the rectangle they will stand beside and the wider width is kept.
        for _ in range(2):
            plot = square_rect(rect, self.SQUARE_ALIGN) if self._square_plot() else rect
            if plot[2] - plot[0] <= 0 or plot[3] - plot[1] <= 0:
                break
            tr = Transform(plot, self._fit_view(view, plot), self._y_down)
            labels = self._ticks_y(p, tr)
            got = min(max([p.text_width(t, TICK_PX) for _, t in labels] or [0]), w * 0.4)
            if got <= lw:
                break
            lw = got
            rect = (left + lw + 8 * k, top, w - right, h - bottom)
        if lw == 0.0:
            rect = (left + 8 * k, top, w - right, h - bottom)
        return rect

    def _render_data(self, p, w, h):
        view0, full, rect = self._plot_view_rect(p, w, h)
        mw, mh = self._min_plot(p)
        if rect[2] - rect[0] < mw or rect[3] - rect[1] < mh:
            self._draw_center_text(p, w, h, TOO_SMALL_TEXT, MUTED)
            self._said_too_small = True
            return None
        view = self._clamp_view(self._fit_view(view0, rect))
        tr = Transform(rect, view, self._y_down)
        if p.is_canvas:
            self._tr = tr
        x0, y0, x1, y1 = tr.rect
        gx, gy = [], []
        if self._has_axes:
            xt = self._ticks_x(p, tr)
            yt = self._ticks_y(p, tr)
            with drawing(p, KIND_GRID):
                if self._grid_x():
                    for v, _ in xt:
                        X = tr.px(v)
                        gx.append(X - x0)
                        p.line([X, y0, X, y1], GRID, 1)
                if self._grid_y():
                    for v, _ in yt:
                        Y = tr.py(v)
                        gy.append(Y - y0)
                        p.line([x0, Y, x1, Y], GRID, 1)
        p.grid_px = (gx, gy)
        with drawing(p, KIND_DATA):
            self._draw_plot(p, tr)
        # mask whatever the marks drew outside the plot rectangle
        with drawing(p, KIND_MASK):
            p.rect(0, 0, w, y0, fill=BG)
            p.rect(0, y1, w, h, fill=BG)
            p.rect(0, y0, x0, y1, fill=BG)
            p.rect(x1, y0, w, y1, fill=BG)
        if self._has_axes:
            with drawing(p, KIND_AXIS):
                self._draw_axes(p, tr, xt, yt, w, h, full)
        with drawing(p, KIND_DECOR):
            self._draw_decor(p, tr, w, h)
        self._draw_outside(p, tr, w, h, full)
        return tr

    def _draw_axes(self, p, tr, xt, yt, w, h, full=None):
        """Axes, ticks and the two axis titles. `full` is the plot rectangle the layout gave before a
        square plot took its part of it: the titles keep their distance to their own axis, so they
        move with the plot (x title by the space left under it; the y title stands 4 k left of the
        widest y tick label drawn)."""
        k = p.k
        x0, y0, x1, y1 = tr.rect
        dy = title_shift(tr.rect, full)[1]
        p.line([x0, y1, x1, y1], AXIS, 1, capstyle="projecting")
        p.line([x0, y0, x0, y1], AXIS, 1, capstyle="projecting")
        for v, t in xt:
            X = tr.px(v)
            p.line([X, y1, X, y1 + 4 * k], AXIS, 1)
            p.text(X, y1 + 6 * k, t, anchor="n", color=MUTED, size=TICK_PX)
        lh = p.text_height(LABEL_PX)
        lw_max = tr.x0 - 14 * k - (lh + 4 * k if self._ylabel else 0)
        drawn = 0.0
        for v, t in yt:
            Y = tr.py(v)
            p.line([x0 - 4 * k, Y, x0, Y], AXIS, 1)
            t = truncate_text(p, t, lw_max)
            drawn = max(drawn, p.text_width(t, TICK_PX))
            p.text(x0 - 6 * k, Y, t, anchor="e", color=MUTED, size=TICK_PX)
        if self._xlabel:
            # the bottom margin's last row but the legend and caption under the plot, so a widget's
            # extra rows under the ticks sit above it
            under = self._under_height(p, w, self._legend_plan(p, w))
            p.text((x0 + x1) / 2, h - 6 * k - dy - under, truncate_words(p, self._xlabel, x1 - x0, LABEL_PX),
                   anchor="s", color=TEXT, size=LABEL_PX)
        if self._ylabel:
            # the clearance the x title has (4 k past the tick labels), measured from the labels as
            # drawn, so it follows the axis wherever the plot stands; never past the canvas edge
            yx = max(lh / 2 + 2 * k, x0 - 6 * k - drawn - 4 * k - lh / 2)
            p.text(yx, (y0 + y1) / 2,
                   truncate_words(p, self._ylabel, y1 - y0, LABEL_PX), anchor="center", color=TEXT,
                   size=LABEL_PX, angle=90)

    def _whole_ticks(self, p, lo, hi, length, horizontal=True, values=None):
        """(value, label) pairs for an axis of whole numbers: never a half, labels without a
        decimal; `values` (the distinct data values) each get a tick when there are few of them."""
        if length <= 0 or not (math.isfinite(lo) and math.isfinite(hi)) or hi == lo:
            return []
        if horizontal:
            ends = ["%d" % v for v in (math.floor(lo), math.ceil(hi))]
            min_px = max(p.text_width(t, TICK_PX) for t in ends) + 14 * p.k
        else:
            min_px = p.text_height(TICK_PX) + 10 * p.k
        out = []
        for v in whole_ticks(lo, hi, length, min_px, values):
            t = "%d" % int(round(v))
            out.append((v, "0" if t == "-0" else t))
        return out

    def _numeric_ticks(self, p, lo, hi, length, horizontal=True):
        """(value, label) pairs whose labels do not overlap."""
        if length <= 0 or not (math.isfinite(lo) and math.isfinite(hi)) or hi == lo:
            return []
        target = length / ((90.0 if horizontal else 42.0) * p.k)
        n = max(2, int(target))
        # `tick_step` takes the count nearest n, so one n less can halve the ticks (and the grid
        # lines drawn at them): the parity's 249 px y axis has target 5.9; n 5 gives 25/30/35, n 6
        # gives 7 ticks. Of n and n + 1 the one whose ticks number nearest the target (W6-plot-grid).
        if abs(len(nice_ticks(lo, hi, n + 1)) - target) < abs(len(nice_ticks(lo, hi, n)) - target):
            n += 1
        th = 0.0 if horizontal else p.text_height(TICK_PX)
        for _ in range(6):
            vals = nice_ticks(lo, hi, n)
            step = tick_step(lo, hi, n)
            labels = [(v, format_tick(v, step)) for v in vals]
            if len(labels) < 2:
                return labels
            px_step = length * step / abs(hi - lo)
            if horizontal:
                need = max(p.text_width(t, TICK_PX) for _, t in labels) + 12 * p.k
            else:   # a short y axis (a small plot at a large factor) gets 3 ticks for n = 2
                need = th + 2 * p.k
            if need <= px_step:
                return labels
            n = max(1, n - 1 if n > 2 else 1)
            if n == 1:
                break
        if len(labels) > 1:
            # first and last, when they stand apart; else the first alone (never two over each other)
            a, b = labels[0], labels[-1]
            gap = length * abs(b[0] - a[0]) / abs(hi - lo)
            if horizontal:
                need = (p.text_width(a[1], TICK_PX) + p.text_width(b[1], TICK_PX)) / 2 + 8 * p.k
            else:
                need = th + 2 * p.k
            return [a, b] if gap >= need else [a]
        return labels

    def _category_ticks(self, p, tr, names, horizontal=True, max_w=None):
        """(position, label) pairs for categories 0..n-1: the first, the last and every k-th, k a round
        stride (1, 2, 5, 10, 20, 25, 50...) anchored on the index, so that 600 positions read
        P0, P50, P100... and zooming in shows more. Long names are cut with an ellipsis."""
        n = len(names)
        if not n:
            return []
        lo = max(0, int(math.ceil((tr.xlo if horizontal else tr.ylo) - 1e-9)))
        hi = min(n - 1, int(math.floor((tr.xhi if horizontal else tr.yhi) + 1e-9)))
        if hi < lo:
            return []
        spacing = max(abs(tr.sx if horizontal else tr.sy), 1e-9)
        kf = p.k
        if max_w is None:
            # wide slots (box, bar) cut a name to its slot; narrow ones thin instead of cutting
            max_w = (spacing - 6 * kf if spacing >= 46 * kf else 120 * kf) if horizontal else 10 ** 6
        if horizontal:
            longest = max(range(lo, hi + 1), key=lambda i: len(str(names[i])))
            need = p.text_width(truncate_text(p, str(names[longest]), max_w)) + 8 * kf
        else:
            need = p.text_height(TICK_PX) + 2 * kf
        k_raw = max(1, int(math.ceil(need / spacing)))
        k = next((s for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000) if s >= k_raw),
                 k_raw)
        idx = [i for i in range(lo, hi + 1) if i % k == 0]
        if hi == n - 1 and (not idx or idx[-1] != hi):
            if len(idx) > 1 and (hi - idx[-1]) * spacing < need:
                idx[-1] = hi    # the last position always shows; it replaces the one before
            elif not idx or (hi - idx[-1]) * spacing >= need:
                idx.append(hi)
        if not idx:
            idx = [lo]
        return [(float(i), truncate_text(p, str(names[i]), max_w)) for i in idx]

    # ----------------------------------------------------------------------------- shared decor

    def _legend_width(self, p, entries, max_w=180):
        """Reference `max_w` (scaled here), whatever the names: the legend keeps the room it
        reserved, so the plot does not move when the names change (D-55, E-483); a name longer
        than its room is cut in the middle with the whole in a tooltip (`_legend_name`)."""
        if not entries:
            return 0
        return int(max_w * p.k)

    def _legend_row_h(self, p):
        return max(18 * p.k, p.text_height(SMALL_PX) + 3 * p.k)

    LEGEND_RIGHT_MIN = 360    # reference pixels of canvas width from which the legend stands right
    LEGEND_CELL = 120         # reference pixels of a legend cell under the plot (at least)

    def _legend_plan(self, p, w):
        """Where the legend goes at the painter's factor and the current `_room`, or None:
        {"place": "right", "width"} right of the plot (a canvas of `LEGEND_RIGHT_MIN` k or wider;
        narrower names once OUT_LEGEND_ENTRIES gave way), or {"place": "under", "cols", "rows",
        "cell", "fit"} in rows under the plot on a narrower canvas (two rows, one once
        OUT_LEGEND_ENTRIES gave way). None when there is no legend or OUT_LEGEND gave way."""
        entries = self._legend_all()
        if not entries or self._gave(OUT_LEGEND):
            return None
        k = p.k
        short = self._gave(OUT_LEGEND_ENTRIES)
        if w >= self.LEGEND_RIGHT_MIN * k:
            cap = min(110 if short else 200, w * (0.2 if short else 0.3) / k)
            return {"place": "right", "width": self._legend_width(p, self._legend_pick(self.MAX_LEGEND), cap)}
        n = len(entries)
        # cells of a width set by the canvas, never by the names (D-55: the plot keeps its height when
        # the names change); a longer name is cut in the middle with the whole in a tooltip
        avail = max(1.0, w - 20 * k)
        cols = max(1, int(avail // (self.LEGEND_CELL * k)))
        cell = avail / cols
        rows = min(1 if short else 2, int(math.ceil(n / float(cols))))
        fit = n if n <= rows * cols else max(1, rows * cols - 1)
        return {"place": "under", "cols": cols, "rows": rows, "cell": cell, "fit": fit}

    def _caption_lines(self, p, w):
        """The caption's lines that fit the canvas width (`fit_annotation`: whole fields only), or
        [] when there is none or OUT_CAPTION gave way."""
        text = self._caption_text()
        if not text or self._gave(OUT_CAPTION):
            return []
        return fit_annotation(p, text, w - 20 * p.k)

    def _under_height(self, p, w, plan):
        """Pixels under the x axis title that the caption and a legend under the plot take."""
        k = p.k
        hgt = 0.0
        lines = self._caption_lines(p, w)
        if lines:
            hgt += p.text_height(LABEL_PX) * len(lines) + 2 * k
        if plan is not None and plan["place"] == "under":
            hgt += plan["rows"] * self._legend_row_h(p)
        return hgt + 4 * k if hgt else 0.0

    def _draw_outside(self, p, tr, w, h, full=None):
        """The legend (right of the plot, or under it) and the caption under the plot."""
        k = p.k
        plan = self._legend_plan(p, w)
        entries = self._legend_all()
        under = self._under_height(p, w, plan)
        if plan is not None and plan["place"] == "right":
            n = len(entries)
            # down to the caption's row at most (the caption may run under the legend's column)
            dy = title_shift(tr.rect, full)[1]
            fit = self._legend_fit(p, h - tr.y0 - 6 * k - (dy + under if under else 0), n, self.MAX_LEGEND)
            with drawing(p, KIND_LEGEND):
                self._draw_legend(p, self._legend_x0(p, tr), tr.y0, self._legend_pick(fit), plan["width"], fit,
                                  kind=self._legend_kind, extra=n - fit)
            self._said_outside(p, OUT_LEGEND)
            if fit < n or self._gave(OUT_LEGEND_ENTRIES):
                self._said_left_out(p, OUT_LEGEND_ENTRIES)
        if not under:
            return
        dy = title_shift(tr.rect, full)[1]
        y = h - 6 * k - dy - under + 4 * k
        lines = self._caption_lines(p, w)
        if lines:
            lh = p.text_height(LABEL_PX)
            tw = max(p.text_width(t, LABEL_PX) for t in lines)
            x = max(10 * k, min(tr.x0, w - 10 * k - tw))
            with drawing(p, KIND_CAPTION):
                p.text(x, y, "\n".join(lines), anchor="nw", color=TEXT, size=LABEL_PX)
            self._said_outside(p, OUT_CAPTION)
            y += lh * len(lines) + 2 * k
        if plan is not None and plan["place"] == "under":
            n = len(entries)
            fit = plan["fit"]
            with drawing(p, KIND_LEGEND):
                self._draw_legend_under(p, 10 * k, y, self._legend_pick(fit), plan, n - fit)
            self._said_outside(p, OUT_LEGEND)
            if fit < n:
                self._said_left_out(p, OUT_LEGEND_ENTRIES)

    def _draw_legend_under(self, p, x, y, entries, plan, more):
        """Entries in rows of `plan["cols"]` cells from (x, y); "+N more" in the cell after them."""
        k = p.k
        lh = self._legend_row_h(p)
        cols, cell = plan["cols"], plan["cell"]
        for i, e in enumerate(entries):
            X = x + (i % cols) * cell
            Y = y + (i // cols) * lh + lh / 2
            self._draw_swatch(p, X, Y, e, self._legend_kind)
            self._legend_name(p, X + 22 * k, Y, str(e[0]), cell - 30 * k)
        if more > 0:
            i = len(entries)
            X = x + (i % cols) * cell
            t = "+%d more" % more
            if X + p.text_width(t, SMALL_PX) > x + cols * cell:
                t = "+%d" % more      # a narrow cell: the count alone, never past the canvas edge
            self._legend_more(p, X, y + (i // cols) * lh + lh / 2, t, entries)

    def _draw_swatch(self, p, x, Y, e, kind="dot"):
        """The entry's sample: its own kind (a 4th field: "dot", "line", or a point shape of
        MARKERS) or the chart's `kind`."""
        k = p.k
        if len(e) > 3 and e[3]:
            kind = e[3]
        if kind == "line":
            if len(e) > 2 and e[2]:
                p.line([x, Y, x + 18 * k, Y], e[1], 2.0, dash=True, capstyle="butt")
            else:
                p.line([x, Y, x + 16 * k, Y], e[1], 2.5)
        elif kind == "mark":
            # a line series' marker: the line piece (when it has a line) with the symbol on it
            shape, size, filled, has_line = e[4]
            if has_line:
                if len(e) > 2 and e[2]:
                    p.line([x, Y, x + 18 * k, Y], e[1], 2.0, dash=True, capstyle="butt")
                else:
                    p.line([x, Y, x + 16 * k, Y], e[1], 2.0)
            p.marks([x + (8 if has_line else 6) * k], [Y], shape, min(size, 5.0) * k, e[1], filled)
        elif kind in ("ring", "diamond"):
            # a ring as wide as the dot of a group; a diamond of the same half diagonal
            p.hollow([x + 6 * k], [Y], (4.6 if kind == "ring" else 4.2) * k, [e[1]], kind, 1.5)
        else:
            p.oval(x + 6 * k, Y, 5 * k, fill=e[1], outline="")

    NAME_TIP_MAX = 20     # names a "+N more" tooltip lists

    def _legend_name(self, p, x, Y, name, room):
        """A legend name at (x, Y) (anchor w) in `room` pixels: whole, or cut in the middle (the ends
        tell wafer and feature names apart) with the whole in a tooltip on hover (E-483)."""
        t = truncate_middle(p, name, room, SMALL_PX)
        p.text(x, Y, t, anchor="w", color=TEXT, size=SMALL_PX)
        if t != name and p.is_canvas:
            hh = p.text_height(SMALL_PX) / 2
            self._name_tips.append((x, Y - hh, x + max(p.text_width(t, SMALL_PX), 6 * p.k), Y + hh, name))

    def _legend_more(self, p, x, Y, text, shown):
        """"+N more" at (x, Y); its tooltip names the entries not shown (the first NAME_TIP_MAX)."""
        p.text(x, Y, text, anchor="w", color=MUTED, size=SMALL_PX)
        if not p.is_canvas:
            return
        names = [str(e[0]) for e in self._legend_all() if e not in shown]
        if not names:
            return
        m = self.NAME_TIP_MAX
        tip = names[:m] + (["and %d more" % (len(names) - m)] if len(names) > m else [])
        hh = p.text_height(SMALL_PX) / 2
        self._name_tips.append((x, Y - hh, x + p.text_width(text, SMALL_PX), Y + hh, chr(10).join(tip)))

    def _legend_fit(self, p, height, n, max_entries=12):
        """How many of `n` legend entries to show in `height` pixels: all when they fit, else as many
        as fit with one row left for "+N more", at most `max_entries`."""
        rows = int(max(0.0, height) // self._legend_row_h(p))
        if n <= min(rows, max_entries):
            return n
        return max(1, min(max_entries, rows - 1))

    def _draw_legend(self, p, x, y, entries, width, max_entries=12, kind="dot", extra=0):
        """Entries (name, colour) or (name, colour, dashed) from (x, y) downwards; "+N more" past
        `max_entries`. A dashed line entry gets a dashed swatch (butt ends, so the gaps show)."""
        k = p.k
        lh = self._legend_row_h(p)
        shown = entries[:max_entries]
        for i, e in enumerate(shown):
            name = e[0]
            Y = y + i * lh + lh / 2
            self._draw_swatch(p, x, Y, e, kind)
            self._legend_name(p, x + 22 * k, Y, str(name), width - 24 * k)
        more = len(entries) + extra - len(shown)
        if more > 0:
            self._legend_more(p, x + 22 * k, y + len(shown) * lh + lh / 2, "+%d more" % more, shown)

    def _colorbar_shown(self, vmin, vmax) -> bool:
        """A colour bar needs a range: none when the limits are missing or the data hold one distinct
        value and no limits were given (`_one_value`, set by the widgets' set_* calls)."""
        if vmin is None or vmax is None or not (math.isfinite(vmin) and math.isfinite(vmax)):
            return False
        return not getattr(self, "_one_value", False)

    def _colorbar_width(self, p, vmin, vmax, unit):
        if not self._colorbar_shown(vmin, vmax):
            return 0
        vals = nice_ticks(vmin, vmax, 5)
        step = tick_step(vmin, vmax, 5)
        tw = max([p.text_width(format_tick(v, step)) for v in vals]
                 + [min(p.text_width(unit or "", SMALL_PX), COLORBAR_TITLE_MAX * p.k)])
        return int((14 + 6 + 8) * p.k + tw)

    def _draw_colorbar(self, p, x, y0, y1, vmin, vmax, diverging_scale=False, unit="", right=None):
        """`right`: the x the colour bar's title must end before (the canvas width). Always right
        of the plot (the widgets reserve its width in `_margins_extra`)."""
        if not self._colorbar_shown(vmin, vmax):
            return
        with drawing(p, KIND_COLORBAR):
            self._draw_colorbar_items(p, x, y0, y1, vmin, vmax, diverging_scale, unit, right)

    def _draw_colorbar_items(self, p, x, y0, y1, vmin, vmax, diverging_scale, unit, right):
        k = p.k
        if unit:
            room = (right - x - 2 * k) if right is not None else COLORBAR_TITLE_MAX * k
            title = truncate_words(p, unit, room, SMALL_PX)
            if title:
                p.text(x, y0, title, anchor="nw", color=MUTED, size=SMALL_PX)
            y0 += p.text_height(SMALL_PX) + 4 * k
        y1 = min(y1, y0 + 320 * k)
        if y1 - y0 < 20 * k:
            return
        self._said_outside(p, OUT_COLORBAR)
        n = 48
        bw = 14 * k
        stops = scale_stops(diverging_scale, n)
        hh = (y1 - y0) / n
        boxes = [(x, y1 - (i + 1) * hh, x + bw, y1 - i * hh + 0.6) for i in range(n)]
        p.rects(boxes, stops)
        p.rect(x, y0, x + bw, y1, outline=AXIS)
        if vmax == vmin:
            p.text(x + bw + 6 * k, (y0 + y1) / 2, fmt_value(vmin), anchor="w", color=MUTED)
            return
        nt = max(2, int((y1 - y0) / (40 * k)))
        vals = nice_ticks(vmin, vmax, nt)
        step = tick_step(vmin, vmax, nt)
        # every s-th tick on a short bar rather than labels over one another (a small map at 250 %)
        gap = (y1 - y0) * step / abs(vmax - vmin)
        need = p.text_height(TICK_PX) + 2 * k
        if len(vals) > 1 and gap < need:
            vals = vals[::int(math.ceil(need / max(gap, 1e-9)))]
        for v in vals:
            Y = y1 - (v - vmin) / (vmax - vmin) * (y1 - y0)
            p.line([x + bw, Y, x + bw + 4 * k, Y], AXIS, 1)
            p.text(x + bw + 6 * k, Y, format_tick(v, step), anchor="w", color=MUTED, size=TICK_PX)

    # -------------------------------------------------------------------------- overlay, tip, busy

    def _paint_overlay(self):
        self.delete("overlay")
        if self._state == "data" and self._has_data() and self._tr is not None:
            self._draw_overlay(_CanvasPainter(self, "overlay", KIND_SELECT), self._tr)
        self.tag_raise("tip")
        self.tag_raise("busy")

    BUSY_LINE = "#d9b84a"

    def _paint_busy(self):
        """`set_busy`: never over the data (D-47). With a plot shown, a bar along the outside of the
        plot's top edge, and the text in the title row right of the title when it fits there;
        without a plot (empty, a message, "Too small") the text at the top right, as before."""
        self.delete("busy")
        if not self._busy_text:
            return
        w, _ = self._size()
        p = _CanvasPainter(self, "busy", KIND_BUSY)
        k = p.k
        tw = p.text_width(self._busy_text, SMALL_PX)
        th = p.text_height(SMALL_PX)
        x1, y0 = w - 8 * k, 8 * k
        tr = self._tr
        if tr is not None:
            p.line([tr.x0, tr.y0 - 4 * k, tr.x1, tr.y0 - 4 * k], self.BUSY_LINE, 3, capstyle="butt")
            # the text only where it stands above the plot and clear of the title
            if y0 + th + 8 * k > tr.y0 - 5 * k or x1 - tw - 16 * k < 10 * k + self._title_w + 8 * k:
                return
        p.rect(x1 - tw - 16 * k, y0, x1, y0 + th + 8 * k, fill="#fff6d6", outline=self.BUSY_LINE)
        p.text(x1 - 8 * k, y0 + 4 * k, self._busy_text, anchor="ne", color="#5c4a00", size=SMALL_PX)

    def _show_tip(self, payload, x, y):
        old = self.bbox("tip")
        last = getattr(self, "_tip_at", None)
        self._tip_at = (x, y)
        self.delete("tip")
        if payload is None:
            return
        if old is not None and last is not None and _far_from(old, x - last[0], y - last[1]):
            # Tk repaints one rectangle: the union of the old and the new tip. When the pointer jumped
            # far, that union crosses every mark between them (the 600-point die map: 12 ms against
            # 7 ms for the two areas painted apart), so the old area is painted on its own first.
            self.update_idletasks()
        p = _CanvasPainter(self, "tip", KIND_TIP)
        k = p.k
        if isinstance(payload, NameTip):
            text = payload.text       # a legend name: no mark to ring
        else:
            if self._tr is not None:
                self._draw_hover(p, self._tr, payload)
            xy = self._mark_xy(payload)
            if xy is not None:
                p.oval(xy[0], xy[1], 7 * k, fill="", outline=HILITE, width=2)
            text = self._tip_text(payload)
        if not text:
            return
        w, h = self._size()
        item = p.text(x + 14 * k, y + 16 * k, text, anchor="nw", color=TEXT, size=SMALL_PX)
        bx0, by0, bx1, by1 = self.bbox(item)
        dx = dy = 0
        if bx1 + 6 * k > w:
            dx = (x - 14 * k) - bx1
        if by1 + 6 * k > h:
            dy = (y - 10 * k) - by1
        if dx or dy:
            self.move(item, dx, dy)
            bx0, by0, bx1, by1 = bx0 + dx, by0 + dy, bx1 + dx, by1 + dy
        bg = self.create_rectangle(bx0 - 6 * k, by0 - 4 * k, bx1 + 6 * k, by1 + 4 * k, fill="#fffffb",
                                   outline="#b5b5b5", width=k, tags=p.tag)
        self.tag_lower(bg, item)
        self.tag_raise("tip")

    # -------------------------------------------------------------------------------------- events

    def _on_configure(self, event):
        size = (event.width, event.height)
        if size == self._last_size:
            return
        first = self._last_size is None
        self._last_size = size
        if first:   # the first size of a new widget: draw at once, nothing to debounce yet
            self.redraw()
            return
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except tk.TclError:
                pass
        self._resize_job = self.after(RESIZE_DEBOUNCE_MS, self._resize_now)

    def _resize_now(self):
        self._resize_job = None
        self.redraw()

    def _scale_changed(self):
        """The process setting or this chart's own factor changed: a shown chart redraws through the
        debounce when its rounded factor differs; a hidden one when it is shown."""
        try:
            shown = bool(self.winfo_viewable())
        except tk.TclError:
            return
        if not shown:
            self._scale_pending = True
            return
        if self.effective_scale() == self._k_wanted:
            return
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except tk.TclError:
                pass
        self._resize_job = self.after(RESIZE_DEBOUNCE_MS, self._resize_now)

    def _on_map(self, event):
        if event.widget is self and self._scale_pending and self.effective_scale() != self._k_wanted:
            self._request_redraw()
        self._scale_pending = False

    def _request_redraw(self):
        if self._redraw_job is None:
            self._redraw_job = self.after_idle(self._redraw_idle)

    def _redraw_idle(self):
        self._redraw_job = None
        self.redraw()

    def _on_destroy(self, event):
        if event.widget is not self:
            return
        for job in ("_resize_job", "_redraw_job"):
            j = getattr(self, job, None)
            if j is not None:
                try:
                    self.after_cancel(j)
                except tk.TclError:
                    pass
                setattr(self, job, None)
        self._photos = []

    def _active(self):
        return self._state == "data" and self._has_data() and self._tr is not None

    def _on_motion(self, event):
        if self._press is not None and self._dragged:
            return
        payload = self._hit(event.x, event.y) if self._active() else None
        if payload is None:
            payload = self._name_tip_at(event.x, event.y)
        if _same(payload, self._hover_payload):
            return
        was_mark = self._hover_payload is not None and not isinstance(self._hover_payload, NameTip)
        self._hover_payload = payload
        self._show_tip(payload, event.x, event.y)
        if self._hover_cb is not None:
            if not isinstance(payload, NameTip):
                self._hover_cb(payload)
            elif was_mark:
                self._hover_cb(None)     # a legend name is no mark: the callback hears the mark left

    def _name_tip_at(self, x, y):
        """The NameTip of a cut legend name (or "+N more") under (x, y), or None."""
        for x0, y0, x1, y1, text in self._name_tips:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return NameTip(text)
        return None

    def name_tip_boxes(self):
        """[(x0, y0, x1, y1, whole text)] of the legend names drawn cut and of "+N more": hovering
        one shows the whole (E-483). For tests and the tabs' walks."""
        return list(self._name_tips)

    def _on_leave(self, event):
        if self._hover_payload is not None:
            was_mark = not isinstance(self._hover_payload, NameTip)
            self._hover_payload = None
            self.delete("tip")
            if self._hover_cb is not None and was_mark:
                self._hover_cb(None)

    def _on_press(self, event):
        try:
            self.focus_set()
        except tk.TclError:
            pass
        self._press = (event.x, event.y)
        self._dragged = False
        self._press_view = self._tr.view if self._tr is not None else None

    def _on_drag(self, event):
        if self._press is None:
            return
        dxp = event.x - self._press[0]
        dyp = event.y - self._press[1]
        if not self._dragged and dxp * dxp + dyp * dyp < 16:
            return
        if not self._dragged:
            self._dragged = True
            self.delete("tip")
            self._hover_payload = None
        if not self._active() or self._press_view is None or not self._pan_axes:
            return
        tr = self._tr
        xlo, xhi, ylo, yhi = self._press_view
        if "x" in self._pan_axes:
            d = dxp / tr.sx
            xlo, xhi = xlo - d, xhi - d
        if "y" in self._pan_axes:
            d = dyp / tr.sy
            if self._y_down:
                ylo, yhi = ylo - d, yhi - d
            else:
                ylo, yhi = ylo + d, yhi + d
        self._view = self._clamp_view((xlo, xhi, ylo, yhi))
        self._request_redraw()

    def _on_release(self, event):
        press, dragged = self._press, self._dragged
        self._press = None
        self._dragged = False
        if press is None or dragged or not self._active():
            return
        payload = self._hit(event.x, event.y)
        if payload is None:
            return
        self._on_pick(payload)
        self._paint_overlay()
        if self._select_cb is not None:
            self._select_cb(payload)

    def _on_double(self, event):
        if self._zoomable or self._wheel_scrolls:
            self.reset_view()

    def _on_wheel(self, event):
        if not self._active() or _control_held(event):
            return    # Ctrl + wheel is the plot size (the application binds it), not a zoom
        if getattr(event, "num", None) == 4:
            up = True
        elif getattr(event, "num", None) == 5:
            up = False
        else:
            up = event.delta > 0
        tr = self._tr
        xlo, xhi, ylo, yhi = tr.view
        if self._wheel_scrolls:
            d = -1.0 if up else 1.0
            if "x" in self._pan_axes:
                xlo, xhi = xlo + d, xhi + d
            if "y" in self._pan_axes:
                ylo, yhi = ylo + d, yhi + d
            self._view = self._clamp_view((xlo, xhi, ylo, yhi))
            self._request_redraw()
            return
        if not self._zoomable:
            return
        f = 0.8 if up else 1.25
        hx0, hx1, hy0, hy1 = self._home_view()
        span_x = (xhi - xlo) * f
        span_y = (yhi - ylo) * f
        home_x = abs(hx1 - hx0) or 1.0
        home_y = abs(hy1 - hy0) or 1.0
        if f > 1 and (span_x > home_x * 20 and span_y > home_y * 20):
            return
        if f < 1 and (span_x < home_x * 1e-4 or span_y < home_y * 1e-4):
            return
        cx, cy = tr.dx(event.x), tr.dy(event.y)
        xlo, xhi = cx - (cx - xlo) * f, cx + (xhi - cx) * f
        ylo, yhi = cy - (cy - ylo) * f, cy + (yhi - cy) * f
        if f < 1 and not self._zoom_ok((xlo, xhi, ylo, yhi), tr):
            return
        self._view = self._clamp_view((xlo, xhi, ylo, yhi))
        self._request_redraw()

    def _zoom_ok(self, view, tr) -> bool:
        """False stops a zoom in that would go past the widget's limit."""
        return True


def _control_held(event) -> bool:
    try:
        return bool(int(getattr(event, "state", 0) or 0) & 0x0004)
    except (TypeError, ValueError):
        return False


def _far_from(box, dx, dy) -> bool:
    """The tip `box` moved by (dx, dy): its old and new places together span more than twice its area,
    so painting the two apart covers less than painting their union."""
    w, h = max(1.0, box[2] - box[0]), max(1.0, box[3] - box[1])
    return (w + abs(dx)) * (h + abs(dy)) > 2.0 * w * h


class NameTip:
    """The hover payload of a legend name drawn cut (or "+N more"): its tooltip is `text`, the whole.
    Never passed to a hover or select callback."""
    __slots__ = ("text",)

    def __init__(self, text: str) -> None:
        self.text = text

    def __eq__(self, other) -> bool:
        return isinstance(other, NameTip) and other.text == self.text

    def __ne__(self, other) -> bool:
        return not self.__eq__(other)

    def __hash__(self) -> int:
        return hash(self.text)


def _same(a, b) -> bool:
    if a is None or b is None:
        return a is b
    try:
        return bool(a == b)
    except (ValueError, TypeError):
        return False
