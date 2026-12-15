"""Charts on tkinter.Canvas (contracts.md section 3). No matplotlib: these widgets are the product's
graphics. They take numpy arrays, sequences and builtins, never pandas, and know nothing of
`semlab.data`, `semlab.ml` or `semlab.runtime`. All widget methods are for the Tk thread.

`python -m semlab.plot` opens a gallery of every widget with generated data.
"""
from .core import (REFERENCE_SIZE, SCALE_STEPS, Chart, auto_factor, get_auto_scale, get_plot_scale,
                   set_auto_scale, set_plot_scale)
from .palette import MISSING_COLOR, categorical, diverging, sequential, sequential_rgb
from .ticks import format_tick, nice_ticks
from .scatter import ScatterChart
from .line import LineChart, LineSeries
from .box import BoxChart
from .bar import BarChart
from .wafermap import WaferMap
from .diemap import DieMap
from .imageview import ImageView
from .heatmap import HeatMap
from .histogram import Histogram

__all__ = [
    "Chart", "ScatterChart", "LineSeries", "LineChart", "BoxChart", "BarChart", "WaferMap", "DieMap",
    "ImageView", "HeatMap", "Histogram", "categorical", "sequential", "diverging", "sequential_rgb", "MISSING_COLOR",
    "nice_ticks", "format_tick", "REFERENCE_SIZE", "SCALE_STEPS", "set_plot_scale", "get_plot_scale",
    "set_auto_scale", "get_auto_scale", "auto_factor",
]
