"""Colours: a colour-blind safe categorical set, viridis for sequential scales, a blue-red diverging
scale, and the small helpers the widgets use to blend and parse colours. Pure functions, no tkinter."""
import colorsys
from typing import List, Optional, Sequence, Tuple

import numpy as np

MISSING_COLOR = "#c8c8c8"
"""The colour of a NaN (a light neutral grey, outside both scales)."""

# Okabe & Ito (2008): distinguishable under the common colour-vision deficiencies. Yellow goes last
# because it is weak on a white background.
_OKABE_ITO = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#000000", "#F0E442"]

# matplotlib's viridis sampled at 0, 0.1, ..., 1.0.
_VIRIDIS = ["#440154", "#482475", "#414487", "#355f8d", "#2a788e", "#21918c", "#22a884",
            "#44bf70", "#7ad151", "#bddf26", "#fde725"]

# ColorBrewer RdBu reversed: blue for below the centre, red for above.
_DIVERGING = ["#2166ac", "#4393c3", "#92c5de", "#d1e5f0", "#f7f7f7", "#fddbc7", "#f4a582",
              "#d6604d", "#b2182b"]


def hex_to_rgb(color: str) -> Tuple[int, int, int]:
    c = color.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def rgb_to_hex(rgb) -> str:
    r, g, b = (int(max(0, min(255, round(float(v))))) for v in rgb[:3])
    return "#%02x%02x%02x" % (r, g, b)


def blend(color: str, toward: str = "#ffffff", t: float = 0.5) -> str:
    """`color` moved a fraction `t` of the way to `toward` (t=0: unchanged)."""
    a = hex_to_rgb(color)
    b = hex_to_rgb(toward)
    return rgb_to_hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


def luminance(color: str) -> float:
    r, g, b = hex_to_rgb(color)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


_LUT_N = 257   # odd, so that the middle of a scale (0.5) falls exactly on an entry
_LUT_TOP = _LUT_N - 1


def _lut(anchors: Sequence[str], n: int = _LUT_N) -> np.ndarray:
    pts = np.array([hex_to_rgb(c) for c in anchors], dtype=float)
    pos = np.linspace(0.0, 1.0, len(anchors))
    t = np.linspace(0.0, 1.0, n)
    out = np.empty((n, 3), dtype=float)
    for k in range(3):
        out[:, k] = np.interp(t, pos, pts[:, k])
    return np.round(out).astype(np.uint8)


_SEQ_LUT = _lut(_VIRIDIS)
_DIV_LUT = _lut(_DIVERGING)
_MISSING_RGB = np.array(hex_to_rgb(MISSING_COLOR), dtype=np.uint8)


def _hex_of_rows(rgb: np.ndarray) -> List[str]:
    return ["#%02x%02x%02x" % (int(r), int(g), int(b)) for r, g, b in rgb.tolist()]


def categorical(n: int) -> List[str]:
    """`n` distinct "#rrggbb" colours; the first 8 are the Okabe-Ito set (colour-blind safe)."""
    n = int(n)
    if n <= 0:
        return []
    out = list(_OKABE_ITO[:n])
    seen = set(c.lower() for c in out)
    k = 0
    while len(out) < n:
        # golden-angle hues at three lightness levels for the rest
        h = (0.07 + k * 0.618033988749895) % 1.0
        light = (0.42, 0.58, 0.32)[(k // 7) % 3]
        sat = (0.70, 0.55, 0.85)[(k // 3) % 3]
        r, g, b = colorsys.hls_to_rgb(h, light, sat)
        c = rgb_to_hex((r * 255, g * 255, b * 255))
        k += 1
        if c.lower() in seen:
            continue
        seen.add(c.lower())
        out.append(c)
    return out


def _as_float(values) -> np.ndarray:
    a = np.asarray(values, dtype=float).ravel()
    return a


def _norm(a: np.ndarray, vmin: Optional[float], vmax: Optional[float]) -> np.ndarray:
    finite = np.isfinite(a)
    if vmin is None or vmax is None:
        if finite.any():
            lo = float(np.min(a[finite])) if vmin is None else float(vmin)
            hi = float(np.max(a[finite])) if vmax is None else float(vmax)
        else:
            lo, hi = 0.0, 1.0
    else:
        lo, hi = float(vmin), float(vmax)
    span = hi - lo
    if not np.isfinite(span) or span <= 0:
        t = np.full(a.shape, 0.5)
    else:
        with np.errstate(invalid="ignore"):
            t = (a - lo) / span
    return np.clip(t, 0.0, 1.0)


def sequential_rgb(values, vmin=None, vmax=None) -> np.ndarray:
    """(n, 3) uint8 viridis colours of `values`; NaN gets `MISSING_COLOR`. For raster drawing."""
    a = _as_float(values)
    if a.size == 0:
        return np.zeros((0, 3), dtype=np.uint8)
    t = _norm(a, vmin, vmax)
    finite = np.isfinite(a)
    idx = np.zeros(a.shape, dtype=np.intp)
    idx[finite] = np.round(t[finite] * _LUT_TOP).astype(np.intp)
    out = _SEQ_LUT[idx]
    out[~finite] = _MISSING_RGB
    return out


def sequential(values, vmin: Optional[float] = None, vmax: Optional[float] = None) -> List[str]:
    return _hex_of_rows(sequential_rgb(values, vmin, vmax))


def diverging_rgb(values, center: float = 0.0, vmax: Optional[float] = None) -> np.ndarray:
    a = _as_float(values)
    if a.size == 0:
        return np.zeros((0, 3), dtype=np.uint8)
    finite = np.isfinite(a)
    d = a - float(center)
    if vmax is None:
        m = float(np.max(np.abs(d[finite]))) if finite.any() else 1.0
    else:
        m = abs(float(vmax) - float(center)) or abs(float(vmax))
    if not np.isfinite(m) or m <= 0:
        m = 1.0
    with np.errstate(invalid="ignore"):
        t = np.clip(0.5 + 0.5 * d / m, 0.0, 1.0)
    idx = np.zeros(a.shape, dtype=np.intp)
    idx[finite] = np.round(t[finite] * _LUT_TOP).astype(np.intp)
    out = _DIV_LUT[idx]
    out[~finite] = _MISSING_RGB
    return out


def diverging(values, center: float = 0.0, vmax: Optional[float] = None) -> List[str]:
    """Blue below `center`, red above, white at it; symmetric about `center` up to `vmax`."""
    return _hex_of_rows(diverging_rgb(values, center, vmax))


def colors_to_rgb(colors: Sequence[str]) -> np.ndarray:
    """(n, 3) uint8 from a sequence of "#rrggbb" strings; parses each distinct string once."""
    arr = np.asarray(list(colors) if not isinstance(colors, np.ndarray) else colors).astype(str)
    if arr.size == 0:
        return np.zeros((0, 3), dtype=np.uint8)
    uniq, inv = np.unique(arr, return_inverse=True)
    table = np.empty((len(uniq), 3), dtype=np.uint8)
    for i, c in enumerate(uniq.tolist()):
        try:
            table[i] = hex_to_rgb(c)
        except (ValueError, IndexError):
            table[i] = _MISSING_RGB
    return table[inv]


def rgb_rows_to_hex(rgb: np.ndarray) -> List[str]:
    return _hex_of_rows(np.asarray(rgb, dtype=np.uint8).reshape(-1, 3))


def scale_stops(diverging_scale: bool, n: int = 64) -> List[str]:
    """`n` colours across a scale from its low end to its high end, for a colour bar."""
    lut = _DIV_LUT if diverging_scale else _SEQ_LUT
    idx = np.round(np.linspace(0, _LUT_TOP, n)).astype(np.intp)
    return _hex_of_rows(lut[idx])
