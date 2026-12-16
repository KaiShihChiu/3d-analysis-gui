"""The words of a fitted line on a chart of predicted against TEM (W7-ui-fit-and-radius, D-47).

Each such chart draws y = x dashed grey and the least-squares fit of its points solid
(`ScatterChart.set_data(..., fit=True, identity=True)`). The chart's legend names groups only, so which
line is which, and the fit's slope and intercept, stand in its caption under the plot:

    "fit: slope 0.97, intercept +0.61 (solid)   y = x (dashed)"

The numbers come from `semlab.plot.scatter.least_squares` over the finite points, the same call and the
same points the chart fits, so the caption says the line drawn. With groups (folds, wafers, the runs of a
compare) it is one fit over every point shown. No numpy or semlab.plot at module level (test_layering).
"""
from typing import Any, Optional, Tuple

IDENTITY_WORDS = "y = x (dashed)"


def line_fit(x: Any, y: Any) -> Optional[Tuple[float, float, int]]:
    """(slope, intercept, n points) of y on x over the pairs where both are finite; None when no line fits
    (fewer than two points, or no spread in x), as the chart then draws none."""
    import numpy as np
    from semlab.plot.scatter import least_squares
    xs = np.asarray(x, dtype=float).ravel()
    ys = np.asarray(y, dtype=float).ravel()
    n = min(len(xs), len(ys))
    xs, ys = xs[:n], ys[:n]
    ok = np.isfinite(xs) & np.isfinite(ys)
    f = least_squares(xs[ok], ys[ok])
    if f is None:
        return None
    b, a, _r2 = f
    if not (np.isfinite(b) and np.isfinite(a)):
        return None
    return float(b), float(a), int(ok.sum())


def number(v: float, signed: bool = False) -> str:
    """Two decimals ("0.97", "+0.61"); four significant digits past a thousand."""
    if abs(v) >= 1000:
        return ("%+.4g" if signed else "%.4g") % v
    return ("%+.2f" if signed else "%.2f") % v


def fit_words(x: Any, y: Any) -> str:
    """The caption's words of the two lines: "fit: slope 0.97, intercept +0.61 (solid)   y = x (dashed)";
    "y = x (dashed)" alone when no line fits. Fields are three spaces apart (the chart drops whole fields
    from the end when the caption is too wide, so the fit's field comes first)."""
    f = line_fit(x, y)
    if f is None:
        return IDENTITY_WORDS
    return "fit: slope %s, intercept %s (solid)   %s" % (number(f[0]), number(f[1], signed=True), IDENTITY_WORDS)
