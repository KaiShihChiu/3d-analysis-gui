"""The two coefficients of one feature, named apart (walk5 of W3-ui-experiments).

The bars of the Model Result page and of the Experiments Features page draw `coef_std`: the change in
the prediction for one standard deviation of the feature, which makes features of different units
comparable. The formula (Models tab) holds `coef`: the change per unit of the feature. One word for
both read as one number given twice and disagreeing. The bars' title says which they are and the hover
gives both.
"""
import math
from typing import Any, Sequence

# short enough to stay whole on the 1280 Result page (about 530 px): the longer "Selected features
# (coefficient per 1 SD of the feature; share of folds)" was cut to "Selected features..." there
COEF_BARS_TITLE = "Coefficient per 1 SD of each feature"


def _fmt(v: Any) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(f):
        return ""
    return "%.4g" % f


def coef_tip_lines(label: str, coef_std: Any, coef: Any, share: Any) -> str:
    lines = [str(label), "per 1 SD of the feature: %s" % _fmt(coef_std)]
    c = _fmt(coef)
    if c:
        lines.append("per unit (the formula): %s" % c)
    try:
        s = float(share)
        if math.isfinite(s):
            lines.append("share of folds: %d%%" % int(round(s * 100)))
    except (TypeError, ValueError):
        pass
    return "\n".join(lines)


def coef_bars_tip(chart: Any, coef: Sequence[float]) -> None:
    """Make the hover of a BarChart drawn with coef_std give both coefficients. `coef` is the formula's
    coefficient per bar, in the bars' order."""
    coef = list(coef or [])

    def tip(i: int) -> str:
        labels = getattr(chart, "_labels", None)
        values = getattr(chart, "_values", None)
        sec = getattr(chart, "_secondary", None)
        labels = [] if labels is None else labels
        values = [] if values is None else values
        if not (0 <= i < len(labels)):
            return ""
        return coef_tip_lines(labels[i], values[i] if i < len(values) else float("nan"),
                              coef[i] if i < len(coef) else float("nan"),
                              sec[i] if sec is not None and i < len(sec) else float("nan"))

    chart._tip_text = tip
