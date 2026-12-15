"""OneRender: a chart drawn once for its data, title and axis labels.

semlab.plot's setters each render the whole chart, so data + labels + title cost three renders; while a
job runs each render waits for the GIL at every Tcl call (the parity plot held Tk 67 ms during a model
run, W3-ui-tabs-e). The calls made on the wrapper are kept and, at `done`, made inside the chart's public
`batch()` block (E-217, W3-plot-fit), which renders once at its end. The window reads the title it gave a
chart back with `title_of(chart)`, never through the chart's private fields.

    ch = OneRender(chart)
    ch.set_dies(...); ch.set_title("..."); ch.set_axis_labels("x", "y")
    ch.done()
"""
from typing import Any, List, Tuple

TITLE_ATTR = "shown_title"


def title_of(chart: Any) -> str:
    """The title last given to `chart` through OneRender ("" when none)."""
    return getattr(chart, TITLE_ATTR, "") if chart is not None else ""


class OneRender(object):
    def __init__(self, chart: Any) -> None:
        self._chart = chart
        self._calls = []        # type: List[Tuple[str, tuple, dict]]

    def __getattr__(self, name: str) -> Any:
        if name == "show_message" or (name.startswith("set_") and name != "set_busy"):
            return lambda *a, **k: self._calls.append((name, a, k))
        return getattr(self._chart, name)

    def done(self) -> None:
        ch, calls = self._chart, self._calls
        self._calls = []
        with ch.batch():
            for name, a, k in calls:
                if name == "set_title":
                    setattr(ch, TITLE_ATTR, (a[0] if a else k.get("text")) or "")
                getattr(ch, name)(*a, **k)
