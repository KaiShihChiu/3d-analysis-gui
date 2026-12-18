"""Chart tokens: every size a chart draws with, in one place, so that no number hides in a draw path
and a chart on a 125 % display has the same physical sizes as on a 100 % one.

A chart that takes its font and marker sizes from its own width grows its texts on a large canvas
and shrinks them on a small one, and a chart that writes pixel numbers ignores the display's dpi.
Here sizes are tokens: typography, marks and strokes in **points** (1 pt = 1/72 inch), paddings and
minimum sizes in **96-dpi pixels**; both are multiplied by one factor, the display scale (1.0 at
96 dpi, 1.25 at 120 dpi). Nothing scales with the canvas: a chart of 1440 x 960 draws the same title,
ticks and markers as one of 640 x 420.

The defaults (`DEFAULT`), and what they are in pixels (pt x 96 / 72 x scale, fonts rounded to whole
pixels):

    token            points   px at scale 1.0   px at scale 1.25   used for
    title_pt         11 bold  15                18                 the chart title
    axis_title_pt    10       13                17                 x and y axis titles
    tick_pt           9       12                15                 tick labels, colour bar labels
    legend_pt         9       12                15                 legend names, "+N more"
    caption_pt        9       12                15                 the caption under the plot, the note
    message_pt       10       13                17                 "No data", a message, "Too small"
    tip_pt            9       12                15                 the hover tip
    marker_pt         5       6.7 (diameter)    8.3                point markers, legend swatches
    marker_dense_pt   3       4.0 (diameter)    5.0                points of a raster of 30,000 and more
    line_pt           1.2     1.6               2.0                series lines, fit line
    axis_line_pt      0.75    1.0               1.25               axis lines, tick marks, box outlines
    grid_line_pt      0.75    1.0               1.25               grid lines
    tick_len_pt       3       4.0               5.0                tick marks
    busy_line_pt      2.25    3.0               3.75               the busy line above the plot

    token (96-dpi px)        value   at 1.25   used for
    pad                       8      10        canvas edge to the outermost band
    gap                       6      7.5       between two bands, tick mark to its label
    legend_swatch            14      17.5      the swatch column of a legend entry
    legend_name_max         160      200       a legend name longer than this is cut with an ellipsis
    category_label_max      120      150       a category tick label longer than this is cut
    colorbar_width           12      15        the colour bar
    min_plot_w x min_plot_h  96 x 64 120 x 80  below this the chart says "Too small"
    x_tick_spacing           80      100       one x tick about every so many pixels
    y_tick_spacing           40      50        one y tick about every so many pixels
    hit_px                    8      10        how near the pointer must be to a mark for the hover
    box_half_max             34      42.5      half the width of a box of a box plot, at most

Other tokens are counts and colours: `raster_threshold` (1,000 marks: above it points, lines and
cells are one image), `outline_max` (300: markers get a separating outline up to this many),
`legend_max_frac` (0.38 of the canvas width for a legend at the right), `legend_max_rows` (3 rows
for a legend at the bottom), `caption_max_lines` (3), `resize_debounce_ms` (40), `min_ticks` (3),
`dash_on` and `dash_off` (5 and 3 line widths drawn and skipped by a dashed line, the same for
canvas lines and for lines drawn as one image), `point_cap` (400,000: a scatter given more points
draws a seeded sample of that many and says "showing N of M", `sample_text`), the palette and the
marker cycle.

`tkkit.theme` is used when it can be imported: its `scale()` is the display scale, its `COLOR`
gives the text, muted and error colours and the background (panel), its "body" font gives the
family, and a dict `theme.CHART` (if the theme defines one) overrides any field by name. Without
the theme the module works alone with the defaults above and reads the scale from Tk (`tk scaling`).
"""
from dataclasses import dataclass, fields, replace
from typing import Any, Optional, Tuple

ELLIPSIS = "…"
"""The mark of a cut text. Every text a chart cuts ends with it (or holds it, for a cut in the middle)."""

PT_TO_PX = 96.0 / 72.0

# Seven of Okabe and Ito's colour-vision-safe set (their yellow is too weak on a white ground) and
# three of Paul Tol's "muted" set. Smallest pairwise CIELAB distance 26 (blue against sky blue), every
# colour at least 47 from white: tests/kit/test_plot_pure.py holds both numbers.
PALETTE = ("#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#000000",
           "#882255", "#999933", "#332288")

MARKERS = ("circle", "square", "diamond", "triangle", "hollow", "ringed", "cross")
"""The marker shapes, in the order series cycle through them after the palette is used up."""

DASHES = (False, True)
"""Solid, then dashed: lines cycle through these after the palette is used up."""


@dataclass(frozen=True)
class ChartStyle:
    """The tokens of a chart (see the module text for the table). Frozen: make a variant with
    `style.with_(tick_pt=10)`; every chart takes `style=` and guarantees that it draws with no
    size or colour that is not a field here."""
    # typography, points
    title_pt: float = 11.0
    title_bold: bool = True
    axis_title_pt: float = 10.0
    tick_pt: float = 9.0
    legend_pt: float = 9.0
    caption_pt: float = 9.0
    message_pt: float = 10.0
    tip_pt: float = 9.0
    font_family: Optional[str] = None       # None: the theme's body family, else the first installed
    # marks and strokes, points
    marker_pt: float = 5.0
    marker_dense_pt: float = 3.0
    line_pt: float = 1.2
    axis_line_pt: float = 0.75
    grid_line_pt: float = 0.75
    tick_len_pt: float = 3.0
    busy_line_pt: float = 2.25
    # paddings and minimum sizes, 96-dpi pixels
    pad: float = 8.0
    gap: float = 6.0
    legend_swatch: float = 14.0
    legend_name_max: float = 160.0
    category_label_max: float = 120.0
    colorbar_width: float = 12.0
    min_plot_w: float = 96.0
    min_plot_h: float = 64.0
    x_tick_spacing: float = 80.0
    y_tick_spacing: float = 40.0
    hit_px: float = 8.0
    box_half_max: float = 34.0
    # counts and fractions
    min_ticks: int = 3
    max_ticks: int = 12
    raster_threshold: int = 1000
    outline_max: int = 300
    legend_max_frac: float = 0.38
    legend_max_rows: int = 3
    caption_max_lines: int = 3
    resize_debounce_ms: int = 40
    density_shade: bool = True
    point_cap: int = 400000                 # a scatter holds and draws at most this many points (0: all)
    dash_on: float = 5.0                    # a dashed line: line widths drawn ...
    dash_off: float = 3.0                   # ... and skipped
    # colours
    bg: str = "#ffffff"
    text: str = "#262626"
    muted: str = "#6b6b6b"
    axis: str = "#8c8c8c"
    grid: str = "#ebebeb"
    accent: str = "#0072B2"
    error: str = "#b3261e"
    missing: str = "#c8c8c8"
    reference: str = "#4d4d4d"              # fit, identity and marker lines
    tip_bg: str = "#fffffb"
    tip_border: str = "#b5b5b5"
    busy: str = "#b45309"                   # the busy line and word (amber)
    palette: Tuple[str, ...] = PALETTE
    markers: Tuple[str, ...] = MARKERS
    # texts
    empty_text: str = "No data"
    too_small_text: str = "Too small"
    busy_text: str = "Updating..."
    sample_text: str = "showing {shown:,} of {total:,}"     # a scatter that draws a sample of its points

    def with_(self, **changes: Any) -> "ChartStyle":
        """A copy with some fields changed; an unknown name raises TypeError."""
        return replace(self, **changes)

    def px(self, points: float, scale: float = 1.0) -> float:
        """Points to pixels at `scale` (1 pt = 96/72 px at scale 1.0)."""
        return float(points) * PT_TO_PX * float(scale)

    def font_px(self, points: float, scale: float = 1.0) -> int:
        """The whole pixel size of a font of `points` at `scale` (never under 1)."""
        return max(1, int(round(self.px(points, scale))))

    def d(self, px96: float, scale: float = 1.0) -> float:
        """A 96-dpi pixel length at `scale`."""
        return float(px96) * float(scale)

    def series_color(self, i: int) -> str:
        """The colour of the i-th series: the palette, cycled."""
        return self.palette[i % len(self.palette)]

    def series_marker(self, i: int) -> str:
        """The marker of the i-th series: one shape per pass through the palette, so series 0-9 are
        circles of ten colours, 10-19 squares of the same colours, and so on."""
        return self.markers[(i // len(self.palette)) % len(self.markers)]

    def series_dashed(self, i: int) -> bool:
        """Whether the i-th line is dashed: solid for the first pass through the palette, dashed for
        the second, and so on."""
        return DASHES[(i // len(self.palette)) % len(DASHES)]


def _theme() -> Any:
    """`tkkit.theme`, or None when it cannot be imported (the plot package works without it)."""
    try:
        from tkkit import theme          # noqa: WPS433  optional by design
        return theme
    except Exception:                    # noqa: BLE001  a half-built theme must not break a chart
        return None


def from_theme() -> ChartStyle:
    """The default style with what `tkkit.theme` offers laid over it: colours from `theme.COLOR`
    (text, muted, error, and panel as the chart's background) and any field named in
    `theme.CHART`. The colours of data (`accent`, the palette) and of axes and grid are not the
    interface's and stay the chart's own. Without the theme, or with a theme that offers none of
    these, the plain defaults. Never raises."""
    style = ChartStyle()
    th = _theme()
    if th is None:
        return style
    changes = {}
    color = getattr(th, "COLOR", None)
    if isinstance(color, dict):
        for field, key in (("text", "text"), ("muted", "muted"), ("error", "error"), ("bg", "panel")):
            value = color.get(key)
            if isinstance(value, str) and value.startswith("#") and len(value) in (4, 7):
                changes[field] = value
    chart = getattr(th, "CHART", None)
    if isinstance(chart, dict):
        known = set(f.name for f in fields(ChartStyle))
        changes.update((k, v) for k, v in chart.items() if k in known)
    try:
        return replace(style, **changes)
    except (TypeError, ValueError):
        return style


def current_scale(widget: Any = None) -> float:
    """The display scale a chart draws at when it was given none: `tkkit.theme.scale()` when the
    theme can be imported, else Tk's own (`tk scaling` x 72 / 96) of `widget`, else 1.0. Always a
    finite number between 0.5 and 4."""
    value = None
    th = _theme()
    if th is not None:
        try:
            value = float(th.scale())
        except Exception:                # noqa: BLE001
            value = None
    if value is None and widget is not None:
        try:
            # Tk keeps the factor from whole pixels of the screen (96 dpi reads 0.99975): two
            # decimals give the display's 1.0, 1.25, 1.5 back
            value = round(float(widget.tk.call("tk", "scaling")) * 72.0 / 96.0, 2)
        except Exception:                # noqa: BLE001
            value = None
    if value is None or not (0.5 <= value <= 4.0):
        return 1.0
    return value


def theme_family(widget: Any = None) -> Optional[str]:
    """The family of the theme's "body" font, or None (no theme, or the theme was not initialised)."""
    th = _theme()
    font = getattr(th, "FONT", {}).get("body") if th is not None and isinstance(getattr(th, "FONT", None), dict) \
        else None
    if font is None:
        return None
    try:
        import tkinter.font as tkfont
        if isinstance(font, str):
            font = tkfont.Font(root=widget, name=font, exists=True)
        return str(font.actual("family")) or None
    except Exception:                    # noqa: BLE001
        return None


DEFAULT = from_theme()
"""The style a chart uses when it is given none."""
