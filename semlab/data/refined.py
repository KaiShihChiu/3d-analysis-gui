"""The refined points of a csv's positions (decision D-53; plan item W8-data-refined-store; E-473).

The csv gives only an approximate position; builder-ml's `semlab.ml.refine.refine_positions` finds each position's
best point on the image (level 3 of D-53). What it found is kept in the workspace (`Workspace.set_refined`) per SEM
csv, care area and channel, so that the features, the placement score and the viewer read the same points and a
result can be reproduced. This module is the plain part: the request read from a refine result (no import of
semlab.ml: the result is plain data, read by its attribute or key names), the arrays packed for sqlite, and what a
read gives back.

The request (`refine_request(result, channel=None)`): either builder-ml's `RefineResult` as it is (attributes
`sites`, `mean`, `summary`, `rounds`, `settle_px`; each site's `site`, `keys`, `refined_px`, `move_px`, `move_units`,
`match`, `found`; the mean's `channel`, `best_point`, `origin`, `centre`, `n_used`), or a mapping of the same names:

    {"channel": "Topography1",                    # the channel the points were found on
     "best_point": (col, row),                    # on the mean structure (MeanStructure.best_point)
     "sites": [{"site": 3,                        # the csv's SITE
                "keys": [SRCROW, ...],            # n ints: site_positions' SRCROW of each position (required)
                "refined_px": [[x, y], ...],      # n x 2 pixels (col, row of pixel centres); NaN for none
                "move_px": [[dx, dy], ...],       # n x 2 pixels: refined minus the csv's position
                "move_units": [[dx, dy], ...],    # n x 2 csv units (through the placement's matrix); NaN for none
                "level2_px": [[x, y], ...],       # optional (W14): n x 2 pixels, the level-2 points the refinement started from; kept as given, NaN when not given
                "match": [...],                   # n: the normalised correlation; NaN without a level-2 point
                "found": [...]}, ...],            # n bools
     # optional, kept as they are: "summary" (text), "rounds" (int), "settle_px" (list of float),
     # "origin", "centre" ((col, row) on the mean structure), "n_used" (int)
    }

Every float is kept to the last bit (float64 bytes, NaN included); `found` as one byte per position; the keys as
int64. A position's move as a feature (IMG_DX, IMG_DY) is `move_units` where `found` and finite, else missing.

The kind `lines` (decision D-57, plan item W10-data-two-points; E-541): builder-ml's `RefineResult.lines`
(`semlab.ml.fswrefine.LinesResult`, or a mapping of the same names) rides with the request:

    "lines": {"points": [{"site": 3, "peak_px": [[x, y], ...], "centre_px": [[x, y], ...],   # n x 2 each
                          "kind": [...], "amp": [...], "strip_half": 4.0}, ...],           # per position, n each
              "point": "peak",                       # the point in use ('peak' | 'centre'): `refined_px` is that set
              "centre_by": "mean", "strip_half": 4.0, "kinds": 2, "gap_mean": ..., "gap_sd": ...,
              "gap_by_kind": {0: (mean, sd, n), ...}, "sentence": "...",
              "mean_lines": [{"kind": 0, "u": [...], "profile": [...], "peak": .., "centre": .., "height": ..,
                              "n": .., "words": ".."}, ...]}

A stored set of the kind `lines` keeps both point sets, the kind of line and `amp` per position, and the point in use
as ONE field of the set: switching it (`Workspace.set_refined_point`) rewrites that field and the set's digest, never
the arrays. What is read back as `refined_px` (and `move_px`, `move_units`, the moves IMG_DX / IMG_DY) is the set in
use; the moves of the point not given with the result are made once, when the set is stored, from the difference of
the two sets through the placement's matrix (the way builder-ml makes its own: `move @ inv(matrix).T`)."""
import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .errors import DataError

REFINED_VERSION = "1"     # the layout of a stored refinement (tables refine_set, refine_site; the blobs below)
INFO_KEYS = ("summary", "rounds", "settle_px", "origin", "centre", "n_used", "args")   # args (W11): the arguments the refinement ran with, a plain mapping (the fingerprint's `refine.args`)
LINES_SETTINGS = ("polarity_x", "polarity_y")   # W11: the polarities a lines refinement ran with (text; None when not given)
STRUCTURES = ("grid", "lines")          # the kind of structure a stored set is of (schema 14; older sets are 'grid')
POINTS = ("peak", "centre")             # the points of the kind `lines`: the line's peak top, its geometric centre
LINES_ARGS = ("min_match", "min_amp", "centre_level", "smooth_px", "x_pitch", "n_under_match", "n_under_height")
LINES_INFO = ("centre_by", "sentence", "strip_half", "kinds", "gap_mean", "gap_sd", "gap_by_kind", "mean_lines")


@dataclass
class RefinedSite:
    """One site's refined positions, in the order given (or, read aligned, site_positions' row order):
    `srcrow` (n int64), `refined_px`, `move_px`, `move_units` (n x 2 float64), `match` (n float64), `found` (n bool),
    `stored` (n bool: the position has a stored point; all True in the stored order), `stale` ('' or why this site's
    points are not to be used: its own offset or its image files changed). Of a set of the kind `lines` also (None on
    a grid set): `peak_px`, `centre_px` (n x 2: the two point sets; `refined_px` and the moves are the one in use),
    `line_kind` (n int64, -1 without a level-2 point), `amp` (n float64). `level2_px` (W14-data-rows-level2; n x 2
    pixels, in the order of the refined points): the level-2 points the refinement started from, NaN where it had none
    and on every site of a set stored before it was kept; None on a site whose arrays were not read."""
    site: int
    srcrow: np.ndarray
    refined_px: np.ndarray
    move_px: np.ndarray
    move_units: np.ndarray
    match: np.ndarray
    found: np.ndarray
    stored: np.ndarray
    stale: str = ""
    peak_px: Optional[np.ndarray] = None
    centre_px: Optional[np.ndarray] = None
    line_kind: Optional[np.ndarray] = None
    amp: Optional[np.ndarray] = None
    level2_px: Optional[np.ndarray] = None


@dataclass
class RefinedPoints:
    """A stored refinement of one csv, care area and channel (`Workspace.refined_points`): `sites` {site:
    RefinedSite}; `best_point` (col, row on the mean structure); `placement` (the Placement they stand on);
    `site_offsets` {site: (x, y)} they stood on; `set_at`, `made_by` (the caller's words: e.g. 'semlab.ml.refine 1'),
    `version` (REFINED_VERSION); `info` (summary, rounds, ... as given); `stale` ('' or why the whole set is not to be
    used: the placement changed or was cleared); `used` (whether IMG_DX / IMG_DY read this set once its care area's
    placement is accepted; `refused` '' or why they do not now: D-51, no accepted proof); `digest` (of the
    stored arrays); `n_positions` {site: positions stored}; `set_id` (the row's id in the workspace). `sites` holds
    the sites read (every site unless fewer were asked for)."""
    dataset_id: int
    carearea: str
    channel: str
    best_point: Tuple[float, float]
    placement: Any
    site_offsets: Dict[int, Tuple[float, float]]
    set_at: str
    made_by: str
    version: str
    info: Dict[str, Any]
    digest: str
    stale: str = ""
    used: bool = False
    sites: Dict[int, RefinedSite] = field(default_factory=dict)
    n_positions: Dict[int, int] = field(default_factory=dict)    # {site: positions stored}
    set_id: int = 0
    refused: str = ""        # D-51: '' or why IMG_DX / IMG_DY are not taken from this used set (no accepted proof)
    structure: str = "grid"  # D-57: 'grid' (today's) or 'lines' (lines between bars: two point sets)
    point: str = ""          # 'peak' | 'centre': the point in use (`refined_px`, the moves); '' on a grid set
    lines: Optional[Dict[str, Any]] = None   # the lines sentence and numbers (`LINES_INFO`), `point_set_at`; None on a grid set
    point_set_at: str = ""   # when the point in use was last set (the set's own time until it is switched)
    other_digest: str = ""   # lines: the digest the set has with the other point in use (what features read at that point stand on)

    def stale_sites(self) -> Dict[int, str]:
        """{site: why} of the sites not to be used (every site when the set is stale)."""
        return {s: (self.stale or r.stale) for s, r in self.sites.items() if self.stale or r.stale}


@dataclass
class RefineRequest:
    channel: str
    best_point: Tuple[float, float]
    sites: List[RefinedSite]
    info: Dict[str, Any]
    structure: str = "grid"
    point: str = ""
    lines: Optional[Dict[str, Any]] = None       # the kind `lines`' sentence and numbers (plain, JSON-able)


_ABSENT = object()


def _get(obj, name: str, default=None):
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _plain(v):
    """A JSON-able copy of an info value (numpy numbers and arrays as Python ones; floats kept exactly by JSON)."""
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, Mapping):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    if isinstance(v, (np.integer, int)) and not isinstance(v, bool):
        return int(v)
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    return None if v is None else str(v)


def _pairs(a, n: int, what: str, site: int) -> np.ndarray:
    out = np.asarray(a if a is not None else np.full((n, 2), np.nan), dtype=np.float64)
    if out.size == 0 and n == 0:
        return np.zeros((0, 2))
    if out.shape != (n, 2):
        raise DataError("Site %d: %s is n x 2 (%d x 2), not of shape %s." % (site, what, n, out.shape))
    return np.ascontiguousarray(out)


TYPED_SETTINGS = tuple(k for k in LINES_ARGS if not k.startswith("n_under")) + LINES_SETTINGS


def refine_request(result, channel: Optional[str] = None, typed: Optional[Mapping] = None) -> RefineRequest:
    """The request read from `result` (builder-ml's RefineResult or a mapping; the module says the shape).
    `channel` overrides the result's own (MeanStructure.channel). `typed` (W11-data-recipe-keep, E-590; the kind
    `lines` only): the settings as the caller TYPED them, which the set keeps in place of what the result says it used
    (a result reports the smoothing it used, 0 for none and for automatic alike; the typed one tells them apart: None is
    automatic). Keys among `TYPED_SETTINGS` (min_match, min_amp, centre_level, smooth_px, x_pitch, polarity_x,
    polarity_y); a key given with None is kept as "not typed, found by the program", a key not given stays what the
    result says. DataError, naming the site: no keys, keys that are not whole numbers or repeat, arrays of another
    length, a site twice, no site; a key that is not a setting; `typed` with a result that is not of the kind lines."""
    mean = _get(result, "mean")
    ch = channel if channel is not None else _get(result, "channel", None)
    if ch is None and mean is not None:
        ch = _get(mean, "channel", "")
    ch = str(ch or "").strip()
    if not ch:
        raise DataError("A refinement names the channel it was found on (channel=).")
    bp = _get(result, "best_point", None)
    if bp is None and mean is not None:
        bp = _get(mean, "best_point", None)
    try:
        best = (float(bp[0]), float(bp[1]))
    except (TypeError, ValueError, IndexError):
        raise DataError("A refinement names the best point (col, row on the mean structure), not %r." % (bp,))
    if not (math.isfinite(best[0]) and math.isfinite(best[1])):
        raise DataError("The best point is (col, row) in numbers, not %r." % (bp,))
    info = {}
    for k in INFO_KEYS:
        v = _get(result, k, None)
        if v is None and mean is not None and k in ("origin", "centre", "n_used"):
            v = _get(mean, k, None)
        if v is not None:
            info[k] = _plain(v)
    sites, seen = [], set()
    for s in list(_get(result, "sites", None) or []):          # a loop over sites
        try:
            site = int(_get(s, "site"))
        except (TypeError, ValueError):
            raise DataError("A refined site names its SITE number, not %r." % (_get(s, "site"),))
        if site in seen:
            raise DataError("Site %d is given twice." % site)
        seen.add(site)
        keys = _get(s, "keys", None)
        if keys is None:
            raise DataError("Site %d: the positions' keys (site_positions' SRCROW) are needed to keep them." % site)
        k = np.asarray(keys)
        kf = np.asarray(k, dtype=np.float64).reshape(-1) if k.size else np.zeros(0)
        if not np.all(np.isfinite(kf)) or not np.all(kf == np.round(kf)):
            raise DataError("Site %d: the keys are the positions' SRCROW (whole numbers)." % site)
        srcrow = kf.astype(np.int64)
        n = len(srcrow)
        if len(np.unique(srcrow)) != n:
            raise DataError("Site %d: a position's key (SRCROW) is given twice." % site)
        match = np.asarray(_get(s, "match", None) if _get(s, "match", None) is not None else np.full(n, np.nan),
                           dtype=np.float64).reshape(-1)
        found = np.asarray(_get(s, "found", None) if _get(s, "found", None) is not None else np.zeros(n, bool))
        if match.shape != (n,) or found.reshape(-1).shape != (n,):
            raise DataError("Site %d: match and found have one value per position (%d)." % (site, n))
        l2 = _get(s, "level2_px", None)
        sites.append(RefinedSite(site, srcrow, _pairs(_get(s, "refined_px"), n, "refined_px", site),
                                 _pairs(_get(s, "move_px"), n, "move_px", site),
                                 _pairs(_get(s, "move_units"), n, "move_units", site),
                                 np.ascontiguousarray(match), found.reshape(-1).astype(bool), np.ones(n, dtype=bool),
                                 level2_px=None if l2 is None else _pairs(l2, n, "level2_px", site)))
    if not sites:
        raise DataError("A refinement holds at least one site.")
    lines = _get(result, "lines", None)
    typed = dict(typed or {})
    bad = [k for k in typed if k not in TYPED_SETTINGS]
    if bad:
        raise DataError("A typed setting is one of %s, not %s." % (", ".join(TYPED_SETTINGS), ", ".join(map(repr, bad))))
    if lines is None:
        if typed:
            raise DataError("Typed settings belong to a refinement of the kind lines; this one is of the kind grid.")
        return RefineRequest(ch, best, sites, info)
    req = _with_lines(RefineRequest(ch, best, sites, info), lines)
    for k, v in typed.items():
        if v is None:
            req.lines[k] = None
        elif k in LINES_SETTINGS:
            if str(v) not in ("dark", "bright"):
                raise DataError("The typed %s is 'dark' or 'bright', not %r." % (k, v))
            req.lines[k] = str(v)
        else:
            f = float(v)
            if not math.isfinite(f):
                raise DataError("The typed %s is a number, not %r." % (k, v))
            req.lines[k] = _plain(f)
    return req


def _floats(v) -> List[Optional[float]]:
    return [_plain(x) for x in np.asarray(v, dtype=np.float64).reshape(-1).tolist()]


def _with_lines(req: RefineRequest, lines) -> RefineRequest:
    """`req` of the kind `lines` from builder-ml's LinesResult (or its mapping): both point sets, the kind and amp per
    position on each site, the point in use and the sentence. DataError naming the site: a site without points, arrays
    of another length, a point that is not 'peak' or 'centre', `refined_px` that is not the point in use."""
    point = str(_get(lines, "point", "") or "").strip()
    if point not in POINTS:
        raise DataError("The point in use is one of %s, not %r." % (", ".join(POINTS), point))
    by_site = {}
    for p in list(_get(lines, "points", None) or []):                # a loop over sites
        try:
            by_site[int(_get(p, "site"))] = p
        except (TypeError, ValueError):
            raise DataError("A site of the lines' points names its SITE number, not %r." % (_get(p, "site"),))
    for s in req.sites:                                              # a loop over the sites
        p = by_site.get(int(s.site))
        if p is None:
            raise DataError("Site %d: the lines' points (peak_px, centre_px) are needed to keep a refinement of the "
                            "kind lines." % s.site)
        n = len(s.srcrow)
        s.peak_px = _pairs(_get(p, "peak_px"), n, "peak_px", s.site)
        s.centre_px = _pairs(_get(p, "centre_px"), n, "centre_px", s.site)
        kind = _get(p, "kind", None)
        kind = np.full(n, -1.0) if kind is None else np.asarray(kind, dtype=np.float64).reshape(-1)
        amp = _get(p, "amp", None)
        amp = np.full(n, np.nan) if amp is None else np.asarray(amp, dtype=np.float64).reshape(-1)
        if kind.shape != (n,) or amp.shape != (n,):
            raise DataError("Site %d: kind and amp have one value per position (%d)." % (s.site, n))
        if not np.all(np.isfinite(kind)) or not np.all(kind == np.round(kind)):
            raise DataError("Site %d: the kind of line is a whole number per position (-1: none)." % s.site)
        s.line_kind = kind.astype(np.int64)
        s.amp = np.ascontiguousarray(amp)
        used = s.peak_px if point == "peak" else s.centre_px
        same = (s.refined_px == used) | (np.isnan(s.refined_px) & np.isnan(used))
        if not same.all():
            raise DataError("Site %d: refined_px is not the point in use (%s) at %d of %d positions." % (
                s.site, point, int((~same.all(axis=1)).sum()), n))
    info = {"strip_half": _plain(_get(lines, "strip_half", None))}
    for k in LINES_INFO:
        v = _get(lines, k, None)
        if k == "gap_by_kind":
            v = {str(int(a)): [_plain(x) for x in b] for a, b in dict(v or {}).items()}
        elif k == "mean_lines":
            v = [{"kind": int(_get(m, "kind")), "u": _floats(_get(m, "u")), "profile": _floats(_get(m, "profile")),
                  "peak": _plain(_get(m, "peak")), "centre": _plain(_get(m, "centre")),
                  "height": _plain(_get(m, "height")), "n": int(_get(m, "n")), "words": str(_get(m, "words", ""))}
                 for m in list(v or [])]
        else:
            v = _plain(v)
        info[k] = v
    for k in LINES_ARGS:                 # W10-data-column-offsets: the arguments in use (None when not given)
        v = _get(lines, k, None)
        info[k] = None if v is None else (int(v) if k.startswith("n_under") else _plain(float(v)))
    for k in LINES_SETTINGS:             # W11-data-recipe: kept for the fingerprint; None when not given
        v = _get(lines, k, None)
        info[k] = None if v is None else str(v)
    info["columns"] = _columns_of(lines, by_site, [int(s.site) for s in req.sites])
    info["point0"] = point               # the point the stored base moves are of
    given = [k for k in ("roi_x", "roi_y") if _get(lines, k, _ABSENT) is not _ABSENT]
    if given:                            # W10-data-rois: the ROIs the job read with (else the store takes the kept ones)
        info["rois"] = {k[-1]: (None if _get(lines, k) is None else [int(v) for v in _get(lines, k)]) for k in
                        ("roi_x", "roi_y")}
    req.structure, req.point, req.lines = "lines", point, info
    return req


def _columns_of(lines, by_site: Mapping, sites: Sequence[int]) -> Optional[Dict[str, Dict[str, Any]]]:
    """{str(site): {"offsets": [float|None, ...], "used": bool, "words": str}} from `LinesFit.columns[i]` objects given
    per site: in the site's entry of `points` under "columns", else in `lines["columns"]` (a mapping {site: columns} or
    a list of mappings with a "site"). A site with none given (None) is left out; none at all: None."""
    top = _get(lines, "columns", None)
    given = {}
    if isinstance(top, Mapping):
        given = {int(k): v for k, v in top.items()}
    elif top is not None:
        for c in list(top):                                           # a loop over sites
            given[int(_get(c, "site"))] = c
    out = {}
    for site in sites:                                                # a loop over the sites
        p = by_site.get(int(site))
        c = _get(p, "columns", None) if p is not None else None
        c = given.get(int(site)) if c is None else c
        if c is None:
            continue
        out[str(int(site))] = {"offsets": _floats(_get(c, "offsets", [])), "used": bool(_get(c, "used", False)),
                               "words": str(_get(c, "words", "") or "")}
    return out or None


def lines_info(raw: Mapping) -> Dict[str, Any]:
    """The stored `lines` numbers as they are read back: None as NaN in the mean lines, `gap_by_kind` {int: (mean, sd,
    n)} (a copy). Of the column offsets and the arguments in use (W10-data-column-offsets): `columns` {site: {"offsets":
    [float, ...] (NaN for none), "used", "words"}} and `LINES_ARGS`, each None when the set was stored without it."""
    def num(v):
        return float("nan") if v is None else float(v)
    out = dict(raw)
    for k in LINES_ARGS:
        out[k] = raw.get(k)
    cols = raw.get("columns")
    out["columns"] = None if not cols else {int(s): {"offsets": [num(x) for x in c["offsets"]], "used": bool(c["used"]),
                                                     "words": str(c["words"])} for s, c in cols.items()}
    out["gap_by_kind"] = {int(k): (num(v[0]), num(v[1]), int(v[2])) for k, v in dict(raw.get("gap_by_kind") or {}).items()}
    out["mean_lines"] = [dict(m, u=np.array([num(x) for x in m["u"]]), profile=np.array([num(x) for x in m["profile"]]),
                              peak=num(m["peak"]), centre=num(m["centre"]), height=num(m["height"]))
                         for m in list(raw.get("mean_lines") or [])]
    for k in ("strip_half", "gap_mean", "gap_sd"):
        if k in out:
            out[k] = num(out[k])
    return out


def other_moves(site: RefinedSite, point: str, matrix) -> Tuple[np.ndarray, np.ndarray]:
    """(move_px, move_units) of the point that is NOT `point` (the one `site`'s own moves are of): the stored move plus
    the difference of the two sets, in csv units through the inverse of `matrix` (2 x 2 or None: NaN)."""
    used = site.peak_px if point == "peak" else site.centre_px
    other = site.centre_px if point == "peak" else site.peak_px
    move = site.move_px + (other - used)
    inv = None
    if matrix is not None:
        a = np.asarray(matrix, dtype=np.float64).reshape(2, 2)
        if abs(float(np.linalg.det(a))) > 1e-300:
            inv = np.linalg.inv(a)
    units = (move @ inv.T) if inv is not None else np.full(move.shape, np.nan)
    return np.ascontiguousarray(move), np.ascontiguousarray(units)


# ------------------------------------------------------------------------------------------------ the blobs

def pack(site: RefinedSite, alt: Optional[Tuple[np.ndarray, np.ndarray]] = None) -> Dict[str, bytes]:
    """The arrays of one site as bytes (little-endian float64 / int64, found one byte each): to the last bit. A site
    of the kind `lines` also packs LINES_BLOBS (`alt`: `other_moves`' pair); a grid site's are empty."""
    out = {"srcrow": np.ascontiguousarray(site.srcrow, dtype="<i8").tobytes(),
           "refined_px": np.ascontiguousarray(site.refined_px, dtype="<f8").tobytes(),
           "move_px": np.ascontiguousarray(site.move_px, dtype="<f8").tobytes(),
           "move_units": np.ascontiguousarray(site.move_units, dtype="<f8").tobytes(),
           "match": np.ascontiguousarray(site.match, dtype="<f8").tobytes(),
           "found": np.ascontiguousarray(site.found, dtype=np.uint8).tobytes()}
    out["level2_px"] = b"" if site.level2_px is None else np.ascontiguousarray(site.level2_px, dtype="<f8").tobytes()
    if site.peak_px is None or alt is None:
        out.update({k: b"" for k in LINES_BLOBS})
        return out
    out.update({"peak_px": np.ascontiguousarray(site.peak_px, dtype="<f8").tobytes(),
                "centre_px": np.ascontiguousarray(site.centre_px, dtype="<f8").tobytes(),
                "line_kind": np.ascontiguousarray(site.line_kind, dtype="<i8").tobytes(),
                "amp": np.ascontiguousarray(site.amp, dtype="<f8").tobytes(),
                "alt_move_px": np.ascontiguousarray(alt[0], dtype="<f8").tobytes(),
                "alt_move_units": np.ascontiguousarray(alt[1], dtype="<f8").tobytes()})
    return out


BLOBS = ("srcrow", "refined_px", "move_px", "move_units", "match", "found")
LINES_BLOBS = ("peak_px", "centre_px", "line_kind", "amp", "alt_move_px", "alt_move_units")
LEVEL2_BLOBS = ("level2_px",)      # W14-data-rows-level2: not in the digest (a set stored before keeps its digest)


def unpack(site: int, n: int, blobs: Sequence[bytes], stale: str = "", point: str = "", point0: str = ""
           ) -> RefinedSite:
    """A RefinedSite from the blobs in BLOBS' order, then LINES_BLOBS' when given (`n` positions). `point` ('peak' |
    'centre', '' on a grid set) is the point in use: `refined_px` and the moves are that set's; `point0` the point the
    base blobs' own moves are of (the other's are the alt_ blobs)."""
    b = dict(zip(BLOBS + LINES_BLOBS + LEVEL2_BLOBS, blobs))
    raw2 = b.get("level2_px") or b""
    level2 = (np.frombuffer(raw2, dtype="<f8").reshape(n, 2).astype(np.float64) if len(raw2) == n * 16 and n
              else np.full((n, 2), np.nan))      # a site stored before the level-2 points were kept: NaN
    base = dict(refined_px=np.frombuffer(b["refined_px"], dtype="<f8").reshape(n, 2).astype(np.float64),
                move_px=np.frombuffer(b["move_px"], dtype="<f8").reshape(n, 2).astype(np.float64),
                move_units=np.frombuffer(b["move_units"], dtype="<f8").reshape(n, 2).astype(np.float64))
    lines = {}
    if point and len(b.get("peak_px") or b""):
        peak = np.frombuffer(b["peak_px"], dtype="<f8").reshape(n, 2).astype(np.float64)
        centre = np.frombuffer(b["centre_px"], dtype="<f8").reshape(n, 2).astype(np.float64)
        lines = dict(peak_px=peak, centre_px=centre,
                     line_kind=np.frombuffer(b["line_kind"], dtype="<i8").astype(np.int64),
                     amp=np.frombuffer(b["amp"], dtype="<f8").astype(np.float64))
        base["refined_px"] = peak.copy() if point == "peak" else centre.copy()
        if point != point0:
            base["move_px"] = np.frombuffer(b["alt_move_px"], dtype="<f8").reshape(n, 2).astype(np.float64)
            base["move_units"] = np.frombuffer(b["alt_move_units"], dtype="<f8").reshape(n, 2).astype(np.float64)
    return RefinedSite(int(site), np.frombuffer(b["srcrow"], dtype="<i8").astype(np.int64), base["refined_px"],
                       base["move_px"], base["move_units"], np.frombuffer(b["match"], dtype="<f8").astype(np.float64),
                       np.frombuffer(b["found"], dtype=np.uint8).astype(bool), np.ones(n, dtype=bool), stale,
                       level2_px=level2, **lines)


def digest(channel: str, best_point: Tuple[float, float], packed: Sequence[Tuple[int, Dict[str, bytes]]],
           lines: Optional[Mapping] = None) -> str:
    """sha1 of the channel, the best point and every site's arrays (the set's identity in the table keys). A set of
    the kind `lines` also hashes LINES_BLOBS and its numbers: that is its BASE digest (`point_digest` adds the point
    in use)."""
    h = hashlib.sha1()
    h.update(json.dumps([REFINED_VERSION, channel, [float(best_point[0]), float(best_point[1])]]).encode("utf-8"))
    for site, blobs in sorted(packed, key=lambda t: t[0]):
        h.update(str(int(site)).encode("ascii"))
        for k in BLOBS:
            h.update(blobs[k])
        if lines is not None:
            for k in LINES_BLOBS:
                h.update(blobs[k])
    if lines is not None:
        h.update(json.dumps(["lines", lines.get("point0"), lines.get("strip_half"), lines.get("centre_by")]).encode("utf-8"))
    return h.hexdigest()


def point_digest(base: str, point: str) -> str:
    """The digest of a `lines` set with `point` in use: what everything that read its points stands on. The same
    point again gives the same digest, so a table made at it holds again."""
    return hashlib.sha1(("%s|%s" % (base, point)).encode("utf-8")).hexdigest()


def aligned(site: RefinedSite, srcrow: np.ndarray) -> RefinedSite:
    """`site` in the row order of `srcrow` (site_positions' SRCROW): a position without a stored point has NaN,
    found False and stored False."""
    srcrow = np.asarray(srcrow, dtype=np.int64)
    n = len(srcrow)
    order = np.argsort(site.srcrow, kind="mergesort")
    keys = site.srcrow[order]
    pos = np.searchsorted(keys, srcrow) if len(keys) else np.zeros(n, dtype=np.int64)
    pos = np.minimum(pos, max(len(keys) - 1, 0))
    hit = (keys[pos] == srcrow) if len(keys) else np.zeros(n, dtype=bool)
    src = order[pos]

    def take(a, width):
        shape = (n, 2) if width == 2 else (n,)
        out = np.full(shape, np.nan)
        out[hit] = a[src[hit]]
        return out
    found = np.zeros(n, dtype=bool)
    found[hit] = site.found[src[hit]]
    extra = {}
    if site.peak_px is not None:
        kind = np.full(n, -1, dtype=np.int64)
        kind[hit] = site.line_kind[src[hit]]
        extra = dict(peak_px=take(site.peak_px, 2), centre_px=take(site.centre_px, 2), line_kind=kind,
                     amp=take(site.amp, 1))
    return RefinedSite(site.site, srcrow.copy(), take(site.refined_px, 2), take(site.move_px, 2),
                       take(site.move_units, 2), take(site.match, 1), found, hit, site.stale,
                       level2_px=None if site.level2_px is None else take(site.level2_px, 2), **extra)
