"""A placement is proved by a number before any feature is taken from it (decision D-51; plan item W8-ml-placement-score).

Many csv features are gray-level quantities measured on these same images (the `GLR_*`), so the mean gray level of a
small ROI at a rightly placed position follows such a feature from position to position, and a wrong placement (a
pitch off, a flip, a turn, another scale) loses it. Three answers, each a job in the process pool:

- **The score** (`placement_score`): the correlation between the ROI mean at each position (a box of about a fifth
  of the smaller pitch, centred on the refined point of D-53, where `found`) and the check feature, per site and
  pooled over the sites of a csv and care area, with its chance level: the same with the values shuffled among the
  positions of each site (seeded, SHUFFLES times), its 95th percentile of |r|. The check feature may be given; else
  the one with the highest |r| is proposed (among the `GLR_*` when any is given) and its chance is that of the best
  of those candidates under the same shuffles, so picking the best is no evidence by itself. Per site: its r, its
  own chance, and its shift (the median of refined point minus the placement's own point) and whether it sits apart
  from the other sites.
- **The offset map** (`offset_map`), with the refinement off (it asks about the placement): the score for every
  offset in a window of a few pitches around the placement at a step below the pitch, for the eight turns and flips.
  One clear peak says the placement is the only one that fits; peaks one pitch apart within NEIGHBOUR_GAP say the
  feature cannot tell neighbours apart, and the words say so instead of choosing. Among the four ways that keep the
  csv's axes on the image's axes as the placement has them (a flip, a turn of 180 or both), the map decides the one
  an even grid leaves open to the comb fit (`profiles.pin`), with its margin, or says "undecided" and why.
- **ROI means** (`box_means`, `roi_means`): one summed-area table per image gives the mean of the box centred on
  every pixel; a point between pixels reads the four around it bilinearly (any ROI mean in constant time).

Gray levels: a SEM file has its own gain and offset, so by default (`norm='site'`) the ROI means and the feature are
standardised within each site and the pooled r is the position-weighted mean of the sites' r; `norm='raw'` pools the
values as read (raw gray levels jump between files and score lower). A missing feature value counts as its site's
mean. Pixels: (col, row) of pixel centres, (0, 0) the centre of the top-left pixel, as in profiles and refine.

semlab.data is not imported: the placement arithmetic (`profiles.arithmetic_of(semlab.data.placement)`) comes in as
an argument, as in profiles. numpy only."""
import math
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np

from .errors import Cancelled, MlError
from .lazyimg import image_of

ROI_FRAC = 0.1              # the ROI box's half width as a share of the smaller pitch: (2 h + 1)^2 pixels
SHUFFLES = 1000             # shuffles of the values among the positions for the chance level
CHANCE_PCT = 95.0           # the chance level: this percentile of |r| over the shuffles
MIN_POSITIONS = 3           # a site with fewer positions read has no r
APART_PX = 2.0              # a site sits apart when its shift is this far (px) from the other sites' ...
APART_PITCH = 0.05          # ... or this share of the smaller pitch, whichever is larger
MAP_WINDOW = 2.0            # the offset map reaches this many pitches each way
MAP_STEPS = 8               # offsets per pitch (the step is the pitch over this)
MAP_MIN_SHARE = 0.75        # an offset that leaves fewer than this share of a site's positions on the image skips the
                            # site, and of all positions has no score (few positions give large |r| by chance)
MAP_SHUFFLES = 100          # shuffles of the values for the map's chance (the largest |r| of a search)
PEAK_SHARE = 0.9            # the peak's centre: the cells around it that reach this share of it
NEIGHBOUR_GAP = 0.2         # a peak one pitch away within this of the best: cannot tell neighbours apart
WAY_GAP = 0.2               # another turn or flip within this of the best: not told apart
NORMS = ("site", "raw")
WAYS = ((0.0, "none"), (90.0, "none"), (180.0, "none"), (270.0, "none"),
        (0.0, "x"), (90.0, "x"), (180.0, "x"), (270.0, "x"))
_VAR_REL = 1e-12            # a variance from sums below this share of the raw sum of squares is 0 (R-81)
CHUNK = 64                  # offsets of the map read at once (memory: positions x CHUNK x 8 bytes, a few times)


# ------------------------------------------------------------------------------------------------ ROI means

def roi_half_of(pitch_px: Sequence[float], frac: float = ROI_FRAC) -> int:
    """The ROI box's half width in pixels: `frac` of the smaller pitch, at least 1."""
    p = min(float(v) for v in pitch_px)
    if not p > 0:
        raise MlError("A pitch of more than 0 pixels is needed for the ROI, not %r." % (tuple(pitch_px),))
    return max(1, int(round(float(frac) * p)))


def _sat(a: np.ndarray) -> np.ndarray:
    """The summed-area table ((rows + 1) x (cols + 1), float64, a zero row and column first) of a 2-D array. numpy's
    cumsum down the rows of a C-ordered array is about 5x slower than along them (60 ms against 13 on 2048 px), so
    the rows are summed along, then added down one row at a time (a loop over image rows, each a vector add)."""
    rows, cols = a.shape
    s = np.zeros((rows + 1, cols + 1))
    np.cumsum(a, axis=1, dtype=np.float64, out=s[1:, 1:])
    for r in range(2, rows + 1):                       # a loop over image rows
        np.add(s[r], s[r - 1], out=s[r])
    return s


def box_means(image, half: int) -> np.ndarray:
    """The mean of the (2 half + 1)^2 box centred on every pixel (float64, the image's shape), from one summed-area
    table; NaN where the box leaves the image or holds a NaN."""
    a = np.asarray(image, dtype=np.float64)
    if a.ndim != 2:
        raise MlError("An image is 2-D, not of shape %s." % (a.shape,))
    h = int(half)
    if h < 0:
        raise MlError("A ROI half width is 0 or more pixels, not %r." % (half,))
    rows, cols = a.shape
    out = np.full((rows, cols), np.nan)
    k = 2 * h + 1
    if rows < k or cols < k:
        return out
    bad = ~np.isfinite(a)
    any_bad = bool(bad.any())
    s = _sat(np.where(bad, 0.0, a) if any_bad else a)
    box = s[k:, k:] - s[:-k, k:] - s[k:, :-k] + s[:-k, :-k]
    out[h:rows - h, h:cols - h] = box / float(k * k)
    if any_bad:
        nb = _sat(bad.astype(np.float64))
        nbox = nb[k:, k:] - nb[:-k, k:] - nb[k:, :-k] + nb[:-k, :-k]
        out[h:rows - h, h:cols - h][nbox > 0.5] = np.nan
    return out


def _framed(boxed: np.ndarray) -> np.ndarray:
    """A box-mean image (float32) in a frame of NaN two pixels wide: `_read` then needs no mask (a point off the
    image reads the frame)."""
    rows, cols = boxed.shape
    out = np.full((rows + 4, cols + 4), np.nan, dtype=np.float32)
    out[2:-2, 2:-2] = boxed
    return out


def _read(framed: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Bilinear reading of a framed box-mean image at (x, y) = (col, row) of the image (finite); NaN off the image
    or where a neighbour is NaN (the frame, a box leaving the image)."""
    rows, cols = framed.shape
    xs = np.clip(x + 2.0, 0.0, cols - 1.001)
    ys = np.clip(y + 2.0, 0.0, rows - 1.001)
    x0 = xs.astype(np.int64)
    y0 = ys.astype(np.int64)
    fx = (xs - x0).astype(np.float32)
    fy = (ys - y0).astype(np.float32)
    flat = framed.ravel()
    i = y0 * cols + x0
    top = flat[i] + (flat[i + 1] - flat[i]) * fx
    bot = flat[i + cols] + (flat[i + cols + 1] - flat[i + cols]) * fx
    return top + (bot - top) * fy


def _sat_read(s: np.ndarray, half: int, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """The box mean at whole pixels (col x, row y; arrays of int) from a summed-area table; NaN where the box leaves
    the image."""
    rows, cols = s.shape[0] - 1, s.shape[1] - 1
    k = 2 * half + 1
    ok = (x >= half) & (y >= half) & (x < cols - half) & (y < rows - half)
    x0 = np.where(ok, x - half, 0)
    y0 = np.where(ok, y - half, 0)
    v = (s[y0 + k, x0 + k] - s[y0, x0 + k] - s[y0 + k, x0] + s[y0, x0]) / float(k * k)
    return np.where(ok, v, np.nan)


def roi_means(image, points, half: int) -> np.ndarray:
    """The mean of the (2 half + 1)^2 box centred on each point (n x 2: col, row; between pixels, bilinear from the
    four boxes around it, each read in constant time from one summed-area table of the image); NaN where a box leaves
    the image or holds a NaN."""
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    a = np.asarray(image, dtype=np.float64)
    if a.ndim != 2:
        raise MlError("An image is 2-D, not of shape %s." % (a.shape,))
    bad = ~np.isfinite(a)
    any_bad = bool(bad.any())
    s = _sat(np.where(bad, 0.0, a) if any_bad else a)
    nb = _sat(bad.astype(np.float64)) if any_bad else None
    out = np.full(len(pts), np.nan)
    ok = np.isfinite(pts).all(axis=1)
    if not ok.any():
        return out
    x, y = pts[ok, 0], pts[ok, 1]
    x0, y0 = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - x0, y - y0
    acc = np.zeros(len(x))
    for ddx, ddy, wgt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy),
                          (1, 1, fx * fy)):           # the four boxes around a point
        v = _sat_read(s, int(half), x0 + ddx, y0 + ddy)
        if nb is not None:
            # the share of NaN pixels in the box: one of (2 half + 1)^2 is enough
            v = np.where(_sat_read(nb, int(half), x0 + ddx, y0 + ddy) > 0.5 / (2 * int(half) + 1) ** 2, np.nan, v)
        acc += v * wgt                                 # a NaN neighbour (off the image) gives NaN, as in _read
    out[ok] = acc
    return out


# ----------------------------------------------------------------------------------------------- the score

@dataclass(frozen=True)
class ScoreSite:
    """One site for `placement_score`: `image` (2-D, the channel, data bar cut off; the same pixels as the points),
    `points_px` (n x 2: where the ROIs are read, the refined points `RefinedSite.refined_px`), `values` (n x F: the
    features of the positions, in the job's `features` order), `found` (n bools: False leaves a position out, a
    wiped or unmatched structure; None: all), `base_px` (n x 2: the placement's own points of the positions without
    the site's own offset, for the site's shift; None: no shift), `keys` (n ids of the positions, e.g. SRCROW, for the
    caller; the per-site result keeps the order given, so `SiteScore.roi_mean[i]` is the position of `keys[i]`)."""
    site: int
    image: np.ndarray
    points_px: np.ndarray
    values: np.ndarray
    found: Optional[np.ndarray] = None
    base_px: Optional[np.ndarray] = None
    keys: Optional[np.ndarray] = None


@dataclass(frozen=True)
class ScoreJob:
    """`placement_score`'s request: the `sites` of one csv, care area and channel; `features` (the F names of the
    values' columns); `pitch_px` (along the image's x, along its y); `check` (a feature's name; None: proposed);
    `roi_half_px` (None: `roi_half_of(pitch_px)`); `norm` ('site' | 'raw'); `shuffles`, `seed`; `channel`."""
    sites: List[ScoreSite]
    features: List[str]
    pitch_px: Tuple[float, float]
    check: Optional[str] = None
    roi_half_px: Optional[int] = None
    norm: str = "site"
    shuffles: int = SHUFFLES
    seed: int = 0
    channel: str = ""


@dataclass(frozen=True)
class FeatureScore:
    """One feature at the placement: `r` (pooled, signed), `n` (positions with a value)."""
    name: str
    r: float
    n: int


@dataclass(frozen=True)
class SiteScore:
    """One site: `n` positions read, `r` of the check feature (signed; NaN under MIN_POSITIONS or flat), `chance` (its
    95th percentile of |r| over the shuffles), `low` (|r| not above its chance), `shift_px` (median of refined minus
    the placement's own point over the positions read; NaN without base_px), `apart` (the shift is APART from the
    other sites' median), `words`; per position (the order given): `roi_mean` (the ROI's mean gray level as the file
    holds it; NaN where not read), `read` (True: found and its box on the image)."""
    site: int
    n: int
    r: float
    chance: float
    low: bool
    shift_px: Tuple[float, float]
    apart: bool
    words: str
    roi_mean: Optional[np.ndarray] = None
    read: Optional[np.ndarray] = None


@dataclass(frozen=True)
class PlacementScore:
    """`placement_score`'s answer: `check` (the feature scored), `proposed` (True: chosen as the highest), `r` (pooled,
    signed), `score` (|r|), `chance` (95th percentile of |r| over the shuffles; of the best candidate when proposed),
    `chance_p99`, `above` (score above chance), `n` (positions read), `n_left_out` (not found or off the image),
    `roi_half_px`, `norm`, `shuffles`, `ranking` (every feature by |r|, highest first), `sites` (per site, the order
    asked), `shift_px` (the sites' median shift), `apart` (the sites that sit apart), `low` (the sites not above their
    chance), `channel`, `words` (the tab's sentences: the score line, then one line per site)."""
    check: str
    proposed: bool
    r: float
    score: float
    chance: float
    chance_p99: float
    above: bool
    n: int
    n_left_out: int
    roi_half_px: int
    norm: str
    shuffles: int
    ranking: List[FeatureScore]
    sites: List[SiteScore]
    shift_px: Tuple[float, float]
    apart: List[int]
    low: List[int]
    channel: str
    words: List[str]


def _standardise(v: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Columns of v (n x F) less their mean over finite entries, over their spread; NaN -> 0 (the mean), a flat column
    all 0. Returns (z, count of finite per column)."""
    ok = np.isfinite(v)
    cnt = ok.sum(axis=0)
    v0 = np.where(ok, v, 0.0)
    mean = v0.sum(axis=0) / np.maximum(cnt, 1)
    d = np.where(ok, v - mean, 0.0)
    ss = (d * d).sum(axis=0)
    raw = (v0 * v0).sum(axis=0)
    flat = ~(ss > _VAR_REL * np.maximum(raw, 1e-300))
    sd = np.sqrt(np.where(flat, 1.0, ss / np.maximum(cnt, 1)))
    z = np.where(flat[None, :], 0.0, d / sd)
    return z, np.where(flat, 0, cnt)


def _groups(job: ScoreJob, half: int):
    """Per site (or one group under 'raw'): (a: ROI means standardised, n_g; B: features standardised, n_g x F; the
    positions' index in the site; site index), the ROI means of every position, and the counts left out."""
    nf = len(job.features)
    reads = []
    left = 0
    for s in job.sites:                                # a loop over sites (images)
        pts = np.asarray(s.points_px, dtype=np.float64).reshape(-1, 2)
        vals = np.asarray(s.values, dtype=np.float64).reshape(len(pts), -1) if len(pts) else np.zeros((0, nf))
        if vals.shape[1] != nf:
            raise MlError("Site %d: %d value columns for %d features." % (int(s.site), vals.shape[1], nf))
        use = np.ones(len(pts), dtype=bool) if s.found is None else np.asarray(s.found, dtype=bool).copy()
        if len(use) != len(pts):
            raise MlError("Site %d: %d found flags for %d points." % (int(s.site), len(use), len(pts)))
        use &= np.isfinite(pts).all(axis=1)
        m = np.full(len(pts), np.nan)
        if use.any():
            m[use] = roi_means(image_of(s.image), pts[use], half)
        use &= np.isfinite(m)
        left += len(pts) - int(use.sum())
        reads.append((m, vals, use))
    groups = []
    if job.norm == "site":
        for i, (m, vals, use) in enumerate(reads):
            idx = np.flatnonzero(use)
            if len(idx) < MIN_POSITIONS:
                groups.append((np.zeros(len(idx)), np.zeros((len(idx), nf)), idx, i, 0, np.zeros(nf, dtype=int)))
                continue
            a, na = _standardise(m[idx, None])
            b, nb = _standardise(vals[idx])
            groups.append((a[:, 0], b, idx, i, int(na[0]), nb if na[0] else np.zeros(nf, dtype=int)))
    else:
        ms = np.concatenate([m[u] for m, _v, u in reads])
        vs = np.vstack([v[u] for _m, v, u in reads])
        a, na = _standardise(ms[:, None])
        b, nb = _standardise(vs)
        groups.append((a[:, 0], b, np.arange(len(ms)), -1, int(na[0]), nb if na[0] else np.zeros(nf, dtype=int)))
    return groups, reads, left


def _pct(v: np.ndarray, q: float) -> float:
    v = v[np.isfinite(v)]
    return float(np.percentile(v, q)) if len(v) else float("nan")


def _site_words(site: int, n: int, r: float, chance: float, shift, apart: bool, common) -> str:
    w = "site %d: " % site
    if r == r:
        w += "r %+.2f over %d positions (chance %.2f)%s" % (r, n, chance, "" if abs(r) > chance else
                                                             " - not above chance")
    else:
        w += "no r (%d positions read)" % n
    if shift[0] == shift[0]:
        w += "; shift (%+.1f, %+.1f) px" % (shift[0], shift[1])
        if apart:
            w += " - sits apart from the others (%+.1f, %+.1f)" % (common[0], common[1])
    return w


def placement_score(job: ScoreJob, cancel=None, progress=None) -> PlacementScore:
    """[process] The placement score of one csv, care area and channel (the module says how). `cancel`, `progress`:
    plain callables (cancel() True stops with Cancelled; progress(fraction, text))."""
    if job.norm not in NORMS:
        raise MlError("A norm is one of %s, not %r." % (", ".join(NORMS), job.norm))
    names = [str(f) for f in job.features]
    if not names:
        raise MlError("No feature to score the placement with.")
    if job.check is not None and job.check not in names:
        raise MlError("The check feature %r is not among the features given." % (job.check,))
    half = roi_half_of(job.pitch_px) if job.roi_half_px is None else int(job.roi_half_px)
    groups, reads, left = _groups(job, half)
    if cancel is not None and cancel():
        raise Cancelled("The placement score was cancelled.")
    nf = len(names)
    # observed: pooled r per feature = sum(a b) / sqrt(sum a^2 sum b^2) over the groups
    # (a site where a feature is flat or the ROI means are flat adds to neither side's count for that feature)
    sab = np.zeros(nf)
    saa = np.zeros(nf)
    sbb = np.zeros(nf)
    for a, b, _idx, _i, na, nb in groups:              # a loop over sites
        sab += a @ b
        saa += float(na) * (nb > 0)
        sbb += nb.astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        r_all = np.where((saa > 0) & (sbb > 0), sab / np.sqrt(saa * np.maximum(sbb, 1)), np.nan)
    n_all = [int(sum(int(nb[j]) for _a, _b, _x, _i, na, nb in groups if na)) for j in range(nf)]
    ranking = sorted((FeatureScore(n, float(r), c) for n, r, c in zip(names, r_all, n_all)),
                     key=lambda f: (-(abs(f.r) if f.r == f.r else -1.0), f.name))
    if job.check is None:
        glr = [j for j, n in enumerate(names) if n.upper().startswith("GLR_")]
        cand = glr or list(range(nf))
        absr = np.abs(np.where(np.isfinite(r_all[cand]), r_all[cand], -1.0))
        c = cand[int(np.argmax(absr))]
        proposed = True
    else:
        c = names.index(job.check)
        cand = [c]
        proposed = False
    # chance: the ROI means shuffled among the positions of each group (the same as shuffling the values), every
    # candidate under the same shuffles; the best candidate's |r| when the check is proposed
    rng = np.random.RandomState(int(job.seed))
    shuffles = max(1, int(job.shuffles))
    null = np.zeros((shuffles, len(cand)))
    site_null = {}
    for gi, (a, b, _idx, i, na, nb) in enumerate(groups):   # a loop over sites
        if not na or len(a) < 2:
            continue
        perm = np.argsort(rng.random_sample((shuffles, len(a))), axis=1)
        ap = a[perm]                                    # shuffles x n
        part = ap @ b[:, cand]                          # shuffles x candidates
        null += part
        if job.norm == "site":
            pos = cand.index(c)
            den = math.sqrt(float(na) * max(float(nb[c]), 1.0))
            site_null[i] = part[:, pos] / den if nb[c] > 0 else np.full(shuffles, np.nan)
        if progress is not None:
            progress((gi + 1) / float(len(groups)), "shuffles of site %d" % (i + 1))
    with np.errstate(invalid="ignore", divide="ignore"):
        null = null / np.sqrt(saa[cand] * np.maximum(sbb[cand], 1))[None, :]
    best_null = np.nanmax(np.abs(null), axis=1) if null.size else np.array([np.nan])
    chance = _pct(best_null, CHANCE_PCT)
    chance99 = _pct(best_null, 99.0)
    r = float(r_all[c])
    score = abs(r) if r == r else float("nan")
    # per site
    base_shift = []
    per = []
    for i, (s, (m, vals, use)) in enumerate(zip(job.sites, reads)):    # a loop over sites
        idx = np.flatnonzero(use)
        rs, ch = float("nan"), float("nan")
        if job.norm == "site":
            g = groups[i]
            if g[4] and g[5][c] > 0:
                rs = float(g[0] @ g[1][:, c]) / math.sqrt(float(g[4]) * float(g[5][c]))
                ch = _pct(np.abs(site_null.get(i, np.array([np.nan]))), CHANCE_PCT)
        else:
            if len(idx) >= MIN_POSITIONS:
                a1, na1 = _standardise(m[idx, None])
                b1, nb1 = _standardise(vals[idx][:, [c]])
                if na1[0] and nb1[0]:
                    rs = float(a1[:, 0] @ b1[:, 0]) / math.sqrt(float(na1[0]) * float(nb1[0]))
                    perm = np.argsort(rng.random_sample((shuffles, len(idx))), axis=1)
                    ch = _pct(np.abs(a1[perm, 0] @ b1[:, 0]) / math.sqrt(float(na1[0]) * float(nb1[0])), CHANCE_PCT)
        shift = (float("nan"), float("nan"))
        if s.base_px is not None and len(idx):
            pts = np.asarray(s.points_px, dtype=np.float64).reshape(-1, 2)
            base = np.asarray(s.base_px, dtype=np.float64).reshape(-1, 2)
            if len(base) != len(pts):
                raise MlError("Site %d: %d base points for %d points." % (int(s.site), len(base), len(pts)))
            d = (pts - base)[idx]
            d = d[np.isfinite(d).all(axis=1)]
            if len(d):
                shift = (float(np.median(d[:, 0])), float(np.median(d[:, 1])))
        base_shift.append(shift)
        per.append((int(s.site), len(idx), rs, ch))
    sh = np.array(base_shift, dtype=np.float64).reshape(-1, 2)
    okd = np.isfinite(sh).all(axis=1)
    common = (float(np.median(sh[okd, 0])), float(np.median(sh[okd, 1]))) if okd.any() else (float("nan"),) * 2
    tol = max(APART_PX, APART_PITCH * min(float(v) for v in job.pitch_px))
    sites, apart, low = [], [], []
    for (site, n, rs, ch), shift, ok, (m_, _v, u_) in zip(per, base_shift, okd, reads):
        ap = bool(ok and okd.sum() >= 2 and math.hypot(shift[0] - common[0], shift[1] - common[1]) > tol)
        lo = bool(not (abs(rs) > ch)) if rs == rs and ch == ch else bool(rs != rs)
        if ap:
            apart.append(site)
        if lo:
            low.append(site)
        sites.append(SiteScore(site, n, rs, ch, lo, shift, ap, _site_words(site, n, rs, ch, shift, ap, common),
                               np.where(u_, m_, np.nan), u_.copy()))
    n_read = int(sum(len(np.flatnonzero(u)) for _m, _v, u in reads))
    above = bool(score == score and chance == chance and score > chance)
    if proposed:
        how = "proposed: the highest |r| of %d %sfeatures" % (len(cand), "GLR " if glr else "")
    else:
        how = "given"
    head = ("%s (%s): r %+.2f over %d positions of %d sites, chance %.2f (%d shuffles, 95th percentile%s)"
            % (names[c], how, r, n_read, len(job.sites), chance, shuffles,
               " of the best candidate" if proposed and len(cand) > 1 else ""))
    if left:
        head += "; %d positions left out (not found or off the image)" % left
    head += (": the placement holds" if above else ": not above chance, the placement is not proved by it") + "."
    words = [head] + [s.words for s in sites]
    if apart:
        words.append("Sites apart: %s (each may keep its own offset)." % ", ".join(str(v) for v in apart))
    return PlacementScore(names[c], proposed, r, score, chance, chance99, above, n_read, int(left), half, job.norm,
                          shuffles, ranking, sites, common, apart, low, job.channel, words)


# ------------------------------------------------------------------------------------------- the offset map

@dataclass(frozen=True)
class MapSite:
    """One site for `offset_map`: `image`; `positions` (n x 2 csv units, every position of the site in the care
    area); `values` (n: the feature mapped); `site_offset` (its own offset in pixels, `Workspace.site_offsets`; None:
    none); `found` (n bools: False leaves a position out; None: all); `centre` (the site's reference point in csv
    units; None: `arith.site_centre(positions)`)."""
    site: int
    image: np.ndarray
    positions: np.ndarray
    values: np.ndarray
    site_offset: Optional[Tuple[float, float]] = None
    found: Optional[np.ndarray] = None
    centre: Optional[Tuple[float, float]] = None


@dataclass(frozen=True)
class OffsetMapJob:
    """`offset_map`'s request: `sites`; `placement` (arith.Placement, the one asked about); `image_size` (width,
    height of the file); `arith` (`profiles.arithmetic_of(semlab.data.placement)`); `pitch_px` (along the image's x and
    y); `feature` (its name, for the words); `window` (pitches each way), `steps` (offsets per pitch); `roi_half_px`,
    `norm`, `shuffles`, `seed`, `channel` as the score's."""
    sites: List[MapSite]
    placement: Any
    image_size: Tuple[int, int]
    arith: Any
    pitch_px: Tuple[float, float]
    feature: str = ""
    window: float = MAP_WINDOW
    steps: int = MAP_STEPS
    roi_half_px: Optional[int] = None
    norm: str = "site"
    shuffles: int = SHUFFLES
    seed: int = 0
    channel: str = ""
    map_shuffles: int = MAP_SHUFFLES


@dataclass(frozen=True)
class OffsetMap:
    """`offset_map`'s answer. The map: `r` (8 x ny x nx, the pooled r, signed; NaN where too few positions stay on
    the image), one picture per way of `ways` ((rotation, flip) with flip 'none' or 'x'; `own` is the placement's),
    columns at `dx` (nx pixels added to offset_x), rows at `dy` (ny, to offset_y); `step_px` (x, y).
    The peak: `peak_way` (index), `peak_dx`, `peak_dy`, `peak_r` (the best cell); `peak_centre_px` (dx, dy: the
    |r|-weighted middle of the peak's cells within half a pitch that reach PEAK_SHARE of it, to a fraction of a step);
    `peak_placement` (rotation, flip, offset_x, offset_y of the best cell); `neighbour_r` (the best |r| one pitch away
    from the peak in its way), `other_way_r` (the best |r| of another way); `chance` (of one placement: at the peak's
    points, 95th percentile of |r| over the shuffles); `map_chance` (of the search: 95th percentile over
    `map_shuffles` shuffles of the values of the largest |r| anywhere on the map; a feature that knows nothing
    reaches it by searching 8 ways x the offsets, so the peak is judged against it).
    The reading: `clear` (one peak: above the map's chance, NEIGHBOUR_GAP over the neighbours and WAY_GAP over the
    other ways),
    `cannot_tell` (a neighbour within NEIGHBOUR_GAP), `flip_decided` (True: among the four ways with the placement's
    axes one leads by WAY_GAP and is above chance), `flip` ((rotation, flip) decided, else the placement's),
    `flip_margin` (the lead over the second of the four), `flip_words`, `words` (the tab's sentences)."""
    feature: str
    ways: List[Tuple[float, str]]
    own: int
    dx: np.ndarray
    dy: np.ndarray
    step_px: Tuple[float, float]
    r: np.ndarray
    peak_way: int
    peak_dx: float
    peak_dy: float
    peak_r: float
    peak_centre_px: Tuple[float, float]
    peak_placement: Tuple[float, str, float, float]
    neighbour_r: float
    other_way_r: float
    chance: float
    map_chance: float
    map_shuffles: int
    clear: bool
    cannot_tell: bool
    flip_decided: bool
    flip: Tuple[float, str]
    flip_margin: float
    flip_words: str
    words: List[str]


def _ways_of(placement) -> Tuple[List[Tuple[float, str]], int]:
    """The eight turns and flips around a placement (its rotation plus 0, 90, 180, 270; flip 'none' or 'x'; a flip
    'y' is flip 'x' turned by 180) and the index of its own."""
    rot = float(placement.rotation)
    fl = str(placement.flip)
    if fl == "y":
        rot, fl = rot + 180.0, "x"
    base = rot % 90.0
    ways = [((base + q) % 360.0, f) for f in ("none", "x") for q in (0.0, 90.0, 180.0, 270.0)]
    own = min(range(8), key=lambda i: (ways[i][1] != fl, abs(((ways[i][0] - rot) + 180.0) % 360.0 - 180.0)))
    return ways, own


def _same_axes(ways: List[Tuple[float, str]], own: int) -> List[int]:
    """The four ways that keep the csv's axes on the image's axes as `own` does: itself, flipped, turned 180, both."""
    r0 = ways[own][0]
    return [i for i, (r, _f) in enumerate(ways) if abs(((r - r0) % 180.0 + 90.0) % 180.0 - 90.0) < 1e-6]


def _r_of(sv, sf, sff, sm, smm, sfm, need):
    """r from masked sums (any shapes that broadcast), and where it stands (enough positions, neither side flat)."""
    with np.errstate(invalid="ignore", divide="ignore"):
        n = np.maximum(sv, 1)
        cov = sfm - sf * sm / n
        vf = sff - sf * sf / n
        vm = smm - sm * sm / n
        good = (sv >= need) & (vf > _VAR_REL * sff) & (vm > _VAR_REL * smm)
        return np.where(good, cov / np.sqrt(np.where(good, vf * vm, 1.0)), 0.0), good


def _map_way(boxeds, pts0, vals, uses, offsets, norm, perms, cancel) -> Tuple[np.ndarray, np.ndarray]:
    """Pooled r of one way at every offset (K x 2 pixels), from masked sums per site (an offset that moves positions
    off the image scores on those left), and per shuffle (`perms`: per site S x n_u indices of the values among its
    positions read) the largest |r| over these offsets. The ROI means are read once for the observed values and
    every shuffle."""
    k = len(offsets)
    out = np.full(k, np.nan)
    ns = len(perms[0]) if perms and perms[0] is not None else 0
    enough = MAP_MIN_SHARE * float(sum(int(u.sum()) for u in uses))
    null_max = np.zeros(ns)
    for c0 in range(0, k, CHUNK):                      # chunks of offsets
        if cancel is not None and cancel():
            raise Cancelled("The offset map was cancelled.")
        off = offsets[c0:c0 + CHUNK]
        kc = len(off)
        acc, tot = np.zeros(kc), np.zeros(kc)
        acc_p = np.zeros((ns, kc))
        raw = np.zeros((6, kc))
        raw_p = np.zeros((3, ns, kc))
        for bx, p, f, u, pm in zip(boxeds, pts0, vals, uses, perms):    # a loop over sites
            if not u.any():
                continue
            pu = p[u]
            m = _read(bx, pu[:, 0, None] + off[None, :, 0], pu[:, 1, None] + off[None, :, 1])   # n_u x kc, float32
            ff = f[u]
            v = np.isfinite(m)
            every = bool(v.all())
            if every:
                m0 = m
                sv = np.full(kc, float(len(ff)))
                sf, sff = np.full(kc, float(ff.sum())), np.full(kc, float((ff * ff).sum()))
            else:
                vf_ = v.astype(np.float32)
                m0 = np.where(v, m, np.float32(0.0))
                sv = vf_.sum(axis=0, dtype=np.float64)
                sf, sff = (ff @ vf_).astype(np.float64), ((ff * ff) @ vf_).astype(np.float64)
            m64 = m0.astype(np.float64)
            sm, smm, sfm = m64.sum(axis=0), (m64 * m64).sum(axis=0), ff @ m64
            if ns:
                fp = ff.astype(np.float32)[pm]                          # S x n_u
                sfmp = (fp @ m0).astype(np.float64)
                if every:
                    sfp, sffp = np.broadcast_to(sf, sfmp.shape), np.broadcast_to(sff, sfmp.shape)
                else:
                    sfp = (fp @ vf_).astype(np.float64)
                    sffp = ((fp * fp) @ vf_).astype(np.float64)
            if norm == "raw":
                raw += np.vstack([sv, sf, sff, sm, smm, sfm])
                if ns:
                    raw_p += np.stack([sfp, sffp, sfmp])
                continue
            need = max(MIN_POSITIONS, MAP_MIN_SHARE * len(ff))
            rs, good = _r_of(sv, sf, sff, sm, smm, sfm, need)
            acc += np.where(good, sv * rs, 0.0)
            tot += np.where(good, sv, 0.0)
            if ns:
                rp, gp = _r_of(sv[None, :], sfp, sffp, sm[None, :], smm[None, :], sfmp, need)
                acc_p += np.where(gp, sv[None, :] * rp, 0.0)
        if norm == "raw":
            sv, sf, sff, sm, smm, sfm = raw
            need = max(MIN_POSITIONS, enough)
            r, good = _r_of(sv, sf, sff, sm, smm, sfm, need)
            out[c0:c0 + kc] = np.where(good, r, np.nan)
            if ns:
                rp, gp = _r_of(sv[None, :], raw_p[0], raw_p[1], sm[None, :], smm[None, :], raw_p[2], need)
                null_max = np.maximum(null_max, np.where(gp, np.abs(rp), 0.0).max(axis=1))
        else:
            ok = (tot > 0) & (tot >= enough)
            with np.errstate(invalid="ignore", divide="ignore"):
                out[c0:c0 + kc] = np.where(ok, acc / np.where(ok, tot, 1.0), np.nan)
                if ns:
                    rp = np.where(ok[None, :], acc_p / np.where(ok, tot, 1.0)[None, :], 0.0)
                    null_max = np.maximum(null_max, np.abs(rp).max(axis=1))
    return out, null_max


def _local_max(a: np.ndarray, j: int, i: int, rad: int = 1) -> float:
    ny, nx = a.shape
    if not (0 <= j < ny and 0 <= i < nx):
        return float("nan")
    win = a[max(0, j - rad):j + rad + 1, max(0, i - rad):i + rad + 1]
    return float(np.nanmax(win)) if np.isfinite(win).any() else float("nan")


def _way_name(w: Tuple[float, str]) -> str:
    return "turn %g, flip %s" % (w[0], w[1])


def offset_map(job: OffsetMapJob, cancel=None, progress=None) -> OffsetMap:
    """[process] The offset map of one csv and care area (the module says how)."""
    if job.norm not in NORMS:
        raise MlError("A norm is one of %s, not %r." % (", ".join(NORMS), job.norm))
    steps = int(job.steps)
    if steps < 2:
        raise MlError("The map needs 2 or more offsets per pitch, not %r." % (job.steps,))
    px, py = float(job.pitch_px[0]), float(job.pitch_px[1])
    if not (px > 0 and py > 0):
        raise MlError("A pitch of more than 0 pixels each way is needed, not %r." % (tuple(job.pitch_px),))
    half = roi_half_of(job.pitch_px) if job.roi_half_px is None else int(job.roi_half_px)
    reach = int(math.ceil(float(job.window) * steps))
    sx, sy = px / steps, py / steps
    dx = np.arange(-reach, reach + 1) * sx
    dy = np.arange(-reach, reach + 1) * sy
    gx, gy = np.meshgrid(dx, dy)
    offsets = np.column_stack([gx.ravel(), gy.ravel()])
    ways, own = _ways_of(job.placement)
    arith = job.arith
    pl = job.placement
    w, h = int(job.image_size[0]), int(job.image_size[1])
    boxeds, vals, uses, xys, centres = [], [], [], [], []
    for s in job.sites:                                # a loop over sites (images)
        xy = np.asarray(s.positions, dtype=np.float64).reshape(-1, 2)
        v = np.asarray(s.values, dtype=np.float64).ravel()
        if len(v) != len(xy):
            raise MlError("Site %d: %d values for %d positions." % (int(s.site), len(v), len(xy)))
        u = np.isfinite(xy).all(axis=1) & np.isfinite(v)
        if s.found is not None:
            u &= np.asarray(s.found, dtype=bool)
        boxeds.append(_framed(box_means(image_of(s.image), half)))
        vals.append(v)
        uses.append(u)
        xys.append(xy)
        centres.append(tuple(s.centre) if s.centre is not None else tuple(arith.site_centre(xy[np.isfinite(xy).all(
            axis=1)])))
    # the values less their mean (per site; over all under 'raw'): r is the same, and the sums of the shuffles, made
    # in float32, keep their digits
    if job.norm == "raw":
        allv = np.concatenate([v[u] for v, u in zip(vals, uses)])
        mu = float(allv.mean()) if len(allv) else 0.0
        vals = [v - mu for v in vals]
    else:
        vals = [v - (float(v[u].mean()) if u.any() else 0.0) for v, u in zip(vals, uses)]
    maps = np.full((8, len(dy), len(dx)), np.nan)
    pts_of = []
    rng = np.random.RandomState(int(job.seed))
    nsh = max(0, int(job.map_shuffles))
    perms = [np.argsort(rng.random_sample((nsh, int(u.sum()))), axis=1) if nsh else None for u in uses]
    null_max = np.zeros(nsh)
    for wi, (rot, fl) in enumerate(ways):              # a loop over the eight ways
        p = arith.Placement(float(pl.scale_x), float(pl.scale_y), float(rot), fl, float(pl.offset_x),
                            float(pl.offset_y))
        pts0 = [np.asarray(arith.place(xy, p, (w, h), c, s.site_offset), dtype=np.float64)
                for xy, c, s in zip(xys, centres, job.sites)]
        pts_of.append(pts0)
        rmap, nm = _map_way(boxeds, pts0, vals, uses, offsets, job.norm, perms, cancel)
        maps[wi] = rmap.reshape(len(dy), len(dx))
        null_max = np.maximum(null_max, nm)
        if progress is not None:
            progress((wi + 1) / 8.0, "%s" % _way_name((rot, fl)))
    a = np.abs(maps)
    if not np.isfinite(a).any():
        raise MlError("No offset leaves enough positions on the image to score.")
    map_chance = _pct(null_max, CHANCE_PCT) if nsh else float("nan")
    flat = np.where(np.isfinite(a), a, -1.0)
    bw, bj, bi = np.unravel_index(int(np.argmax(flat)), flat.shape)
    best = float(a[bw, bj, bi])
    # the peak's centre: the |r|-weighted middle of its cells within half a pitch that reach PEAK_SHARE of it
    rad = steps // 2
    j0, i0 = max(0, bj - rad), max(0, bi - rad)
    win = a[bw, j0:bj + rad + 1, i0:bi + rad + 1]
    wt = np.where(np.isfinite(win) & (win >= PEAK_SHARE * best), win, 0.0)
    jj, ii = np.mgrid[j0:j0 + win.shape[0], i0:i0 + win.shape[1]]
    centre_px = (float((wt * dx[ii]).sum() / wt.sum()), float((wt * dy[jj]).sum() / wt.sum()))
    # one pitch away in the peak's way: the best within a step of each of the four neighbours
    nb = [_local_max(a[bw], bj, bi + d) for d in (-steps, steps)] + [_local_max(a[bw], bj + d, bi) for d in
                                                                     (-steps, steps)]
    nb_names = ["-x", "+x", "-y", "+y"]
    nbf = [v for v in nb if v == v]
    neighbour = max(nbf) if nbf else float("nan")
    which = nb_names[int(np.nanargmax(np.array([v if v == v else -1.0 for v in nb])))] if nbf else ""
    others = [float(np.nanmax(a[i])) for i in range(8) if i != bw and np.isfinite(a[i]).any()]
    other_r = max(others) if others else float("nan")
    # chance at the peak's points
    peak_pts = [p + np.array([dx[bi], dy[bj]]) for p in pts_of[bw]]
    sj = ScoreJob([ScoreSite(int(s.site), s.image, pp, v[:, None], u) for s, pp, v, u in
                   zip(job.sites, peak_pts, vals, uses)], [job.feature or "feature"], job.pitch_px,
                  job.feature or "feature", half, job.norm, job.shuffles, job.seed, job.channel)
    chance = placement_score(sj).chance
    cannot = bool(neighbour == neighbour and neighbour >= best - NEIGHBOUR_GAP)
    ref = map_chance if map_chance == map_chance else chance
    above = bool(ref == ref and best > ref)
    clear = bool(above and not cannot and not (other_r == other_r and other_r >= best - WAY_GAP))
    peak_way = ways[bw]
    pp = (float(peak_way[0]), peak_way[1], float(pl.offset_x) + float(dx[bi]), float(pl.offset_y) + float(dy[bj]))
    name = job.feature or "the feature"
    at = "%s, offset (%+.1f, %+.1f) px from the placement" % (_way_name(peak_way), float(dx[bi]), float(dy[bj]))
    if not above:
        head = ("%s does not tell the placement: its best |r| is %.2f (%s), not above the map's chance %.2f."
                % (name, best, at, ref))
    elif cannot:
        head = ("%s cannot tell neighbours apart: |r| %.2f at %s and %.2f one pitch away (%s); the map does not "
                "choose." % (name, best, at, neighbour, which))
    elif clear:
        head = ("One clear peak: %s scores |r| %.2f at %s; one pitch away %.2f, the best other turn or flip %.2f "
                "(the map's chance %.2f)." % (name, best, at, neighbour, other_r, ref))
    else:
        head = ("No single peak: %s scores |r| %.2f at %s, and another turn or flip %.2f (within %.1f); the map does "
                "not choose." % (name, best, at, other_r, WAY_GAP))
    # the flip of an even grid: among the four ways with the placement's axes
    four = _same_axes(ways, own)
    tops = sorted(((float(np.nanmax(a[i])) if np.isfinite(a[i]).any() else -1.0, i) for i in four), reverse=True)
    (t1, i1), (t2, i2) = tops[0], tops[1]
    margin = t1 - t2
    if not above:
        fd, fw = False, ("Undecided: %s scores no way above the map's chance (best %.2f, chance %.2f), so %s stands."
                         % (name, best, ref, _way_name(ways[own])))
    elif cannot:
        fd, fw = False, ("Undecided: %s cannot tell neighbours apart, so it cannot tell the flip either; %s stands."
                         % (name, _way_name(ways[own])))
    elif margin >= WAY_GAP and t1 > ref:
        fd, fw = True, ("Decided by the score: %s (|r| %.2f against %.2f for %s, margin %.2f)."
                        % (_way_name(ways[i1]), t1, t2, _way_name(ways[i2]), margin))
    else:
        fd, fw = False, ("Undecided: %s scores %.2f with %s and %.2f with %s (within %.1f); %s stands."
                         % (name, t1, _way_name(ways[i1]), t2, _way_name(ways[i2]), WAY_GAP, _way_name(ways[own])))
    flip = ways[i1] if fd else ways[own]
    words = [head, fw]
    return OffsetMap(name, ways, own, dx, dy, (sx, sy), maps, int(bw), float(dx[bi]), float(dy[bj]),
                     float(maps[bw, bj, bi]), centre_px, pp, neighbour, other_r, chance, map_chance, nsh, clear, cannot,
                     fd, flip, margin, fw, words)
