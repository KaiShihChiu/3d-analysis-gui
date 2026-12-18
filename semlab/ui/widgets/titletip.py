"""The whole title of a chart in a tooltip when the chart draws it cut (D-49, W7-ui-csv-label).

semlab.plot cuts a title that is wider than its chart after a whole word with "..." (`Chart.shown.title` is "cut")
and keeps the chart's width. A display name of a csv can be long, so a chart titled by one names it whole here:

    set_title(chart, "Line wafer 7 of the March lot: predicted TEM per die")

gives the chart its title (kept as `onerender.TITLE_ATTR`, as OneRender keeps it) and, once per chart, a tooltip
over the title's line that reads the whole title and what a display name in it stands for (the csv's own name,
lot and wafer: `project.name_tip`). A chart given its title through OneRender needs only `title_tip(chart)`.
"""
from typing import Any, Optional

from semlab.ui.widgets.onerender import TITLE_ATTR, title_of

TIP_ATTR = "semlab_title_tip"
TITLE_BAND = 30          # reference px: the title's line at the top of a chart (8 above, 14 high, 8 below)


def set_title(chart: Any, text: str) -> None:
    """`chart.set_title(text)`, with the whole title kept for its tooltip."""
    setattr(chart, TITLE_ATTR, text or "")
    title_tip(chart)
    chart.set_title(text or "")


def title_tip(chart: Any) -> Any:
    """The tooltip of the chart's title (made once per chart)."""
    tip = getattr(chart, TIP_ATTR, None)
    if tip is None:
        from semlab.ui.widgets.tooltip import Tooltip
        tip = Tooltip(chart, lambda e=None: whole_title_at(chart, e))
        setattr(chart, TIP_ATTR, tip)
    return tip


def whole_title_at(chart: Any, e: Any = None) -> Optional[str]:
    """The tooltip's words at the pointer: the whole title when the pointer is on the title's line and the chart
    drew it cut or left it out, with the csv a display name in it stands for; None elsewhere."""
    whole = title_of(chart)
    if not whole:
        return None
    try:
        shown = chart.shown
    except Exception:  # noqa: BLE001 - a chart not rendered yet
        return None
    if e is not None and getattr(e, "y", None) is not None and e.y > TITLE_BAND * float(shown.k or 1.0):
        return None
    if shown.title not in ("cut", "left out"):
        return None
    from semlab.ui.project import label_book, name_tip
    more = [name_tip(t) for t in sorted(label_book().own_of, key=len, reverse=True) if t and t in whole]
    more += [name_tip(t) for t in sorted(set(label_book().wafers.values()), key=len, reverse=True)
             if t and t in whole and t not in label_book().own_of]
    more = [m for m in more if m]
    return whole + ("\n" + "\n".join(more[:2]) if more else "")
