"""Process-map helpers that name no package of the application (runtime imports nothing of
semlab.ui/data/ml/plot): the functions they call arrive pickled by reference.

`call_each(fns, item)` calls every function on one item and keeps each failure's reason next to the
other results, so one unreadable file costs one cell, not the item, and the reason reaches the window.
Bind the functions with functools.partial: `partial(call_each, (f, g))` is the map's function.
"""
from typing import Any, Callable, List, Sequence, Tuple


def call_each(fns: Sequence[Callable[[Any], Any]], item: Any) -> List[Tuple[bool, Any]]:
    """[process] [(True, f(item)) or (False, "why")] for every f, in order."""
    out = []   # type: List[Tuple[bool, Any]]
    for fn in fns:
        try:
            out.append((True, fn(item)))
        except Exception as exc:  # noqa: BLE001 - the reason is the result
            out.append((False, str(exc) or type(exc).__name__))
    return out
