"""Image features at the placed positions, on the csv's rows (decision D-50 part C; the owner's points 1 to 5 of the
feature proposal, 2026-12-16; plan item W8-ml-position-features; inbox E-476).

1. **ROIs** (`RoiBox`, `RoiSet`): named boxes kept in nanometres against the structure's centre, along the csv's own
   axes (x along the csv's x, y along the csv's y, upward as in the csv), one set per care area, applied to every
   position, site and wafer. The set is a plain value with its checks (`problems`, `check`: a name usable in a feature
   name, no two alike, every box inside the patch) and its conversion to pixels by the placement's matrix
   (`to_pixels`: pixels per csv unit over nanometres per csv unit; a turn of 90 or a flip turns the box with the
   structure). `roi_from_pixels` is the inverse, for a box drawn on the mean structure's picture.
2. **Statistics** per ROI and channel: mean, std (of the box's pixels, ddof 0), median, p10, p90 (numpy's linear
   percentile), and per pair of ROIs (a, b) the difference of means and their ratio, named
   `IMG_<channel>_<roi>_<stat>`, `IMG_<channel>_<a>_minus_<b>`, `IMG_<channel>_<a>_over_<b>`. The box is a whole
   number of pixels (its width and height rounded, at least 1), centred on the position's centre to the nearest
   pixel. The centre is the refined point (D-53) where it was found, else, when the caller allows it
   (`refined_only=False`), the placed or level-2 point; `PositionFeatures.centre` says which per position. A value
   that cannot be read is NaN with a counted reason (`REASONS`), never a silent value.
3. **Gray levels made comparable** (`NORMS`, one choice per feature set): 'raw' (as the files hold them); 'ref_sub'
   and 'ref_scale' against a reference ROI of the same image; 'ratio' (ratios of ROI means only). The arithmetic is
   `PositionFeatures.arithmetic` and `_ARITHMETIC`. Per feature the share of its variance that lies between images
   (`jump_table`: sites, one image per site and channel) against the share expected by chance, so a feature that
   follows the image and not the structure shows.
4. **The table** (`position_features`, a [process] job): one row per position given, keyed by `SRCROW` (site_positions'
   row, as the refined points are) with `SITE`; nothing is stored here. Refused without an accepted placement
   (D-51): `accepted` is the caller's (`Workspace.placement_accepted(...)` or a bool).
5. **Correlations** (`correlation_table`, a [process] job): each image feature against each csv feature handed in,
   and against TEM where aligned, never on the rows a model is validated on (`tem_validated`, required with TEM).
   Pooled as the placement score (R-228): standardised within each site, each side counted only where both vary.
   Chance: the same table on values shuffled among the positions of each site; the table's largest |r| per shuffle
   gives the chance a cell must beat (R-226), each cell's own 95th percentile is beside it.

Cost (measured before building, 2048 px, 600 positions, one thread): gathering a box's pixels 0.15 ms (9 x 9) to
3.8 ms (45 x 61), its five statistics 1.1 to 33 ms (the percentiles need the pixels); a summed-area table 23 ms per
image, more than gathering every box, so the means come from the gathered pixels too (one pass per image and channel).

semlab.data is not imported: images, points and the placement's matrix are handed in. numpy and pandas only."""
import hashlib
import json
import math
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .errors import Cancelled, MlError
from .imgfeat import STAT_NAMES as _WHOLE_IMAGE_STATS
from .lazyimg import image_of

POSFEAT_VERSION = "1"
STATS = ("mean", "std", "median", "p10", "p90")
_PCTS = (10.0, 50.0, 90.0)                     # median, p10, p90 from one percentile call
NORMS = ("raw", "ref_sub", "ref_scale", "ratio")
REASONS = ("not_found", "no_point", "no_image", "off_image", "nan_pixels", "no_reference", "zero_denominator")
_WHY = {r: i + 1 for i, r in enumerate(REASONS)}  # 0: read
REASON_WORDS = {
    "not_found": "the refined point was not found (refined points only)",
    "no_point": "no point to read at (no refined and no placed point)",
    "no_image": "the site has no image of the channel",
    "off_image": "the box leaves the image",
    "nan_pixels": "the box holds pixels that are not numbers",
    "no_reference": "the image's reference ROI could not be read",
    "zero_denominator": "the ratio's denominator is 0",
}
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,23}$")      # an ROI's name: a letter, then letters or digits
CHANNEL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,31}$")
JUMP_SHARE = 0.5            # a feature with this share of its variance between images is said to follow the image
SHUFFLES = 200              # shuffles of the values among the positions of each site, for the correlations' chance
CHANCE_PCT = 95.0
MIN_POSITIONS = 3           # a site with fewer values of a column adds nothing to that column's correlations
_VAR_REL = 1e-12            # a variance from sums below this share of the raw sum of squares is 0 (R-81)
_DEN_REL = 1e-9             # a ratio's denominator within this share of the levels is 0
_CHUNK_VALUES = 4000000     # pixels gathered at once (positions x box pixels)
_SHUFFLE_CHUNK = 50
_ARITHMETIC = {
    "raw": "Gray levels as the files hold them; ratio = mean_a / mean_b.",
    "ref_sub": ("Per image (one site and channel): L = the median over the image's positions of the reference ROI "
                "'{ref}''s mean. mean, median, p10, p90 are v - L; std and differences as read; ratio = (mean_a - L) "
                "/ (mean_b - L), not made when b is the reference."),
    "ref_scale": ("Per image (one site and channel): L = the median over the image's positions of the reference ROI "
                  "'{ref}''s mean, S = the median over them of its pixels' standard deviation. mean, median, p10, "
                  "p90 are (v - L) / S; std and differences are divided by S; ratio = (mean_a - L) / (mean_b - L), "
                  "not made when b is the reference."),
    "ratio": "Only ratios of ROI means, mean_a / mean_b, as the files hold them.",
}


# ------------------------------------------------------------------------------------------------- the ROIs

@dataclass(frozen=True)
class RoiBox:
    """One named box in nanometres against the structure's centre, along the csv's axes (x along the csv's x, y along
    its y, upward as in the csv): x0 < x1, y0 < y1."""
    name: str
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return float(self.x1) - float(self.x0)

    @property
    def height(self) -> float:
        return float(self.y1) - float(self.y0)


@dataclass(frozen=True)
class RoiPixels:
    """An ROI as read on one placement: `width_px` x `height_px` whole pixels, its centre `centre_px` (col, row
    offset from the position's centre on the image), `span_px` (c0, r0, c1, r1: the box's offsets before rounding),
    `aligned` (False: the placement turns by other than a multiple of 90 and the box is the bounding box), `words`."""
    name: str
    width_px: int
    height_px: int
    centre_px: Tuple[float, float]
    span_px: Tuple[float, float, float, float]
    aligned: bool
    words: str


def _finite(*v) -> bool:
    return all(isinstance(x, (int, float, np.integer, np.floating)) and math.isfinite(float(x)) for x in v)


def _px_per_nm(matrix, unit_nm) -> np.ndarray:
    try:
        a = np.asarray(matrix, dtype=np.float64).reshape(2, 2)
    except (TypeError, ValueError):
        raise MlError("The placement's matrix is 2 x 2 pixels per csv unit, not %r." % (matrix,))
    if not (_finite(unit_nm) and float(unit_nm) > 0):
        raise MlError("Nanometres per csv unit is a positive number (1000 for um, 1e6 for mm), not %r." % (unit_nm,))
    if not np.isfinite(a).all() or abs(float(np.linalg.det(a))) <= 1e-300:
        raise MlError("The placement's matrix cannot turn a box into pixels: %r." % (a.tolist(),))
    return a / float(unit_nm)


def _aligned(a: np.ndarray) -> bool:
    big = float(np.abs(a).max())
    return bool(max(abs(a[0, 1]), abs(a[1, 0])) <= 1e-6 * big or max(abs(a[0, 0]), abs(a[1, 1])) <= 1e-6 * big)


@dataclass(frozen=True)
class RoiSet:
    """The ROIs of one care area (one definition for every position, site and wafer): `patch_nm` (width, height of
    the patch around the centre that every box must lie in), `rois`, `reference` (the reference ROI's name for the
    norms 'ref_sub' and 'ref_scale'; '' none), `pairs` ((a, b): a difference a - b and a ratio a / b of their means)."""
    carearea: str
    patch_nm: Tuple[float, float]
    rois: Tuple[RoiBox, ...]
    reference: str = ""
    pairs: Tuple[Tuple[str, str], ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "rois", tuple(self.rois))
        object.__setattr__(self, "pairs", tuple(tuple(p) for p in self.pairs))
        object.__setattr__(self, "patch_nm", tuple(self.patch_nm))

    @property
    def names(self) -> List[str]:
        return [str(b.name) for b in self.rois]

    def problems(self) -> List[str]:
        """Why the set cannot be used, one sentence each (empty: it can)."""
        out = []
        if not str(self.carearea).strip():
            out.append("A ROI set belongs to a care area: name it.")
        if len(self.patch_nm) != 2 or not _finite(*self.patch_nm) or min(float(v) for v in self.patch_nm) <= 0:
            out.append("The patch is a positive width and height in nm, not %r." % (self.patch_nm,))
            w = h = float("inf")
        else:
            w, h = float(self.patch_nm[0]), float(self.patch_nm[1])
        if not self.rois:
            out.append("A ROI set holds at least one box.")
        seen = set()
        tol = 1e-9 * max(w, h) if math.isfinite(w) else 0.0
        whole = {s.lower() for s in _WHOLE_IMAGE_STATS}
        for b in self.rois:
            nm = str(b.name)
            if not NAME_RE.match(nm):
                out.append("ROI name %r cannot be used in a feature name: a letter, then letters or digits, 24 at "
                           "most (no '_', blank or sign)." % (nm,))
            elif any(("%s_%s" % (nm.lower(), s)) in whole for s in STATS):
                out.append("ROI name %r would give a feature named like a whole-image statistic (IMG_<channel>_%s_"
                           "...): choose another." % (nm, nm))
            if nm.lower() in seen:
                out.append("Two ROIs are named %r (case is ignored)." % (nm,))
            seen.add(nm.lower())
            if not _finite(b.x0, b.y0, b.x1, b.y1):
                out.append("ROI %r has a corner that is not a number." % (nm,))
                continue
            if not (float(b.x0) < float(b.x1) and float(b.y0) < float(b.y1)):
                out.append("ROI %r is empty: x0 < x1 and y0 < y1 are needed (x %g..%g, y %g..%g nm)."
                           % (nm, b.x0, b.x1, b.y0, b.y1))
                continue
            if (float(b.x0) < -w / 2 - tol or float(b.x1) > w / 2 + tol or float(b.y0) < -h / 2 - tol
                    or float(b.y1) > h / 2 + tol):
                out.append("ROI %r reaches outside the patch (%g x %g nm around the centre): x %g..%g, y %g..%g nm."
                           % (nm, w, h, b.x0, b.x1, b.y0, b.y1))
        names = self.names
        if self.reference and self.reference not in names:
            out.append("The reference ROI %r is not among the ROIs (%s)." % (self.reference, ", ".join(names)))
        pseen = set()
        for p in self.pairs:
            if len(p) != 2:
                out.append("A pair is two ROI names, not %r." % (p,))
                continue
            a, b = str(p[0]), str(p[1])
            if a not in names or b not in names:
                out.append("The pair (%s, %s) names an ROI that is not in the set." % (a, b))
            elif a == b:
                out.append("The pair (%s, %s) is one ROI twice." % (a, b))
            elif (a, b) in pseen:
                out.append("The pair (%s, %s) is given twice." % (a, b))
            pseen.add((a, b))
        return out

    def check(self) -> "RoiSet":
        """The set itself when it can be used; MlError naming every problem otherwise."""
        p = self.problems()
        if p:
            raise MlError(" ".join(p))
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {"version": 1, "carearea": str(self.carearea), "patch_nm": [float(v) for v in self.patch_nm],
                "rois": [{"name": str(b.name), "x0": float(b.x0), "y0": float(b.y0), "x1": float(b.x1),
                          "y1": float(b.y1)} for b in self.rois],
                "reference": str(self.reference), "pairs": [[str(a), str(b)] for a, b in self.pairs]}

    @staticmethod
    def from_dict(d: Dict[str, Any]) -> "RoiSet":
        return RoiSet(str(d.get("carearea", "")), tuple(float(v) for v in d.get("patch_nm", (0.0, 0.0))),
                      tuple(RoiBox(str(r["name"]), float(r["x0"]), float(r["y0"]), float(r["x1"]), float(r["y1"]))
                            for r in d.get("rois", [])),
                      str(d.get("reference", "") or ""), tuple((str(a), str(b)) for a, b in d.get("pairs", [])))

    def digest(self) -> str:
        """A short fingerprint of the set (what a stored feature table was made with)."""
        text = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]

    def to_pixels(self, matrix, unit_nm: float) -> List[RoiPixels]:
        """Each ROI as read on a placement: `matrix` 2 x 2 pixels per csv unit (`Placement.matrix()`), `unit_nm`
        nanometres per csv unit (1000 for um, 1e6 for mm)."""
        self.check()
        a = _px_per_nm(matrix, unit_nm)
        al = _aligned(a)
        out = []
        for b in self.rois:
            corners = np.array([[b.x0, b.y0], [b.x1, b.y0], [b.x0, b.y1], [b.x1, b.y1]], dtype=np.float64) @ a.T
            lo, hi = corners.min(axis=0), corners.max(axis=0)
            nw = max(1, int(round(float(hi[0] - lo[0]))))
            nh = max(1, int(round(float(hi[1] - lo[1]))))
            c = (float((lo[0] + hi[0]) / 2.0), float((lo[1] + hi[1]) / 2.0))
            words = "%s: %d x %d px (%g x %g nm), centre (%+.1f, %+.1f) px from the structure's centre" % (
                b.name, nw, nh, b.width, b.height, c[0], c[1])
            if min(nw, nh) < 2:
                words += "; under 2 px across: its spread and percentiles say little"
            if not al:
                words += "; the placement is turned by other than a multiple of 90: the bounding box is read"
            out.append(RoiPixels(str(b.name), nw, nh, c, (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])),
                                 al, words))
        return out


def roi_from_pixels(name: str, box_px: Sequence[float], matrix, unit_nm: float) -> RoiBox:
    """The ROI of a box drawn on the image or the mean structure's picture: `box_px` (c0, r0, c1, r1) in pixels
    from the structure's centre (col, row; rows down), on a placement `matrix` (pixels per csv unit) with `unit_nm`
    nanometres per csv unit. The inverse of `RoiSet.to_pixels` (before its rounding to whole pixels)."""
    a = _px_per_nm(matrix, unit_nm)
    c0, r0, c1, r1 = (float(v) for v in box_px)
    corners = np.array([[c0, r0], [c1, r0], [c0, r1], [c1, r1]]) @ np.linalg.inv(a).T
    lo, hi = corners.min(axis=0), corners.max(axis=0)
    return RoiBox(str(name), float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))


def _has_ratio(pair, roiset: RoiSet, norm: str) -> bool:
    """Under a reference norm the ratio of a pair whose denominator is the reference itself, (a - L) / (ref - L),
    divides by the reference's noise about its own median: it is not made (the difference stays)."""
    return not (norm in ("ref_sub", "ref_scale") and pair[1] == roiset.reference)


def feature_names(channels: Sequence[str], roiset: RoiSet, norm: str = "raw") -> List[str]:
    """The feature columns of a set, in the table's order: per channel, per ROI its STATS, then per pair its
    difference and ratio ('ratio': the ratios only; under 'ref_sub' / 'ref_scale' no ratio over the reference)."""
    out = []
    for ch in channels:
        if norm != "ratio":
            for b in roiset.rois:
                out.extend("IMG_%s_%s_%s" % (ch, b.name, s) for s in STATS)
        for a, b in roiset.pairs:
            if norm != "ratio":
                out.append("IMG_%s_%s_minus_%s" % (ch, a, b))
            if _has_ratio((a, b), roiset, norm):
                out.append("IMG_%s_%s_over_%s" % (ch, a, b))
    return out


# --------------------------------------------------------------------------------------------- the features

@dataclass(frozen=True)
class FeatureSite:
    """One site: `keys` (n SRCROW of site_positions, the table's key), `placed_px` (n x 2: the placed or level-2
    points, NaN where none), `refined_px` (n x 2: the refined points `RefinedSite.refined_px`; None: no refined set),
    `found` (n bools; None: every finite refined point), `images` (channel name -> 2-D image, the data bar cut off,
    the same pixels as the points; a channel missing: its values are NaN, reason 'no_image')."""
    site: int
    keys: np.ndarray
    placed_px: np.ndarray
    refined_px: Optional[np.ndarray] = None
    found: Optional[np.ndarray] = None
    images: Dict[str, np.ndarray] = field(default_factory=dict)


@dataclass(frozen=True)
class FeatureJob:
    """`position_features`' request, one csv and care area: `sites`, `channels` (names as the workspace gives them,
    sumExternal included), `roiset`, `matrix` (2 x 2 pixels per csv unit: `Placement.matrix()` of the accepted
    placement), `unit_nm` (nanometres per csv unit), `accepted` (D-51: `Workspace.placement_accepted(...)` or a
    bool; anything not accepted is refused), `norm` (one of NORMS), `refined_only` (True: a position whose refined
    point was not found gives NaN; False: it is read at its placed point), `name` (for the words)."""
    sites: List[FeatureSite]
    channels: List[str]
    roiset: RoiSet
    matrix: Any
    unit_nm: float
    accepted: Any
    norm: str = "raw"
    refined_only: bool = True
    name: str = ""


@dataclass(frozen=True)
class PositionFeatures:
    """`position_features`' answer: `table` (SRCROW, SITE, then `columns`, float64, NaN where not read; one row per
    position in the order given), `centre` (per row 'refined', 'placed' or '' none: the centre read at), `n_refined`,
    `n_placed`, `missing` (frame: one row per feature, one column per REASONS: how many positions lack it and why),
    `reasons` (per reason, the (position, channel, ROI) cells it took), `jump` (`jump_table` of the table), `norm`,
    `reference`, `arithmetic` (the sentence), `rois_px` (each ROI as read), `signature` (what the table depends on
    besides the placement, refined points and images: the ROI set and its digest, the channels, norm,
    refined_only, matrix, unit_nm, version), `seconds` (per step), `words`."""
    table: pd.DataFrame
    columns: List[str]
    centre: np.ndarray
    n_refined: int
    n_placed: int
    missing: pd.DataFrame
    reasons: Dict[str, int]
    jump: pd.DataFrame
    norm: str
    reference: str
    arithmetic: str
    rois_px: List[RoiPixels]
    signature: Dict[str, Any]
    seconds: Dict[str, float]
    words: List[str]


def _accepted(acc) -> Tuple[bool, str]:
    if isinstance(acc, (bool, np.bool_)):
        return bool(acc), ""
    if acc is None:
        return False, "no proof was given"
    ok = getattr(acc, "accepted", None)
    return bool(ok) if ok is not None else False, str(getattr(acc, "words", "") or "")


def _centres(s: FeatureSite, refined_only: bool):
    """(n x 2 centres, labels, reason codes) of one site's positions."""
    keys = np.asarray(s.keys).ravel()
    n = len(keys)
    placed = np.asarray(s.placed_px, dtype=np.float64).reshape(-1, 2)
    if len(placed) != n:
        raise MlError("Site %d: %d placed points for %d positions." % (int(s.site), len(placed), n))
    cen = np.full((n, 2), np.nan)
    lab = np.full(n, "", dtype=object)
    code = np.zeros(n, dtype=np.int8)
    use_ref = np.zeros(n, dtype=bool)
    if s.refined_px is not None:
        ref = np.asarray(s.refined_px, dtype=np.float64).reshape(-1, 2)
        if len(ref) != n:
            raise MlError("Site %d: %d refined points for %d positions." % (int(s.site), len(ref), n))
        fnd = np.isfinite(ref).all(axis=1) if s.found is None else np.asarray(s.found, dtype=bool).ravel()
        if len(fnd) != n:
            raise MlError("Site %d: %d found flags for %d positions." % (int(s.site), len(fnd), n))
        use_ref = fnd & np.isfinite(ref).all(axis=1)
        cen[use_ref] = ref[use_ref]
        lab[use_ref] = "refined"
    elif refined_only:
        raise MlError("Site %d has no refined points, and only refined points were asked for: refine the "
                      "positions first, or allow the placed points (refined_only=False)." % int(s.site))
    rest = ~use_ref
    if refined_only:
        code[rest] = _WHY["not_found"]
    else:
        pl_ok = rest & np.isfinite(placed).all(axis=1)
        cen[pl_ok] = placed[pl_ok]
        lab[pl_ok] = "placed"
        code[rest & ~pl_ok] = _WHY["no_point"]
    return cen, lab, code


def _box_stats(img: np.ndarray, cen: np.ndarray, rp: RoiPixels, base: np.ndarray):
    """(n x 5 STATS, reason codes) of one ROI over the positions of one image; `base` the positions' codes so far."""
    n = len(cen)
    out = np.full((n, len(STATS)), np.nan)
    code = base.copy()
    rows, cols = img.shape
    nw, nh = int(rp.width_px), int(rp.height_px)
    todo = np.flatnonzero(code == 0)
    if not len(todo):
        return out, code
    c0 = np.floor(cen[todo, 0] + rp.centre_px[0] - (nw - 1) / 2.0 + 0.5).astype(np.int64)
    r0 = np.floor(cen[todo, 1] + rp.centre_px[1] - (nh - 1) / 2.0 + 0.5).astype(np.int64)
    inside = (c0 >= 0) & (r0 >= 0) & (c0 + nw <= cols) & (r0 + nh <= rows)
    code[todo[~inside]] = _WHY["off_image"]
    todo, c0, r0 = todo[inside], c0[inside], r0[inside]
    dc = np.arange(nw)[None, None, :]
    dr = np.arange(nh)[:, None][None, :, :]
    step = max(1, _CHUNK_VALUES // (nw * nh))
    for k in range(0, len(todo), step):                # chunks of positions (memory)
        i, cc, rr = todo[k:k + step], c0[k:k + step], r0[k:k + step]
        blk = img[rr[:, None, None] + dr, cc[:, None, None] + dc].reshape(len(i), -1).astype(np.float64)
        good = np.isfinite(blk).all(axis=1)
        code[i[~good]] = _WHY["nan_pixels"]
        if not good.any():
            continue
        b = blk[good]
        j = i[good]
        out[j, 0] = b.mean(axis=1)
        out[j, 1] = b.std(axis=1)
        q = np.percentile(b, _PCTS, axis=1)
        out[j, 2], out[j, 3], out[j, 4] = q[1], q[0], q[2]
    return out, code


def _image_columns(stats: Dict[str, np.ndarray], codes: Dict[str, np.ndarray], roiset: RoiSet, norm: str):
    """One image's feature columns (n x F_channel) and their reason codes, under the norm."""
    with np.errstate(invalid="ignore", divide="ignore"):    # a NaN level (no reference) is coded, not warned
        return _image_columns_of(stats, codes, roiset, norm)


def _image_columns_of(stats, codes, roiset: RoiSet, norm: str):
    n = len(next(iter(codes.values())))
    cols, ccode = [], []
    L = S = float("nan")
    ref_bad = False
    if norm in ("ref_sub", "ref_scale"):
        ok = codes[roiset.reference] == 0
        if ok.any():
            L = float(np.median(stats[roiset.reference][ok, 0]))
            if norm == "ref_scale":
                S = float(np.median(stats[roiset.reference][ok, 1]))
                if not (S > _DEN_REL * max(abs(L), 1e-300)):
                    ref_bad = True
        else:
            ref_bad = True

    def coded(c):
        c = c.copy()
        if ref_bad:
            c[c == 0] = _WHY["no_reference"]
        return c

    if norm != "ratio":
        for b in roiset.rois:
            v = stats[b.name].copy()
            if norm in ("ref_sub", "ref_scale"):
                v[:, [0, 2, 3, 4]] -= L
                if norm == "ref_scale":
                    v /= S
            c = coded(codes[b.name])
            v[c != 0] = np.nan
            for k in range(len(STATS)):                # a loop over the five statistics
                cols.append(v[:, k])
                ccode.append(c)
    for a, b in roiset.pairs:
        ma, mb = stats[a][:, 0], stats[b][:, 0]
        c = codes[a].copy()
        c[c == 0] = codes[b][c == 0]
        c = coded(c) if norm in ("ref_sub", "ref_scale") else c
        if norm != "ratio":
            d = ma - mb
            if norm == "ref_scale":
                d = d / S
            cols.append(np.where(c == 0, d, np.nan))
            ccode.append(c)
        if not _has_ratio((a, b), roiset, norm):
            continue
        lvl = L if norm in ("ref_sub", "ref_scale") else 0.0
        num, den = ma - lvl, mb - lvl
        scale = np.abs(ma) + np.abs(mb) + abs(lvl if lvl == lvl else 0.0)
        cz = c.copy()
        zero = (cz == 0) & ~(np.abs(den) > _DEN_REL * np.maximum(scale, 1e-300))
        cz[zero] = _WHY["zero_denominator"]
        with np.errstate(invalid="ignore", divide="ignore"):
            cols.append(np.where(cz == 0, num / np.where(cz == 0, den, 1.0), np.nan))
        ccode.append(cz)
    if not cols:
        return np.zeros((n, 0)), np.zeros((n, 0), dtype=np.int8)
    return np.column_stack(cols), np.column_stack(ccode).astype(np.int8)


def jump_table(table: pd.DataFrame, columns: Optional[Sequence[str]] = None, site: str = "SITE") -> pd.DataFrame:
    """Per feature, whether it jumps from image to image: `share` = the variance between sites (one image per site
    and channel) over the total, sum_g n_g (mean_g - mean)^2 / sum (v - mean)^2 over the positions with a value;
    `expected` = (k - 1) / (n - 1), the share k sites give by chance alone; `jumps` (share >= JUMP_SHARE). A feature
    that jumps follows the image (its gain and offset) or a real difference between sites: the table cannot tell
    which, the norm's choice can. Columns: feature, share, expected, n, n_sites, jumps."""
    cols = [c for c in table.columns if c not in ("SRCROW", site)] if columns is None else list(columns)
    if not cols:
        return pd.DataFrame({"feature": [], "share": [], "expected": [], "n": [], "n_sites": [], "jumps": []})
    v = table[cols].to_numpy(dtype=np.float64)
    _u, g = np.unique(np.asarray(table[site]), return_inverse=True)
    k = int(g.max()) + 1 if len(g) else 0
    ok = np.isfinite(v)
    v0 = np.where(ok, v, 0.0)
    # per site the count and the sum of each feature: a bincount a feature. (A one-hot matrix, positions x sites, then
    # onehot.T @ values, was 8 bytes x positions x sites: 150 MB at 90 sites of 2280 lines, growing with the square of
    # the sites.)
    cnt_g = np.empty((k, len(cols)))                   # k x F
    sum_g = np.empty((k, len(cols)))
    for f in range(len(cols)):                         # a loop over the features (tens)
        cnt_g[:, f] = np.bincount(g, weights=ok[:, f], minlength=k)
        sum_g[:, f] = np.bincount(g, weights=v0[:, f], minlength=k)
    n = ok.sum(axis=0).astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = v0.sum(axis=0) / np.maximum(n, 1.0)
        d = np.where(ok, v - mean, 0.0)
        sst = (d * d).sum(axis=0)
        mg = np.where(cnt_g > 0, sum_g / np.maximum(cnt_g, 1.0), 0.0)
        ssb = (cnt_g * (mg - mean) ** 2).sum(axis=0)
        ks = (cnt_g > 0).sum(axis=0)
        good = (sst > _VAR_REL * (v0 * v0).sum(axis=0)) & (ks >= 2) & (n >= 3)
        share = np.where(good, ssb / np.where(good, sst, 1.0), np.nan)
        expected = np.where(n > 1, (ks - 1) / np.maximum(n - 1.0, 1.0), np.nan)
    return pd.DataFrame({"feature": cols, "share": share, "expected": expected, "n": n.astype(np.int64),
                         "n_sites": ks.astype(np.int64), "jumps": np.where(good, share >= JUMP_SHARE, False)})


def position_features(job: FeatureJob, cancel=None, progress=None) -> PositionFeatures:
    """[process] Image features at the positions of one csv and care area (the module says how). One pass per image
    (site and channel): every ROI's pixels gathered once. `cancel` (a callable; True stops with Cancelled) is asked
    before each image, `progress(fraction, text)` told after each."""
    ok, why = _accepted(job.accepted)
    if not ok:
        raise MlError("Image-position features are taken only from an accepted placement (D-51)%s."
                      % (": " + why if why else ": accept the placement score first"))
    if job.norm not in NORMS:
        raise MlError("A norm is one of %s, not %r." % (", ".join(NORMS), job.norm))
    rs = job.roiset.check()
    if job.norm in ("ref_sub", "ref_scale") and not rs.reference:
        raise MlError("The norm %r reads against a reference ROI: name one in the ROI set." % job.norm)
    if job.norm == "ratio" and not rs.pairs:
        raise MlError("Ratios only needs pairs of ROIs (a, b) in the ROI set.")
    chans = [str(c) for c in job.channels]
    if not chans:
        raise MlError("Name at least one channel.")
    for c in chans:
        if not CHANNEL_RE.match(c):
            raise MlError("Channel name %r cannot be used in a feature name (a letter, then letters or digits)." % c)
    if len({c.lower() for c in chans}) != len(chans):
        raise MlError("A channel is named twice: %s." % ", ".join(chans))
    if not job.sites:
        raise MlError("No site to read.")
    t0 = time.perf_counter()
    rois_px = rs.to_pixels(job.matrix, job.unit_nm)
    by_name = {r.name: r for r in rois_px}
    columns = feature_names(chans, rs, job.norm)
    per_ch = len(columns) // len(chans)
    n_all = int(sum(len(np.asarray(s.keys).ravel()) for s in job.sites))
    values = np.full((n_all, len(columns)), np.nan)
    codes = np.zeros((n_all, len(columns)), dtype=np.int8)
    cell = np.zeros(len(REASONS) + 1, dtype=np.int64)
    centre = np.full(n_all, "", dtype=object)
    keys, sites = [], []
    t_read = t_norm = 0.0
    n_img = len(job.sites) * len(chans)
    done = 0
    at = 0
    t_cen = 0.0
    for s in job.sites:                                # a loop over sites
        tc = time.perf_counter()
        cen, lab, base = _centres(s, bool(job.refined_only))
        t_cen += time.perf_counter() - tc
        n = len(cen)
        keys.append(np.asarray(s.keys).ravel())
        sites.append(np.full(n, int(s.site), dtype=np.int64))
        centre[at:at + n] = lab
        for ci, ch in enumerate(chans):                # a loop over channels: one image each
            if cancel is not None and cancel():
                raise Cancelled("The image features were cancelled.")
            img = image_of(s.images.get(ch) if s.images else None)       # a function reads the file here
            tr = time.perf_counter()
            st, cd = {}, {}
            if img is None:
                for b in rs.rois:
                    st[b.name] = np.full((n, len(STATS)), np.nan)
                    cd[b.name] = np.where(base == 0, _WHY["no_image"], base).astype(np.int8)
            else:
                a = np.asarray(img)
                if a.ndim != 2:
                    raise MlError("Site %d, %s: an image is 2-D, not of shape %s." % (int(s.site), ch, a.shape))
                for b in rs.rois:                      # a loop over the ROIs of the image
                    st[b.name], cd[b.name] = _box_stats(a, cen, by_name[b.name], base)
            img = a = None                             # the image goes before the next one is read
            for c in cd.values():
                cell += np.bincount(c.astype(np.int64), minlength=len(REASONS) + 1)
            tn = time.perf_counter()
            t_read += tn - tr
            v, c = _image_columns(st, cd, rs, job.norm)
            values[at:at + n, ci * per_ch:(ci + 1) * per_ch] = v
            codes[at:at + n, ci * per_ch:(ci + 1) * per_ch] = c
            t_norm += time.perf_counter() - tn
            done += 1
            if progress is not None:
                progress(done / float(n_img), "site %d, %s" % (int(s.site), ch))
        at += n
    tj = time.perf_counter()
    table = pd.DataFrame({"SRCROW": np.concatenate(keys), "SITE": np.concatenate(sites)})
    table = pd.concat([table, pd.DataFrame(values, columns=columns)], axis=1)
    miss = np.zeros((len(columns), len(REASONS)), dtype=np.int64)
    for k, r in enumerate(REASONS):                    # a loop over the reasons
        miss[:, k] = (codes == _WHY[r]).sum(axis=0)
    missing = pd.DataFrame(miss, index=columns, columns=list(REASONS))
    jump = jump_table(table, columns)
    t_jump = time.perf_counter() - tj
    reasons = {r: int(cell[_WHY[r]]) for r in REASONS}
    n_ref = int((centre == "refined").sum())
    n_pl = int((centre == "placed").sum())
    arith = _ARITHMETIC[job.norm].format(ref=rs.reference)
    sig = {"version": POSFEAT_VERSION, "roiset": rs.to_dict(), "roiset_digest": rs.digest(), "channels": chans,
           "norm": job.norm, "reference": rs.reference if job.norm in ("ref_sub", "ref_scale") else "",
           "refined_only": bool(job.refined_only),
           "matrix": np.asarray(job.matrix, dtype=np.float64).reshape(2, 2).tolist(), "unit_nm": float(job.unit_nm)}
    who = (job.name + " " if job.name else "") + "care area %s" % rs.carearea
    words = ["%s: %d features (%d channels x %d ROIs%s) at %d positions of %d sites; %d at their refined point, %d at "
             "their placed point%s." % (who, len(columns), len(chans), len(rs.rois),
                                        (", %d pairs" % len(rs.pairs)) if rs.pairs else "", n_all, len(job.sites),
                                        n_ref, n_pl, ", %d not read" % (n_all - n_ref - n_pl)
                                        if n_all - n_ref - n_pl else "")]
    words.append("Gray levels: %s" % arith)
    lost = ["%d %s" % (reasons[r], REASON_WORDS[r]) for r in REASONS if reasons[r]]
    if lost:
        words.append("Cells (position x channel x ROI) not read: " + "; ".join(lost) + ".")
    jj = jump[jump["jumps"]]
    if len(jj):
        top = jj.sort_values("share", ascending=False).head(3)
        words.append("%d features follow the image more than the structure (%s); a reference ROI or ratios may "
                     "remove it." % (len(jj), ", ".join("%s %.0f %% between images, %.0f %% by chance"
                                                        % (f, 100 * s, 100 * e) for f, s, e in
                                                        zip(top["feature"], top["share"], top["expected"]))))
    words.extend(r.words for r in rois_px)
    secs = {"centres": t_cen, "read": t_read, "norm": t_norm, "jump": t_jump, "total": time.perf_counter() - t0}
    return PositionFeatures(table, columns, centre.astype(str), n_ref, n_pl, missing, reasons, jump, job.norm,
                            rs.reference, arith, rois_px, sig, secs, words)


# --------------------------------------------------------------------------------------------- correlations

@dataclass(frozen=True)
class CorrelationJob:
    """`correlation_table`'s request: `features` (`PositionFeatures.table`: SRCROW, SITE, image features),
    `csv` (the csv's rows: SRCROW and the csv features; other rows are ignored), `csv_features` (their names),
    `tem` (a Series of TEM by SRCROW, NaN or absent where not aligned; None: no TEM), `tem_validated` (bools aligned
    with `features`' rows: True for a row a model is validated on; those rows are never used against TEM; required
    with `tem`, all False to say none), `image_features` (None: every column but SRCROW and SITE), `pool` ('site':
    standardised within each site, sums pooled; 'all': one group), `shuffles`, `seed`."""
    features: pd.DataFrame
    csv: pd.DataFrame
    csv_features: List[str]
    tem: Optional[pd.Series] = None
    tem_validated: Optional[np.ndarray] = None
    image_features: Optional[List[str]] = None
    pool: str = "site"
    shuffles: int = SHUFFLES
    seed: int = 0


@dataclass(frozen=True)
class CorrelationTable:
    """`correlation_table`'s answer: `table` (one row per image feature and partner: image_feature, against ('csv' |
    'TEM'), feature, r (pooled, signed; NaN where no site has both varying), n (positions with both), n_sites (sites
    adding to it), chance (this cell's 95th percentile of |r| over the shuffles), above (|r| over the table's chance
    of its kind)), sorted by |r| within image feature; `chance_csv` (95th percentile over the shuffles of the
    largest |r| of all csv cells), `chance_tem` (of all TEM cells; NaN without TEM), `tem_rows` (rows with a TEM
    value used), `tem_left_out` (rows with a TEM value left out as validated), `pool`, `shuffles`, `rule` (the
    TEM sentence), `words`."""
    table: pd.DataFrame
    chance_csv: float
    chance_tem: float
    tem_rows: int
    tem_left_out: int
    pool: str
    shuffles: int
    rule: str
    words: List[str]


def _zs(v: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per column over its finite entries: z (mean 0, sd 1; NaN -> 0), ok (finite and the column varies), varies."""
    ok = np.isfinite(v)
    cnt = ok.sum(axis=0)
    v0 = np.where(ok, v, 0.0)
    mean = v0.sum(axis=0) / np.maximum(cnt, 1)
    d = np.where(ok, v - mean, 0.0)
    ss = (d * d).sum(axis=0)
    varies = (cnt >= MIN_POSITIONS) & (ss > _VAR_REL * np.maximum((v0 * v0).sum(axis=0), 1e-300))
    sd = np.sqrt(np.where(varies, ss / np.maximum(cnt, 1), 1.0))
    z = np.where(varies[None, :], d / sd, 0.0)
    return z, ok & varies[None, :], varies


def correlation_table(job: CorrelationJob, cancel=None, progress=None) -> CorrelationTable:
    """[process] The correlations of the image features with the csv features and TEM (the module says how). Per
    site: r's sums from three products, the shuffles' from one batched product of the shuffled partners; the
    shuffled r are divided by the observed sums of squares."""
    if job.pool not in ("site", "all"):
        raise MlError("pool is 'site' or 'all', not %r." % (job.pool,))
    f = job.features
    for c in ("SRCROW", "SITE"):
        if c not in f.columns:
            raise MlError("The feature table has no %s column." % c)
    img = list(job.image_features) if job.image_features is not None else [c for c in f.columns
                                                                         if c not in ("SRCROW", "SITE")]
    if not img:
        raise MlError("No image feature to correlate.")
    csvf = [str(c) for c in job.csv_features]
    lost = [c for c in csvf if c not in job.csv.columns] + ([] if "SRCROW" in job.csv.columns else ["SRCROW"])
    if lost:
        raise MlError("The csv rows lack the columns %s." % ", ".join(lost))
    keys = np.asarray(f["SRCROW"])
    csv = job.csv.drop_duplicates("SRCROW", keep=False)
    if len(csv) != len(job.csv):
        raise MlError("The csv rows hold one SRCROW more than once.")
    B = csv.set_index("SRCROW").reindex(keys)[csvf].to_numpy(dtype=np.float64) if csvf else np.zeros((len(f), 0))
    tem_rows = tem_left = 0
    rule = "No TEM was given."
    has_tem = job.tem is not None
    if has_tem:
        if job.tem_validated is None:
            raise MlError("TEM is correlated only on rows no model is validated on: pass tem_validated (the rows a "
                          "model is validated on; all False for none).")
        val = np.asarray(job.tem_validated, dtype=bool).ravel()
        if len(val) != len(f):
            raise MlError("tem_validated has %d flags for %d rows." % (len(val), len(f)))
        t = pd.Series(job.tem)
        if t.index.has_duplicates:
            raise MlError("TEM is given twice for one SRCROW.")
        tv = t.reindex(keys).to_numpy(dtype=np.float64)
        has = np.isfinite(tv)
        tem_left = int((has & val).sum())
        tv = np.where(val, np.nan, tv)
        tem_rows = int(np.isfinite(tv).sum())
        B = np.column_stack([B, tv])
        rule = ("TEM correlations use %d aligned rows; %d aligned rows a model is validated on are left out."
                % (tem_rows, tem_left))
    A = f[img].to_numpy(dtype=np.float64)
    fi, fb = A.shape[1], B.shape[1]
    groups = np.asarray(f["SITE"]) if job.pool == "site" else np.zeros(len(f), dtype=np.int64)
    uniq, g = np.unique(groups, return_inverse=True)
    sab = np.zeros((fi, fb))
    saa = np.zeros((fi, fb))
    sbb = np.zeros((fi, fb))
    nn = np.zeros((fi, fb))
    ns = np.zeros((fi, fb))
    shuffles = max(1, int(job.shuffles))
    null = np.zeros((shuffles, fi, fb))
    rng = np.random.RandomState(int(job.seed))
    for gi in range(len(uniq)):                        # a loop over sites
        if cancel is not None and cancel():
            raise Cancelled("The correlation table was cancelled.")
        rows = np.flatnonzero(g == gi)
        za, oka, va = _zs(A[rows])
        zb, okb, vb = _zs(B[rows])
        if not (va.any() and vb.any()):
            continue
        fa, fbm = oka.astype(np.float64), okb.astype(np.float64)
        sab += za.T @ zb
        saa += (za * za).T @ fbm
        sbb += fa.T @ (zb * zb)
        nn += fa.T @ fbm
        ns += (va[:, None] & vb[None, :])
        perm = np.argsort(rng.random_sample((shuffles, len(rows))), axis=1)
        zat = za.T
        for k in range(0, shuffles, _SHUFFLE_CHUNK):   # chunks of shuffles (memory)
            null[k:k + _SHUFFLE_CHUNK] += np.matmul(zat[None, :, :], zb[perm[k:k + _SHUFFLE_CHUNK]])
        if progress is not None:
            progress((gi + 1) / float(len(uniq)), "site %s" % (uniq[gi],))
    with np.errstate(invalid="ignore", divide="ignore"):
        good = (saa > 0) & (sbb > 0) & (nn >= MIN_POSITIONS)
        den = np.sqrt(np.where(good, saa * sbb, 1.0))
        r = np.where(good, sab / den, np.nan)
        nr = np.where(good[None, :, :], np.abs(null) / den[None, :, :], np.nan)
    cell_chance = np.full((fi, fb), np.nan)
    if good.any():
        cell_chance[good] = np.percentile(nr[:, good], CHANCE_PCT, axis=0)
    ncsv = len(csvf)

    def table_chance(part):
        m = nr[:, :, part]
        if not np.isfinite(m).any():
            return float("nan")
        best = np.where(np.isfinite(m), m, -1.0).reshape(shuffles, -1).max(axis=1)
        return float(np.percentile(best, CHANCE_PCT))

    ch_csv = table_chance(slice(0, ncsv)) if ncsv else float("nan")
    ch_tem = table_chance(slice(ncsv, ncsv + 1)) if has_tem else float("nan")
    names = csvf + (["TEM"] if has_tem else [])
    against = ["csv"] * ncsv + (["TEM"] if has_tem else [])
    lim = np.array([ch_csv] * ncsv + ([ch_tem] if has_tem else []))
    ii, jj = np.meshgrid(np.arange(fi), np.arange(fb), indexing="ij")
    ii, jj = ii.ravel(), jj.ravel()
    rv = r[ii, jj]
    with np.errstate(invalid="ignore"):
        above = np.abs(rv) > lim[jj]
    table = pd.DataFrame({"image_feature": np.array(img, dtype=object)[ii], "against": np.array(against)[jj],
                          "feature": np.array(names, dtype=object)[jj], "r": rv, "n": nn[ii, jj].astype(np.int64),
                          "n_sites": ns[ii, jj].astype(np.int64), "chance": cell_chance[ii, jj],
                          "above": np.where(np.isfinite(rv), above, False)})
    table["_abs"] = np.abs(table["r"]).fillna(-1.0)
    table["_ord"] = np.arange(len(table)) // max(fb, 1)
    table = table.sort_values(["_ord", "_abs"], ascending=[True, False], kind="mergesort")
    table = table.drop(columns=["_abs", "_ord"]).reset_index(drop=True)
    how = "standardised within each of %d sites" % len(uniq) if job.pool == "site" else "over all positions"
    words = ["%d image features against %d csv features%s, %s; a cell must beat the table's chance %.2f (the "
             "largest |r| of the table on values shuffled among the positions of each site, %d shuffles, 95th "
             "percentile)." % (fi, ncsv, " and TEM" if has_tem else "", how, ch_csv, shuffles)]
    if has_tem:
        words.append(rule + " TEM chance %.2f." % ch_tem)
    top = table[table["above"]].copy()
    top["_a"] = np.abs(top["r"])
    for _i, row in top.sort_values("_a", ascending=False).head(5).iterrows():
        words.append("%s with %s: r %+.2f over %d positions of %d sites" % (row["image_feature"], row["feature"],
                                                                           row["r"], row["n"], row["n_sites"]))
    if not len(top):
        words.append("No image feature beats the table's chance.")
    return CorrelationTable(table, ch_csv, ch_tem, tem_rows, tem_left, job.pool, shuffles, rule, words)
