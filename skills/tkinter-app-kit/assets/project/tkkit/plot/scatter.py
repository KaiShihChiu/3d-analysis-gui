"""`ScatterChart`: points in series with their own colour and marker, a fitted line and the line
y = x named in the legend, and one image in place of a canvas item per point when there are many.

A scatter of 5,000 canvas ovals takes 100 ms to draw and as long at every exposure; a fit line
with no name leaves the reader guessing what it is; a second kind of point used to need a
subclass. Here: above `style.raster_threshold` points the chart stamps them into one image
(`raster.stamp_points`); `fit=True` and `identity=True` add legend entries that say
"fit: y = 1.02 x + 0.31" and "y = x" (in the caption when the legend is off); `marker=` per series
gives hollow, diamond, ringed and other shapes.

Variants: one series; series by `groups`; explicit `series`; `fit`; `identity` (a square plot with
equal ranges, the parity plot); few points (vector, outlined), many (one image, shaded by density,
the series drawn in one mixed order); more than `style.point_cap` (a seeded sample that keeps the
extremes, and the chart says "showing N of M").

What belongs in a job and not on the Tk thread is here as pure functions: `sample_points` and
`sample_series` (the sample the chart would take itself), `split_groups` (one series per group).
"""
import math
import random
from collections import OrderedDict
from dataclasses import dataclass, replace
from typing import Any, List, Optional, Sequence, Tuple

from . import _num, raster
from .core import Chart, LegendEntry, OUT_MARKS
from .ticks import fmt_value, pad_range

DENSE_POINTS = 30000
"""From this many visible points the raster uses the small marker (`style.marker_dense_pt`)."""
FILLED = ("circle", "square", "diamond", "triangle")


@dataclass
class Series:
    """One series of a scatter or line chart. `x` None means positions 0..n-1 (lines). `color`
    and `marker` None take the next of the style's cycle; `marker` is one of `style.markers`
    ("circle", "square", "diamond", "triangle", "hollow", "ringed", "cross"), and "" on a line
    means no markers. `labels` name each point in the hover. `dashed` and `width` (points) are for
    lines."""
    name: str = ""
    x: Any = None
    y: Any = None
    color: Optional[str] = None
    marker: Optional[str] = None
    labels: Optional[Sequence[str]] = None
    dashed: Optional[bool] = None
    width: Optional[float] = None


def least_squares(x, y) -> Optional[Tuple[float, float, float]]:
    """(slope, intercept, r2) of y on x over the pairs given (finite values), or None with fewer
    than two points or no spread in x. r2 is NaN when y has no spread."""
    np = _num.numpy_or_none()
    n = len(x)
    if n < 2:
        return None
    if np is not None:
        xa, ya = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        mx, my = float(xa.mean()), float(ya.mean())
        sxx = float(((xa - mx) ** 2).sum())
        sxy = float(((xa - mx) * (ya - my)).sum())
        syy = float(((ya - my) ** 2).sum())
    else:
        mx, my = sum(x) / n, sum(y) / n
        sxx = sum((a - mx) ** 2 for a in x)
        sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
        syy = sum((b - my) ** 2 for b in y)
    if sxx <= 0:
        return None
    slope = sxy / sxx
    return slope, my - slope * mx, ((sxy * sxy) / (sxx * syy) if syy > 0 else float("nan"))


def fit_text(fit: Tuple[float, float, float], with_r2: bool = True) -> str:
    """"fit: y = 1.02 x + 0.31 (R2 0.94)": the name of a fitted line, with slope and intercept.
    `with_r2` False leaves the R2 out: the short form a legend beside the plot has room for."""
    slope, icept, r2 = fit
    sign = "-" if icept < 0 else "+"
    text = "fit: y = %s x %s %s" % (fmt_value(slope, 3), sign, fmt_value(abs(icept), 3))
    if with_r2 and r2 == r2:
        text += " (R2 %s)" % fmt_value(r2, 3)       # plain ASCII: the text also reaches consoles and logs
    return text


def clip_segment(x0: float, y0: float, x1: float, y1: float, ylo: float, yhi: float):
    """The part of a segment whose y lies in ylo..yhi, as (x0, y0, x1, y1), or None."""
    if (y0 < ylo and y1 < ylo) or (y0 > yhi and y1 > yhi):
        return None
    if y1 != y0:
        for bound in (ylo, yhi):
            if (y0 - bound) * (y1 - bound) < 0:
                t = (bound - y0) / (y1 - y0)
                xb = x0 + (x1 - x0) * t
                if (y0 < ylo and bound == ylo) or (y0 > yhi and bound == yhi):
                    x0, y0 = xb, bound
                else:
                    x1, y1 = xb, bound
    return x0, y0, x1, y1


def shares(counts: Sequence[int], cap: int) -> List[int]:
    """How many points of each series are kept when `cap` may be kept in all. A small series
    keeps every point: one with no more than a quarter of an equal share (cap / 4 / the number of
    series), so that a group of a few rows beside groups of thousands loses nothing. The rest of
    the cap is shared among the larger series by their size (largest remainders first), each
    keeping at least one point and never more than it has. All of them when the counts sum to
    `cap` or less (or `cap` is 0: no cap). With more series than `cap` every series keeps one
    point, so the sum can then exceed `cap`."""
    counts = [max(0, int(c)) for c in counts]
    total = sum(counts)
    cap = int(cap)
    if cap <= 0 or total <= cap:
        return counts
    floor = cap // (4 * max(1, sum(1 for c in counts if c)))
    large = [i for i, c in enumerate(counts) if c > floor]
    room = cap - sum(c for c in counts if c <= floor)
    among = float(sum(counts[i] for i in large))
    takes = list(counts)
    exact = {}
    for i in large:
        exact[i] = counts[i] * room / among
        takes[i] = min(counts[i], max(1, int(exact[i])))
    spare = cap - sum(takes)
    by_rest = sorted(large, key=lambda i: (-(exact[i] - int(exact[i])), -counts[i]))
    turn = 0
    while spare > 0 and by_rest and turn < 4 * len(by_rest):
        i = by_rest[turn % len(by_rest)]
        if takes[i] < counts[i]:
            takes[i] += 1
            spare -= 1
        turn += 1
    by_size = sorted(large, key=lambda i: -takes[i])
    turn = 0
    while spare < 0 and by_size and turn < 4 * len(by_size):
        i = by_size[turn % len(by_size)]
        if takes[i] > 1:
            takes[i] -= 1
            spare += 1
        turn += 1
    return takes


def sample_points(x, y, cap: int, seed: int = 0):
    """The indices, ascending, of at most `cap` of the points (x[i], y[i]): all of them when there
    are no more than `cap`; else the points with the lowest and the highest x and y (the sample
    keeps the ranges of the whole, so the axes do not change) and a uniform sample of the others
    drawn with `seed` (the same input gives the same sample, so a redraw does not flicker).
    A numpy array with numpy, a list without. Pure: call it in a job for data of a size that
    matters (about 27 ms per million points) and hand the chart the sample with `total=`."""
    np = _num.numpy_or_none()
    n = min(len(x), len(y))
    cap = max(0, int(cap))
    if np is not None:
        if n <= cap:
            return np.arange(n, dtype=np.int64)
        xa, ya = np.asarray(x, dtype=float).ravel()[:n], np.asarray(y, dtype=float).ravel()[:n]
        keys = np.random.RandomState(int(seed) & 0x7FFFFFFF).random_sample(n)
        ok = np.isfinite(xa) & np.isfinite(ya)
        if ok.any():
            some = np.nonzero(ok)[0] if not ok.all() else None
            for a in (xa, ya):
                part = a if some is None else a[some]
                for k in (int(part.argmin()), int(part.argmax())):
                    keys[k if some is None else int(some[k])] = -1.0     # an extreme: kept first
        if cap <= 0:
            return np.zeros(0, dtype=np.int64)
        limit = np.partition(keys, cap - 1)[cap - 1]
        idx = np.nonzero(keys <= limit)[0]
        if len(idx) > cap:                  # equal keys at the limit (more than `cap` extremes)
            idx = np.sort(np.argsort(keys, kind="stable")[:cap])
        return idx.astype(np.int64)
    if n <= cap:
        return list(range(n))
    xs, ys = _num.floats(x)[:n], _num.floats(y)[:n]
    ok = [i for i in range(n) if math.isfinite(xs[i]) and math.isfinite(ys[i])]
    first = []
    for a in (xs, ys):
        if ok:
            for i in (min(ok, key=lambda j: a[j]), max(ok, key=lambda j: a[j])):
                if i not in first:
                    first.append(i)
    first = first[:cap]
    chosen = set(first)
    rest = [i for i in range(n) if i not in chosen]
    rnd = random.Random(int(seed))
    return sorted(first + rnd.sample(rest, min(len(rest), cap - len(first))))


def sample_series(series: Sequence["Series"], cap: int, seed: int = 0) -> Tuple[List["Series"], int]:
    """(the series cut to `cap` points in all, the number of points they had): what `ScatterChart`
    does itself above `style.point_cap`, as a pure function for a job. Every series keeps its
    share (`shares`) and, inside it, its extremes and a seeded sample (`sample_points`); pairs
    with a NaN or an infinity are dropped first and not counted. Hand the result to the chart as
    `set_data(series=..., total=...)`: the chart then says "showing N of M" itself."""
    np = _num.numpy_or_none()
    kept = []
    for s in series:
        xs, ys, idx = ScatterChart._finite_pairs(np, s.x, s.y, None)
        kept.append((s, xs, ys, idx))
    counts = [len(k[1]) for k in kept]
    out = []
    for i, ((s, xs, ys, idx), take) in enumerate(zip(kept, shares(counts, cap))):
        labels = s.labels
        if take < len(xs):
            pick = sample_points(xs, ys, take, seed + i)
            if np is not None:
                xs, ys, idx = xs[pick], ys[pick], idx[pick]
            else:
                xs, ys, idx = [xs[j] for j in pick], [ys[j] for j in pick], [idx[j] for j in pick]
        if labels is not None and len(idx) != len(labels):
            where = idx.tolist() if hasattr(idx, "tolist") else idx
            labels = [labels[j] if j < len(labels) else "" for j in where]
        out.append(replace(s, x=xs, y=ys, labels=labels))
    return out, sum(counts)


def split_groups(x, y, groups, labels=None) -> list:
    """One raw series (name, x, y, None, None, labels, index) per distinct group label, in natural
    order, keeping each point's place in the input (for the hover's label and the select payload).
    The group of a point is factorised once per DISTINCT value: a numeric numpy array through
    `numpy.unique`, anything else through a dict; `str()` is called once per distinct value, never
    per point (200,000 points in 12 groups of text: 49 ms with a string per point, 14 ms this
    way; an array of whole numbers 80 ms and 9 ms). Two values with the same text ("1" and 1)
    are one group, as before."""
    np = _num.numpy_or_none()
    n = min(len(x), len(y), len(groups))
    given = groups if len(groups) == n else groups[:n]
    if np is None:
        members = OrderedDict()
        try:
            for i, g in enumerate(given):
                members.setdefault(g, []).append(i)
        except TypeError:                   # a group value that cannot be a key: by its text
            members = OrderedDict()
            for i, g in enumerate(given):
                members.setdefault(str(g), []).append(i)
        named = OrderedDict()
        for g, idx in members.items():
            named.setdefault(str(g), []).extend(idx)
        raw = []
        for nm in sorted(named, key=_num.natural_key):
            idx = sorted(named[nm]) if len(named) != len(members) else named[nm]
            raw.append((nm, [x[i] for i in idx], [y[i] for i in idx], None, None, labels, idx))
        return raw
    xa, ya = np.asarray(x, dtype=float).ravel()[:n], np.asarray(y, dtype=float).ravel()[:n]
    if hasattr(given, "dtype") and given.dtype.kind in "biuf":
        distinct, inv = np.unique(np.asarray(given).ravel(), return_inverse=True)
        distinct = list(distinct)
    else:
        values = given.tolist() if hasattr(given, "tolist") else given
        try:
            codes = dict((g, i) for i, g in enumerate(OrderedDict.fromkeys(values)))
        except TypeError:                   # a group value that cannot be a key: by its text
            values = [str(g) for g in values]
            codes = dict((g, i) for i, g in enumerate(OrderedDict.fromkeys(values)))
        inv = np.fromiter(map(codes.__getitem__, values), dtype=np.intp, count=n)
        distinct = sorted(codes, key=codes.__getitem__)
    names = [str(g) for g in distinct]
    by_name = OrderedDict()
    for code, nm in enumerate(names):
        by_name.setdefault(nm, len(by_name))
    if len(by_name) != len(names):          # two values with one text: one group
        inv = np.asarray([by_name[nm] for nm in names], dtype=np.intp)[inv]
    uniq = list(by_name)
    order = np.argsort(inv, kind="stable")  # one sort, then one slice per group
    ends = np.cumsum(np.bincount(inv, minlength=len(uniq)))
    raw = []
    for j in sorted(range(len(uniq)), key=lambda j: _num.natural_key(uniq[j])):
        ia = order[(ends[j - 1] if j else 0):ends[j]].astype(np.int64)
        raw.append((uniq[j], xa[ia], ya[ia], None, None, labels, ia))
    return raw


class ScatterChart(Chart):
    """Points, in one or several series.

    Guarantees: every point of every series is drawn up to `style.point_cap` points (as a canvas
    item up to `style.raster_threshold` visible points, as one image above; without numpy every
    k-th, said in `layout().left_out`); above the cap a seeded sample that keeps every series'
    extremes is drawn and the chart says so itself ("showing N of M" in the note's place and in
    `left_out`); in an image the series that share a marker shape are drawn in one mixed order,
    so the last series never simply covers the others; any mix of dense and sparse series draws;
    a fit or identity line is named in the legend, or in the caption when the legend is "none";
    the hover names the nearest point within `style.hit_px`.
    """

    def __init__(self, master, **kw) -> None:
        self._series = []               # prepared: dicts with name, color, marker, x, y, index, labels
        self._total = 0                 # points held (and drawn)
        self._of_total = 0              # points they stand for: more when the chart holds a sample
        self._fit = None
        self._identity = False
        self._square_opt = None
        self._bounds = None
        self._hit_data = None
        self.rastered = False
        self.drawn_points = 0
        self.mixed_series = 0           # series drawn in one mixed order by the last image
        Chart.__init__(self, master, **kw)

    def set_data(self, x=None, y=None, groups: Optional[Sequence[Any]] = None,
                 series: Optional[Sequence[Series]] = None, labels: Optional[Sequence[str]] = None,
                 name: str = "", color: Optional[str] = None, marker: Optional[str] = None,
                 fit: bool = False, identity: bool = False, square: Optional[bool] = None,
                 max_points: Optional[int] = None, total: Optional[int] = None) -> None:
        """The points. Either `x` and `y` (one series called `name`, or one series per distinct
        value of `groups`, a label per point, in natural order), or `series`, a list of `Series`
        with their own colour, marker and labels. Pairs with a NaN or an infinity are left out.
        `fit`: the least-squares line over all points, named with slope and intercept. `identity`:
        the line y = x, with equal ranges on both axes and (`square` None or True) a square plot.

        `max_points`: the most points the chart holds and draws (None: `style.point_cap`; 0: no
        cap). With more, every series keeps its share, its extremes and a seeded sample
        (`sample_series`); the ranges and the fit are those of all the points; the chart says
        "showing N of M" (`style.sample_text`) in the note's place unless `set_note` gave another
        text, and in `layout().left_out`. `total`: the points given are already a sample of this
        many (made in a job with `sample_series`): the chart says the same words. `sampled()`
        gives (N, M). Replaces what was shown and returns to the home view."""
        st = self.style
        raw = []
        if series is not None:
            for s in series:
                raw.append((str(s.name or ""), s.x, s.y, s.color, s.marker, s.labels, None))
        elif x is not None and y is not None:
            if groups is not None:
                raw = split_groups(x, y, groups, labels)
            else:
                raw = [(str(name or ""), x, y, color, marker, labels, None)]
        out, held = [], 0
        lo = [float("inf"), float("inf")]
        hi = [float("-inf"), float("-inf")]
        np = _num.numpy_or_none()
        for i, (nm, sx, sy, col, mk, lab, index) in enumerate(raw):
            xs, ys, idx = self._finite_pairs(np, sx, sy, index)
            if len(xs):
                lo = [min(lo[0], float(min(xs)) if np is None else float(xs.min())),
                      min(lo[1], float(min(ys)) if np is None else float(ys.min()))]
                hi = [max(hi[0], float(max(xs)) if np is None else float(xs.max())),
                      max(hi[1], float(max(ys)) if np is None else float(ys.max()))]
            held += len(xs)
            out.append({"name": nm, "color": col or st.series_color(i), "marker": mk or st.series_marker(i),
                        "x": xs, "y": ys, "index": idx, "labels": list(lab) if lab is not None else None})
        self._bounds = (lo[0], hi[0], lo[1], hi[1]) if held else None
        self._identity = bool(identity)
        self._square_opt = square
        self._fit = None
        if fit and held >= 2:               # over all the points, before any is left out
            if np is not None:
                ax = np.concatenate([s["x"] for s in out])
                ay = np.concatenate([s["y"] for s in out])
            else:
                ax = [v for s in out for v in s["x"]]
                ay = [v for s in out for v in s["y"]]
            self._fit = least_squares(ax, ay)
        given = held
        cap = int(st.point_cap if max_points is None else max_points)
        if cap > 0 and held > cap:
            for i, (s, take) in enumerate(zip(out, shares([len(s["x"]) for s in out], cap))):
                if take < len(s["x"]):
                    pick = sample_points(s["x"], s["y"], take, i)
                    if np is not None:
                        s["x"], s["y"], s["index"] = s["x"][pick], s["y"][pick], s["index"][pick]
                    else:
                        s["x"], s["y"] = [s["x"][j] for j in pick], [s["y"][j] for j in pick]
                        s["index"] = [s["index"][j] for j in pick]
            held = sum(len(s["x"]) for s in out)
        self._series = out
        self._total = held
        try:
            self._of_total = max(given, int(total)) if total is not None else given
        except (TypeError, ValueError):
            self._of_total = given
        self._hit_data = None
        self._view = None
        self._message = None
        self._changed()

    def sampled(self) -> Optional[Tuple[int, int]]:
        """(points drawn, points they are a sample of) while the chart shows a sample (its own cap,
        or `total=` of `set_data`); None when every point is drawn."""
        if self._total and self._of_total > self._total:
            return self._total, self._of_total
        return None

    def _sample_words(self) -> str:
        got = self.sampled()
        if got is None:
            return ""
        try:
            return self.style.sample_text.format(shown=got[0], total=got[1])
        except (IndexError, KeyError, ValueError):
            return "showing %d of %d" % got

    def _own_note(self) -> str:
        return self._sample_words()

    # ------------------------------------------------------------------------------- preparing

    @staticmethod
    def _split_groups(x, y, groups, labels):
        """`split_groups`: one raw series per distinct group label."""
        return split_groups(x, y, groups, labels)

    @staticmethod
    def _finite_pairs(np, sx, sy, index):
        """(x, y, index) of the pairs with two finite values: numpy arrays with numpy, lists
        without. `index` maps each kept pair to its place in the caller's input."""
        if np is not None:
            xs = np.asarray(sx if sx is not None else [], dtype=float).ravel()
            ys = np.asarray(sy if sy is not None else [], dtype=float).ravel()
            n = min(len(xs), len(ys))
            xs, ys = xs[:n], ys[:n]
            ok = np.isfinite(xs) & np.isfinite(ys)
            idx = np.arange(n, dtype=np.int64) if index is None else np.asarray(index, dtype=np.int64)[:n]
            return xs[ok], ys[ok], idx[ok]
        xs, ys = _num.floats(sx or []), _num.floats(sy or [])
        n = min(len(xs), len(ys))
        keep = [i for i in range(n) if math.isfinite(xs[i]) and math.isfinite(ys[i])]
        idx = keep if index is None else [index[i] for i in keep]
        return [xs[i] for i in keep], [ys[i] for i in keep], idx

    # ----------------------------------------------------------------------------------- hooks

    def _has_data(self) -> bool:
        return self._total > 0

    def _clear_data(self) -> None:
        self._series, self._total, self._fit, self._identity, self._bounds = [], 0, None, False, None
        self._of_total = 0
        self._hit_data = None

    def _home_view(self):
        if self._bounds is None:
            return 0.0, 1.0, 0.0, 1.0
        xlo, xhi, ylo, yhi = self._bounds
        if self._identity:
            lo, hi = pad_range(min(xlo, ylo), max(xhi, yhi))
            return lo, hi, lo, hi
        xlo, xhi = pad_range(xlo, xhi)
        ylo, yhi = pad_range(ylo, yhi)
        return xlo, xhi, ylo, yhi

    def _square(self) -> bool:
        return self._identity if self._square_opt is None else bool(self._square_opt)

    def _reference_names(self, with_r2: bool = False) -> List[Tuple[str, bool]]:
        """(name, dashed) of the reference lines drawn. The legend names the fit by slope and
        intercept; the caption, which has the canvas' width, adds its R2."""
        out = []
        if self._fit is not None:
            out.append((fit_text(self._fit, with_r2), False))
        if self._identity:
            out.append(("y = x", True))
        return out

    def _legend_entries(self) -> List[LegendEntry]:
        st = self.style
        named = [s for s in self._series if s["name"] and len(s["x"])]
        out = [LegendEntry(s["name"], s["color"], "marker", s["marker"]) for s in named]
        out += [LegendEntry(name, st.reference, "line", "", dashed) for name, dashed in self._reference_names()]
        return out

    def _caption_lines_extra(self) -> List[str]:
        if self._legend_pos != "none":
            return []
        parts = ["%s line: %s" % ("dashed" if dashed else "solid", name)
                 for name, dashed in self._reference_names(True)]
        return ["; ".join(parts)] if parts else []

    def _shades(self) -> bool:
        """Dense points of a series are shaded by density: a series' colour names a group, never
        a value (the chart has no colour bar), so shading it misleads nobody."""
        return bool(self.style.density_shade)

    def _stride(self) -> int:
        """Without numpy there is no raster: above the threshold every k-th point is drawn."""
        if _num.numpy_or_none() is not None or self._total <= self.style.raster_threshold:
            return 1
        return int(math.ceil(self._total / float(self.style.raster_threshold)))

    def _marks_left_out(self) -> List[str]:
        out = []
        got = self.sampled()
        if got is not None:
            out.append("%s: %s points (a seeded sample that keeps every series' lowest and highest x and y)"
                       % (OUT_MARKS, self._sample_words()))
        k = self._stride()
        if k > 1:
            out.append("%s: every %d-th point is drawn (about %d of %d); numpy is not installed, so the points "
                       "cannot be drawn as one image"
                       % (OUT_MARKS, k, int(math.ceil(self._total / float(k))), self._total))
        return out

    def _draw_marks(self, plan) -> None:
        st, tr, rect = self.style, plan.tr, plan.rect
        np = _num.numpy_or_none()
        r = self._marker_r()
        pad = r * 1.4 + 1.0
        stride = self._stride()
        vis = []                        # (series, px, py, original index) of what is in view
        n_vis = 0
        for k, s in enumerate(self._series):
            if not len(s["x"]):
                continue
            if np is not None:
                px, py = tr.px(s["x"]), tr.py(s["y"])
                keep = (px >= tr.x0 - pad) & (px <= tr.x1 + pad) & (py >= tr.y0 - pad) & (py <= tr.y1 + pad)
                px, py, idx = px[keep], py[keep], s["index"][keep]
            else:
                px, py, idx = [], [], []
                for i in range(0, len(s["x"]), stride):
                    a, b = tr.px(s["x"][i]), tr.py(s["y"][i])
                    if tr.inside(a, b, pad):
                        px.append(a)
                        py.append(b)
                        idx.append(s["index"][i])
            vis.append((s, px, py, idx, k))
            n_vis += len(px)
        self.rastered = bool(np is not None and n_vis > st.raster_threshold)
        self.drawn_points = n_vis
        if self.rastered:
            self._draw_raster(np, plan, vis, n_vis)
        else:
            outlined = n_vis <= st.outline_max
            for s, px, py, _, _ in vis:
                xs, ys = (px.tolist(), py.tolist()) if np is not None else (px, py)
                self.markers(s["marker"], xs, ys, r, s["color"], outlined and s["marker"] in FILLED)
        self._hit_data = self._hit_arrays(np, vis)
        # the reference lines lie over the points: an opaque image would hide them otherwise
        width = max(1.0, self._pt(st.line_pt))
        if self._identity:
            lo, hi = max(tr.xlo, tr.ylo), min(tr.xhi, tr.yhi)
            if hi > lo:
                self.polyline([tr.px(lo), tr.py(lo), tr.px(hi), tr.py(hi)], st.reference, width, True,
                              tag="reference")
        if self._fit is not None:
            slope, icept, _ = self._fit
            seg = clip_segment(tr.xlo, icept + slope * tr.xlo, tr.xhi, icept + slope * tr.xhi,
                               min(tr.ylo, tr.yhi), max(tr.ylo, tr.yhi))
            if seg is not None:
                self.polyline([tr.px(seg[0]), tr.py(seg[1]), tr.px(seg[2]), tr.py(seg[3])], st.reference, width,
                              tag="reference")

    def _draw_raster(self, np, plan, vis, n_vis: int) -> None:
        """The points as one image. Every series is shaded by its own density (when the style
        allows and its marker is a filled shape). The series are layers by size
        (`raster.size_tiers`): the large ones first, a series far smaller over them, whatever
        its marker, so a few points are never buried. Inside a size, the series that share a
        marker shape are one layer drawn in one mixed order (`raster.mix_series`): where clouds
        overlap each series shows and the last one does not cover the others; a single series is
        drawn densest last. Series of like size and different shapes (from the eleventh series
        on) are layers in the order of their first series: there the later shape lies on top."""
        st, rect = self.style, plan.rect
        w, h = int(rect.width), int(rect.height)
        r = self._marker_r() * 0.85
        if n_vis >= DENSE_POINTS:
            r = self._pt(st.marker_dense_pt) / 2.0
        r = raster.cap_radius(r, n_vis)
        stroke = max(1.0, round(self._pt(st.axis_line_pt)))
        members = [(s, px - rect.x0, py - rect.y0, idx) for s, px, py, idx, _ in vis if len(px)]
        layers = []
        self.mixed_series = 0
        shade = st.density_shade
        cell = max(3.0, 2.0 * r)
        offsets = {}
        for tier in raster.size_tiers([len(m[1]) for m in members]):
            by_shape = OrderedDict()        # marker shape -> the series of this tier drawn with it
            for i in tier:
                by_shape.setdefault(members[i][0]["marker"], []).append(members[i])
            for shape, group in by_shape.items():
                if shape not in offsets:
                    offsets[shape] = raster.marker_offsets(shape, r, stroke)
                alone = len(group) == 1
                parts = []
                for s, lx, ly, idx in group:
                    color, order = s["color"], None
                    if shade and shape in FILLED:
                        color, order = raster.density_shade(np, lx, ly, s["color"], w, h, cell=cell, ordered=alone)
                    parts.append((lx, ly, color, idx))
                if alone:
                    lx, ly, color, _ = parts[0]
                    if order is not None:   # the densest last, so the core of a cluster shows
                        lx, ly, color = lx[order], ly[order], color[order]
                else:
                    lx, ly, color = raster.mix_series(np, parts)
                    self.mixed_series += len(parts)
                layers.append((lx, ly, color, offsets[shape]))
        data = raster.stamp_points(np, w, h, layers, st.bg, plan.grid_x, plan.grid_y, st.grid,
                                   int(max(1.0, round(self._pt(st.grid_line_pt)))))
        self.image(rect.x0, rect.y0, raster.photo_from_rgb(self, w, h, data))

    @staticmethod
    def _hit_arrays(np, vis):
        """The drawn pixel positions with their series and index, for the nearest-point scan."""
        if np is not None:
            if not vis:
                return None
            return (np.concatenate([np.asarray(v[1], dtype=float) for v in vis]),
                    np.concatenate([np.asarray(v[2], dtype=float) for v in vis]),
                    np.concatenate([np.full(len(v[1]), v[4], dtype=np.int64) for v in vis]),
                    np.concatenate([np.asarray(v[3], dtype=np.int64) for v in vis]))
        px, py, si, ii = [], [], [], []
        for v in vis:
            px += list(v[1])
            py += list(v[2])
            si += [v[4]] * len(v[1])
            ii += list(v[3])
        return px, py, si, ii

    def _hit(self, x: float, y: float):
        """(series name, index of the point in that series' input) of the drawn point nearest to
        the pixel, within `style.hit_px`; a scan of the drawn positions (about a millisecond for
        200,000 points with numpy), so no index is built."""
        hd = self._hit_data
        if hd is None or not len(hd[0]):
            return None
        px, py, si, ii = hd
        limit = max(self._d(self.style.hit_px), self._marker_r() + 2.0) ** 2
        np = _num.numpy_or_none()
        if np is not None and hasattr(px, "shape"):
            d2 = (px - x) ** 2 + (py - y) ** 2
            k = int(np.argmin(d2))
            best = float(d2[k])
        else:
            k, best = -1, limit + 1.0
            for j in range(len(px)):
                d = (px[j] - x) ** 2 + (py[j] - y) ** 2
                if d < best:
                    k, best = j, d
        if k < 0 or best > limit:
            return None
        self._hit_xy = (float(px[k]), float(py[k]))
        return (int(si[k]), int(ii[k]))

    def point(self, payload) -> dict:
        """What a hover or select payload stands for: {"series", "index", "x", "y", "label"}."""
        si, idx = payload
        s = self._series[si]
        pos = None
        np = _num.numpy_or_none()
        if np is not None and hasattr(s["index"], "shape"):
            found = np.nonzero(s["index"] == idx)[0]
            pos = int(found[0]) if len(found) else None
        else:
            pos = s["index"].index(idx) if idx in s["index"] else None
        label = ""
        if s["labels"] is not None and 0 <= idx < len(s["labels"]):
            label = str(s["labels"][idx])
        return {"series": s["name"], "index": idx, "label": label,
                "x": float(s["x"][pos]) if pos is not None else float("nan"),
                "y": float(s["y"][pos]) if pos is not None else float("nan")}

    def _mark_xy(self, payload):
        return getattr(self, "_hit_xy", None)

    def _tip_text(self, payload) -> str:
        p = self.point(payload)
        lines = [t for t in (p["label"], p["series"]) if t]
        lines.append("%s: %s" % (self._x_title or "x", fmt_value(p["x"])))
        lines.append("%s: %s" % (self._y_title or "y", fmt_value(p["y"])))
        return "\n".join(lines)
