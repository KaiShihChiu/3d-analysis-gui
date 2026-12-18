"""`Chart`, the base of every chart: a plot rectangle that holds the data only, with everything
else in reserved bands around it, and a `layout()` that says where each thing is.

Charts drawn by hand on a canvas go wrong in the same few ways: a legend over the points, tick
labels over each other, a title cut by the edge, a plot squeezed to nothing with its axes still
drawn, a redraw per resize event. This base plans before it paints. `_plan` measures every text
and gives each part a band:

    +-------------------------------------------------------------+
    | title ............................................... note |
    | y   | y tick |                      | colour | legend      |
    | axis| labels |        PLOT          |  bar   | ("right")   |
    | title        |                      |        |             |
    |              +----------------------+        |             |
    |                x tick labels                               |
    |                x axis title                                |
    | legend ("bottom")                                          |
    | caption                                                    |
    +-------------------------------------------------------------+

When the plot would be under `style.min_plot_w` x `min_plot_h`, parts give way in a fixed order
(`GIVE_WAY`: the caption, legend entries, the legend, the axis titles, the title) and each is named
in `layout().left_out`; when the plot does not fit even then, the chart draws "Too small" and
`layout().too_small` is true. `_paint` then draws exactly what the plan holds: every text on the
canvas is a `TextBox` of the layout, so `tkkit.plot.rules.check_chart` can prove the picture from
`layout()` alone.

A chart draws at most once per Tk pass (`redraw` only marks it), waits out a resize
(`style.resize_debounce_ms`) and does not draw while it is not viewable or is suspended: it marks
itself stale and draws when it is shown. A change of a title, the note or the busy state that
leaves the plot rectangle where it is repaints the texts only, not the marks.

Two more things a panel around a chart needs: `min_size()` (the smallest canvas on which nothing
gives way, so the panel can reserve it) and `set_busy()` (a line above the plot and a word in the
title row, so the panel needs no overlay over the plot).

And one a layout that must not move needs: `reserve()`. A chart's bands take their room from what
they hold, so the plot rectangle of an empty chart is not that of a loaded one (a legend appears,
the tick labels get wider, a title is set). `chart.reserve(...)` says once what room the chart
keeps whatever it shows: the title row, the axis titles, the tick labels of the y axis by a number
of characters, the legend (its side and width, or its lines under the plot), the caption's lines,
the colour bar. From then on the plot rectangle depends on the canvas size and the scale only:
the same pixels with no data, one point, a million points, short names and the longest. What does
not fit its band gives way inside the band (a name or a tick label is cut with an ellipsis and the
hover shows it whole, the legend ends in "+N more", a caption line is left out and named in
`left_out`), never by taking room from the plot.
"""
import heapq
import math
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from . import ticks as _ticks
from .style import DEFAULT, ELLIPSIS, ChartStyle, current_scale, theme_family

SHOWN_NONE = "none"            # nothing planned yet
SHOWN_DATA = "data"            # the plot with its marks
SHOWN_EMPTY = "empty"          # the empty text in the plot's place
SHOWN_MESSAGE = "message"      # show_message(text)
SHOWN_ERROR = "error"          # show_message(text, "error")
SHOWN_TOO_SMALL = "too small"  # "Too small" in place of the chart

OUT_CAPTION = "caption"
OUT_LEGEND_ENTRIES = "legend entries"
OUT_LEGEND = "legend"
OUT_AXIS_TITLES = "axis titles"
OUT_TITLE = "title"
OUT_PLOT = "plot"
OUT_MARKS = "marks"            # points, vertices or cells drawn thinned (no numpy or no Pillow)
GIVE_WAY = (OUT_CAPTION, OUT_LEGEND_ENTRIES, OUT_LEGEND, OUT_AXIS_TITLES, OUT_TITLE)
"""What gives way, in this order, when the plot would be under the minimum size."""

RESERVE_DEFAULTS = {"title": True, "x_title": True, "y_title": True, "y_tick_chars": 8, "legend_width": None,
                    "legend_lines": 2, "caption_lines": 0, "colorbar": False, "colorbar_chars": 6, "square": None}
"""What `Chart.reserve()` keeps when it is told nothing else (a chart class may change some in
its `RESERVE`): the title row; both axis titles; y tick labels of 8 characters ("-0.00125",
"123456.5": what the tick formats write for all but the narrowest views, and a longer label is
cut); a legend where `set_legend` has it, as wide as one entry with a name of
`style.legend_name_max` at the right, 2 lines at the bottom; no caption line; no colour bar (the
heat map: one, with labels of 6 characters); `square` None: the plot is square when the data asks
for it (True or False fixes it, so that an empty parity chart has the plot of a loaded one)."""

UI_FAMILIES = ("Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans", "Liberation Sans", "Helvetica")
_FAMILY = {}


class Rect(NamedTuple):
    """A rectangle in canvas pixels, (x0, y0) its top left corner and (x1, y1) its bottom right."""
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        """x1 - x0."""
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        """y1 - y0."""
        return self.y1 - self.y0

    def intersects(self, other: "Rect", tol: float = 0.0) -> bool:
        """True when the two share more than `tol` pixels in both directions."""
        return (min(self.x1, other.x1) - max(self.x0, other.x0) > tol
                and min(self.y1, other.y1) - max(self.y0, other.y0) > tol)

    def within(self, other: "Rect", tol: float = 0.0) -> bool:
        """True when this rectangle lies inside `other`, give or take `tol` pixels."""
        return (self.x0 >= other.x0 - tol and self.y0 >= other.y0 - tol
                and self.x1 <= other.x1 + tol and self.y1 <= other.y1 + tol)

    def contains(self, x: float, y: float) -> bool:
        """True when the point lies inside or on the edge."""
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1


class TextBox(NamedTuple):
    """One text of the chart as drawn: its `role` ("title", "note", "busy", "x_title", "y_title",
    "tick", "legend", "legend_more", "colorbar_title", "caption", "message"), the `text` on the canvas,
    the `full` text it stands for (longer when it was cut), its `bbox`, and for a tick label the
    `axis` it belongs to ("x", "y" or "colorbar"; "" otherwise)."""
    role: str
    text: str
    full: str
    bbox: Rect
    axis: str = ""


class AxisInfo(NamedTuple):
    """One axis as planned: `kind` ("numeric", "whole" for whole numbers only, "category"), the
    number of `ticks`, how many were `possible` (categories or whole values in view; a large number
    for a numeric axis), its `length` in pixels, and the number of ticks that length `wanted`
    (length / the style's tick spacing, inside min_ticks..max_ticks; 0 for categories)."""
    kind: str
    ticks: int
    possible: int
    length: float
    wanted: float = 0.0


class LegendEntry(NamedTuple):
    """A legend entry: `name`, `color`, `kind` of swatch ("marker", "line", "box"), the `marker`
    shape for a marker (or for a line with markers; "" for none) and whether the line is `dashed`."""
    name: str
    color: str
    kind: str = "marker"
    marker: str = "circle"
    dashed: bool = False


@dataclass
class ChartLayout:
    """Where everything of a chart is, in canvas pixels: the result of the plan the canvas was (or
    will next be) painted from. A band that is not drawn is None. `left_out` holds one line per
    thing that did not fit, "<what>: <reason>", in the order it gave way, and `gave_way` the names
    of the parts that made room for the plot (a prefix of `GIVE_WAY`, then "plot" when the chart is
    too small); `tick_labels` the tick labels of every axis; `texts` every text on the canvas, tick
    labels included. When `too_small` is true, `plot` is where the plot would have been and nothing
    is drawn in it.

    For the rules that need more than rectangles: `grid` is the number of grid lines per axis (0
    when that axis has none), `font_asked` the family the chart asked Tk for and `font_family` the
    one Tk draws with, `value_coded` true when the colour of a mark encodes a value (a colour bar),
    `shaded` true when the chart may shade mark colours by density, and `mark_slot`/`mark_gap` the
    width of a category's slot and the free pixels between the marks of two neighbouring slots (None
    for charts without slots). `busy` is the busy line's rectangle while the chart is busy.
    `reserved` is empty for a chart whose bands follow its content; after `Chart.reserve()` it
    holds the rooms the chart keeps whatever it shows, by name ("title", "y_title", "y_ticks",
    "x_ticks", "x_title", "legend", "colorbar", "caption"): the plot is what they leave."""
    size: Tuple[int, int] = (0, 0)
    scale: float = 1.0
    shown: str = SHOWN_NONE
    plot: Rect = Rect(0, 0, 0, 0)
    title: Optional[Rect] = None
    note: Optional[Rect] = None
    x_axis: Optional[Rect] = None
    y_axis: Optional[Rect] = None
    legend: Optional[Rect] = None
    colorbar: Optional[Rect] = None
    caption: Optional[Rect] = None
    legend_position: str = "none"
    legend_shown: int = 0
    legend_total: int = 0
    left_out: List[str] = field(default_factory=list)
    tick_labels: List[TextBox] = field(default_factory=list)
    texts: List[TextBox] = field(default_factory=list)
    axes: Dict[str, AxisInfo] = field(default_factory=dict)
    ticks: Dict[str, List[float]] = field(default_factory=dict)
    too_small: bool = False
    min_plot: Tuple[float, float] = (0.0, 0.0)
    gave_way: List[str] = field(default_factory=list)
    busy: Optional[Rect] = None
    grid: Dict[str, int] = field(default_factory=dict)
    font_asked: str = ""
    font_family: str = ""
    value_coded: bool = False
    shaded: bool = False
    mark_slot: Optional[float] = None
    mark_gap: Optional[float] = None
    reserved: Dict[str, Rect] = field(default_factory=dict)

    def bands(self) -> Dict[str, Rect]:
        """The bands that are drawn, by name (the plot is not among them)."""
        out = {}
        for name in ("title", "note", "busy", "x_axis", "y_axis", "legend", "colorbar", "caption"):
            r = getattr(self, name)
            if r is not None:
                out[name] = r
        return out

    def left_out_names(self) -> List[str]:
        """The <what> of every `left_out` line, in order."""
        return [s.split(":", 1)[0] for s in self.left_out]


class Transform:
    """Maps data coordinates to canvas pixels inside the plot rectangle (floats or numpy arrays)."""

    def __init__(self, rect: Rect, view: Sequence[float], y_down: bool = False) -> None:
        self.x0, self.y0, self.x1, self.y1 = [float(v) for v in rect]
        self.xlo, self.xhi, self.ylo, self.yhi = [float(v) for v in view]
        self.y_down = y_down
        self.sx = (self.x1 - self.x0) / ((self.xhi - self.xlo) or 1.0)
        self.sy = (self.y1 - self.y0) / ((self.yhi - self.ylo) or 1.0)

    def px(self, x):
        """Pixel x of data x."""
        return self.x0 + (x - self.xlo) * self.sx

    def py(self, y):
        """Pixel y of data y (upwards unless `y_down`)."""
        if self.y_down:
            return self.y0 + (y - self.ylo) * self.sy
        return self.y1 - (y - self.ylo) * self.sy

    def dx(self, px):
        """Data x of pixel x."""
        return self.xlo + (px - self.x0) / self.sx

    def dy(self, py):
        """Data y of pixel y."""
        if self.y_down:
            return self.ylo + (py - self.y0) / self.sy
        return self.ylo + (self.y1 - py) / self.sy

    def inside(self, px: float, py: float, pad: float = 0.0) -> bool:
        """True when the pixel lies in the plot rectangle (grown by `pad`)."""
        return (self.x0 - pad <= px <= self.x1 + pad) and (self.y0 - pad <= py <= self.y1 + pad)


class _Text(NamedTuple):
    x: float
    y: float
    anchor: str
    token: str
    color: str
    angle: int
    justify: str
    box: TextBox


class _Plan:
    """What `_paint` draws: the layout and the items behind it."""

    def __init__(self) -> None:
        self.layout = ChartLayout()
        self.state = SHOWN_NONE
        self.fits = False
        self.rect = Rect(0, 0, 0, 0)
        self.avail = Rect(0, 0, 0, 0)   # the room the plot was given (a square plot uses part of it)
        self.tr = None                  # type: Optional[Transform]
        self.texts = []                 # type: List[_Text]
        self.xt = []                    # type: List[Tuple[float, float]]   (value, pixel) of every tick
        self.yt = []                    # type: List[Tuple[float, float]]
        self.x_marks = []               # type: List[float]   pixels of the tick marks drawn
        self.y_marks = []               # type: List[float]
        self.grid_x = []                # type: List[float]   pixels of the grid lines, from the plot's left
        self.grid_y = []                # type: List[float]   ... from its top
        self.swatches = []              # type: List[Tuple[float, float, LegendEntry]]
        self.colorbar = None            # type: Optional[dict]
        self.frame = False              # the axis lines are drawn


def ui_family(widget, style: ChartStyle) -> str:
    """The family chart text is drawn in: `style.font_family`, else the theme's body family, else
    the first of `UI_FAMILIES` that Tk has installed, else what TkDefaultFont resolves to. Always
    an installed family: a name Tk cannot resolve silently becomes a serif face on Windows."""
    key = (str(widget.tk), style.font_family)
    fam = _FAMILY.get(key)
    if fam is None:
        try:
            installed = set(tkfont.families(widget))
        except tk.TclError:
            installed = set()
        wanted = [style.font_family, theme_family(widget)] + list(UI_FAMILIES)
        fam = next((f for f in wanted if f and f in installed), None)
        if fam is None:
            try:
                fam = tkfont.Font(root=widget, name="TkDefaultFont", exists=True).actual("family")
            except tk.TclError:
                fam = "Helvetica"
        _FAMILY[key] = fam
    return fam


def _common_prefix(names: Sequence[str]) -> str:
    """What every name begins with, ended at a word (so the part kept starts with a whole word)."""
    if not names:
        return ""
    lo, hi = min(names), max(names)
    n = 0
    while n < len(lo) and n < len(hi) and lo[n] == hi[n]:
        n += 1
    while n > 0 and lo[n - 1].isalnum() and n < len(lo) and lo[n].isalnum():
        n -= 1                          # not inside a word or a number: "row 1" and "row 12" keep their digits
    return lo[:n]


def text_room(room: bool, text: str, reserved: Optional[dict]) -> bool:
    """Whether a line takes room under the plot: a reserved line always, any other when it has a text."""
    return bool(room) if reserved is not None else bool(text)


def _anchor_box(x: float, y: float, w: float, h: float, anchor: str) -> Rect:
    """The rectangle of a text of w x h placed at (x, y) by a Tk anchor."""
    if anchor in ("n", "s", "center"):
        x0 = x - w / 2.0
    elif "e" in anchor:
        x0 = x - w
    else:
        x0 = x
    if anchor in ("w", "e", "center"):
        y0 = y - h / 2.0
    elif "s" in anchor:
        y0 = y - h
    else:
        y0 = y
    return Rect(x0, y0, x0 + w, y0 + h)


class Chart(tk.Canvas):
    """The base canvas of every chart.

    Guarantees: nothing but the data's marks, the grid and reference lines lies inside the plot
    rectangle; every text is measured and placed by the plan and reported by `layout()`; sizes come
    from `style` and scale only with `scale` (the display), never with the canvas; a redraw request
    costs one draw per Tk pass; a resize is debounced; a chart that is not viewable or is suspended
    does not draw until it is shown.

    Subclasses set data through their own `set_data` and fill the hooks `_has_data`, `_home_view`,
    `_axis`, `_legend_entries`, `_draw_marks`, `_hit`, `_tip_text`.
    """

    RESERVE = RESERVE_DEFAULTS  # what `reserve()` keeps by default; a chart class may give its own
    _tip_split = True       # a hover tip that jumps far is repainted in two steps (see `_show_tip`)
    _zoom_axes = "xy"       # which axes the wheel zooms and a drag pans ("" for none)
    _y_down = False         # y grows downwards (rows of a grid, horizontal bars)

    def __init__(self, master, style: Optional[ChartStyle] = None, scale: Optional[float] = None,
                 width: Optional[int] = None, height: Optional[int] = None, reserve: Any = None, **kw) -> None:
        self.style = style or DEFAULT
        self._scale = float(scale) if scale else current_scale(master)
        self._scale_given = bool(scale)
        kw.setdefault("background", self.style.bg)
        kw.setdefault("highlightthickness", 0)
        kw.setdefault("borderwidth", 0)
        if width is None:
            width = int(self.style.d(480, self._scale))
        if height is None:
            height = int(self.style.d(320, self._scale))
        tk.Canvas.__init__(self, master, width=width, height=height, **kw)
        self._fonts = {}
        self._measures = {}
        self._photos = []
        self._title = ""
        self._x_title = ""
        self._y_title = ""
        self._caption = ""
        self._note = ""
        self._legend_pos = "right"
        self._reserve = None            # the rooms kept whatever is shown (`reserve()`), or None
        self._message = None            # (text, kind) while a message is shown
        self._busy = None               # the busy word while the chart is busy
        self._view = None               # None: the home view
        self._version = 0               # grows with every change that needs a new plan
        self._marks_version = 0         # grows with every change that can move or change the marks
        self._painted_marks = None      # (marks version, w, h, scale) of the marks on the canvas
        self._mark_draws = 0
        self._min_key = None
        self._min_size = (0, 0)
        self._family_used = None
        self._shared = 0                # how many characters the category names in view all begin with
        self._plan_key = None
        self._plan_made = None          # the plan of the current state (made by layout() or a draw)
        self._drawn = None              # the plan on the canvas
        self._dirty = True
        self._stale = False
        self._suspended = False
        self._draw_job = None
        self._resize_job = None
        self._last_size = None
        self._draws = 0
        self._plans = 0
        self._can_rotate = tk.TkVersion >= 8.6
        self._hover = None
        self._tip_text_now = ""
        self._hover_cb = None
        self._select_cb = None
        self._press = None
        self._press_view = None
        self._dragged = False
        self.bind("<Configure>", self._on_configure, add="+")
        self.bind("<Map>", self._on_map, add="+")
        self.bind("<Destroy>", self._on_destroy, add="+")
        self.bind("<Motion>", self._on_motion, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        self.bind("<ButtonPress-1>", self._on_press, add="+")
        self.bind("<B1-Motion>", self._on_drag, add="+")
        self.bind("<ButtonRelease-1>", self._on_release, add="+")
        self.bind("<Double-Button-1>", self._on_double, add="+")
        self.bind("<MouseWheel>", self._on_wheel, add="+")
        self.bind("<Button-4>", self._on_wheel, add="+")
        self.bind("<Button-5>", self._on_wheel, add="+")
        self._draw_job = self.after_idle(self._draw_idle)
        if reserve:
            self.reserve(**(dict(reserve) if isinstance(reserve, dict) else {}))

    # ------------------------------------------------------------------------------ public API

    def set_titles(self, title: Optional[str] = None, x: Optional[str] = None, y: Optional[str] = None,
                   caption: Optional[str] = None) -> None:
        """The chart title, the two axis titles and the caption under the plot. None leaves a text
        as it is, "" removes it. Each has its own band; a text longer than its band is cut with an
        ellipsis and the hover over it shows it whole."""
        if title is not None:
            self._title = str(title)
        if x is not None:
            self._x_title = str(x)
        if y is not None:
            self._y_title = str(y)
        if caption is not None:
            self._caption = str(caption)
        self._changed(texts_only=True)

    def reserve(self, on: bool = True, title: Optional[bool] = None, x_title: Optional[bool] = None,
                y_title: Optional[bool] = None, y_tick_chars: Optional[int] = None,
                legend: Optional[str] = None, legend_width: Optional[float] = None,
                legend_lines: Optional[int] = None, caption_lines: Optional[int] = None,
                colorbar: Optional[bool] = None, colorbar_chars: Optional[int] = None,
                square: Optional[bool] = None) -> None:
        """Keep room for every band whatever the chart shows, so that the plot rectangle depends
        on the canvas size and the scale only: the same pixels empty, loading, loaded with one
        point or a million, with short names and the longest, and in error. Call it once, when the
        chart is made (or pass `reserve=True` or `reserve={...}` to the constructor). A
        `ChartPanel` calls it for the chart it is given, so a chart in a panel is reserved without
        being told; a call without arguments keeps what was reserved before, so what the panel's
        factory reserved itself stays. `reserve(False)` goes back to bands that follow the
        content. What is not given keeps what an earlier call set, else the chart class's default
        (`RESERVE`):

        `title`         the title row (it also holds the note and the busy word)
        `x_title`, `y_title`   the lines of the axis titles
        `y_tick_chars`  the room of the labels left of the plot, in characters (digits) of the
                        tick font: values, or the category names of a horizontal bar chart or a
                        heat map. A longer label is cut with an ellipsis; the hover shows it whole
        `legend`        "right", "bottom" or "none": the same as `set_legend` (not given: where
                        the legend is now)
        `legend_width`  at the right: the room of a name in 96-dpi pixels (None:
                        `style.legend_name_max`); the band never takes more than
                        `style.legend_max_frac` of the canvas. Longer names are cut; entries that
                        do not fit the band become "+N more"
        `legend_lines`  at the bottom: how many rows the band holds
        `caption_lines` lines of caption under the plot (0: a caption is not drawn and
                        `left_out` says so)
        `colorbar`, `colorbar_chars`   the colour bar's band and the room of its labels
        `square`        True or False: the plot is (or is never) square whatever the data asks

        When the canvas is too small for the plot, whole bands give way in the order of
        `GIVE_WAY`, as before, but by the canvas size alone: the same bands for any data."""
        if not on:
            if self._reserve is not None:
                self._reserve = None
                self._changed()
            return
        if legend is not None:
            if legend not in ("right", "bottom", "none"):
                raise ValueError("legend position must be 'right', 'bottom' or 'none', not %r" % (legend,))
            self._legend_pos = legend
        new = dict(RESERVE_DEFAULTS)
        new.update(self.RESERVE)
        if self._reserve is not None:
            new.update(self._reserve)
        given = {"title": title, "x_title": x_title, "y_title": y_title, "y_tick_chars": y_tick_chars,
                 "legend_width": legend_width, "legend_lines": legend_lines, "caption_lines": caption_lines,
                 "colorbar": colorbar, "colorbar_chars": colorbar_chars}
        new.update((k, v) for k, v in given.items() if v is not None)
        if square is not None:
            new["square"] = bool(square)
        for key in ("y_tick_chars", "legend_lines", "caption_lines", "colorbar_chars"):
            new[key] = max(0, int(new[key]))
        new["legend_lines"] = max(1, new["legend_lines"])
        self._reserve = new
        self._changed()

    def reserved(self) -> Optional[dict]:
        """What `reserve()` keeps (a copy, with "legend": the legend's position), or None for a
        chart whose bands follow its content."""
        if self._reserve is None:
            return None
        return dict(self._reserve, legend=self._legend_pos)

    def set_note(self, text: str) -> None:
        """A short note at the right end of the title row ("showing 1,000 of 200,000"), never
        over the plot; "" removes it."""
        self._note = str(text or "")
        self._changed(texts_only=True)

    def set_busy(self, busy: bool = True, text: Optional[str] = None) -> None:
        """The chart's own busy state, so that nothing has to be laid over the plot: a line in
        `style.busy` just above the plot's top edge and, when the chart has a title row (a title or
        a note), the word (`text`, default `style.busy_text`) at its right end in the note's place.
        The data stays drawn and the plot rectangle does not move; the marks are not painted again.
        A chart without a title row shows the line only and says so in `layout().left_out`."""
        new = (str(text) if text else self.style.busy_text) if busy else None
        if new != self._busy:
            self._busy = new
            self._changed(texts_only=True)

    def is_busy(self) -> bool:
        """True between `set_busy()` and `set_busy(False)`."""
        return self._busy is not None

    def min_size(self) -> Tuple[int, int]:
        """(width, height) in pixels, at the chart's scale, of the smallest canvas on which the
        chart as it is now (its data, titles, caption, note and legend position) draws its plot at
        `style.min_plot_w` x `min_plot_h` with nothing giving way: no "Too small", no title, axis
        title, legend or caption left out for room (a long legend may still end in "+N more"). It
        holds for every larger canvas too: the width reserves the widest y tick labels any plot
        height brings, and a legend at the right its uncut names. A panel reserves this; a layout
        test asserts the canvas is never under it. It changes with the titles, the legend position
        and the data, so read it after they are set (the result is kept until one of them changes)."""
        key = (self._version, self._scale)
        if self._min_key == key:
            return self._min_size
        mw, mh = self._min_plot()
        if self._square():
            mw = mh = max(mw, mh)
        w, h = int(mw * 3), int(mh * 4)
        plan = None
        for _ in range(12):
            plan = self._plan_at(w, h, set(), [], self._label_floors(w))
            a = plan.avail
            if a.height <= 0 or a.width <= 0:       # not even the bands fit: find them on a larger canvas
                w, h = int(w + mw), int(h + 2 * mh)
                continue
            nw = int(math.ceil(w - a.width + mw))
            nh = int(math.ceil(h - a.height + mh))
            if (nw, nh) == (w, h):
                break
            w, h = nw, nh
        for _ in range(64):                         # whole pixels: the plot's edges are rounded
            plan = self._plan_at(w, h, set(), [], self._label_floors(w))
            if plan.fits:
                break
            short_w = plan.rect.width < plan.layout.min_plot[0] or plan.avail.width <= 0
            short_h = plan.rect.height < plan.layout.min_plot[1] or plan.avail.height <= 0
            w, h = w + (1 if short_w else 0), h + (1 if short_h or not short_w else 0)
        self._min_key, self._min_size = key, (w, h)
        return self._min_size

    def _label_floors(self, w: int) -> Dict[str, float]:
        """The widest the y tick labels ("y") and the colour bar ("cb") get at any plot height, on
        a canvas `w` wide. A taller plot has more ticks, a finer step and so wider labels ("0.25"
        for "0.5"), and shows category names a lower one thins away: `min_size` reserves the widest,
        so that a canvas larger than it never has less room for the plot."""
        st = self.style
        if not self._has_data() or self._reserve is not None:
            return {}                   # reserved rooms do not follow the labels
        out = {}
        view = self._clamp_view(self._view if self._view is not None else self._home_view())
        lo, hi = view[2], view[3]
        cap = max(self._tw("0", "tick"), w * 0.3)
        lengths = [k * self._d(st.y_tick_spacing) for k in range(st.min_ticks, st.max_ticks + 1)]
        spec = self._axis("y")
        if spec is not None and spec.get("kind") == "category":
            names = spec.get("names") or []
            cap = min(self._d(st.category_label_max), cap)
            longest = heapq.nlargest(8, names, key=lambda s: len(str(s)))
            out["y"] = max([0.0] + [self._tw(self._cut(str(s), cap, "tick"), "tick") for s in longest])
        elif spec is not None and hi != lo:
            widest = 0.0
            for length in lengths:
                t = self._axis_ticks("y", lo, hi, length, lambda v, s=length / (hi - lo): (v - lo) * s, cap)
                widest = max([widest] + [self._tw(text, "tick") for _, _, text, _ in t["labels"]])
            out["y"] = widest
        cbar = self._colorbar()
        if cbar is not None:
            out["cb"] = max(self._colorbar_plan(cbar, length)["width"] for length in lengths)
        return out

    def set_legend(self, position: str = "right") -> None:
        """Where the legend stands: "right" of the plot, at the "bottom" under the x axis title, or
        "none". It is never drawn over the plot: with many entries it takes more columns (right) or
        rows (bottom) of its band and is then cut with "+N more"."""
        if position not in ("right", "bottom", "none"):
            raise ValueError("legend position must be 'right', 'bottom' or 'none', not %r" % (position,))
        self._legend_pos = position
        self._changed()

    def show_message(self, text: str, kind: str = "info") -> None:
        """A message ("Loading", an error with kind="error") in the plot's place. The data, the
        bands and the plot rectangle stay as they are, so nothing around the chart moves;
        `clear_message()` brings the data back."""
        self._message = (str(text or ""), "error" if kind == "error" else "info")
        self._changed()

    def clear_message(self) -> None:
        """Remove the message: the data (or the empty text) shows again."""
        if self._message is not None:
            self._message = None
            self._changed()

    def clear(self) -> None:
        """Remove the data and any message: the empty text (`style.empty_text`) shows in the plot's
        place, in the same layout."""
        self._clear_data()
        self._message = None
        self._view = None
        self._changed()

    def set_scale(self, scale: Optional[float]) -> None:
        """The display scale this chart draws at (1.0 at 96 dpi, 1.25 at 120); None follows the
        theme (or Tk) again. Fonts, markers, strokes and paddings all follow."""
        self._scale_given = bool(scale)
        self._scale = float(scale) if scale else current_scale(self)
        self._drop_fonts()
        self._family_used = None
        self._changed()

    def scale(self) -> float:
        """The display scale the chart draws at."""
        return self._scale

    def on_hover(self, callback: Optional[Callable[[Any], None]]) -> None:
        """`callback(payload)` when the pointer comes over a mark, `callback(None)` when it leaves."""
        self._hover_cb = callback

    def on_select(self, callback: Optional[Callable[[Any], None]]) -> None:
        """`callback(payload)` when a mark is clicked (not after a drag)."""
        self._select_cb = callback

    def reset_view(self) -> None:
        """Back to the view that shows all the data (also a double click)."""
        self._view = None
        self._changed()

    def redraw(self) -> None:
        """Ask for a full draw, marks included (after a change the chart cannot know of). Any
        number of requests in one Tk pass cost one draw, at idle; a chart that is not viewable or
        is suspended marks itself stale instead and draws when shown."""
        self._version += 1
        self._marks_version += 1
        self._schedule()

    def _schedule(self) -> None:
        """One draw at idle for any number of calls; what it paints is decided when it runs."""
        self._dirty = True
        if self._draw_job is None:
            try:
                self._draw_job = self.after_idle(self._draw_idle)
            except tk.TclError:
                pass

    def draw_now(self) -> None:
        """Draw at once, viewable or not (a capture, a test). Cancels a pending draw. The marks
        are painted when the data, the view, the size, the scale or the plot rectangle changed
        since they were last painted, or `redraw()` was called; otherwise only the texts are."""
        self._cancel_jobs()
        w, h = self._size()
        plan = self._plan(w, h)
        old = self._drawn
        if (old is not None and self._painted_marks == (self._marks_version, w, h, self._scale)
                and old.rect == plan.rect and old.state == plan.state and old.frame == plan.frame
                and len(old.swatches) == len(plan.swatches)):
            self._paint_texts(plan)             # only a text changed: the marks stay as they are
        else:
            self._paint(plan, w, h)
            self._painted_marks = (self._marks_version, w, h, self._scale)
            self._mark_draws += 1
        self._drawn = plan
        self._dirty = False
        self._stale = False
        self._draws += 1

    def layout(self) -> ChartLayout:
        """The layout of the chart's current state at its current size. It is planned without
        painting, so it is right even while a draw is pending or the chart is stale; the next draw
        paints exactly this plan."""
        w, h = self._size()
        return self._plan(w, h).layout

    def to_pixel(self, x: float, y: float) -> Optional[Tuple[float, float]]:
        """The canvas pixel of the data point (x, y) in the view that is drawn (for a category
        axis: the category's index); None while no data is drawn. For a mark of your own beside
        the chart's, and for a test that reads what was painted at a point."""
        plan = self._drawn
        if plan is None or plan.tr is None:
            return None
        return float(plan.tr.px(float(x))), float(plan.tr.py(float(y)))

    def suspend(self) -> None:
        """Stop drawing (the chart's tab is hidden): requests only mark the chart stale."""
        self._suspended = True

    def resume(self) -> None:
        """Draw again; a stale chart redraws once, at idle."""
        self._suspended = False
        if self._stale or self._dirty:
            self._schedule()

    def is_stale(self) -> bool:
        """True when a draw was asked for while the chart could not be seen and has not run yet."""
        return self._stale

    def test_state(self) -> dict:
        """What a test may read: draws made so far (`mark_draws` of them painted the marks, the
        others only texts), plans made, pending, stale and busy flags, what is shown, the size
        planned for, the scale, the legend position, the hover payload, the tip's text, the number
        of images the chart holds and the names of its Tk fonts. Every field is read from memory:
        no Tk call, no plan."""
        lay = self._drawn.layout if self._drawn is not None else ChartLayout()
        return {"draws": self._draws, "mark_draws": self._mark_draws, "plans": self._plans, "stale": self._stale,
                "busy": self._busy is not None, "photos": len(self._photos),
                "fonts": sorted(f.name for f in self._fonts.values()),
                "pending": bool(self._dirty or self._draw_job is not None or self._resize_job is not None),
                "suspended": self._suspended, "shown": lay.shown, "size": lay.size, "scale": self._scale,
                "legend": self._legend_pos, "hover": self._hover, "reserved": self._reserve is not None,
                "tip": self._tip_text_now}

    # ------------------------------------------------------------------- hooks for subclasses

    def _has_data(self) -> bool:
        return False

    def _clear_data(self) -> None:
        pass

    def _home_view(self) -> Tuple[float, float, float, float]:
        """(xlo, xhi, ylo, yhi) showing all the data."""
        return 0.0, 1.0, 0.0, 1.0

    def _clamp_view(self, view):
        """The nearest allowed view (category axes stay inside their categories)."""
        return view

    def _axis(self, which: str) -> Optional[dict]:
        """The kind of axis "x" or "y": {"kind": "numeric"}, {"kind": "whole"} (whole numbers
        only), {"kind": "category", "names": [...]} or None for no axis."""
        return {"kind": "numeric"}

    def _grid(self, which: str) -> bool:
        """Whether grid lines are drawn at the ticks of axis `which` (never for categories)."""
        return True

    def _square(self) -> bool:
        """True: the plot rectangle is made square."""
        return False

    def _legend_entries(self) -> List[LegendEntry]:
        return []

    def _caption_lines_extra(self) -> List[str]:
        """Lines the chart adds to the caption (the names of reference lines when there is no legend)."""
        return []

    def _own_note(self) -> str:
        """Words the chart itself writes in the note's place when `set_note` gave none (a scatter
        that draws a sample: "showing N of M")."""
        return ""

    def _colorbar(self) -> Optional[dict]:
        """{"limits": (lo, hi), "cmap": name, "title": text} for a colour bar, or None."""
        return None

    def _marks_left_out(self) -> List[str]:
        """`left_out` lines about the marks themselves (drawn thinned without numpy)."""
        return []

    def _draw_marks(self, plan: _Plan) -> None:
        """The marks, inside `plan.rect` (anything beyond it is masked afterwards)."""

    def _hit(self, x: float, y: float):
        """The payload of the mark at a pixel, or None."""
        return None

    def _tip_text(self, payload) -> str:
        return str(payload)

    def _mark_xy(self, payload) -> Optional[Tuple[float, float]]:
        """The pixel of a mark, for the hover ring, or None."""
        return None

    # ------------------------------------------------------------------------ text and tokens

    _TOKENS = {"title": "title_pt", "axis_title": "axis_title_pt", "tick": "tick_pt", "legend": "legend_pt",
               "caption": "caption_pt", "message": "message_pt", "tip": "tip_pt"}

    def _font(self, token: str):
        f = self._fonts.get(token)
        if f is None:
            st = self.style
            bold = token == "title" and st.title_bold
            f = tkfont.Font(root=self, family=ui_family(self, st),
                            size=-st.font_px(getattr(st, self._TOKENS[token]), self._scale),
                            weight="bold" if bold else "normal")
            f.delete_font = False  # the chart deletes it, on the Tk thread: see _drop_fonts
            self._fonts[token] = f
        return f

    def _drop_fonts(self) -> None:
        """Delete the chart's named fonts here, on the Tk thread. A Font object left to the garbage
        collector deletes its Tk font from whichever thread collects it, and a Tk call from a
        thread that is not the interpreter's waits for the main loop: a second per font when no
        main loop is running, which stalls a worker thread for as long as the chart had fonts."""
        fonts, self._fonts, self._measures = self._fonts, {}, {}
        for f in fonts.values():
            try:
                self.tk.call("font", "delete", f.name)
            except (tk.TclError, RuntimeError):
                pass

    def _tw(self, s: str, token: str = "tick") -> float:
        """The width of `s` in the token's font (cached: a Tk measure is a round trip)."""
        key = (s, token)
        w = self._measures.get(key)
        if w is None:
            if len(self._measures) > 20000:
                self._measures.clear()
            font = self._font(token)
            w = self._measures[key] = font.measure(s)   # tkkit: allow measure - the chart's one cached measure
        return w

    def _lh(self, token: str = "tick") -> int:
        """The line height of the token's font."""
        key = (None, token)
        v = self._measures.get(key)
        if v is None:
            v = self._measures[key] = self._font(token).metrics("linespace")
        return v

    def _cut(self, s: str, max_w: float, token: str = "tick", where: str = "end") -> str:
        """`s` whole when it fits `max_w` pixels, else cut with an ellipsis at its end (at a word's
        end when one is near) or in its middle; "" when not even a character and the ellipsis fit."""
        s = str(s)
        if max_w <= 0 or not s:
            return ""
        if self._tw(s, token) <= max_w:
            return s
        if where == "distinct":             # without what all names begin with: "...3 (filtered)"
            rest = s[self._shared:] if 0 < self._shared < len(s) else s
            if self._tw(ELLIPSIS + rest, token) <= max_w:
                return ELLIPSIS + rest
            best = ""
            for keep in range(1, len(rest)):
                cand = ELLIPSIS + rest[:keep].rstrip() + ELLIPSIS
                if self._tw(cand, token) > max_w:
                    break
                best = cand
            return best
        if where == "middle":
            best, lo, hi = "", 1, len(s) - 1
            while lo <= hi:
                keep = (lo + hi) // 2
                head = (keep + 1) // 2
                cand = s[:head].rstrip() + ELLIPSIS + s[len(s) - (keep - head):].lstrip()
                if self._tw(cand, token) <= max_w:
                    best, lo = cand, keep + 1
                else:
                    hi = keep - 1
            return best
        lo, hi = 0, len(s) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self._tw(s[:mid].rstrip() + ELLIPSIS, token) <= max_w:
                lo = mid
            else:
                hi = mid - 1
        if lo <= 0:
            return ""
        head = s[:lo]
        space = head.rfind(" ")
        if s[lo:lo + 1] not in ("", " ") and space >= max(1, lo - 10):
            head = head[:space]             # end at a word rather than inside one
        opened = head.rfind("(")
        if opened > 0 and opened > head.rfind(")") and head[:opened].strip():
            head = head[:opened]            # nor inside a parenthesis: "Height (n" says less than "Height"
        return head.rstrip(" ,;:(-") + ELLIPSIS

    def _wrap(self, text: str, max_w: float, token: str, max_lines: int) -> List[str]:
        """`text` wrapped at words to `max_w` pixels; with more than `max_lines` lines the last
        kept one ends in an ellipsis, and a word wider than a line is cut with one."""
        lines = []
        for para in str(text).split("\n"):
            cur = ""
            for word in para.split(" "):
                t = word if not cur else cur + " " + word
                if not cur or self._tw(t, token) <= max_w:
                    cur = t
                else:
                    lines.append(cur)
                    cur = word
            lines.append(cur)
        lines = [t for t in (self._cut(t, max_w, token) for t in lines) if t]
        if len(lines) > max(1, max_lines):
            lines = lines[:max(1, max_lines)]
            last = lines[-1].rstrip(ELLIPSIS).rstrip()
            while last and self._tw(last + ELLIPSIS, token) > max_w:
                last = last[:-1].rstrip()
            lines[-1] = last + ELLIPSIS
        return lines

    def _d(self, px96: float) -> float:
        return self.style.d(px96, self._scale)

    def _pt(self, points: float) -> float:
        return self.style.px(points, self._scale)

    def _marker_r(self) -> float:
        """The radius of a point marker, pixels."""
        return self._pt(self.style.marker_pt) / 2.0

    # -------------------------------------------------------------------------------- planning

    def _changed(self, texts_only: bool = False) -> None:
        """Something changed. `texts_only`: a text outside the plot; when the new plan leaves the
        plot rectangle where it is, the draw repaints the texts and keeps the marks."""
        self._version += 1
        if not texts_only:
            self._marks_version += 1
        self._schedule()

    def _family(self) -> Tuple[str, str]:
        """(the family asked of Tk, the family Tk draws the tick font with)."""
        if self._family_used is None:
            self._family_used = (ui_family(self, self.style), str(self._font("tick").actual("family")))
        return self._family_used

    def _mark_spacing(self, tr: "Transform") -> Optional[Tuple[float, float]]:
        """(slot, gap) in pixels for a chart whose marks stand in category slots: the slot's width
        and the free room between the marks of two neighbouring slots. None for other charts."""
        return None

    def _shades(self) -> bool:
        """True when the chart may shade the colours of its marks by density."""
        return False

    def _size(self) -> Tuple[int, int]:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1 or h <= 1:
            try:
                w = int(self.winfo_pixels(self.cget("width")))
                h = int(self.winfo_pixels(self.cget("height")))
            except tk.TclError:
                w, h = 0, 0
        return w, h

    def _state_now(self) -> str:
        if self._message is not None:
            return SHOWN_ERROR if self._message[1] == "error" else SHOWN_MESSAGE
        return SHOWN_DATA if self._has_data() else SHOWN_EMPTY

    def _present(self) -> List[str]:
        """What of `GIVE_WAY` this chart has and so can let give way, in order."""
        data = self._has_data()
        res = self._reserve
        if res is not None:             # whole bands, by what is reserved: the same for any data
            has = {OUT_CAPTION: res["caption_lines"] > 0, OUT_LEGEND_ENTRIES: False,
                   OUT_LEGEND: self._legend_pos != "none", OUT_AXIS_TITLES: res["x_title"] or res["y_title"],
                   OUT_TITLE: res["title"]}
            return [name for name in GIVE_WAY if has[name]]
        has = {OUT_CAPTION: bool(self._caption or (data and self._caption_lines_extra())),
               OUT_LEGEND_ENTRIES: data and self._legend_pos != "none" and bool(self._legend_entries()),
               OUT_AXIS_TITLES: bool(self._x_title or self._y_title),
               OUT_TITLE: bool(self._title)}
        has[OUT_LEGEND] = has[OUT_LEGEND_ENTRIES]
        return [name for name in GIVE_WAY if has[name]]

    def _plan(self, w: int, h: int) -> _Plan:
        key = (w, h, self._version, self._scale)
        if self._plan_made is not None and self._plan_key == key:
            return self._plan_made
        self._plans += 1
        present = self._present()
        plan = None
        for level in range(len(present) + 1):
            plan = self._plan_at(w, h, set(present[:level]), present[:level])
            if plan.fits:
                break
        if not plan.fits:
            plan = self._plan_too_small(w, h, plan, present)
        self._plan_key, self._plan_made = key, plan
        return plan

    def _min_plot(self) -> Tuple[float, float]:
        return self._d(self.style.min_plot_w), self._d(self.style.min_plot_h)

    def _plan_too_small(self, w: int, h: int, tried: _Plan, present: List[str]) -> _Plan:
        st = self.style
        plan = _Plan()
        lay = plan.layout
        lay.size, lay.scale, lay.shown, lay.too_small = (w, h), self._scale, SHOWN_TOO_SMALL, True
        lay.min_plot = self._min_plot()
        r = tried.rect
        lay.plot = plan.rect = Rect(r.x0, r.y0, max(r.x0, r.x1), max(r.y0, r.y1))
        lay.legend_position = self._legend_pos
        lay.gave_way = list(tried.layout.gave_way) + [OUT_PLOT]
        lay.left_out = list(tried.layout.left_out)
        lay.left_out.append("%s: %d x %d px is left for it on a canvas of %d x %d, under the minimum %d x %d"
                            % (OUT_PLOT, max(0, r.width), max(0, r.height), w, h, lay.min_plot[0], lay.min_plot[1]))
        plan.state = SHOWN_TOO_SMALL
        pad = self._d(st.pad) / 2.0
        text = self._cut(st.too_small_text, w - 2 * pad, "message")
        if text and self._lh("message") <= h - 2 * pad:
            self._add_text(plan, "message", w / 2.0, h / 2.0, text, st.too_small_text, "center", "message",
                           st.muted)
        return plan

    def _add_text(self, plan: _Plan, role: str, x: float, y: float, text: str, full: str, anchor: str,
                  token: str, color: str, axis: str = "", angle: int = 0, justify: str = "left") -> Optional[Rect]:
        """Record one text of the plan: nothing reaches the canvas as text any other way."""
        if not text:
            return None
        lines = text.split("\n")
        tw = max(self._tw(t, token) for t in lines)
        th = self._lh(token) * len(lines)
        box = _anchor_box(x, y, th, tw, anchor) if angle else _anchor_box(x, y, tw, th, anchor)
        tb = TextBox(role, text, full, box, axis)
        plan.texts.append(_Text(x, y, anchor, token, color, angle, justify, tb))
        plan.layout.texts.append(tb)
        if role == "tick":
            plan.layout.tick_labels.append(tb)
        return box

    def _axis_ticks(self, which: str, lo: float, hi: float, length: float, to_px: Callable[[float], float],
                    max_label: float, limits: Tuple[Optional[float], Optional[float]] = (None, None),
                    fit: Optional[float] = None) -> dict:
        """The ticks of one axis for a view range on `length` pixels: {"kind", "ticks": [(value,
        pixel)], "labels": [(value, pixel, text, full)], "possible", "grid"}. Numeric axes get at
        least `style.min_ticks` ticks, whatever room their labels have; the labels are thinned
        afterwards (`ticks.thin_numeric`) and categories by a round stride (`ticks.category_labels`).
        `fit`: the reserved width of the labels of a y axis; a number wider than it is cut
        (`_fit_labels`) and keeps its whole text as `full`."""
        st = self.style
        spec = self._axis(which)
        out = {"kind": "none", "ticks": [], "labels": [], "possible": 0, "grid": False, "wanted": 0.0}
        if spec is None or length <= 0 or not (math.isfinite(lo) and math.isfinite(hi)) or hi == lo:
            return out
        kind = spec.get("kind", "numeric")
        out["kind"] = kind
        horizontal = which == "x"
        gap = self._d(st.gap)
        if kind == "category":
            names = spec.get("names") or []
            a, b = (lo, hi) if lo <= hi else (hi, lo)
            first = max(0, int(math.ceil(a - 1e-9)))
            last = min(len(names) - 1, int(math.floor(b + 1e-9)))
            out["possible"] = max(0, last - first + 1)
            slot = length / abs(hi - lo)
            cap = min(self._d(st.category_label_max), max_label)
            room_of = None
            if horizontal and limits[0] is not None:
                # a label stays centred on its slot: the canvas edge (or the band beside the plot)
                # leaves it this much room, on both sides of the slot's centre
                def room_of(i):
                    p = to_px(float(i))
                    return 2.0 * min(p - limits[0], limits[1] - p)

            def labelled(where):
                return _ticks.category_labels(names, first, last, slot, lambda s: self._tw(s, "tick"),
                                              lambda s, w: self._cut(s, w, "tick", where), cap,
                                              gap if horizontal else max(1.0, gap / 3.0), along=horizontal,
                                              line_px=self._lh("tick"), room_of=room_of)
            def same(found):
                return len(set(t for _, t in found)) < len(set(str(names[i]) for i, _ in found))
            pairs = labelled("end")
            if same(pairs):
                pairs = labelled("middle")      # names that differ only at their end: keep both ends
                if same(pairs):                 # ... or only in their middle: keep the part that differs
                    self._shared = len(_common_prefix([str(names[i]) for i in range(first, last + 1)]))
                    other = labelled("distinct")
                    if len(other) >= len(pairs) and not same(other):
                        pairs = other
            for i, text in pairs:
                p = to_px(float(i))
                out["ticks"].append((float(i), p))
                out["labels"].append((float(i), p, text, str(names[i])))
            return out
        spacing = self._d(st.x_tick_spacing if horizontal else st.y_tick_spacing)
        target = min(float(st.max_ticks), max(float(st.min_ticks), length / spacing))
        out["wanted"] = target
        if kind == "whole":
            values = _ticks.whole_ticks(lo, hi, target, st.min_ticks)
            a, b = (lo, hi) if lo <= hi else (hi, lo)
            out["possible"] = max(0, int(math.floor(b + 1e-9) - math.ceil(a - 1e-9) + 1))
            texts = ["%d" % int(round(v)) for v in values]
        else:
            values = _ticks.nice_ticks(lo, hi, target, st.min_ticks)
            out["possible"] = 10 ** 6
            step = _ticks.tick_step_of(values)
            texts = [_ticks.format_tick(v, step) for v in values]
        out["grid"] = self._grid(which)
        pixels = [to_px(v) for v in values]
        out["ticks"] = list(zip(values, pixels))
        if horizontal:
            sizes = [self._tw(t, "tick") for t in texts]
            keep = _ticks.thin_numeric(values, pixels, sizes, gap, limits[0], limits[1])
        else:
            sizes = [float(self._lh("tick"))] * len(texts)
            keep = _ticks.thin_numeric(values, pixels, sizes, max(1.0, gap / 3.0))
        shown = texts
        if fit is not None and not horizontal:
            shown = self._fit_labels([texts[i] for i in keep], fit)
            shown = dict(zip(keep, shown))
        out["labels"] = [(values[i], pixels[i], shown[i], texts[i]) for i in keep]
        return out

    def _fit_labels(self, texts: List[str], room: float, token: str = "tick") -> List[str]:
        """`texts` as they are when each fits `room` pixels; else every one that does not is cut
        with an ellipsis, so that two different labels never read the same: at the end, else in
        the middle, else down to the part in which they differ ("123456.7891" and "123456.7892"
        become "…7891" and "…7892"). A label that cannot be shown at all is "" (left out)."""
        if all(self._tw(t, token) <= room for t in texts):
            return list(texts)
        distinct = len(set(texts))
        out = list(texts)
        for where in ("end", "middle"):
            out = [self._cut(t, room, token, where) for t in texts]
            if len(set(out)) == distinct and all(out):
                return out
        self._shared = len(_common_prefix(list(texts)))
        other = [self._cut(t, room, token, "distinct") for t in texts]
        return other if len(set(other)) == distinct and all(other) else out

    def _legend_room(self) -> Tuple[float, float, float]:
        """(row height, the room one entry needs at least, the width of the reserved band of a
        legend at the right for a canvas-independent name room) in pixels."""
        st = self.style
        sw, gap = self._d(st.legend_swatch), self._d(st.gap)
        row_h = max(self._lh("legend") + max(2.0, gap / 3.0), sw)
        least = sw + gap / 2.0 + self._tw("Ww" + ELLIPSIS, "legend") + gap
        name = (self._reserve or {}).get("legend_width")
        band = sw + gap / 2.0 + self._d(st.legend_name_max if name is None else float(name)) + gap * 1.5
        return row_h, least, band

    def _legend_plan(self, entries: List[LegendEntry], position: str, reduced: bool, w: int, plot_h: float,
                     spare: Optional[float] = None, band: Optional[float] = None):
        """How the legend lies in its band: {"cols", "rows", "cell", "row_h", "shown", "more",
        "width", "height"}, or None when it has no room at all. At the right the entries fill
        columns downwards and take as many columns as `style.legend_max_frac` of the canvas holds
        (and no more than `spare`, the width the plot can give up and stay at its minimum: a wider
        canvas never costs the plot its room to one more legend column);
        at the bottom they fill rows, up to `style.legend_max_rows`. What does not fit is counted in
        "more" and drawn as "+N more" in the last cell. `reduced` (legend entries gave way): one
        column or one row. `band` (a reserved legend): at the right the width the band has, which
        the columns fill and never leave; at the bottom the number of rows it has."""
        st = self.style
        n = len(entries)
        if not n:
            return None
        sw, gap, pad = self._d(st.legend_swatch), self._d(st.gap), self._d(st.pad)
        row_h = max(self._lh("legend") + max(2.0, gap / 3.0), sw)
        longest = heapq.nlargest(8, entries, key=lambda e: len(e.name))
        name_w = min(max(self._tw(e.name, "legend") for e in longest), self._d(st.legend_name_max))
        more_w = self._tw("+%d more" % n, "legend")
        cell = sw + gap / 2.0 + max(name_w, more_w) + gap * 1.5
        least = sw + gap / 2.0 + self._tw("Ww" + ELLIPSIS, "legend") + gap
        if position == "right" and band is not None:
            if band < least:
                return None
            cell = min(cell, band)
            rows = max(1, int(plot_h // row_h))
            cols = max(1, min(int(math.ceil(n / float(rows))), int(band // cell)))
        elif position == "right":
            room = w * st.legend_max_frac
            if room < least:
                return None
            if reduced:
                room = max(least, 0.6 * room)
            if spare is not None:
                room = max(least, min(room, spare))
            cell = min(cell, room)
            rows = max(1, int(plot_h // row_h))
            cols = max(1, min(int(math.ceil(n / float(rows))), int(room // cell)))
            if reduced:
                cols = 1
        else:
            room = w - 2 * pad
            if room < least:
                return None
            cell = min(cell, room)
            cols = max(1, int(room // cell))
            most = int(band) if band is not None else (1 if reduced else st.legend_max_rows)
            rows = max(1, min(int(math.ceil(n / float(cols))), most))
            cols = min(cols, int(math.ceil(n / float(rows))))
        cap = rows * cols
        shown = n if n <= cap else cap - 1
        items = shown + (1 if shown < n else 0)
        used_rows = min(rows, items) if position == "right" else int(math.ceil(items / float(cols)))
        return {"cols": cols, "rows": rows, "cell": cell, "row_h": row_h, "shown": shown, "more": n - shown,
                "width": cols * cell, "height": used_rows * row_h}

    def _plan_at(self, w: int, h: int, gone: set, order: List[str],
                 floors: Optional[Dict[str, float]] = None) -> _Plan:
        """The plan on a canvas of w x h with the parts in `gone` left out (`order`: the same, in
        the order they gave way). `floors` (only `min_size` passes it) are least widths for the y
        tick labels and the colour bar.

        With reserved bands (`reserve()`) every band has the room that was reserved, whether or
        not it holds anything, and nothing below reads the data to size a band: the plot rectangle
        follows from w, h, the scale and what is reserved (less the bands in `gone`)."""
        st = self.style
        floors = floors or {}
        res = self._reserve
        plan = _Plan()
        lay = plan.layout
        state = self._state_now()
        data = self._has_data()
        lay.size, lay.scale, lay.shown = (w, h), self._scale, state
        lay.min_plot = self._min_plot()
        lay.legend_position = self._legend_pos
        plan.state = state
        pad, gap = self._d(st.pad), self._d(st.gap)
        tick_len = self._pt(st.tick_len_pt)
        reasons = {OUT_CAPTION: "no room under the plot", OUT_LEGEND_ENTRIES: "the legend was made smaller",
                   OUT_LEGEND: "no room beside or under the plot", OUT_AXIS_TITLES: "no room beside the axes",
                   OUT_TITLE: "no room above the plot"}
        lay.gave_way = list(order)
        for name in order:
            lay.left_out.append("%s: %s (the plot would be under %d x %d px)"
                                % (name, reasons[name], lay.min_plot[0], lay.min_plot[1]))
        lay.left_out.extend(self._marks_left_out() if data else [])

        # what has a band: by content, or (reserved) by what the chart keeps whatever it shows
        if res is None:
            title = self._title if OUT_TITLE not in gone else ""
            x_title = self._x_title if OUT_AXIS_TITLES not in gone else ""
            y_title = self._y_title if OUT_AXIS_TITLES not in gone else ""
            row_title, room_x_title, room_y_title = bool(title), bool(x_title), bool(y_title)
            cap_room = st.caption_max_lines if OUT_CAPTION not in gone else 0
        else:
            row_title = res["title"] and OUT_TITLE not in gone
            room_x_title = res["x_title"] and OUT_AXIS_TITLES not in gone
            room_y_title = res["y_title"] and OUT_AXIS_TITLES not in gone
            title = self._title if row_title else ""
            x_title = self._x_title if room_x_title else ""
            y_title = self._y_title if room_y_title else ""
            cap_room = min(st.caption_max_lines, res["caption_lines"]) if OUT_CAPTION not in gone else 0
            for text, kept, flag, what in ((self._title, res["title"], OUT_TITLE, "title"),
                                           (self._x_title, res["x_title"], OUT_AXIS_TITLES, "x axis title"),
                                           (self._y_title, res["y_title"], OUT_AXIS_TITLES, "y axis title")):
                if text and not kept and flag not in gone:
                    lay.left_out.append("%s: the chart reserves no room for it" % what)
        note_text = self._note or (self._own_note() if data else "")
        ax_x = self._axis("x") if data else None
        ax_y = self._axis("y") if data else None
        has_x = ax_x is not None or not data or res is not None    # an empty chart keeps the room of its axes
        has_y = ax_y is not None or not data or res is not None
        legend_on = self._legend_pos != "none" and OUT_LEGEND not in gone
        entries = self._legend_entries() if data and legend_on else []
        reduced = OUT_LEGEND_ENTRIES in gone
        lay.legend_total = len(self._legend_entries()) if data else 0
        cap_lines = []
        raw = [t for t in self._caption.split("\n") if t.strip()] if self._caption else []
        raw += self._caption_lines_extra() if data else []
        if OUT_CAPTION not in gone:
            cap_lines = raw[:cap_room]
            if len(raw) > len(cap_lines):
                lay.left_out.append("%s: %d of %d lines shown (%s)"
                                    % (OUT_CAPTION, len(cap_lines), len(raw),
                                       "at most %d" % st.caption_max_lines if res is None
                                       else "the chart reserves %d" % res["caption_lines"]))

        # ---- vertical bands: they depend on the canvas width only
        y_rot = room_y_title and self._can_rotate
        top = pad
        if res is None:
            head = max(self._lh("title") if title else 0, self._lh("caption") if note_text else 0)
        else:
            head = max(self._lh("title"), self._lh("caption")) if row_title else 0
            if note_text and not head and OUT_TITLE not in gone:
                lay.left_out.append("note: the chart reserves no title row to write %r in" % note_text)
        if head:
            top += head + gap
        if room_y_title and not y_rot:          # no rotated text in this Tk: the y title lies above the plot
            top += self._lh("axis_title") + gap / 2.0
        if not head:
            top += self._lh("tick") / 2.0       # the topmost y tick label reaches half a line above the plot
        bottom = h - pad
        cap_h = (len(cap_lines) if res is None else cap_room) * self._lh("caption")
        if cap_h:
            bottom -= cap_h + gap / 2.0
        leg_bottom = None
        leg_bottom_h = 0.0
        row_h, _, band_w = self._legend_room()
        if legend_on and self._legend_pos == "bottom":
            if res is not None:
                leg_bottom_h = res["legend_lines"] * row_h
                bottom -= leg_bottom_h + gap
            if entries:
                leg_bottom = self._legend_plan(entries, "bottom", reduced, w, 0.0,
                                               band=None if res is None else res["legend_lines"])
                if leg_bottom is None:
                    lay.left_out.append("%s: narrower than one entry" % OUT_LEGEND)
                elif res is None:
                    bottom -= leg_bottom["height"] + gap
        if room_x_title:
            bottom -= self._lh("axis_title") + gap / 2.0
        x_band = (tick_len + gap / 2.0 + self._lh("tick")) if has_x else gap
        bottom -= x_band

        # ---- horizontal bands: the y labels, the colour bar and a legend at the right depend on
        # the plot's height, and a square plot's height on its width, so it is settled in a few rounds
        # (reserved bands have their widths from the start: one round)
        view = self._clamp_view(self._view if self._view is not None else self._home_view()) if data \
            else (0.0, 1.0, 0.0, 1.0)
        cbar = self._colorbar() if data else None
        coded = cbar is not None
        square = self._square() if res is None or res["square"] is None else bool(res["square"])
        y_title_w = (self._lh("axis_title") + gap / 2.0) if y_rot else 0.0
        y_label_cap = max(self._tw("0", "tick"), w * 0.3)
        y_w = self._tw("0000", "tick") if has_y and not data else 0.0
        y_fit = None
        cb_room = None
        leg_band = None
        if res is not None:
            y_w = y_label_cap = y_fit = res["y_tick_chars"] * self._tw("0", "tick")
            if res["colorbar"]:
                cb_room = (self._d(st.colorbar_width) + tick_len + gap / 2.0
                           + res["colorbar_chars"] * self._tw("0", "tick"))
            elif cbar is not None:
                lay.left_out.append("colour bar: the chart reserves no band for it")
                cbar = None
            if legend_on and self._legend_pos == "right":
                leg_band = max(0.0, min(band_w, w * st.legend_max_frac))
        ph = bottom - top
        rect = Rect(0, 0, 0, 0)
        ty = {"kind": "none", "ticks": [], "labels": [], "possible": 0, "grid": False}
        leg_right = None
        cb = None
        for _ in range(4):
            if ph <= 0:
                break
            if ax_y is not None and res is None:
                lo, hi = (view[2], view[3])
                ty = self._axis_ticks("y", lo, hi, ph, lambda v, a=lo, s=ph / ((hi - lo) or 1.0): (v - a) * s,
                                      y_label_cap)
                y_w = max([y_w, floors.get("y", 0.0)] + [self._tw(t, "tick") for _, _, t, _ in ty["labels"]])
            left = pad + y_title_w + ((y_w + gap / 2.0 + tick_len) if has_y else 0.0)
            right = pad + gap
            if cb_room is not None:
                right += cb_room + gap
                cb = self._colorbar_plan(cbar, ph, cb_room) if cbar is not None else None
            elif cbar is not None:
                cb = self._colorbar_plan(cbar, ph)
                cb["width"] = max(cb["width"], floors.get("cb", 0.0))
                right += cb["width"] + gap
            if leg_band is not None:
                right += leg_band + gap
                leg_right = self._legend_plan(entries, "right", False, w, ph, band=leg_band) if entries else None
            elif entries and self._legend_pos == "right":
                least_w = max(lay.min_plot) if square else lay.min_plot[0]
                leg_right = self._legend_plan(entries, "right", reduced, w, ph, w - left - right - gap - least_w)
                if leg_right is not None:
                    right += leg_right["width"] + gap
            avail = Rect(left, top, w - right, top + (bottom - top))
            plan.avail = avail
            rect = Rect(int(round(avail.x0)), int(round(avail.y0)), int(round(avail.x1)), int(round(avail.y1)))
            if square and avail.width > 0 and avail.height > 0:
                side = int(min(rect.width, rect.height))        # whole pixels, the same both ways
                x0 = int(round(avail.x0 + (avail.width - side) / 2.0))
                rect = Rect(x0, rect.y0, x0 + side, rect.y0 + side)
            if rect.height == ph:
                break
            ph = rect.height
        if entries and self._legend_pos == "right" and leg_right is None and ph > 0:
            lay.left_out.append("%s: narrower than one entry" % OUT_LEGEND)
        plan.rect = lay.plot = rect
        plan.fits = rect.width >= lay.min_plot[0] and rect.height >= lay.min_plot[1]
        if not plan.fits:
            return plan

        asked, used = self._family()
        lay.font_asked, lay.font_family = asked, used
        lay.value_coded = coded
        lay.shaded = bool(data and self._shades())

        # ---- the title row; while the chart is busy the busy word stands in the note's place
        if self._busy is not None:
            t = max(2.0, round(self._pt(st.busy_line_pt)))
            lay.busy = Rect(rect.x0, rect.y0 - 1 - t, rect.x1, rect.y0 - 1)
            if head:
                word = self._cut(self._busy, (w - 2 * pad) * (0.5 if title else 1.0), "caption")
                lay.note = self._add_text(plan, "busy", w - pad, pad, word, self._busy, "ne", "caption", st.busy)
            else:
                lay.left_out.append("busy text: the chart has no title row to write %r in; the line above the "
                                    "plot shows the state" % self._busy)
        elif note_text and head:
            note = self._cut(note_text, (w - 2 * pad) * (0.5 if title else 1.0), "caption")
            lay.note = self._add_text(plan, "note", w - pad, pad, note, note_text, "ne", "caption", st.muted)
        if title:
            room = w - 2 * pad - ((lay.note.width + gap) if lay.note is not None else 0.0)
            text = self._cut(title, room, "title")
            if text:
                lay.title = self._add_text(plan, "title", pad, pad, text, title, "nw", "title", st.text)
            else:
                lay.left_out.append("%s: not even its first letters fit beside the note" % OUT_TITLE)

        # ---- axes and ticks
        plan.frame = True
        if data:
            tr = plan.tr = Transform(rect, view, self._y_down)
            spacing = self._mark_spacing(tr)
            if spacing is not None:
                lay.mark_slot, lay.mark_gap = spacing
            if ax_y is not None:
                ty = self._axis_ticks("y", view[2], view[3], rect.height, tr.py, y_label_cap, fit=y_fit)
                self._place_ticks(plan, "y", ty, rect, tick_len, gap)
            if ax_x is not None:
                beside = cb is not None or leg_right is not None
                tx = self._axis_ticks("x", view[0], view[1], rect.width, tr.px, w,
                                      (pad / 2.0, rect.x1 + gap * 1.5 if beside else w - pad / 2.0))
                self._place_ticks(plan, "x", tx, rect, tick_len, gap)
        y = rect.y1 + x_band
        x_lo = min([rect.x0] + [t.box.bbox.x0 for t in plan.texts if t.box.axis == "x"])
        x_hi = max([rect.x1] + [t.box.bbox.x1 for t in plan.texts if t.box.axis == "x"])
        kept = lay.reserved if res is not None else {}      # a chart that reserves nothing records nothing
        half = self._lh("tick") / 2.0
        if head:
            kept["title"] = Rect(pad, pad, w - pad, pad + head)
        if has_x:
            kept["x_ticks"] = Rect(rect.x0, rect.y1 + tick_len + gap / 2.0, rect.x1, y)
        if room_x_title:
            kept["x_title"] = Rect(rect.x0, y, rect.x1, y + self._lh("axis_title"))
        if x_title:
            text = self._cut(x_title, rect.width, "axis_title")
            if text:
                self._add_text(plan, "x_title", (rect.x0 + rect.x1) / 2.0, y, text, x_title, "n", "axis_title",
                               st.text)
            else:
                lay.left_out.append("x axis title: not even its first letters fit under the plot")
        if text_room(room_x_title, x_title, res):
            y += self._lh("axis_title") + gap / 2.0
        if has_x or x_title:
            lay.x_axis = Rect(x_lo, rect.y1 + 1, x_hi, y)
        y_left = rect.x0 - tick_len - gap / 2.0 - y_w
        if has_y:
            kept["y_ticks"] = Rect(y_left, rect.y0 - half, rect.x0 - tick_len - gap / 2.0, rect.y1 + half)
        if y_rot:
            kept["y_title"] = Rect(y_left - gap / 2.0 - self._lh("axis_title"), rect.y0, y_left - gap / 2.0, rect.y1)
        if y_title:
            if y_rot:
                text = self._cut(y_title, rect.height, "axis_title")
                if text:
                    cx = y_left - gap / 2.0 - self._lh("axis_title") / 2.0
                    box = self._add_text(plan, "y_title", cx, (rect.y0 + rect.y1) / 2.0, text, y_title, "center",
                                         "axis_title", st.text, angle=90)
                    y_left = box.x0
                else:
                    lay.left_out.append("y axis title: not even its first letters fit beside the plot")
            else:
                text = self._cut(y_title, w - 2 * pad, "axis_title")
                if text:
                    self._add_text(plan, "y_title", pad, rect.y0 - gap / 2.0 - self._lh("tick") / 2.0, text, y_title,
                                   "sw", "axis_title", st.text)
        if has_y or (y_title and y_rot):
            lay.y_axis = Rect(y_left, rect.y0 - half, rect.x0 - 1, rect.y1 + half)

        # ---- right of the plot: the colour bar, then the legend
        x = rect.x1 + gap * 2
        if cb_room is not None:
            kept["colorbar"] = Rect(x, rect.y0 - half, x + cb_room, rect.y1 + half)
        if cb is not None and data:
            lay.colorbar = self._place_colorbar(plan, cbar, cb, x, rect)
        if cb_room is not None or (cb is not None and data):
            x += (cb_room if cb_room is not None else cb["width"]) + gap
        if leg_band is not None:
            kept["legend"] = Rect(x, rect.y0, x + leg_band, rect.y1)
        if leg_right is not None:
            lay.legend = self._place_legend(plan, entries, leg_right, x, rect.y0, column_major=True)
        # ---- under the plot: the legend, then the caption
        if leg_bottom_h:
            kept["legend"] = Rect(pad, y + gap / 2.0, w - pad, y + gap / 2.0 + leg_bottom_h)
        if leg_bottom is not None:
            lay.legend = self._place_legend(plan, entries, leg_bottom, pad, y + gap / 2.0, column_major=False)
        if leg_bottom_h or leg_bottom is not None:
            y += (leg_bottom_h if res is not None else leg_bottom["height"]) + gap
        if res is not None and cap_room:
            kept["caption"] = Rect(pad, y + gap / 2.0, w - pad, y + gap / 2.0 + cap_h)
        if cap_lines:
            y += gap / 2.0
            x0, y0, x1 = pad, y, pad
            for line in cap_lines:
                text = self._cut(line, w - 2 * pad, "caption")
                box = self._add_text(plan, "caption", pad, y, text, line, "nw", "caption", st.text)
                if box is not None:
                    x1 = max(x1, box.x1)
                y += self._lh("caption")
            lay.caption = Rect(x0, y0, x1, y)

        # ---- a message or the empty text stands in the plot's place: no marks, ticks or legend
        if state != SHOWN_DATA:
            keep = ("title", "note", "x_title", "y_title", "caption")
            plan.texts = [t for t in plan.texts if t.box.role in keep]
            lay.texts = [t.box for t in plan.texts]
            lay.tick_labels, lay.legend, lay.colorbar, lay.axes, lay.ticks = [], None, None, {}, {}
            lay.legend_shown, lay.grid, lay.mark_slot, lay.mark_gap = 0, {}, None, None
            plan.xt, plan.yt, plan.x_marks, plan.y_marks, plan.grid_x, plan.grid_y = [], [], [], [], [], []
            plan.swatches, plan.colorbar, plan.tr = [], None, None
            text, kind = self._message if self._message is not None else (st.empty_text, "info")
            if text:
                room = rect.width - 2 * gap
                lines = self._wrap(text, room, "message", max(1, int((rect.height - gap) // self._lh("message"))))
                self._add_text(plan, "message", (rect.x0 + rect.x1) / 2.0, (rect.y0 + rect.y1) / 2.0,
                               "\n".join(lines), text, "center", "message",
                               st.error if kind == "error" else st.muted, justify="center")
        return plan

    def _place_ticks(self, plan: _Plan, which: str, t: dict, rect: Rect, tick_len: float, gap: float) -> None:
        st = self.style
        lay = plan.layout
        lay.axes[which] = AxisInfo(t["kind"], len(t["ticks"]), t["possible"],
                                   rect.width if which == "x" else rect.height, t.get("wanted", 0.0))
        lay.ticks[which] = [p for _, p in t["ticks"]]
        lay.grid[which] = len(t["ticks"]) if t["grid"] else 0
        if which == "x":
            plan.xt = t["ticks"]
            plan.grid_x = [p - rect.x0 for _, p in t["ticks"]] if t["grid"] else []
            plan.x_marks = [p for _, p, _, _ in t["labels"]] if t["kind"] == "category" else lay.ticks["x"]
            y = rect.y1 + tick_len + gap / 2.0
            for _, p, text, full in t["labels"]:
                self._add_text(plan, "tick", p, y, text, full, "n", "tick", st.muted, axis="x")
        else:
            plan.yt = t["ticks"]
            plan.grid_y = [p - rect.y0 for _, p in t["ticks"]] if t["grid"] else []
            plan.y_marks = [p for _, p, _, _ in t["labels"]] if t["kind"] == "category" else lay.ticks["y"]
            x = rect.x0 - tick_len - gap / 2.0
            for _, p, text, full in t["labels"]:
                self._add_text(plan, "tick", x, p, text, full, "e", "tick", st.muted, axis="y")

    def _colorbar_plan(self, cbar: dict, plot_h: float, room: Optional[float] = None) -> dict:
        """The colour bar's band for a plot height: its ticks (thinned like a y axis), the width of
        its labels and its title. `room` (a reserved band): the band is exactly that wide, and a
        label or the title wider than it is cut (`_fit_labels`)."""
        st = self.style
        lo, hi = cbar["limits"]
        gap = self._d(st.gap)
        title = str(cbar.get("title") or "")
        title_h = (self._lh("tick") * 1.5 + gap / 2.0) if title else 0.0
        bar_h = max(0.0, plot_h - title_h)
        target = min(float(st.max_ticks), max(float(st.min_ticks), bar_h / self._d(st.y_tick_spacing)))
        values = _ticks.nice_ticks(lo, hi, target, st.min_ticks)
        step = _ticks.tick_step_of(values)
        texts = [_ticks.format_tick(v, step) for v in values]
        span = (hi - lo) or 1.0
        pixels = [bar_h * (1.0 - (v - lo) / span) for v in values]
        keep = _ticks.thin_numeric(values, pixels, [float(self._lh("tick"))] * len(values), max(1.0, gap / 3.0),
                                   0.0 - self._lh("tick") / 2.0, bar_h + self._lh("tick") / 2.0)
        bar_w = self._d(st.colorbar_width)
        tick_len = self._pt(st.tick_len_pt)
        fulls = list(texts)
        if room is not None:
            cut = self._fit_labels([texts[i] for i in keep], max(0.0, room - bar_w - tick_len - gap / 2.0))
            for i, text in zip(keep, cut):
                texts[i] = text
            width = room
            title_cut = self._cut(title, room, "tick") if title else ""
        else:
            label_w = max([self._tw(texts[i], "tick") for i in keep] or [0.0])
            width = bar_w + tick_len + gap / 2.0 + label_w
            title_cut = self._cut(title, max(width, self._d(st.category_label_max)), "tick") if title else ""
            width = max(width, self._tw(title_cut, "tick") if title_cut else 0.0)
        return {"width": width, "title": title_cut, "title_full": title, "title_h": title_h, "values": values,
                "wanted": target, "fulls": fulls,
                "texts": texts, "pixels": pixels, "keep": keep, "bar_w": bar_w, "bar_h": bar_h}

    def _place_colorbar(self, plan: _Plan, cbar: dict, cb: dict, x: float, rect: Rect) -> Rect:
        st = self.style
        gap = self._d(st.gap)
        tick_len = self._pt(st.tick_len_pt)
        y0 = rect.y0
        if cb["title"]:
            self._add_text(plan, "colorbar_title", x, y0, cb["title"], cb["title_full"], "nw", "tick", st.muted)
            y0 += cb["title_h"]
        bar_h = rect.y1 - y0
        scale = bar_h / (cb["bar_h"] or 1.0)
        marks = []
        for i, p in enumerate(cb["pixels"]):
            marks.append(y0 + p * scale)
        for i in cb["keep"]:
            self._add_text(plan, "tick", x + cb["bar_w"] + tick_len + gap / 2.0, marks[i], cb["texts"][i],
                           cb["fulls"][i], "w", "tick", st.muted, axis="colorbar")
        plan.colorbar = {"x": x, "y0": y0, "y1": rect.y1, "w": cb["bar_w"], "cmap": cbar.get("cmap", "sequential"),
                         "marks": marks}
        plan.layout.axes["colorbar"] = AxisInfo("numeric", len(marks), 10 ** 6, bar_h, cb["wanted"])
        plan.layout.ticks["colorbar"] = marks
        half = self._lh("tick") / 2.0
        return Rect(x, rect.y0 - (0.0 if cb["title"] else half), x + cb["width"], rect.y1 + half)

    def _place_legend(self, plan: _Plan, entries: List[LegendEntry], lp: dict, x: float, y: float,
                      column_major: bool) -> Rect:
        st = self.style
        sw, gap = self._d(st.legend_swatch), self._d(st.gap)
        cell, row_h, rows, cols = lp["cell"], lp["row_h"], lp["rows"], lp["cols"]
        name_room = cell - sw - gap / 2.0 - gap
        shown = entries[:lp["shown"]]
        # names that differ only past the cut ("... number 1", "... number 2") stay apart: cut in the middle
        names = self._fit_labels([e.name for e in shown], name_room, "legend")
        x1 = x
        for i in range(len(shown) + (1 if lp["more"] else 0)):
            col, row = (i // rows, i % rows) if column_major else (i % cols, i // cols)
            cx, cy = x + col * cell, y + row * row_h + row_h / 2.0
            if i < len(shown):
                e = shown[i]
                plan.swatches.append((cx + sw / 2.0, cy, e))
                box = self._add_text(plan, "legend", cx + sw + gap / 2.0, cy,
                                     names[i] or self._cut(e.name, name_room, "legend"), e.name, "w", "legend",
                                     st.text)
            else:
                more = "+%d more" % lp["more"]
                if self._tw(more, "legend") > cell - gap:
                    more = "+%d" % lp["more"]
                box = self._add_text(plan, "legend_more", cx, cy, more, more, "w", "legend", st.muted)
            if box is not None:
                x1 = max(x1, box.x1)
        plan.layout.legend_shown = len(shown)
        if lp["more"]:
            plan.layout.left_out.append("%s: %d of %d shown, +%d more (the legend's band holds %d)"
                                        % (OUT_LEGEND_ENTRIES, len(shown), len(entries), lp["more"],
                                           lp["rows"] * lp["cols"]))
        return Rect(x, y, max(x1, x + sw), y + lp["height"])

    # -------------------------------------------------------------------------------- painting

    def _paint(self, plan: _Plan, w: int, h: int) -> None:
        st = self.style
        self.delete("all")
        self._photos = []
        self._hover = None
        self._tip_text_now = ""
        r = plan.rect
        axis_w = max(1.0, round(self._pt(st.axis_line_pt)))
        if plan.state == SHOWN_DATA and plan.tr is not None:
            grid_w = max(1.0, round(self._pt(st.grid_line_pt)))
            for gx in plan.grid_x:
                self.create_line(r.x0 + gx, r.y0, r.x0 + gx, r.y1, fill=st.grid, width=grid_w, tags="grid")
            for gy in plan.grid_y:
                self.create_line(r.x0, r.y0 + gy, r.x1, r.y0 + gy, fill=st.grid, width=grid_w, tags="grid")
            self._draw_marks(plan)
            # the canvas cannot clip: what the marks drew past the plot is covered by its surroundings
            for box in ((0, 0, w, r.y0), (0, r.y1 + 1, w, h), (0, r.y0, r.x0, r.y1 + 1), (r.x1 + 1, r.y0, w, r.y1 + 1)):
                self.create_rectangle(*box, fill=st.bg, outline="", width=0, tags="mask")
            tick_len = self._pt(st.tick_len_pt)
            for p in plan.x_marks:
                self.create_line(p, r.y1, p, r.y1 + tick_len, fill=st.axis, width=axis_w, tags="axis")
            for p in plan.y_marks:
                self.create_line(r.x0 - tick_len, p, r.x0, p, fill=st.axis, width=axis_w, tags="axis")
            if plan.colorbar is not None:
                self._paint_colorbar(plan.colorbar, axis_w, tick_len)
            for cx, cy, e in plan.swatches:
                self._paint_swatch(cx, cy, e)
        if plan.frame:
            self.create_line(r.x0, r.y0, r.x0, r.y1, r.x1, r.y1, fill=st.axis, width=axis_w, tags="axis",
                             capstyle="projecting")
        self._paint_texts(plan)

    def _paint_texts(self, plan: _Plan) -> None:
        """Every text of the plan and the busy line, in place of the ones on the canvas; the marks,
        the axes and the legend's swatches are left as they are."""
        self.delete("text", "busy", "tip")
        self._tip_text_now = ""
        b = plan.layout.busy
        if b is not None:
            self.create_rectangle(b.x0, b.y0, b.x1, b.y1, fill=self.style.busy, outline="", width=0, tags="busy")
        for t in plan.texts:
            kw = {"text": t.box.text, "anchor": t.anchor, "fill": t.color, "font": self._font(t.token),
                  "justify": t.justify, "tags": ("text", "role:" + t.box.role)}
            if t.angle:
                kw["angle"] = t.angle
            self.create_text(t.x, t.y, **kw)        # the plan's texts only: each is a TextBox of layout()

    def _paint_colorbar(self, cb: dict, axis_w: float, tick_len: float) -> None:
        from .palette import scale_stops
        st = self.style
        n = max(2, min(64, int(cb["y1"] - cb["y0"])))
        stops = scale_stops(cb["cmap"], n)
        step = (cb["y1"] - cb["y0"]) / float(n)
        x0, x1 = cb["x"], cb["x"] + cb["w"]
        for i, c in enumerate(stops):
            self.create_rectangle(x0, cb["y1"] - (i + 1) * step, x1, cb["y1"] - i * step + 0.6, fill=c, outline="",
                                  width=0, tags="colorbar")
        self.create_rectangle(x0, cb["y0"], x1, cb["y1"], outline=st.axis, width=axis_w, tags="colorbar")
        for p in cb["marks"]:
            self.create_line(x1, p, x1 + tick_len, p, fill=st.axis, width=axis_w, tags="colorbar")

    def _paint_swatch(self, cx: float, cy: float, e: LegendEntry) -> None:
        st = self.style
        half = self._d(st.legend_swatch) / 2.0 - 1.0
        if e.kind == "line":
            self.polyline([cx - half, cy, cx + half, cy], e.color, self._pt(st.line_pt), e.dashed, tag="legend")
            if e.marker:
                self.markers(e.marker, [cx], [cy], min(half, self._marker_r()) * 0.8, e.color, tag="legend")
        elif e.kind == "box":
            s = min(half, self._marker_r() * 1.3)
            self.create_rectangle(cx - s, cy - s, cx + s, cy + s, fill=e.color, outline="", width=0, tags="legend")
        else:
            self.markers(e.marker or "circle", [cx], [cy], min(half, self._marker_r()), e.color, tag="legend")

    # ------------------------------------------------------------- drawing helpers for subclasses

    def markers(self, shape: str, xs: Sequence[float], ys: Sequence[float], r: float, color: str,
                outlined: bool = False, tag: str = "marks") -> None:
        """Point markers of one shape and colour at pixel positions, radius `r`: "circle",
        "square", "diamond", "triangle", "hollow" (an open circle), "ringed" (a dot inside a ring) or
        "cross". `outlined` gives filled shapes a thin outline in the background colour, which keeps
        touching points apart. Guarantees the same shapes as `raster.marker_offsets` stamps."""
        call, path, bg = self.tk.call, self._w, self.style.bg
        lw = max(1.0, round(self._pt(self.style.axis_line_pt) * 1.4))
        out = bg if outlined else ""
        ow = 1 if outlined else 0
        if shape == "square":
            s = 0.9 * r
            for x, y in zip(xs, ys):
                call(path, "create", "rectangle", x - s, y - s, x + s, y + s, "-fill", color, "-outline", out,
                     "-width", ow, "-tags", tag)
        elif shape == "diamond":
            s = 1.25 * r
            for x, y in zip(xs, ys):
                call(path, "create", "polygon", x, y - s, x + s, y, x, y + s, x - s, y, "-fill", color,
                     "-outline", out, "-width", ow, "-tags", tag)
        elif shape == "triangle":
            for x, y in zip(xs, ys):
                call(path, "create", "polygon", x, y - r, x + r, y + 0.8 * r, x - r, y + 0.8 * r, "-fill", color,
                     "-outline", out, "-width", ow, "-tags", tag)
        elif shape == "hollow":
            for x, y in zip(xs, ys):
                call(path, "create", "oval", x - r, y - r, x + r, y + r, "-fill", bg, "-outline", color,
                     "-width", lw, "-tags", tag)
        elif shape == "ringed":
            s, big = 0.5 * r, 1.3 * r
            for x, y in zip(xs, ys):
                call(path, "create", "oval", x - big, y - big, x + big, y + big, "-fill", "", "-outline", color,
                     "-width", lw, "-tags", tag)
                call(path, "create", "oval", x - s, y - s, x + s, y + s, "-fill", color, "-outline", color,
                     "-width", 1, "-tags", tag)
        elif shape == "cross":
            for x, y in zip(xs, ys):
                call(path, "create", "line", x - r, y - r, x + r, y + r, "-fill", color, "-width", lw, "-tags", tag)
                call(path, "create", "line", x - r, y + r, x + r, y - r, "-fill", color, "-width", lw, "-tags", tag)
        else:
            for x, y in zip(xs, ys):
                call(path, "create", "oval", x - r, y - r, x + r, y + r, "-fill", color, "-outline", out,
                     "-width", ow, "-tags", tag)

    def image(self, x: float, y: float, photo) -> None:
        """A photo at a pixel (its top left corner). The chart holds it for as long as its canvas
        item exists: the next draw deletes the item first and lets go of the photo after, so no
        item ever names an image that is gone (hiding or reconfiguring it then raises in Tk)."""
        self._photos.append(photo)
        self.create_image(x, y, image=photo, anchor="nw", tags="marks")

    def line_width(self, width_px: float) -> int:
        """The whole number of pixels a line of `width_px` is drawn with, at least 1: the same
        rounding for canvas lines and for lines drawn into an image."""
        return max(1, int(round(width_px)))

    def polyline(self, coords: Sequence[float], color: str, width_px: float, dashed: bool = False,
                 tag: str = "marks", round_ends: bool = False) -> int:
        """A line through `coords` (x0, y0, x1, y1 ...), solid or dashed; returns the number of
        pieces drawn. A dashed line is drawn as its own pieces (`raster.dash_segments`:
        `style.dash_on` line widths drawn, `dash_off` skipped) and not with Tk's dash option, which
        on Windows becomes one of two system pens whatever the list says: so a dashed line has the
        same dashes as canvas items, in an image that stands for them, at every scale."""
        w = self.line_width(width_px)
        cap = "round" if round_ends else "butt"
        if not dashed:
            self.create_line(*coords, fill=color, width=w, tags=tag, capstyle=cap, joinstyle="round")
            return 1
        from .raster import dash_segments
        pieces = dash_segments(coords, self.style.dash_on * w, self.style.dash_off * w)
        call, path = self.tk.call, self._w
        for seg in pieces:
            call(path, "create", "line", seg[0], seg[1], seg[2], seg[3], "-fill", color, "-width", w,
                 "-capstyle", "butt", "-tags", tag)
        return len(pieces)

    # ---------------------------------------------------------------------------- hover and tip

    def _show_tip(self, text: str, x: float, y: float, mark: Optional[Tuple[float, float]] = None) -> None:
        """The hover tip: drawn over the canvas while the pointer rests, removed when it leaves; it
        is not part of the chart's layout."""
        st = self.style
        old = self.bbox("tip") if self._tip_split else None
        self.delete("tip")
        self._tip_text_now = text or ""
        if old is not None and self._draw_job is None and not self._dirty:
            # Tk repaints one rectangle per pass, the union of all damage: a tip that jumps far would
            # repaint every mark between its old and its new place. The old place is painted first.
            reach = 2.0 * max(old[2] - old[0], old[3] - old[1])
            if abs(x - (old[0] + old[2]) / 2.0) > reach or abs(y - (old[1] + old[3]) / 2.0) > reach:
                self.update_idletasks()
        if mark is not None:
            r = self._marker_r() + self._pt(1.5)
            self.create_oval(mark[0] - r, mark[1] - r, mark[0] + r, mark[1] + r, outline=st.text,
                             width=max(1.0, self._pt(st.line_pt)), tags="tip")
        if not text:
            return
        w, h = self._size()
        gap = self._d(st.gap)
        lines = text.split("\n")
        tw = max(self._tw(t, "tip") for t in lines)
        th = self._lh("tip") * len(lines)
        bx = x + 2 * gap
        by = y + 2 * gap
        if bx + tw + gap > w:
            bx = max(gap, x - 2 * gap - tw)
        if by + th + gap > h:
            by = max(gap, y - 2 * gap - th)
        self.create_rectangle(bx - gap, by - gap / 2.0, bx + tw + gap, by + th + gap / 2.0, fill=st.tip_bg,
                              outline=st.tip_border, tags="tip")
        self.create_text(bx, by, text=text, anchor="nw", fill=st.text, font=self._font("tip"),
                         tags="tip")           # the hover tip: shown while the pointer rests, not in layout()

    def hover_at(self, x: float, y: float):
        """What the pointer at a canvas pixel hovers: shows the tip and returns the payload of the
        mark there (None when there is none). A cut text under the pointer shows its full text."""
        plan = self._drawn
        payload = None
        if plan is not None and plan.state == SHOWN_DATA and plan.tr is not None and plan.tr.inside(x, y, 2.0):
            payload = self._hit(x, y)
        if payload is not None:
            self._show_tip(self._tip_text(payload), x, y, self._mark_xy(payload))
        else:
            full = ""
            if plan is not None:
                for t in plan.texts:
                    if t.box.text != t.box.full and t.box.bbox.contains(x, y):
                        full = t.box.full
                        break
            self._show_tip(full, x, y)
        if payload != self._hover:
            self._hover = payload
            if self._hover_cb is not None:
                self._hover_cb(payload)
        return payload

    # ---------------------------------------------------------------------------------- events

    def _cancel_jobs(self) -> None:
        for name in ("_draw_job", "_resize_job"):
            job = getattr(self, name, None)
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, name, None)

    def _draw_idle(self) -> None:
        self._draw_job = None
        if not self._dirty:
            return
        try:
            seen = bool(self.winfo_viewable())
        except tk.TclError:
            return
        if self._suspended or not seen:
            self._stale = True          # drawn when it is shown: `_on_map`, `resume`
            return
        self.draw_now()

    def _on_configure(self, event) -> None:
        size = (event.width, event.height)
        if size == self._last_size:
            return
        first = self._last_size is None
        self._last_size = size
        self._dirty = True
        if first:                        # the first size of a new chart: nothing to wait out
            self._schedule()
            return
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except tk.TclError:
                pass
        self._resize_job = self.after(self.style.resize_debounce_ms, self._resize_done)

    def _resize_done(self) -> None:
        self._resize_job = None
        if self._dirty or self._drawn is None or self._drawn.layout.size != self._size():
            self._schedule()

    def _on_map(self, event) -> None:
        if event.widget is self and (self._stale or self._dirty):
            self._schedule()

    def _on_destroy(self, event) -> None:
        if event.widget is self:
            self._cancel_jobs()
            self._photos = []
            self._drop_fonts()

    def _on_motion(self, event) -> None:
        if self._press is not None and self._dragged:
            return
        self.hover_at(event.x, event.y)

    def _on_leave(self, event) -> None:
        self.delete("tip")
        self._tip_text_now = ""
        if self._hover is not None:
            self._hover = None
            if self._hover_cb is not None:
                self._hover_cb(None)

    def _on_press(self, event) -> None:
        self._press = (event.x, event.y)
        self._dragged = False
        plan = self._drawn
        self._press_view = (plan.tr.xlo, plan.tr.xhi, plan.tr.ylo, plan.tr.yhi) \
            if plan is not None and plan.tr is not None else None

    def _on_drag(self, event) -> None:
        if self._press is None:
            return
        dxp, dyp = event.x - self._press[0], event.y - self._press[1]
        if not self._dragged and dxp * dxp + dyp * dyp < 16:
            return
        self._dragged = True
        self.delete("tip")
        plan = self._drawn
        if self._press_view is None or not self._zoom_axes or plan is None or plan.tr is None:
            return
        tr = plan.tr
        xlo, xhi, ylo, yhi = self._press_view
        if "x" in self._zoom_axes:
            d = dxp / tr.sx
            xlo, xhi = xlo - d, xhi - d
        if "y" in self._zoom_axes:
            d = dyp / tr.sy * (-1.0 if self._y_down else 1.0)
            ylo, yhi = ylo + d, yhi + d
        self._view = self._clamp_view((xlo, xhi, ylo, yhi))
        self._changed()

    def _on_release(self, event) -> None:
        press, dragged = self._press, self._dragged
        self._press, self._dragged = None, False
        if press is None or dragged or self._select_cb is None:
            return
        plan = self._drawn
        if plan is None or plan.tr is None or not plan.tr.inside(event.x, event.y, 2.0):
            return
        payload = self._hit(event.x, event.y)
        if payload is not None:
            self._select_cb(payload)

    def _on_double(self, event) -> None:
        if self._zoom_axes and self._view is not None:
            self.reset_view()

    def _on_wheel(self, event) -> None:
        plan = self._drawn
        if not self._zoom_axes or plan is None or plan.tr is None or plan.state != SHOWN_DATA:
            return
        try:
            if int(getattr(event, "state", 0) or 0) & 0x0004:
                return                  # Ctrl + wheel belongs to the application
        except (TypeError, ValueError):
            pass
        num = getattr(event, "num", None)
        up = True if num == 4 else (False if num == 5 else getattr(event, "delta", 0) > 0)
        self.zoom(0.8 if up else 1.25, event.x, event.y)

    def zoom(self, factor: float, x: Optional[float] = None, y: Optional[float] = None) -> None:
        """Zoom the view by `factor` (under 1 zooms in) about a canvas pixel (default: the plot's
        centre), along the chart's zoom axes; never further out than 20 times the home view, never
        further in than a ten-thousandth of it."""
        plan = self._drawn if self._drawn is not None else self._plan(*self._size())
        tr = plan.tr
        if tr is None or not self._zoom_axes:
            return
        x = (tr.x0 + tr.x1) / 2.0 if x is None else x
        y = (tr.y0 + tr.y1) / 2.0 if y is None else y
        xlo, xhi, ylo, yhi = tr.xlo, tr.xhi, tr.ylo, tr.yhi
        hx0, hx1, hy0, hy1 = self._home_view()
        if "x" in self._zoom_axes:
            span, home = (xhi - xlo) * factor, abs(hx1 - hx0) or 1.0
            if home * 1e-4 <= abs(span) <= home * 20:
                cx = tr.dx(x)
                xlo, xhi = cx - (cx - xlo) * factor, cx + (xhi - cx) * factor
        if "y" in self._zoom_axes:
            span, home = (yhi - ylo) * factor, abs(hy1 - hy0) or 1.0
            if home * 1e-4 <= abs(span) <= home * 20:
                cy = tr.dy(y)
                ylo, yhi = cy - (cy - ylo) * factor, cy + (yhi - cy) * factor
        self._view = self._clamp_view((xlo, xhi, ylo, yhi))
        self._changed()
