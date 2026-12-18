"""The rules of a chart as a check: given a chart, the list of what lies over its plot, overlaps,
leaves the canvas or was cut without saying so.

Whether a legend covers the data or two tick labels collide was found by a person looking at a
screenshot, one size and one dataset at a time. `check_chart(chart)` finds it from
`chart.layout()` alone (no canvas item is read, no pixel is looked at), so a test, a walk-through
or the application itself can run it at every size, scale and state.

What it reports (each line starts with the rule's name):

    band over plot       a band (legend, colour bar, title, note, caption, an axis band) intersects
                         the plot rectangle
    text over plot       a text other than the message that stands in the plot's place intersects it
    tick labels overlap  two tick labels of one axis intersect
    text outside canvas  a text ends outside the canvas
    band outside canvas  a band ends outside the canvas
    plot too small       the plot is under the minimum size and the chart does not say "Too small"
    too few ticks        an axis of a plot that is big enough has fewer than three ticks (fewer than
                         min(3, what is possible) for categories and whole numbers), or a numeric
                         axis has under half the ticks its length asks for
    cut without ellipsis a text differs from its full text and holds no ellipsis
    silent drop          the chart says "Too small" or shows fewer legend entries than it has, and
                         `left_out` does not say so
    title far from plot  the chart title, an axis title or the busy line stands further from the
                         plot (an axis title: from its tick labels, or from the room reserved for
                         them) than about a line and a half, or an axis title is not centred on
                         the plot's side
    grid not at ticks    an axis draws grid lines, but not one per tick
    font family          Tk draws the texts with another family than the chart asked for (a name Tk
                         cannot resolve silently becomes a fallback face), or the chart asked for a
                         named font ("TkDefaultFont") as if it were a family
    value colours shaded the colours of the marks encode a value (the chart has a colour bar) and
                         the chart shades mark colours by density
    marks touch          the marks of neighbouring category slots (bars, boxes) leave no gap
                         although a slot is four pixels or wider

An empty list means the chart is clean. What a layout cannot say stays with tests that read pixels
or count canvas items: the colour of a drawn cell against the colour bar, one grid item per tick.
"""
from typing import Any, List

from .core import SHOWN_DATA, ChartLayout, Rect
from .style import ELLIPSIS

TOL = 1.0
"""Pixels two rectangles may share before they count as intersecting: neighbours touch."""
MIN_TICKS = 3

SPARSE = 0.5
"""A numeric axis needs at least this share of the ticks its length asks for (`AxisInfo.wanted`)."""
TITLE_REACH = 1.5
"""How many of its own line heights a title may stand from what it labels."""
SLOT_MIN = 4.0
"""From this slot width (96-dpi pixels) neighbouring bars or boxes must keep a gap."""

RULES = ("band over plot", "text over plot", "tick labels overlap", "text outside canvas",
         "band outside canvas", "plot too small", "too few ticks", "cut without ellipsis", "silent drop",
         "title far from plot", "grid not at ticks", "font family", "value colours shaded", "marks touch")


def _fmt(r: Rect) -> str:
    return "(%d, %d, %d, %d)" % (round(r.x0), round(r.y0), round(r.x1), round(r.y1))


def _squash(s: str) -> str:
    return " ".join(str(s).split())


def _titles(layout: ChartLayout, tol: float) -> List[str]:
    """The title-distance rule: each title against the plot side or the tick labels it labels."""
    out = []
    plot = layout.plot
    ticks = {}
    for t in layout.tick_labels:
        ticks.setdefault(t.axis, []).append(t.bbox)
    # without data (a message, the empty text) the axis titles stay where the data has them, beside
    # the room of the tick labels, so that nothing moves: only their centring is judged then
    loose = 0.0 if layout.shown == SHOWN_DATA else float(max(layout.size))
    for t in layout.texts:
        b = t.bbox
        if t.role == "title":
            reach = 2.0 * TITLE_REACH * b.height        # a row for the note or a y title may lie between
            if plot.y0 - b.y1 > reach + tol:
                out.append("title far from plot: the title %r ends %d px above the plot (at most %d)"
                           % (t.text, plot.y0 - b.y1, reach))
        elif t.role == "x_title":
            edge = max([plot.y1] + [r.y1 for r in ticks.get("x", [])])
            reach = TITLE_REACH * b.height + loose
            if b.y0 - edge > reach + tol:
                out.append("title far from plot: the x axis title %r starts %d px under its tick labels "
                           "(at most %d)" % (t.text, b.y0 - edge, reach))
            mid = (b.x0 + b.x1) / 2.0
            if abs(mid - (plot.x0 + plot.x1) / 2.0) > max(2.0, tol):
                out.append("title far from plot: the x axis title %r is centred at x %d, the plot at %d"
                           % (t.text, mid, (plot.x0 + plot.x1) / 2.0))
        elif t.role == "y_title":
            if b.x1 <= plot.x0 + tol:                   # beside the plot, turned
                edge = min([plot.x0] + [r.x0 for r in ticks.get("y", [])])
                if "y_ticks" in layout.reserved:        # a reserved room: the title stands beside the room,
                    edge = min(edge, layout.reserved["y_ticks"].x0)     # not beside what is in it now
                reach = TITLE_REACH * b.width + loose
                if edge - b.x1 > reach + tol:
                    out.append("title far from plot: the y axis title %r ends %d px left of its tick labels "
                               "(at most %d)" % (t.text, edge - b.x1, reach))
                mid = (b.y0 + b.y1) / 2.0
                if abs(mid - (plot.y0 + plot.y1) / 2.0) > max(2.0, tol):
                    out.append("title far from plot: the y axis title %r is centred at y %d, the plot at %d"
                               % (t.text, mid, (plot.y0 + plot.y1) / 2.0))
            else:                                       # in a row above the plot
                reach = 2.0 * TITLE_REACH * b.height
                if plot.y0 - b.y1 > reach + tol:
                    out.append("title far from plot: the y axis title %r ends %d px above the plot (at most %d)"
                               % (t.text, plot.y0 - b.y1, reach))
    if layout.busy is not None:
        b = layout.busy
        if plot.y0 - b.y1 > 3.0 * max(1.0, layout.scale) + tol or b.x0 < plot.x0 - tol or b.x1 > plot.x1 + tol:
            out.append("title far from plot: the busy line %s is not at the plot's top edge %s"
                       % (_fmt(b), _fmt(plot)))
    return out


def check_layout(layout: ChartLayout, tol: float = TOL) -> List[str]:
    """The violations of one `ChartLayout`, as lines "<rule>: <what and where>"; [] when clean.
    Guarantees that it reads nothing but the layout."""
    out = []
    w, h = layout.size
    canvas = Rect(0, 0, w, h)
    plot = layout.plot
    if layout.too_small:
        if not any(s.startswith("plot:") for s in layout.left_out):
            out.append("silent drop: the chart says it is too small and left_out has no 'plot:' line")
        for t in layout.texts:
            if not t.bbox.within(canvas, tol):
                out.append("text outside canvas: %s %r at %s on a canvas of %d x %d"
                           % (t.role, t.text, _fmt(t.bbox), w, h))
        return out
    if plot.width < layout.min_plot[0] - tol or plot.height < layout.min_plot[1] - tol:
        out.append("plot too small: the plot is %d x %d px, under the minimum %d x %d, and the chart does not say "
                   "'Too small'" % (plot.width, plot.height, layout.min_plot[0], layout.min_plot[1]))
    if not plot.within(canvas, tol):
        out.append("band outside canvas: the plot %s on a canvas of %d x %d" % (_fmt(plot), w, h))
    for name, band in sorted(layout.bands().items()):
        if band.intersects(plot, tol):
            out.append("band over plot: %s %s intersects the plot %s" % (name, _fmt(band), _fmt(plot)))
        if not band.within(canvas, tol):
            out.append("band outside canvas: %s %s on a canvas of %d x %d" % (name, _fmt(band), w, h))
    for t in layout.texts:
        if not t.bbox.within(canvas, tol):
            out.append("text outside canvas: %s %r at %s on a canvas of %d x %d"
                       % (t.role, t.text, _fmt(t.bbox), w, h))
        if t.role != "message" and t.bbox.intersects(plot, tol):
            out.append("text over plot: %s %r at %s intersects the plot %s" % (t.role, t.text, _fmt(t.bbox),
                                                                              _fmt(plot)))
        if _squash(t.text) != _squash(t.full) and ELLIPSIS not in t.text and "..." not in t.text:
            out.append("cut without ellipsis: %s %r stands for %r" % (t.role, t.text, t.full))
    out.extend(_titles(layout, tol))
    asked, used = layout.font_asked, layout.font_family
    if asked.startswith("Tk"):
        out.append("font family: the chart asked for the named font %r as a family" % asked)
    elif asked and used and asked.lower() != used.lower():
        out.append("font family: the chart asked for %r and Tk draws with %r" % (asked, used))
    by_axis = {}
    for t in layout.tick_labels:
        by_axis.setdefault(t.axis, []).append(t)
    for axis in sorted(by_axis):
        labels = by_axis[axis]
        for i in range(len(labels)):
            for j in range(i + 1, len(labels)):
                if labels[i].bbox.intersects(labels[j].bbox, tol):
                    out.append("tick labels overlap: %s axis, %r at %s and %r at %s"
                               % (axis, labels[i].text, _fmt(labels[i].bbox), labels[j].text,
                                  _fmt(labels[j].bbox)))
    if layout.shown == SHOWN_DATA:
        for axis in sorted(layout.axes):
            info = layout.axes[axis]
            need = MIN_TICKS if info.kind == "numeric" else min(MIN_TICKS, info.possible)
            if info.ticks < need:
                out.append("too few ticks: the %s axis (%s, %d px) has %d tick%s, needs %d"
                           % (axis, info.kind, info.length, info.ticks, "" if info.ticks == 1 else "s", need))
            elif info.kind == "numeric" and info.ticks < SPARSE * info.wanted:
                out.append("too few ticks: the %s axis (%d px) has %d ticks, its length asks for %.1f"
                           % (axis, info.length, info.ticks, info.wanted))
            lines = layout.grid.get(axis, 0)
            if lines and lines != info.ticks:
                out.append("grid not at ticks: the %s axis has %d ticks and %d grid lines"
                           % (axis, info.ticks, lines))
        if layout.mark_slot is not None and layout.mark_gap is not None:
            if layout.mark_slot >= SLOT_MIN * max(1.0, layout.scale) and layout.mark_gap < 1.0:
                out.append("marks touch: slots of %.1f px leave %.1f px between the marks of two neighbours"
                           % (layout.mark_slot, layout.mark_gap))
        if layout.value_coded and layout.shaded:
            out.append("value colours shaded: the marks' colours encode a value (colour bar) and are shaded "
                       "by density")
        if layout.legend_position != "none" and layout.legend_shown < layout.legend_total:
            said = [s for s in layout.left_out if s.startswith("legend")]
            if not said:
                out.append("silent drop: %d of %d legend entries are shown and left_out does not say so"
                           % (layout.legend_shown, layout.legend_total))
    return out


def check_chart(chart: Any) -> List[str]:
    """The violations of a chart's current state at its current size: `check_layout` of
    `chart.layout()`. It asks the chart for nothing else, so anything with a `layout()` that
    returns a `ChartLayout` can be checked. [] means clean."""
    return check_layout(chart.layout())


def assert_clean(testcase: Any, chart: Any, what: str = "") -> None:
    """Fail `testcase` with every violation of `chart` listed; `what` names the chart in the
    message (its variant, size and scale)."""
    faults = check_chart(chart)
    if faults:
        testcase.fail("%s: %d chart rule violation%s\n  %s" % (what or type(chart).__name__, len(faults),
                                                               "" if len(faults) == 1 else "s",
                                                               "\n  ".join(faults)))
