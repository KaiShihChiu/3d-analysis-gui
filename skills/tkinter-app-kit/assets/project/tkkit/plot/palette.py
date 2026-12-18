"""Colours of series and of value scales: ten series stay apart, the eleventh changes its marker,
and a value scale is one of two tested maps with a colour for "no value" that lies outside both.

Charts that pick colours by hand end with two series nobody can tell apart or with a rainbow
scale that invents steps in the data. Series colours come from `style.palette` (ten colours, their
smallest pairwise CIELAB distance held by a test); values go through `sequential` (viridis: dark
to light, readable in grey) or `diverging` (blue below the centre, white at it, red above).

Pure Python; `value_rgb_array` alone uses numpy, for charts that draw a raster.
"""
import math
from typing import List, Optional, Sequence, Tuple

MISSING = "#c8c8c8"
"""The colour of a missing value (NaN): a light neutral grey, on neither scale."""

# matplotlib's viridis sampled at 0, 0.1 ... 1.0
_SEQUENTIAL = ("#440154", "#482475", "#414487", "#355f8d", "#2a788e", "#21918c", "#22a884",
               "#44bf70", "#7ad151", "#bddf26", "#fde725")
# ColorBrewer RdBu, reversed: blue for below the centre, red for above
_DIVERGING = ("#2166ac", "#4393c3", "#92c5de", "#d1e5f0", "#f7f7f7", "#fddbc7", "#f4a582",
              "#d6604d", "#b2182b")
CMAPS = {"sequential": _SEQUENTIAL, "diverging": _DIVERGING}
LUT_N = 257          # odd, so the middle of a scale falls on an entry
_LUTS = {}


def hex_to_rgb(color: str) -> Tuple[int, int, int]:
    """(r, g, b) of "#rrggbb" or "#rgb"."""
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def rgb_to_hex(rgb) -> str:
    """"#rrggbb" of three numbers, each clamped to 0..255."""
    r, g, b = (int(max(0, min(255, round(float(v))))) for v in tuple(rgb)[:3])
    return "#%02x%02x%02x" % (r, g, b)


def blend(color: str, toward: str = "#ffffff", t: float = 0.5) -> str:
    """`color` moved the fraction `t` of the way to `toward` (0: unchanged, 1: `toward`)."""
    a, b = hex_to_rgb(color), hex_to_rgb(toward)
    return rgb_to_hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


def lab(color: str) -> Tuple[float, float, float]:
    """CIELAB (D65) of a colour, for measuring how far apart two colours look."""
    lin = []
    for v in hex_to_rgb(color):
        v = v / 255.0
        lin.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    x = (0.4124 * lin[0] + 0.3576 * lin[1] + 0.1805 * lin[2]) / 0.95047
    y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    z = (0.0193 * lin[0] + 0.1192 * lin[1] + 0.9505 * lin[2]) / 1.08883

    def f(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else 7.787 * t + 16.0 / 116.0
    return 116.0 * f(y) - 16.0, 500.0 * (f(x) - f(y)), 200.0 * (f(y) - f(z))


def color_distance(a: str, b: str) -> float:
    """The CIELAB distance of two colours (about 2 is just noticeable; series need far more)."""
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(lab(a), lab(b))))


def lut(cmap: str = "sequential") -> List[Tuple[int, int, int]]:
    """The `LUT_N` (r, g, b) entries of a map from its low end to its high end."""
    table = _LUTS.get(cmap)
    if table is None:
        anchors = [hex_to_rgb(c) for c in CMAPS[cmap]]
        last = len(anchors) - 1
        table = []
        for i in range(LUT_N):
            t = i / float(LUT_N - 1) * last
            j = min(last - 1, int(t))
            f = t - j
            table.append(tuple(int(round(anchors[j][k] + (anchors[j + 1][k] - anchors[j][k]) * f))
                               for k in range(3)))
        _LUTS[cmap] = table
    return table


def value_limits(values, cmap: str = "sequential", vmin: Optional[float] = None, vmax: Optional[float] = None,
                 center: Optional[float] = None) -> Optional[Tuple[float, float]]:
    """(low, high) of the scale for `values` (any nesting of finite numbers and NaN is flattened
    by the caller): the data's range, or the given limits. A diverging scale is made symmetric about
    `center` (default 0), so the centre is the middle colour. None when there is no finite value
    and no limits. Guarantees low < high."""
    lo = hi = None
    for v in values:
        if v == v and v not in (float("inf"), float("-inf")):
            lo = v if lo is None or v < lo else lo
            hi = v if hi is None or v > hi else hi
    if vmin is not None:
        lo = float(vmin)
    if vmax is not None:
        hi = float(vmax)
    if lo is None or hi is None:
        return None
    lo, hi = float(lo), float(hi)
    if cmap == "diverging":
        c = 0.0 if center is None else float(center)
        m = max(abs(hi - c), abs(lo - c)) or 1.0
        return c - m, c + m
    if hi <= lo:
        d = abs(lo) * 0.1 or 1.0
        return lo - d, hi + d
    return lo, hi


def value_colors(values: Sequence[float], limits: Optional[Tuple[float, float]], cmap: str = "sequential",
                 missing: str = MISSING) -> List[str]:
    """"#rrggbb" for each value on the scale `limits` (values outside are clamped to its ends; NaN
    and a missing scale give `missing`)."""
    table = lut(cmap)
    top = LUT_N - 1
    out = []
    if limits is None:
        return [missing] * len(values)
    lo, hi = limits
    span = (hi - lo) or 1.0
    cache = {}
    for v in values:
        if v != v or v in (float("inf"), float("-inf")):
            out.append(missing)
            continue
        i = int(round(max(0.0, min(1.0, (v - lo) / span)) * top))
        c = cache.get(i)
        if c is None:
            c = cache[i] = "#%02x%02x%02x" % table[i]
        out.append(c)
    return out


def value_rgb_array(np, values, limits: Optional[Tuple[float, float]], cmap: str = "sequential",
                    missing: str = MISSING):
    """An (..., 3) uint8 array of the colours of a numpy array of values (`np` is the numpy module
    the caller imported): the same colours as `value_colors`, for a raster."""
    a = np.asarray(values, dtype=float)
    out = np.empty(a.shape + (3,), dtype=np.uint8)
    out[...] = np.array(hex_to_rgb(missing), dtype=np.uint8)
    if limits is None:
        return out
    lo, hi = limits
    finite = np.isfinite(a)
    t = np.zeros(a.shape, dtype=float)
    t[finite] = np.clip((a[finite] - lo) / ((hi - lo) or 1.0), 0.0, 1.0)
    idx = np.round(t * (LUT_N - 1)).astype(np.intp)
    table = np.array(lut(cmap), dtype=np.uint8)
    out[finite] = table[idx[finite]]
    return out


def scale_stops(cmap: str = "sequential", n: int = 48) -> List[str]:
    """`n` colours across a map from its low end to its high end, for a colour bar."""
    table = lut(cmap)
    n = max(2, int(n))
    return ["#%02x%02x%02x" % table[int(round(i * (LUT_N - 1) / float(n - 1)))] for i in range(n)]
