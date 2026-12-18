"""The ROI set per care area and the image features at the positions, as the workspace keeps them (decision D-50
part C; plan item W8-data-pos-features; inbox E-491).

builder-ml's `semlab.ml.posfeat` defines the ROIs (`RoiSet`, in nm about the structure's centre, one set per care
area) and computes the features of one csv and care area (`position_features` -> `PositionFeatures`: `table` with
SRCROW, SITE and the feature columns, `signature`). semlab.data does not import semlab.ml: the set comes in as its
dict (`RoiSet.to_dict()`, read back by `RoiSet.from_dict`), the table and the signature as they are. This module is the
plain part: the two requests read and checked, the table packed for sqlite (float64 bytes, to the last bit), and what
a read gives back.

The ROI set (`roiset_request`): `RoiSet.to_dict()` or the RoiSet itself (its `to_dict`), a mapping {"version": 1,
"carearea", "patch_nm": [w, h], "rois": [{"name", "x0", "y0", "x1", "y1"}, ...], "reference", "pairs": [[a, b]]}.
It is kept as given (through JSON), so `roiset_digest` of it is `RoiSet.digest()` of the set it came from.

The table (`features_request`): a DataFrame with SRCROW (site_positions' row of each position, int), SITE (int) and
the feature columns (`schema.is_position_feature` names: `IMG_<channel>_<roi>_<stat>`, `..._<a>_minus_<b>`,
`..._<a>_over_<b>`), numbers, NaN where not read. The signature: `PositionFeatures.signature` (a mapping with at least
"roiset_digest", "channels", "norm"; "matrix", "unit_nm", "refined_only", "reference", "version" when given)."""
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import DataError
from .schema import MOVE_FEATURES, SITE, SRCROW, is_position_feature

POSFEAT_STORE_VERSION = "1"     # the layout of a stored feature table (table position_feature, the blobs below)
_NAME_OK = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,23}$")
# position_feature_sets()' columns
POSITION_SET_COLUMNS = ["dataset_id", "carearea", "n_rows", "n_sites", "n_features", "channels", "norm",
                        "roiset_digest", "refined", "unit_nm", "made_by", "set_at", "version", "stale", "used",
                        "fingerprint", "n_skipped"]
ROI_SET_COLUMNS = ["carearea", "digest", "n_rois", "rois", "reference", "n_pairs", "patch_nm", "set_at", "made_by",
                   "n_tables", "n_other_tables"]        # roi_sets()


def roiset_digest(d: Mapping) -> str:
    """The fingerprint of an ROI set's dict: `RoiSet.digest()` of the set whose `to_dict()` it is (sha1 of its JSON,
    keys sorted, no blanks; 16 hex digits)."""
    text = json.dumps(d, sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def roiset_request(roiset) -> Dict[str, Any]:
    """The ROI set as kept: a plain dict (JSON round trip of `roiset.to_dict()` or of the mapping). DataError naming
    what cannot be kept: no box, a box without a name or four numbers, an empty box, a name not usable in a feature
    name (a letter, then letters or digits, 24 at most) or given twice, a reference or a pair naming no box. The
    finer checks (the patch, names spelling a whole-image statistic) are builder-ml's `RoiSet.problems()`."""
    d = roiset.to_dict() if hasattr(roiset, "to_dict") and not isinstance(roiset, Mapping) else roiset
    if not isinstance(d, Mapping):
        raise DataError("An ROI set is RoiSet.to_dict() (a mapping), not %s." % type(roiset).__name__)
    try:
        d = json.loads(json.dumps(d, allow_nan=False))
    except (TypeError, ValueError) as e:
        raise DataError("An ROI set is plain numbers and text (RoiSet.to_dict()): %s." % e)
    rois = d.get("rois")
    if not isinstance(rois, list) or not rois:
        raise DataError("An ROI set holds at least one box (`rois`).")
    names = []
    for r in rois:
        if not isinstance(r, Mapping) or not all(k in r for k in ("name", "x0", "y0", "x1", "y1")):
            raise DataError("A box of an ROI set has a name and x0, y0, x1, y1 in nm, not %r." % (r,))
        nm = str(r["name"])
        if not _NAME_OK.match(nm):
            raise DataError("ROI name %r cannot be used in a feature name: a letter, then letters or digits, 24 at "
                            "most." % nm)
        if nm.lower() in {n.lower() for n in names}:
            raise DataError("Two ROIs are named %r (case is ignored)." % nm)
        if not all(_finite(r[k]) for k in ("x0", "y0", "x1", "y1")):
            raise DataError("ROI %r has a corner that is not a number." % nm)
        if not (float(r["x0"]) < float(r["x1"]) and float(r["y0"]) < float(r["y1"])):
            raise DataError("ROI %r is empty: x0 < x1 and y0 < y1 are needed." % nm)
        names.append(nm)
    ref = str(d.get("reference", "") or "")
    if ref and ref not in names:
        raise DataError("The reference ROI %r is not among the ROIs (%s)." % (ref, ", ".join(names)))
    for p in d.get("pairs", []) or []:
        if not isinstance(p, list) or len(p) != 2 or str(p[0]) not in names or str(p[1]) not in names:
            raise DataError("A pair of an ROI set is two of its ROI names, not %r." % (p,))
    return d


@dataclass
class RoiSetRecord:
    """A kept ROI set: `carearea`, `roiset` (the dict, for `RoiSet.from_dict`), `digest`, `set_at`, `made_by`."""
    carearea: str
    roiset: Dict[str, Any]
    digest: str
    set_at: str
    made_by: str

    @property
    def names(self) -> List[str]:
        return [str(r["name"]) for r in self.roiset.get("rois", [])]


@dataclass
class FeaturesRequest:
    """A feature table as it will be kept: `srcrow`, `site` (n int64), `values` (n x k float64, C order), `columns`,
    `signature` (a plain dict), `roiset_digest`, `channels`, `norm`, `matrix` (2 x 2 or None), `unit_nm` (or None)."""
    srcrow: np.ndarray
    site: np.ndarray
    values: np.ndarray
    columns: List[str]
    signature: Dict[str, Any]
    roiset_digest: str
    channels: List[str]
    norm: str
    matrix: Optional[np.ndarray]
    unit_nm: Optional[float]


def _plain(v):
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, Mapping):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    return v


def _ints(s: pd.Series, what: str) -> np.ndarray:
    v = pd.to_numeric(s, errors="coerce").to_numpy(dtype=np.float64)
    ok = np.isfinite(v)
    ok[ok] = v[ok] == np.round(v[ok])
    if not ok.all():
        raise DataError("The feature table's %s are whole numbers on every row (%d are not)." % (
            what, int((~ok).sum())))
    return v.astype(np.int64)


def features_request(table, signature) -> FeaturesRequest:
    """The table and signature as kept (see the module's text). DataError naming what cannot be kept: not a frame,
    no SRCROW or SITE, no feature column, a column not named as an image feature at the positions (or a move), a
    column twice, a row twice (SRCROW), a cell that is not a number, a signature without roiset_digest, channels
    and norm."""
    if not isinstance(table, pd.DataFrame):
        raise DataError("The features are PositionFeatures.table (a DataFrame), not %s." % type(table).__name__)
    for c in (SRCROW, SITE):
        if c not in table.columns:
            raise DataError("The feature table has no column %s (PositionFeatures.table: SRCROW, SITE, features)." % c)
    cols = [str(c) for c in table.columns if c not in (SRCROW, SITE)]
    if not cols:
        raise DataError("The feature table has no feature column.")
    if len(set(cols)) != len(cols):
        raise DataError("The feature table names a column twice: %s." % ", ".join(
            sorted({c for c in cols if cols.count(c) > 1})))
    bad = [c for c in cols if c in MOVE_FEATURES or not is_position_feature(c)]
    if bad:
        raise DataError("Not the name of an image feature at the positions (IMG_<channel>_<roi>_<stat>, "
                        "IMG_<channel>_<a>_minus_<b>, IMG_<channel>_<a>_over_<b>): %s." % ", ".join(bad[:5]))
    if not isinstance(signature, Mapping):
        raise DataError("The features are kept with their signature (PositionFeatures.signature, a mapping).")
    sig = _plain(dict(signature))
    for k in ("roiset_digest", "channels", "norm"):
        if k not in sig:
            raise DataError("The signature lacks %r (PositionFeatures.signature)." % k)
    chans = [str(c) for c in (sig.get("channels") or [])]
    if not chans:
        raise DataError("The signature names no channel.")
    srcrow = _ints(table[SRCROW], "SRCROW")
    site = _ints(table[SITE], "SITE")
    if len(np.unique(srcrow)) != len(srcrow):
        raise DataError("The feature table holds a position twice (SRCROW %d)." % int(
            pd.Series(srcrow)[pd.Series(srcrow).duplicated()].iloc[0]))
    try:
        values = np.ascontiguousarray(table[cols].to_numpy(dtype=np.float64))
    except (TypeError, ValueError):
        raise DataError("The feature table holds a cell that is not a number.")
    m = sig.get("matrix")
    matrix = None
    if m is not None:
        try:
            matrix = np.asarray(m, dtype=np.float64).reshape(2, 2)
        except (TypeError, ValueError):
            raise DataError("The signature's matrix is 2 x 2 pixels per csv unit, not %r." % (m,))
    u = sig.get("unit_nm")
    unit = float(u) if u is not None and _finite(u) and float(u) > 0 else None
    return FeaturesRequest(srcrow, site, values, cols, sig, str(sig["roiset_digest"]), chans, str(sig["norm"]),
                           matrix, unit)


BLOBS = ("srcrow", "site", "vals")


def pack(req: FeaturesRequest) -> Dict[str, bytes]:
    return {"srcrow": np.ascontiguousarray(req.srcrow, dtype="<i8").tobytes(),
            "site": np.ascontiguousarray(req.site, dtype="<i8").tobytes(),
            "vals": np.ascontiguousarray(req.values, dtype="<f8").tobytes()}


def unpack(n: int, k: int, blobs: Sequence[bytes]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    src = np.frombuffer(blobs[0], dtype="<i8").astype(np.int64)
    site = np.frombuffer(blobs[1], dtype="<i8").astype(np.int64)
    vals = np.frombuffer(blobs[2], dtype="<f8").astype(np.float64).reshape(n, k)
    return src, site, vals


def table_digest(columns: Sequence[str], blobs: Mapping[str, bytes]) -> str:
    h = hashlib.sha1(json.dumps(list(columns)).encode("utf-8"))
    for k in BLOBS:
        h.update(blobs[k])
    return h.hexdigest()[:16]


@dataclass
class StoredPositionFeatures:
    """A kept feature table of one csv and care area (`Workspace.position_features`): `table` (SRCROW, SITE, then
    `columns`, float64 to the last bit, rows in the order stored; None when it does not hold and the read did not ask
    for it), `columns`, `sites`, `n_rows`, `signature` (as given), `roiset_digest`, `channels`, `norm`, `refined` (the
    refined set's digest it read, '' for the placed points; `refined_point`: of the kind lines, the point in use it was
    read at, 'peak' | 'centre'; a switch of that point makes the table stale, the point put back makes it hold), `unit_nm` (nm per csv unit it was read with; None:
    unknown), `placement` (the Placement it stands on), `site_offsets` {site: (x, y)}, `proof_at` (when the proof it
    stood on was accepted), `made_by`, `set_at`, `version`, `digest` (of the stored arrays), `stale` ('' or why it
    does not hold), `words` (the sentence to show). Its truth value: it holds."""
    dataset_id: int
    carearea: str
    columns: List[str]
    sites: Tuple[int, ...]
    n_rows: int
    signature: Dict[str, Any]
    roiset_digest: str
    channels: List[str]
    norm: str
    refined: str
    unit_nm: Optional[float]
    placement: Any
    site_offsets: Dict[int, Tuple[float, float]]
    proof_at: str
    made_by: str
    set_at: str
    version: str
    digest: str
    stale: str = ""
    words: str = ""
    table: Optional[pd.DataFrame] = None
    files: Dict[str, Any] = field(default_factory=dict)
    refined_point: str = ""      # D-57: 'peak' | 'centre' when they were read at refined points of the kind lines, else ''
    # W11-data-recipe: the fingerprint they were made under (semlab.data.recipe; {} and '' for a table kept before
    # fingerprints existed: "no fingerprint", never guessed) and the sites left out by the per-site gate {site: reason}
    # (the table has no rows for them)
    fingerprint: Dict[str, Any] = field(default_factory=dict)
    fingerprint_digest: str = ""
    skipped: Dict[int, str] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return not self.stale


def held_words(t: StoredPositionFeatures) -> str:
    return ("Image features at the positions of care area %s: %d features at %d positions of %d sites (channels %s, "
            "norm %s, made %s)." % (t.carearea or "(none)", len(t.columns), t.n_rows, len(t.sites),
                                    ", ".join(t.channels), t.norm, t.set_at))


def stale_words(ca: str, set_at: str, why: str) -> str:
    return ("The image features at the positions of care area %s (made %s) no longer hold: %s; compute them again. "
            "They are not offered." % (ca or "(none)", set_at, why))


def refused_words(ca: str, why: str) -> str:
    """The load's warning for a table that does not hold."""
    return "Image features at the positions of care area %s are not offered: %s" % (ca or "(none)", why)
