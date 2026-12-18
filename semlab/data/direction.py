"""The direction of a csv's axes against its image, kept per csv and care area (decision D-57, the owner's second round,
point 4: "every site is taken the same way", so the direction is ONE fact per csv and care area, decided once and used for
every site; plan item W10-data-two-points; E-541).

What is kept is builder-ml's `semlab.ml.fswlines.Direction` (or a mapping of the same names): `sign_y`, `sign_x` (+1 when the
image's rows (columns) grow with the csv coordinate that holds the rows (columns), -1 against it), `decided_y`,
`decided_x` (whether the axis was decided), `by` (how: 'spacings', 'score', 'user' or 'cannot tell'; builder-ml's
'given' is read as 'user', its '' as 'cannot tell'), `scores` ({(sign_y, sign_x): (|r|, chance_p99)} of the four ways
when the score was read), `check` (the check feature the score read), `words`. Set (`Workspace.set_direction`), read
(`direction`), cleared (`clear_direction`). It does not go stale by itself: it is a decision, and what it was decided
on is in its words."""
import json
import math
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Tuple

from .errors import DataError

HOWS = ("spacings", "score", "user", "cannot tell")      # `by`
_ALIASES = {"given": "user", "": "cannot tell", "none": "cannot tell"}


@dataclass
class DirectionRecord:
    """The direction kept for one csv and care area. `signs()` gives the pair to hand a job (None for an axis that
    was not decided); `decided` says both axes were."""
    dataset_id: int
    carearea: str
    sign_y: float
    sign_x: float
    decided_y: bool
    decided_x: bool
    by: str
    scores: Dict[Tuple[float, float], Tuple[float, float]]
    check: str
    words: str
    set_at: str
    made_by: str = ""

    @property
    def decided(self) -> bool:
        return bool(self.decided_y and self.decided_x)

    def signs(self) -> Tuple[Optional[float], Optional[float]]:
        return (self.sign_y if self.decided_y else None, self.sign_x if self.decided_x else None)


def _get(obj, name: str, default=None):
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _sign(v, name: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise DataError("The direction's %s is +1 or -1, not %r." % (name, v))
    if f not in (1.0, -1.0):
        raise DataError("The direction's %s is +1 or -1, not %r." % (name, v))
    return f


def direction_request(direction) -> Dict[str, Any]:
    """The direction as kept (plain, JSON-able): sign_y, sign_x, decided_y, decided_x, by, scores [[sy, sx, r, chance]],
    check, words. DataError: a sign that is not +1 or -1, a `by` other than HOWS, scores that are not (sign pair ->
    two numbers)."""
    if direction is None:
        raise DataError("A direction is builder-ml's Direction or a mapping of its names, not None.")
    by = str(_get(direction, "by", "") or "").strip()
    by = _ALIASES.get(by, by)
    if by not in HOWS:
        raise DataError("The direction was decided by one of %s, not %r." % (", ".join(HOWS), by))
    scores = []
    for k, v in dict(_get(direction, "scores", None) or {}).items():
        try:
            sy, sx = k
            r, c = v
            row = [_sign(sy, "score key"), _sign(sx, "score key"), float(r), float(c)]
        except (TypeError, ValueError):
            raise DataError("A direction's scores are {(sign_y, sign_x): (|r|, chance)}, not %r: %r." % (k, v))
        scores.append([row[0], row[1], row[2] if math.isfinite(row[2]) else None,
                       row[3] if math.isfinite(row[3]) else None])
    return {"sign_y": _sign(_get(direction, "sign_y"), "sign_y"), "sign_x": _sign(_get(direction, "sign_x"), "sign_x"),
            "decided_y": bool(_get(direction, "decided_y", False)), "decided_x": bool(_get(direction, "decided_x", False)),
            "by": by, "scores": scores, "check": str(_get(direction, "check", "") or ""),
            "words": str(_get(direction, "words", "") or "")}


def scores_of(text: str) -> Dict[Tuple[float, float], Tuple[float, float]]:
    """{(sign_y, sign_x): (|r|, chance)} from the stored JSON (a missing number reads NaN)."""
    out = {}
    for sy, sx, r, c in json.loads(text or "[]"):
        out[(float(sy), float(sx))] = (float("nan") if r is None else float(r), float("nan") if c is None else float(c))
    return out
