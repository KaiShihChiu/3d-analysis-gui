"""`HeatmapChart`: a grid of cells coloured by value, with the colour bar in its own band beside
the plot and its tick labels thinned like an axis.

A map of values is unreadable without its scale, and a scale drawn inside the map covers cells;
a missing value drawn in a colour of the scale reads as a value. Here the colour bar has a band
right of the plot (bar, ticks, labels, title), a missing value (NaN) takes `style.missing`, a
grey on neither scale, and more than `style.raster_threshold` cells are one image, each pixel the
colour of its cell (never blended: a blend would be a value that is not in the data).

Variants: `cmap` "sequential" (low to high) or "diverging" (symmetric about `center`); given
limits (`vmin`, `vmax`); row and column names (thinned, cut) or plain indices; a few cells (canvas
rectangles) or thousands (one image).
"""
import math
from typing import List, Optional, Sequence

from . import _num, raster
from .bar import clamp_span
from .core import Chart, OUT_MARKS
from .palette import value_colors, value_limits, value_rgb_array
from .ticks import fmt_value


class HeatmapChart(Chart):
    """Cells on a grid, with a colour bar.

    Guarantees: every cell is drawn in the colour of its value on the scale the colour bar shows
    (values beyond given limits take the end colours); NaN is `style.missing`; the colour bar never
    lies over the cells and its labels never overlap; row 0 is at the top; the hover names row,
    column and value.
    """

    _y_down = True
    RESERVE = {"colorbar": True, "y_tick_chars": 12}    # `reserve()`: a colour bar, row names of 12 characters

    def __init__(self, master, **kw) -> None:
        self._rows_data = []            # list of rows of floats, or a numpy array
        self._nr = 0
        self._nc = 0
        self._row_names = []
        self._col_names = []
        self._cmap = "sequential"
        self._limits = None
        self._cb_title = ""
        self.rastered = False
        Chart.__init__(self, master, **kw)

    def set_data(self, values, rows: Optional[Sequence[str]] = None, cols: Optional[Sequence[str]] = None,
                 cmap: str = "sequential", vmin: Optional[float] = None, vmax: Optional[float] = None,
                 center: Optional[float] = None, colorbar_title: str = "") -> None:
        """`values`: rows of numbers (a list of lists or a 2-D array; NaN for no value); `rows`,
        `cols`: the names along y and x (default: the indices); `cmap`: "sequential" or
        "diverging" (symmetric about `center`, default 0); `vmin`, `vmax`: the limits of the scale
        (default: the data's); `colorbar_title`: the text above the colour bar (a unit). Replaces
        what was shown."""
        if cmap not in ("sequential", "diverging"):
            raise ValueError("cmap must be 'sequential' or 'diverging', not %r" % (cmap,))
        np = _num.numpy_or_none()
        if np is not None:
            a = np.asarray(values if values is not None else [], dtype=float)
            if a.ndim != 2:
                a = a.reshape((0, 0)) if a.size == 0 else a.reshape((1, -1))
            self._rows_data = a
            self._nr, self._nc = int(a.shape[0]), int(a.shape[1])
            flat = a.ravel().tolist() if a.size <= 4096 else None
            if flat is None:            # many cells: the limits from the array, not from a list
                fin = a[np.isfinite(a)]
                flat = [float(fin.min()), float(fin.max())] if fin.size else []
        else:
            data = [_num.floats(r) for r in (values or [])]
            nc = min((len(r) for r in data), default=0)
            self._rows_data = [r[:nc] for r in data]
            self._nr, self._nc = (len(data), nc) if nc else (0, 0)
            flat = [v for r in self._rows_data for v in r]
        self._row_names = self._names(rows, self._nr)
        self._col_names = self._names(cols, self._nc)
        self._cmap = cmap
        self._limits = value_limits(flat, cmap, vmin, vmax, center)
        self._cb_title = str(colorbar_title or "")
        self._view = None
        self._message = None
        self._changed()

    @staticmethod
    def _names(names, n: int) -> List[str]:
        out = [str(v) for v in (names or [])][:n]
        return out + [str(i) for i in range(len(out), n)]

    # ----------------------------------------------------------------------------------- hooks

    def _has_data(self) -> bool:
        return self._nr > 0 and self._nc > 0

    def _clear_data(self) -> None:
        self._rows_data, self._nr, self._nc, self._limits = [], 0, 0, None

    def _home_view(self):
        return -0.5, self._nc - 0.5, -0.5, self._nr - 0.5

    def _clamp_view(self, view):
        a, b = clamp_span(view[0], view[1], self._nc)
        c, d = clamp_span(view[2], view[3], self._nr)
        return a, b, c, d

    def _axis(self, which: str) -> Optional[dict]:
        return {"kind": "category", "names": self._col_names if which == "x" else self._row_names}

    def _colorbar(self) -> Optional[dict]:
        if self._limits is None:
            return None
        return {"limits": self._limits, "cmap": self._cmap, "title": self._cb_title}

    def _stride(self) -> int:
        """Without numpy there is no image: above the threshold every k-th row and column is drawn."""
        cells = self._nr * self._nc
        if _num.numpy_or_none() is not None or cells <= self.style.raster_threshold:
            return 1
        return int(math.ceil(math.sqrt(cells / float(self.style.raster_threshold))))

    def _marks_left_out(self) -> List[str]:
        k = self._stride()
        if k <= 1:
            return []
        return ["%s: every %d-th row and column is drawn, each as a block of %d x %d cells (%d x %d cells in "
                "all); numpy is not installed, so the cells cannot be drawn as one image"
                % (OUT_MARKS, k, k, k, self._nr, self._nc)]

    def _draw_marks(self, plan) -> None:
        st, tr, rect = self.style, plan.tr, plan.rect
        np = _num.numpy_or_none()
        c0 = max(0, int(math.floor(tr.xlo + 0.5)))
        c1 = min(self._nc - 1, int(math.ceil(tr.xhi - 0.5)))
        r0 = max(0, int(math.floor(tr.ylo + 0.5)))
        r1 = min(self._nr - 1, int(math.ceil(tr.yhi - 0.5)))
        if c1 < c0 or r1 < r0:
            return
        cells = (c1 - c0 + 1) * (r1 - r0 + 1)
        self.rastered = bool(np is not None and cells > st.raster_threshold)
        if self.rastered:
            rgb = value_rgb_array(np, self._rows_data[r0:r1 + 1, c0:c1 + 1], self._limits, self._cmap, st.missing)
            x0, x1 = int(round(tr.px(c0 - 0.5))), int(round(tr.px(c1 + 0.5)))
            y0, y1 = int(round(tr.py(r0 - 0.5))), int(round(tr.py(r1 + 0.5)))
            w, h = max(1, x1 - x0), max(1, y1 - y0)
            self.image(x0, y0, raster.photo_from_rgb(self, w, h, raster.cells_rgb(np, rgb, w, h)))
            return
        k = self._stride()
        call, path = self.tk.call, self._w
        for r in range(r0, r1 + 1, k):
            row = self._rows_data[r]
            vals = [float(row[c]) for c in range(c0, c1 + 1, k)]
            colors = value_colors(vals, self._limits, self._cmap, st.missing)
            ya, yb = tr.py(r - 0.5), tr.py(min(self._nr, r + k) - 0.5)
            for j, c in enumerate(range(c0, c1 + 1, k)):
                call(path, "create", "rectangle", tr.px(c - 0.5), ya, tr.px(min(self._nc, c + k) - 0.5), yb,
                     "-fill", colors[j], "-outline", "", "-width", 0, "-tags", "marks")

    def _hit(self, x: float, y: float):
        """(row, column) of the cell under the pixel."""
        plan = self._drawn
        if plan is None or plan.tr is None:
            return None
        c = int(math.floor(plan.tr.dx(x) + 0.5))
        r = int(math.floor(plan.tr.dy(y) + 0.5))
        if 0 <= r < self._nr and 0 <= c < self._nc:
            return (r, c)
        return None

    def point(self, payload) -> dict:
        """What a payload stands for: {"row", "column", "row_name", "column_name", "value"}."""
        r, c = payload
        return {"row": r, "column": c, "row_name": self._row_names[r], "column_name": self._col_names[c],
                "value": float(self._rows_data[r][c])}

    def _tip_text(self, payload) -> str:
        p = self.point(payload)
        value = "no value" if p["value"] != p["value"] else fmt_value(p["value"])
        unit = (" " + self._cb_title) if self._cb_title and p["value"] == p["value"] else ""
        return "%s\n%s\n%s%s" % (p["row_name"], p["column_name"], value, unit)
