"""tkkit.plot: charts on tk.Canvas only, with everything but the data outside the plot area.

A chart drawn by hand on a canvas ends with a legend over its points, tick labels over each
other, texts sized by the canvas and a redraw per resize event. These charts plan before they
paint (bands around the plot, sizes from tokens, ticks thinned), report the plan (`layout()`) and
can be checked from it (`rules.check_chart`).

    ScatterChart, LineChart, BarChart, BoxChart, HistogramChart, HeatmapChart   the charts
    Chart, ChartLayout, Rect, TextBox, LegendEntry                             the base and its layout
    ChartStyle, DEFAULT                                                        the tokens
    Series                                                                     one series of a scatter or line
    chart.reserve(...), RESERVE_DEFAULTS                                       bands kept, so the plot does not move
    histogram_bins, split_groups, sample_series, sample_points, shares         what a job makes for a chart
    check_chart, check_layout                                                  the rules
    python -m tkkit.plot.gallery                                               every chart and variant

Needs tkinter only; numpy and Pillow make large data fast and are imported when a chart draws.
"""
from .bar import BarChart
from .box import BoxChart, box_stats
from .core import (GIVE_WAY, RESERVE_DEFAULTS, AxisInfo, Chart, ChartLayout, LegendEntry, Rect, TextBox,
                   Transform)
from .heatmap import HeatmapChart
from .histogram import HistogramChart, histogram_bins
from .line import LineChart
from .rules import assert_clean, check_chart, check_layout
from .scatter import (ScatterChart, Series, least_squares, sample_points, sample_series, shares,
                      split_groups)
from .style import DEFAULT, ELLIPSIS, ChartStyle

__all__ = ["AxisInfo", "BarChart", "BoxChart", "Chart", "ChartLayout", "ChartStyle", "DEFAULT", "ELLIPSIS",
           "GIVE_WAY", "HeatmapChart", "HistogramChart", "LegendEntry", "LineChart", "RESERVE_DEFAULTS", "Rect",
           "ScatterChart", "Series", "TextBox", "Transform", "assert_clean", "box_stats", "check_chart",
           "check_layout", "histogram_bins", "least_squares", "sample_points", "sample_series", "shares",
           "split_groups"]
