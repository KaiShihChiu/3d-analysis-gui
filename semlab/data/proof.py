"""The accepted proof of a placement (decision D-51; plan item W8-data-placement-proof; inbox E-481).

D-51: image features are taken only from a placement that was accepted with a proof, a number: builder-ml's
`semlab.ml.placescore.placement_score` (the gray level read at each position against a csv feature, against chance)
and, when it was run, `offset_map` (which turn and flip, by what margin). The workspace keeps the accepted proof per
SEM csv and care area beside the stored placement (`Workspace.set_placement_proof`); every caller that hands out
image-position features asks `Workspace.placement_accepted` first and shows its words when the answer is no.

This module is the plain part: the request read from a score and a map (no import of semlab.ml: they are plain
data, read by attribute or key names), the stored record and the answer of the cheap call.

The request (`proof_request(score, offset_map=None, channel=None)`): builder-ml's `PlacementScore` as it is
(attributes `check`, `r`, `chance`, `n`, `roi_half_px`, `norm`, `channel`, `sites` (each with `site`, `n`, `r`,
`chance`, `low`), and the optional `score`, `chance_p99`, `above`, `n_left_out`, `shuffles`, `proposed`, `shift_px`,
`apart`, `low`), or a mapping of the same names (`sites` may be plain site numbers). `offset_map`: builder-ml's
`OffsetMap` or a mapping: `flip` ((rotation, flip) decided, else the placement's), `flip_decided`, `flip_margin`, and
the optional `feature`, `clear`, `cannot_tell`, `peak_r`, `chance`, `map_chance`, `neighbour_r`, `other_way_r`,
`peak_placement`, `flip_words`.

Stale (a stored proof reads as no proof, the reason in words): the care area's placement changed (scale, rotation,
flip, offset) or was cleared; a site's own offset in that care area was set, changed or cleared; the csv file changed
(size or mtime) or is gone; an image file of the scored channel at a scored site changed, appeared or is gone (the
image set); the proof read refined points and that set was stored again or cleared; the record is of another
PROOF_VERSION. Putting the same placement back makes it good again (as for the refined points)."""
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .errors import DataError

PROOF_VERSION = "1"            # the layout of a stored proof (table placement_proof)
ACCEPTED_BY = ("user", "auto")
POINTS = ("placed", "refined")  # where the score read: the csv's positions placed, or the stored refined points
SCORE_INFO = ("score", "chance_p99", "above", "n_left_out", "shuffles", "proposed", "shift_px", "apart", "low")
MAP_INFO = ("feature", "clear", "cannot_tell", "peak_r", "chance", "map_chance", "neighbour_r", "other_way_r",
            "peak_placement", "flip_words")
NOT_TAKEN = "image features are not taken from it (D-51)"


@dataclass
class PlacementProof:
    """An accepted proof of the placement of one SEM csv in one care area (`Workspace.placement_proof`).

    The score: `check` (the csv feature scored), `channel` (the image channel read), `r` (pooled, signed), `chance`
    (95th percentile of |r| over the shuffles), `n` (positions read), `roi_half_px`, `norm`; `sites` (the sites
    scored). The map (None when no map was run): `flip` ((rotation, flip) it decided, else the placement's),
    `flip_decided`, `flip_margin` (NaN without a map). Who and when: `accepted_by` ('user' or 'auto'), `accepted_at`,
    `made_by` (the caller's words, e.g. 'semlab.ml.placescore 1'). What it stood on: `placement` (Placement),
    `site_offsets` {site: (x, y)} of the care area, `points` ('placed' or 'refined') with `refined_channel` and
    `refined_digest` of the set read. `info`: the rest of the score and map (score, chance_p99, above, n_left_out,
    shuffles, ..., `sites`: [[site, n, r, chance, low]], `map`: {...}). `version` (PROOF_VERSION). `stale`: '' or
    why the proof no longer holds."""
    dataset_id: int
    carearea: str
    check: str
    channel: str
    r: float
    chance: float
    n: int
    roi_half_px: int
    norm: str
    flip: Optional[Tuple[float, str]]
    flip_decided: Optional[bool]
    flip_margin: float
    accepted_by: str
    accepted_at: str
    made_by: str
    points: str
    refined_channel: str
    refined_digest: str
    placement: Any
    site_offsets: Dict[int, Tuple[float, float]]
    sites: Tuple[int, ...]
    info: Dict[str, Any] = field(default_factory=dict)
    version: str = PROOF_VERSION
    stale: str = ""

    @property
    def above(self) -> bool:
        """|r| above chance."""
        return abs(self.r) > self.chance


@dataclass
class ProofStatus:
    """The answer of `Workspace.placement_accepted`: `accepted` (True only for a stored proof that still holds),
    `state` ('accepted', 'none': no proof stored, 'stale': one stored that no longer holds), `words` (one sentence
    for the user: what was accepted, or why image features are refused), `stale` ('' or why), `proof` (the stored
    record, stale or not; None for none). Truth value: `accepted`."""
    dataset_id: int
    carearea: str
    accepted: bool
    state: str
    words: str
    stale: str = ""
    proof: Optional[PlacementProof] = None

    def __bool__(self) -> bool:
        return bool(self.accepted)


@dataclass
class ProofRequest:
    check: str
    channel: str
    r: float
    chance: float
    n: int
    roi_half_px: int
    norm: str
    sites: Tuple[int, ...]
    flip: Optional[Tuple[float, str]]
    flip_decided: Optional[bool]
    flip_margin: float
    info: Dict[str, Any]


def _get(obj, name: str, default=None):
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _plain(v):
    """A JSON-able copy of an info value (numpy numbers and arrays as Python ones; NaN and inf as None)."""
    if hasattr(v, "tolist") and not isinstance(v, (str, bytes)):
        v = v.tolist()
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, int):
        return v
    return None if v is None else str(v)


def _number(v, what: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise DataError("A placement score states %s as a number, not %r." % (what, v))
    if not math.isfinite(f):
        raise DataError("A placement score states %s as a finite number, not %r." % (what, v))
    return f


def proof_request(score, offset_map=None, channel: Optional[str] = None) -> ProofRequest:
    """The request read from `score` (builder-ml's PlacementScore or a mapping) and `offset_map` (its OffsetMap, a
    mapping, or None). `channel` overrides the score's own. DataError for a score that cannot be a proof: no check
    feature or channel, r or chance not finite, n under 3, roi_half_px under 1, no site, a site twice."""
    check = str(_get(score, "check", "") or "").strip()
    if not check:
        raise DataError("A placement score names its check feature (check).")
    ch = str((channel if channel is not None else _get(score, "channel", "")) or "").strip()
    if not ch:
        raise DataError("A placement score names the image channel it read (channel=).")
    r = _number(_get(score, "r"), "r")
    chance = _number(_get(score, "chance"), "its chance level")
    n = int(_number(_get(score, "n"), "n (the positions read)"))
    if n < 3:
        raise DataError("A placement score of %d positions proves nothing: at least 3 are read." % n)
    half = int(_number(_get(score, "roi_half_px"), "roi_half_px"))
    if half < 1:
        raise DataError("A placement score's ROI is at least 1 pixel each way, not %d." % half)
    norm = str(_get(score, "norm", "") or "site")
    sites, rows, seen = [], [], set()
    for s in list(_get(score, "sites", None) or []):              # a loop over the sites scored
        num = s if isinstance(s, (int, float, str)) or hasattr(s, "__index__") else _get(s, "site")
        try:
            site = int(num)
        except (TypeError, ValueError):
            raise DataError("A scored site names its SITE number, not %r." % (num,))
        if site in seen:
            raise DataError("Site %d is scored twice." % site)
        seen.add(site)
        sites.append(site)
        if not isinstance(s, (int, float, str)) and not hasattr(s, "__index__"):
            rows.append([site, _plain(_get(s, "n")), _plain(_get(s, "r")), _plain(_get(s, "chance")),
                         _plain(_get(s, "low"))])
    if not sites:
        raise DataError("A placement score names the sites it read (sites).")
    info = {}
    for k in SCORE_INFO:
        v = _get(score, k, None)
        if v is not None:
            info[k] = _plain(v)
    if rows:
        info["sites"] = rows
    flip, decided, margin = None, None, float("nan")
    if offset_map is not None:
        fv = _get(offset_map, "flip", None)
        try:
            flip = (float(fv[0]), str(fv[1]))
        except (TypeError, ValueError, IndexError):
            raise DataError("The offset map states its flip as (rotation, flip), not %r." % (fv,))
        if flip[1] not in ("none", "x", "y"):
            raise DataError("A flip is 'none', 'x' or 'y', not %r." % (flip[1],))
        decided = bool(_get(offset_map, "flip_decided", False))
        m = _get(offset_map, "flip_margin", None)
        margin = float(m) if m is not None else float("nan")
        info["map"] = {k: _plain(_get(offset_map, k)) for k in MAP_INFO if _get(offset_map, k, None) is not None}
    return ProofRequest(check, ch, r, chance, n, half, norm, tuple(sites), flip, decided, margin, info)


def same_way(flip: Tuple[float, str], placement) -> bool:
    """Whether the map's (rotation, flip) is the placement's own (rotation to 1e-6 degree, modulo 360)."""
    d = (float(flip[0]) - float(placement.rotation)) % 360.0
    return min(d, 360.0 - d) < 1e-6 and str(flip[1]) == str(placement.flip)


def _area(ca: str) -> str:
    return ca or "(none)"


def accepted_words(p: PlacementProof) -> str:
    """One sentence: what was accepted, by whom and when, on what numbers."""
    who = "by the user" if p.accepted_by == "user" else "automatically"
    s = "The placement of care area %s was accepted %s (%s): %s r %.3f against chance %.3f over %d positions of " \
        "%d sites, channel %s%s" % (_area(p.carearea), who, p.accepted_at, p.check, p.r, p.chance, p.n, len(p.sites),
                                     p.channel, ", at the refined points" if p.points == "refined" else "")
    if p.flip is not None:
        s += "; the map %s %s turned %g (margin %s)" % (
            "decided" if p.flip_decided else "could not decide the flip, kept", p.flip[1], p.flip[0],
            "%.3f" % p.flip_margin if math.isfinite(p.flip_margin) else "none")
    if not p.above:
        s += "; below chance, accepted by the user"
    return s + "."


def none_words(ca: str) -> str:
    return ("No placement score accepted for care area %s: score the placement and accept it; %s." % (
        _area(ca), NOT_TAKEN))


def stale_words(ca: str, at: str, why: str) -> str:
    return ("The placement score accepted for care area %s (%s) no longer holds: %s; score it again; %s." % (
        _area(ca), at, why, NOT_TAKEN))


def changed_fields(then: Sequence, now: Sequence) -> List[str]:
    """The names of the placement fields that differ ([scale_x, scale_y, rotation, flip, offset_x, offset_y])."""
    names = ("scale x", "scale y", "rotation", "flip", "offset x", "offset y")
    return [n for n, a, b in zip(names, then, now) if a != b]
