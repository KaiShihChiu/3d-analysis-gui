"""The words of a fitted line on a chart of predicted against TEM (W7-ui-fit-and-radius, D-47).

Each such chart draws y = x dashed grey and the least-squares fit of its points solid
(`ScatterChart.set_data(..., fit=True, identity=True, fit_label=FIT_LABEL, identity_label=IDENTITY_LABEL)`).
Since E-493 the chart's legend names the two lines with a line sample, so the caption under the plot only
gives the fit's slope and intercept:

    "fit: slope 0.97, intercept +0.61"

The numbers come from `semlab.plot.scatter.least_squares` over the finite points, the same call and the
same points the chart fits, so the caption says the line drawn. With groups (folds, wafers, the runs of a
compare) it is one fit over every point shown. No numpy or semlab.plot at module level (test_layering).
"""
from typing import Any, Optional, Tuple

FIT_LABEL = "fit"
IDENTITY_LABEL = "y = x"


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
    """The caption's words of the fitted line: "fit: slope 0.97, intercept +0.61"; "" when no line fits
    (the legend then has no "fit" entry either: the chart gives none to a line it does not draw)."""
    f = line_fit(x, y)
    if f is None:
        return ""
    return "fit: slope %s, intercept %s" % (number(f[0]), number(f[1], signed=True))


def join_words(*parts: str) -> str:
    """Caption fields three spaces apart, the empty ones left out (the chart drops whole fields from the end)."""
    return "   ".join(p for p in parts if p)
