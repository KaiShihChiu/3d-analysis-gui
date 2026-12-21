"""Level 3 of D-53 for the kind `lines` (lines between bars, the owner's FSW structure; decision D-57, plan item
W10-ml-fsw-lines): every line refined on a strip profile between its two bars, and BOTH best points kept.

The order (the owner: "csv physical position + template matching, then fine tuning"): level 1 and 2 (`fswlines`) put each
csv row on its line by a rigid comb; here each line is read where level 2 put it.

1. **x**: the midline of the two bars beside the position: half-way between the left bar's falling edge and the right
   bar's rising edge (the extremes of the gradient of the gap's profile over `MID_ROWS` rows each side of the line).
2. **The strip**: the midline +- `strip_half` columns (the user's, default 4): its mean along x is the line's profile along
   y, over `reach` rows each way; the ground's trend along y is taken out (a straight line through the rows farther than
   `GROUND_SHARE` of the smallest spacing from every line of the site).
3. **y, two best points from one job**: by the matching of the **mean line** (the mean strip profile of the lines of one
   kind: the two lines of a pair are two kinds, their neighbours sit on opposite sides; the csv's own row spacing says
   how many kinds: alternating spacings two, even spacing one) to a fraction of a pixel, inside a window of `window` of
   the smallest spacing (under half, so no point reaches the other line of its pair). The matched place is the line's
   **peak top**: the top of the mean line aligned to it. The **geometric centre** is the middle of the line's extent
   along y at `profiles.EDGE_LEVEL` of its height above the ground; it is carried over from the mean line (`centre_by`
   'mean'), or read on the line's own profile ('own': at the foot of a line the noise is a tenth of the height, so
   it is far noisier), or a mix (`mix`: the mean line's, moved by the share of the line's own deviation from it that
   its noise allows). The mean line, with its peak top and centre marked, is what the screen shows in place of the mean
   structure.
4. **Not found**: a line whose match is under `min_match`, whose best place is on the window's edge, or that ends half
   the smaller spacing or more from its level-2 point is not found and stays at level 2, as in the grid kind; so is the
   wiped line (drawn with no line), which must not be placed on its neighbour.

`RefineResult.lines` holds both point sets per position, the mean line of each kind, and the comparison (`centre -
peak`). `RefinedSite.refined_px` is the point in use (`point`: 'peak' | 'centre'; the other is `LinesSite.other_px`).

Pixels: (col, row) of pixel centres, (0, 0) the centre of the top-left pixel. numpy and scipy only; the move in csv
units comes from the placement's matrix, passed in."""
import math
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple

import numpy as np

from .errors import Cancelled, MlError
from .lazyimg import image_of
from .profiles import EDGE_LEVEL

KINDS = ("lines",)
POINTS = ("peak", "centre")
CENTRE_BY = ("mean", "own", "mix")
STRIP_HALF = 4.0            # the strip's half width in pixels (the user's)
MID_ROWS = 4                # the midline is read over the line's row +- this many rows
MID_REACH = 0.45            # ... over the gap's middle +- this share of the x pitch
MID_SMOOTH = 1.3            # px: the gap profile is smoothed before its gradient
GROUND_SHARE = 0.33         # rows within this share of the smallest spacing of a line are not ground
WINDOW = 0.4                # the search reaches this share of the smallest spacing from the level-2 line
HALF_SHARE = 0.45           # the mean line covers its line +- this share of the smallest spacing
BOUND = 0.5                 # a point this share of the smallest spacing from its level-2 point is not taken
# A line is found when it clears what the bare ground gives the same search (a mean line matched, within the window, to a
# strip of ground): the 99th percentile of the ground's best match and of its fitted height, measured on 1080 ground
# positions of qa's fsw preset (match 0.51, height 0.31 of the mean line's; a real line's 5th percentile is 0.70 and
# 0.68, its weakest 0.44 and 0.29). The noise does not separate the two tails: about 1 in 100 bare places passes and
# about 1 in 900 real lines is lost (`[fsw null]` in tests/ml/test_fswlines.py).
MIN_MATCH = 0.5             # below this normalised correlation a line is not found (the grid kind's is 0.6)
MIN_AMP = 0.3               # ... nor one whose height is under this share of its mean line's (a wiped line: about 0)
SETTLE_PX = 0.03
MIX_SHARE = 0.3             # centre_by 'mix': the share of the line's own deviation from the mean line's gap taken
SHIFT_STEP = 0.1            # px: the matching is searched on this grid, then a parabola
KIND_RATIO = 1.2            # two groups of spacings differ by at least this ratio
MATCH_MAX = 0.99            # the arguments' ranges: least match 0 to this, least height 0 to 1, centre level, smoothing
LEVEL_RANGE = (0.02, 0.9)
SMOOTH_MAX = 6.0


@dataclass(frozen=True)
class MeanLine:
    """The mean line of one kind: `kind` (0: the first line of a pair, seen from the top of the image; 1: the second),
    `u` (pixels along y from the aligned place: the peak top is where the matches put it, about 0), `profile` (the mean
    strip profile, the ground taken out), `peak` (its top, in `u`), `centre` (the middle of its extent at EDGE_LEVEL of
    its height, in `u`), `height`, `n` (lines averaged), `words`."""
    kind: int
    u: np.ndarray
    profile: np.ndarray
    peak: float
    centre: float
    height: float
    n: int
    words: str


@dataclass(frozen=True)
class LinesPoints:
    """One site's two point sets (the order of the site's positions): `peak_px`, `centre_px` (n x 2, (col, row): the
    midline and the peak top; the midline and the geometric centre; the level-2 point where not found; NaN without
    one), `gap_px` (centre minus peak along the image's rows, +: the centre lies below the peak; NaN where not found),
    `gap_units` (the same in csv units through the matrix: the csv's y component, NaN without a matrix), `kind` (per
    position, -1 without a level-2 point), `amp` (the line's height as a share of its kind's mean line, NaN without a
    level-2 point), `strip_half`."""
    site: int
    peak_px: np.ndarray
    centre_px: np.ndarray
    gap_px: np.ndarray
    gap_units: np.ndarray
    kind: np.ndarray
    amp: np.ndarray
    strip_half: float


@dataclass(frozen=True)
class LinesResult:
    """What the lines kind adds to `RefineResult`: `points` (a `LinesPoints` per site), `mean_lines` (per kind), `point` (in
    use), `centre_by`, `strip_half`, `kinds` (how many), `gap_mean`, `gap_sd` (px, over every found line), `gap_by_kind`
    ({kind: (mean, sd, n)}), `sentence` ('600 lines: the centre lies 0.7 px above the peak on average, sd 0.3 px; ...',
    then what the three arguments did: the lines under the least match and under the least height, the centre's level),
    the arguments as used (`min_match`, `min_amp`, `centre_level`, `smooth_px`) and `n_under_match`, `n_under_height`
    (lines, of the positions with a level-2 point, below each limit)."""
    points: List[LinesPoints]
    mean_lines: List[MeanLine]
    point: str
    centre_by: str
    strip_half: float
    kinds: int
    gap_mean: float
    gap_sd: float
    gap_by_kind: dict
    sentence: str
    min_match: float = MIN_MATCH
    min_amp: float = MIN_AMP
    centre_level: float = EDGE_LEVEL
    smooth_px: float = 0.0
    n_under_match: int = 0
    n_under_height: int = 0
    polarity_x: Optional[str] = None        # W11 (E-577): what the placing ran with, as the job was told (None: not said)
    polarity_y: Optional[str] = None
    x_pitch: Optional[float] = None


# ------------------------------------------------------------------------------------------------ the kinds

AGREE_MIN = 0.9             # share of neighbouring spacing pairs whose near one sits on the near parity


class _Read(object):
    """What the spacings of one or more sites say: `parity` (0 or 1: the spacings at this parity, counted from the top, are
    the near ones; None when they do not tell), `near`, `far` (px, mean of each parity), `ratio` (far / near), `agree`
    (share of neighbouring spacing pairs in which the near parity's is the smaller), `reason` (when None, why)."""
    parity = None
    near = far = ratio = agree = float("nan")
    reason = ""


def _read_spacings(ys_list) -> _Read:
    """The alternation of the rows' spacings, pooled over the sites (each a row place array, any order). The spacings of
    every site that has the usual number of rows are read by their place in the column: the even-numbered ones against the
    odd-numbered ones, so the decision is one for all of them. Two kinds when the means of the two parities differ by
    KIND_RATIO or more and at least AGREE_MIN of the neighbouring pairs agree which parity is the near one; there is no
    cut between 'near' and 'far' to fall on the wrong side of for one site."""
    r = _Read()
    ds = []
    for ys in ys_list:
        v = np.sort(np.asarray(ys, dtype=np.float64))
        if len(v) >= 3 and np.isfinite(v).all():
            ds.append(np.diff(v))
    if not ds:
        r.reason = "fewer than 3 rows"
        return r
    counts = {}
    for d in ds:
        counts[len(d)] = counts.get(len(d), 0) + 1
    modal = max(counts, key=lambda c: (counts[c], c))
    full = [d for d in ds if len(d) == modal]
    even = np.concatenate([d[0::2] for d in full])
    odd = np.concatenate([d[1::2] for d in full])
    if not len(even) or not len(odd):
        r.reason = "fewer than 3 rows"
        return r
    me, mo = float(even.mean()), float(odd.mean())
    r.parity = 0 if me <= mo else 1
    r.near, r.far = min(me, mo), max(me, mo)
    r.ratio = r.far / max(r.near, 1e-9)
    wins, total = 0, 0
    for d in full:
        for j in range(len(d) - 1):
            a, b = (d[j], d[j + 1]) if (j % 2) == r.parity else (d[j + 1], d[j])     # a: near parity's, b: far parity's
            wins += int(a < b)
            total += 1
    r.agree = wins / float(max(total, 1))
    if not r.ratio >= KIND_RATIO:
        r.reason = ("the two parities' spacings are %.1f and %.1f px (ratio %.2f, under %.1f): too close to tell"
                    % (r.near, r.far, r.ratio, KIND_RATIO))
        r.parity = None
    elif not r.agree >= AGREE_MIN:
        r.reason = ("the spacings do not alternate (the near parity's is the smaller in %.0f %% of the neighbouring pairs, "
                    "under %.0f %%)" % (100.0 * r.agree, 100.0 * AGREE_MIN))
        r.parity = None
    return r


def _own_parity(ys, r: _Read) -> int:
    """For a site whose row count differs from the others': the near parity by its own spacings against the pooled middle
    between the near and the far spacing."""
    d = np.diff(np.sort(np.asarray(ys, dtype=np.float64)))
    if len(d) < 2 or not np.isfinite(d).all():
        return int(r.parity)
    near = d < 0.5 * (r.near + r.far)
    votes = [int((near[p::2]).sum()) for p in (0, 1)]
    return 0 if votes[0] >= votes[1] else 1


def job_kinds(csv_ys_list, image_ys_list=None) -> Tuple[List[np.ndarray], str]:
    """([kind per row for each site], words): the kinds of line, decided ONCE for the csv and care area (every site is the
    same structure), from the csv's own row spacings of all sites together (the csv's spacings are the ground), and checked
    against the image's (`image_ys_list`, the rows' places on the image). Spacings that alternate between a near and a far
    one (a, b, a, b ...) give two kinds, 0 for the line whose next neighbour is the near one (the first of a pair, seen
    from the top of the image), 1 for the other, the same labelling on every site; too close to tell (their means differ
    by less than KIND_RATIO) or not alternating: one kind, and the words give the reason. A site with another number of
    rows than most takes its phase from its own spacings. Each array keeps its input's order."""
    csv_ys_list = [np.asarray(y, dtype=np.float64) for y in csv_ys_list]
    r = _read_spacings(csv_ys_list)
    if r.parity is None:
        words = "one kind of line (%s)" % (r.reason or "the spacings do not tell")
        return [np.zeros(len(y), dtype=np.int64) for y in csv_ys_list], words
    counts = {}
    for y in csv_ys_list:
        counts[len(y)] = counts.get(len(y), 0) + 1
    modal = max(counts, key=lambda c: (counts[c], c))
    out, other = [], 0
    for y in csv_ys_list:
        par = r.parity
        if len(y) != modal and len(y) >= 3 and np.isfinite(y).all():
            par = _own_parity(y, r)
            other += 1
        order = np.argsort(y, kind="mergesort")
        kind = (np.arange(len(y)) % 2 != par).astype(np.int64)         # the row whose next spacing is the near one: 0
        k = np.empty(len(y), dtype=np.int64)
        k[order] = kind
        out.append(k)
    words = ("two kinds of line: the spacings %.1f and %.1f px alternate (ratio %.2f, over %.1f; read over %d site%s; "
             "kind 0: the next line down the image is the near one, the first of a pair; kind 1: the other)" % (
                 r.near, r.far, r.ratio, KIND_RATIO, len(csv_ys_list), "" if len(csv_ys_list) == 1 else "s"))
    if other:
        words += "; %d site%s with another number of rows took the phase from its own spacings" % (
            other, "" if other == 1 else "s")
    if image_ys_list is not None:
        ri = _read_spacings([np.asarray(y, dtype=np.float64) for y in image_ys_list])
        if ri.parity == r.parity:
            words += "; the image's row spacings agree (%.1f and %.1f px)" % (ri.near, ri.far)
        elif ri.parity is None:
            words += ("; the image's row spacings do not tell (%s), the csv's stand"
                      % (ri.reason or "no reading"))
        else:
            words += "; the image's row spacings read the other way round, the csv's stand"
    return out, words


def line_kinds(row_ys) -> Tuple[np.ndarray, str]:
    """(kind per row, words) from the rows' places along the image's rows: `job_kinds` for one site (see there)."""
    kinds, words = job_kinds([row_ys])
    return kinds[0], words


def _rows_of(y: np.ndarray, rows: Optional[np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
    """(row index per position (-1 without), the rows' places ascending): from the labels given (their members' median
    y), else the y values split where two neighbours are 3 px or more apart."""
    ok = np.isfinite(y)
    lab = np.full(len(y), -1, dtype=np.int64)
    if not ok.any():
        return lab, np.zeros(0)
    if rows is not None:
        r = np.asarray(rows)
        use = ok & (r >= 0)
        uniq, inv = np.unique(r[use], return_inverse=True)
        med = np.array([float(np.median(y[use][inv == i])) for i in range(len(uniq))])
        order = np.argsort(med, kind="mergesort")
        rank = np.empty(len(order), dtype=np.int64)
        rank[order] = np.arange(len(order))
        lab[np.flatnonzero(use)] = rank[inv]
        return lab, med[order]
    order = np.argsort(y[ok], kind="mergesort")
    sv = y[ok][order]
    cut = np.flatnonzero(np.diff(sv) >= 3.0)
    grp = np.zeros(len(sv), dtype=np.int64)
    for c in cut:
        grp[c + 1:] += 1
    lab_ok = np.empty(len(sv), dtype=np.int64)
    lab_ok[order] = grp
    lab[np.flatnonzero(ok)] = lab_ok
    med = np.array([float(np.median(sv[grp == g])) for g in range(int(grp[-1]) + 1)])
    return lab, med


def _every_row(rows, ok, start_y, csv, lab):
    """None when every csv row (a label of `rows` whose positions have a csv place) has a position with a point. Else
    (the csv's place of every row in the order of the labels, for each row that has a point its index in that order, in the
    order `_rows_of` ranks them): a row's place is the median over its positions with a point, else over all of them."""
    if rows is None:
        return None
    rr = np.asarray(rows)
    cyv = csv[:, 1]
    use_all = (rr >= 0) & np.isfinite(cyv)
    use = ok & (rr >= 0)
    uniq_all = np.unique(rr[use_all])
    uniq = np.unique(rr[use])
    if len(uniq_all) == len(uniq) and np.array_equal(uniq_all, uniq):
        return None
    ys = np.empty(len(uniq_all))
    for i, v in enumerate(uniq_all):
        m = (rr == v) & np.isfinite(cyv)
        mo = m & ok
        ys[i] = float(np.median(cyv[mo] if mo.any() else cyv[m]))
    # the rows with a point, ranked as `_rows_of` ranks them (their median start y ascending)
    med = np.array([float(np.median(start_y[use & (rr == v)])) for v in uniq])
    order = np.argsort(med, kind="mergesort")
    return ys, np.searchsorted(uniq_all, uniq[order])


# ------------------------------------------------------------------------------------------------ the pieces

def _vertex(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Per element the vertex of the parabola through (-1, a), (0, b), (1, c) where b is a maximum, within +-0.5."""
    den = a - 2.0 * b + c
    with np.errstate(invalid="ignore", divide="ignore"):
        v = np.where(den < 0, 0.5 * (a - c) / np.where(den < 0, den, -1.0), 0.0)
    return np.clip(v, -0.5, 0.5)


def midlines(image, x: np.ndarray, y: np.ndarray, reach: int, rows: int = MID_ROWS) -> np.ndarray:
    """Per position (x, y: col, row near the line) the midline between the two bars beside it: half-way between the
    left bar's falling edge and the right bar's rising edge, the extremes of the gradient of the gap's profile (the mean
    over y +- `rows` rows, smoothed) in x +- `reach` columns, each to a fraction of a pixel by a parabola. NaN where an
    extreme is at the window's end or the position has no point."""
    from scipy.ndimage import gaussian_filter1d
    img = np.asarray(image)
    h, w = img.shape
    n = len(x)
    out = np.full(n, np.nan)
    ok = np.isfinite(x) & np.isfinite(y)
    if not ok.any():
        return out
    xi = np.floor(x[ok] + 0.5).astype(np.int64)
    yi = np.floor(y[ok] + 0.5).astype(np.int64)
    rr = np.clip(yi[:, None] + np.arange(-rows, rows + 1)[None, :], 0, h - 1)
    cc = np.clip(xi[:, None] + np.arange(-reach, reach + 1)[None, :], 0, w - 1)
    prof = img[rr[:, :, None], cc[:, None, :]].astype(np.float64).mean(axis=1)
    g = np.gradient(gaussian_filter1d(prof, MID_SMOOTH, axis=1, mode="nearest"), axis=1)
    m = g.shape[1]
    c = reach
    fall = np.argmin(g[:, :c + 1], axis=1)
    rise = c + np.argmax(g[:, c:], axis=1)
    k = np.arange(len(fall))
    fine = (fall > 0) & (fall < m - 1) & (rise > 0) & (rise < m - 1)
    f0, f1 = np.clip(fall - 1, 0, m - 1), np.clip(fall + 1, 0, m - 1)
    r0, r1 = np.clip(rise - 1, 0, m - 1), np.clip(rise + 1, 0, m - 1)
    fs = fall + _vertex(-g[k, f0], -g[k, fall], -g[k, f1])
    rs = rise + _vertex(g[k, r0], g[k, rise], g[k, r1])
    mid = xi - reach + 0.5 * (fs + rs)
    out[np.flatnonzero(ok)] = np.where(fine, mid, np.nan)
    return out


def _strips(image, mid: np.ndarray, y0: np.ndarray, half: int, reach: int) -> np.ndarray:
    """n x (2 reach + 1): the mean over the columns round(mid) +- half, rows y0 +- reach (y0: whole rows; rows off the
    image repeat its edge row)."""
    img = np.asarray(image)
    h, w = img.shape
    xi = np.floor(np.where(np.isfinite(mid), mid, 0.0) + 0.5).astype(np.int64)
    rr = np.clip(y0[:, None] + np.arange(-reach, reach + 1)[None, :], 0, h - 1)
    cols = np.clip(xi[:, None] + np.arange(-half, half + 1)[None, :], 0, w - 1)
    out = np.empty((len(mid), 2 * reach + 1))
    for lo in range(0, len(mid), 256):                  # chunks of lines (memory)
        sl = slice(lo, lo + 256)
        out[sl] = img[rr[sl][:, :, None], cols[sl][:, None, :]].astype(np.float64).mean(axis=2)
    return out


def _column_shifts(st: np.ndarray, ok: np.ndarray, lab: np.ndarray, row_ys: np.ndarray) -> np.ndarray:
    """Per position how far its column's level-2 points sit below the rows' places (the median over the column of
    point minus its row's place): 0 where the columns line up (then exactly 0 up to rounding)."""
    out = np.zeros(len(st))
    use = ok & (lab >= 0)
    if use.sum() < 2 or not len(row_ys):
        return out
    cl, _ = _rows_of(np.where(use, st[:, 0], np.nan), None)
    d = st[:, 1] - row_ys[np.maximum(lab, 0)]
    for c in np.unique(cl[use]):                         # a loop over columns (tens)
        sel = use & (cl == c)
        out[sel] = float(np.median(d[sel]))
    return out


def _ground_out(prof: np.ndarray, y0: np.ndarray, row_ys: np.ndarray, mask_px: float, h: int,
                shift: Optional[np.ndarray] = None) -> np.ndarray:
    """The strip profiles less their ground: per line a straight line through its window's rows that are farther than
    `mask_px` from every line of the site (weighted least squares in closed form; the profile's mean where fewer than 8
    rows are ground). `shift` (per line, px; None: none): how far the line's own column sits below the rows' places
    (columns that do not line up): the lines to keep clear of are then the rows' places moved by it."""
    if shift is not None and (np.abs(shift) > 1e-6).any():
        out = np.empty_like(prof)
        key = np.round(shift, 2)
        for s in np.unique(key):                         # a loop over distinct column offsets (a few)
            sel = key == s
            out[sel] = _ground_out(prof[sel], y0[sel], row_ys + float(s), mask_px, h)
        return out
    n, m = prof.shape
    reach = (m - 1) // 2
    yy = np.arange(h, dtype=np.float64)
    if len(row_ys):
        j = np.clip(np.searchsorted(row_ys, yy), 1, len(row_ys)) if len(row_ys) > 1 else np.zeros(h, dtype=np.int64)
        if len(row_ys) > 1:
            near = np.minimum(np.abs(yy - row_ys[j - 1]), np.abs(yy - row_ys[np.minimum(j, len(row_ys) - 1)]))
        else:
            near = np.abs(yy - row_ys[0])
        ground = near > mask_px
    else:
        ground = np.ones(h, dtype=bool)
    rr = y0[:, None] + np.arange(-reach, reach + 1)[None, :]
    inside = (rr >= 0) & (rr < h)
    w = np.where(inside, ground[np.clip(rr, 0, h - 1)], False).astype(np.float64)
    t = np.arange(-reach, reach + 1, dtype=np.float64)[None, :] / float(reach)
    s0 = w.sum(axis=1)
    s1 = (w * t).sum(axis=1)
    s2 = (w * t * t).sum(axis=1)
    t0 = (w * prof).sum(axis=1)
    t1 = (w * t * prof).sum(axis=1)
    det = s0 * s2 - s1 * s1
    good = (s0 >= 8) & (det > 1e-9)
    safe = np.where(good, det, 1.0)
    a = np.where(good, (t0 * s2 - t1 * s1) / safe, prof.mean(axis=1))
    b = np.where(good, (s0 * t1 - s1 * t0) / safe, 0.0)
    return prof - a[:, None] - b[:, None] * t


def _resample(prof: np.ndarray, at: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Per line its profile (rows -reach..reach about its whole row) at the fractional places `at` + u (cubic)."""
    from scipy.ndimage import map_coordinates
    reach = (prof.shape[1] - 1) // 2
    rows = np.arange(len(prof), dtype=np.float64)[:, None] + 0 * u[None, :]
    cols = reach + at[:, None] + u[None, :]
    return map_coordinates(prof, [rows.ravel(), cols.ravel()], order=3, mode="nearest").reshape(rows.shape)


def _top_and_centre(u: np.ndarray, t: np.ndarray, level: float = EDGE_LEVEL) -> Tuple[float, float, float]:
    """(top, centre, height) of a mean line sampled on `u` (one pixel apart): the maximum of a cubic spline through it,
    and the middle of the two places where the spline crosses EDGE_LEVEL of the height (the ground is 0, the profile's
    ground taken out); NaN for the centre when a side has no crossing."""
    from scipy.interpolate import CubicSpline
    cs = CubicSpline(u, t, bc_type="natural")
    fine = np.linspace(u[0], u[-1], int(round((u[-1] - u[0]) * 40)) + 1)
    v = cs(fine)
    ip = int(np.argmax(v))
    top, height = float(fine[ip]), float(v[ip])
    if not height > 0:
        return top, float("nan"), height
    lvl = level * height
    below = v < lvl
    li = np.flatnonzero(below[:ip])
    ri = np.flatnonzero(below[ip:])
    if not len(li) or not len(ri):
        return top, float("nan"), height
    a = int(li[-1])
    b = ip + int(ri[0])
    left = fine[a] + (lvl - v[a]) / (v[a + 1] - v[a]) * (fine[a + 1] - fine[a])
    right = fine[b - 1] + (lvl - v[b - 1]) / (v[b] - v[b - 1]) * (fine[b] - fine[b - 1]) if b > 0 else float("nan")
    return top, 0.5 * (float(left) + float(right)), height


def _match(prof: np.ndarray, u: np.ndarray, t: np.ndarray, top: float, window: float, wx: int
           ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per line (profiles about their whole rows) the shift `s` of the mean line `t` (sampled on `u`, its top at
    `top`) that matches best, to a fraction of a pixel: (s such that the line's top is at its whole row + s, the
    normalised correlation there, inside: the best is not at the window's end). The profile is read over wx rows each
    way; the mean line is a cubic spline, 0 beyond `u`."""
    from scipy.interpolate import CubicSpline
    reach = (prof.shape[1] - 1) // 2
    shifts = np.arange(-window, window + 1e-9, SHIFT_STEP)
    j = np.arange(-wx, wx + 1, dtype=np.float64)
    cs = CubicSpline(u, t, bc_type="natural")
    at = j[:, None] - shifts[None, :] + top                  # template coordinate of row j when the top is at s
    tmpl = np.where((at >= u[0]) & (at <= u[-1]), cs(np.clip(at, u[0], u[-1])), 0.0)
    p = prof[:, reach - wx:reach + wx + 1]
    num = p @ tmpl
    tt = (tmpl * tmpl).sum(axis=0)
    den = np.sqrt((p * p).sum(axis=1))[:, None] * np.sqrt(tt)[None, :]
    with np.errstate(invalid="ignore", divide="ignore"):
        score = np.where(den > 0, num / den, -1.0)
    i = np.argmax(score, axis=1)
    k = np.arange(len(i))
    inside = (i > 0) & (i < len(shifts) - 1)
    il, ir = np.clip(i - 1, 0, len(shifts) - 1), np.clip(i + 1, 0, len(shifts) - 1)
    frac = np.where(inside, _vertex(score[k, il], score[k, i], score[k, ir]), 0.0)
    amp = num[k, i] / np.maximum(tt[i], 1e-30)                  # the line's height as a share of the mean line's
    return shifts[i] + SHIFT_STEP * frac, score[k, i], inside, amp


# ------------------------------------------------------------------------------------------------ the job

@dataclass
class _Site:
    """One site's working arrays (internal)."""
    n: int
    ok: np.ndarray
    start: np.ndarray
    mid: np.ndarray
    y0: np.ndarray
    kind: np.ndarray
    prof: np.ndarray
    y: np.ndarray
    match: np.ndarray
    inside: np.ndarray
    found: np.ndarray
    row_ys: Optional[np.ndarray] = None
    amp: Optional[np.ndarray] = None
    bad: Optional[np.ndarray] = None
    lab: Optional[np.ndarray] = None
    prof_s: Optional[np.ndarray] = None


def _site_strips(s, w, cut):
    """(strips, strips smoothed for the match, bad) of one site, made from its image now (read through `image_of`): the
    ground out, a NaN strip set to 0 (`bad`: not found). `cut` = (reach, half, mask_px, smooth). Nothing is kept."""
    from scipy.ndimage import gaussian_filter1d
    reach, half, mask_px, smooth = cut
    img = np.asarray(image_of(s.image))
    prof = _strips(img, np.where(np.isfinite(w.mid), w.mid, np.where(w.ok, w.start[:, 0], 0.0)), w.y0, half, reach)
    prof = _ground_out(prof, w.y0, w.row_ys, mask_px, img.shape[0], _column_shifts(w.start, w.ok, w.lab, w.row_ys))
    del img
    bad = ~np.isfinite(prof).all(axis=1)                                 # a NaN pixel in the strip: not found
    prof[bad] = 0.0
    prof_s = gaussian_filter1d(prof, smooth, axis=1, mode="nearest") if smooth > 0 else prof
    return prof, prof_s, bad


def refine_lines(job, cancel=None, progress=None):
    """[process] Level 3 of D-53 for the kind `lines` (the module says how): `job` is a `refine.RefineJob` with kind
    'lines', `strip_half`, `point` and `centre_by`. Returns `refine.RefineResult` with `lines` set."""
    from scipy.ndimage import gaussian_filter1d
    from . import refine as rf
    if job.point not in POINTS:
        raise MlError("The best point is one of %s, not %r." % (", ".join(POINTS), job.point))
    if job.centre_by not in CENTRE_BY:
        raise MlError("The centre is taken by one of %s, not %r." % (", ".join(CENTRE_BY), job.centre_by))
    if not 0 < float(job.window) < BOUND:
        raise MlError("The search window is under half the smaller spacing (0 < window < %.1f), not %r." % (
            BOUND, job.window))
    if not float(job.strip_half) >= 0:
        raise MlError("The strip's half width is 0 or more pixels, not %r." % (job.strip_half,))
    px_x, px_y = float(job.pitch_px[0]), float(job.pitch_px[1])
    if not (px_x > 4 and px_y > 4):
        raise MlError("A pitch of more than 4 pixels each way is needed to refine, not %r." % (tuple(job.pitch_px),))
    half = int(round(float(job.strip_half)))
    min_match = MIN_MATCH if job.min_match is None else float(job.min_match)
    min_amp = MIN_AMP if job.min_amp is None else float(job.min_amp)
    level = EDGE_LEVEL if job.centre_level is None else float(job.centre_level)
    smooth = 0.0 if job.smooth_px is None else float(job.smooth_px)
    if not 0.0 <= min_match <= MATCH_MAX:
        raise MlError("The least match is 0 to %.2f, not %r." % (MATCH_MAX, job.min_match))
    if not 0.0 <= min_amp <= 1.0:
        raise MlError("The least height is 0 to 1 of the mean line's, not %r." % (job.min_amp,))
    if not LEVEL_RANGE[0] <= level <= LEVEL_RANGE[1]:
        raise MlError("The centre's level is %.2f to %.2f of the line's height, not %r." % (
            LEVEL_RANGE + (job.centre_level,)))
    if not 0.0 <= smooth <= SMOOTH_MAX:
        raise MlError("The smoothing is 0 to %g pixels (0: none), not %r." % (SMOOTH_MAX, job.smooth_px))
    reach_x = int(max(8, round(MID_REACH * px_x)))
    # the sites: their rows and kinds
    work: List[_Site] = []
    min_gap = float("inf")
    pre = []
    for s in job.sites:
        st = np.asarray(s.start_px, dtype=np.float64).reshape(-1, 2)
        n = len(st)
        ok = np.isfinite(st).all(axis=1)
        mm = getattr(s, "measured", None)
        if mm is not None:                       # W15: a position placed by the grid has a start but is not read: as one with none
            mm = np.asarray(mm, dtype=bool).ravel()
            if len(mm) != n:
                raise MlError("Site %d: %d measured flags for %d level-2 points." % (int(s.site), len(mm), n))
            ok = ok & mm
        lab, row_ys = _rows_of(np.where(ok, st[:, 1], np.nan), getattr(s, "rows", None))
        # the kinds come from the csv's own row spacing in px (its places on the image, each row the median of its
        # positions): the lines' own peaks are skewed, the csv's rows are not
        csv = np.asarray(s.csv_px, dtype=np.float64).reshape(-1, 2)
        csv_ys = row_ys
        every = None
        if len(csv) == n and len(row_ys):
            cy = np.where(ok & np.isfinite(csv[:, 1]), csv[:, 1], np.nan)
            med = np.array([float(np.median(cy[(lab == i) & np.isfinite(cy)])) if ((lab == i) & np.isfinite(cy)).any()
                            else np.nan for i in range(len(row_ys))])
            if np.isfinite(med).all():
                csv_ys = med
            every = _every_row(getattr(s, "rows", None), ok, st[:, 1], csv, lab)
        pre.append((st, n, ok, lab, row_ys, csv_ys, every))
        if len(row_ys) > 1:
            min_gap = min(min_gap, float(np.min(np.diff(row_ys))))
    # the kinds are a property of the csv and care area: decided once from every site's csv spacings together (the image's
    # as the check), one labelling on every site. A csv row that got no line (left out by the user, or not found) is still
    # a row of the csv: the kinds are read over every row of the csv, so a row without a point shifts none of them (W15)
    kinds_by_site, words_kinds = job_kinds([p[6][0] if p[6] is not None else p[5] for p in pre],
                                           [p[4] for p in pre if p[6] is None] or None)
    for (st, n, ok, lab, row_ys, _cy, every), kind_row in zip(pre, kinds_by_site):
        if every is not None:
            kind_row = kind_row[every[1]]                                # the rows with a point, in their image order
        kind = np.where(ok, np.where(lab >= 0, kind_row[np.maximum(lab, 0)] if len(kind_row) else 0, 0), -1)
        work.append(_Site(n, ok, st, np.full(n, np.nan), np.zeros(n, dtype=np.int64), kind, np.zeros((0, 0)),
                          st[:, 1].copy(), np.full(n, np.nan), np.zeros(n, dtype=bool), np.zeros(n, dtype=bool),
                          row_ys, np.full(n, np.nan), None, lab))
    if not any(w.ok.any() for w in work):
        raise MlError("No position has a level-2 point: nothing is refined.")
    if not min_gap < float("inf"):
        min_gap = px_y
    n_kinds = int(max([int(w.kind.max()) for w in work if w.n] or [0])) + 1
    tr = max(3, int(math.floor(HALF_SHARE * min_gap)))                  # the mean line covers its line +- tr rows
    win = float(job.window) * min_gap
    wx = tr + int(math.ceil(win)) + 1
    reach = max(wx + 4, int(round(0.85 * px_y)))                        # the strip profile's rows each way
    mask_px = GROUND_SHARE * min_gap
    # x of each site; the strips are NOT kept (a site's strips are 2 reach + 1 floats a line, about 2 MB a site at 2280 lines,
    # and the rounds below would hold every site's): each pass reads the site's image again and makes them (`_site_strips`)
    cut = (reach, half, mask_px, smooth)
    for s, w in zip(job.sites, work):
        img = np.asarray(image_of(s.image))
        if img.ndim != 2:
            raise MlError("An image is 2-D, not of shape %s." % (img.shape,))
        w.mid = midlines(img, np.where(w.ok, w.start[:, 0], np.nan), np.where(w.ok, w.start[:, 1], np.nan),
                         reach_x)
        w.y0 = np.floor(np.where(w.ok, w.start[:, 1], 0.0) + 0.5).astype(np.int64)
        w.bad = np.zeros(w.n, dtype=bool)
        w.y = np.zeros(w.n)                                              # the place relative to y0 (rows)
        del img                                                          # the image goes before the next site's is read
    # rounds: the mean line of each kind from the aligned strips, every line matched to it. Two passes over the sites a
    # round, each with one site's strips alive: the kinds are disjoint lines, so a kind's mean and match do not read
    # another kind's lines and all kinds share one pass.
    u = np.arange(-tr, tr + 1, dtype=np.float64)
    means = {}
    settle = []
    rounds = 0
    for rnd in range(max(1, int(job.rounds))):
        if cancel is not None and cancel():
            raise Cancelled("The refinement was cancelled.")
        moved = 0.0
        sums = {}                                    # kind: (the running sum of the aligned strips' rows, how many rows)
        for s, w in zip(job.sites, work):
            uses = {kd: w.ok & (w.kind == kd) & (w.found if rnd else True) for kd in range(n_kinds)}
            uses = {kd: use for kd, use in uses.items() if use.any()}
            if not uses:
                continue
            prof = _site_strips(s, w, cut)[0]
            for kd, use in uses.items():
                part = _resample(prof[use], w.y[use], u)
                if kd in sums:                       # the rows are added in the order vstack(parts).mean(axis=0) adds them
                    sums[kd] = (np.add.reduce(np.vstack([sums[kd][0][None, :], part]), axis=0), sums[kd][1] + len(part))
                else:
                    sums[kd] = (np.add.reduce(part, axis=0), len(part))
            del prof
        tmatch_of = {}
        for kd in range(n_kinds):
            if kd not in sums:
                continue
            tmean = sums[kd][0] / sums[kd][1]
            # the mean line (its top and centre, what is reported) is read on the strips as they are; only the match
            # is made on smoothed strips against the same smoothing of the mean line, so that the shift found is the
            # shift of the unsmoothed line (a smoothing moves a skewed top toward its gentle side, strip and template
            # alike) and no bias of the smoothing reaches the points
            top, centre, height = _top_and_centre(u, tmean, level)
            if not height > 0:
                raise MlError("The mean line of kind %d has no peak: nothing to match." % kd)
            means[kd] = (tmean, top, centre, height, int(sums[kd][1]))
            tmatch_of[kd] = gaussian_filter1d(tmean, smooth, mode="constant") if smooth > 0 else tmean
        for s, w in zip(job.sites, work):
            sels = {kd: np.flatnonzero(w.ok & (w.kind == kd)) for kd in tmatch_of}
            sels = {kd: sel for kd, sel in sels.items() if len(sel)}
            if not sels:
                continue
            _prof, prof_s, bad = _site_strips(s, w, cut)
            for kd, sel in sels.items():
                shift, val, inside, amp = _match(prof_s[sel], u, tmatch_of[kd], means[kd][1], win, wx)
                new = shift                                              # the line's top, relative to its whole row
                found = (inside & (val >= min_match) & (amp >= min_amp) & (np.abs(new) < BOUND * min_gap)
                         & ~bad[sel])
                w.amp[sel] = amp
                if rnd:
                    both = found & w.found[sel]
                    if both.any():
                        moved = max(moved, float(np.abs(new - w.y[sel])[both].max()))
                w.y[sel] = new
                w.match[sel] = val
                w.inside[sel] = inside
                w.found[sel] = found
            del _prof, prof_s, bad
        rounds = rnd + 1
        settle.append(moved)
        if progress is not None:
            progress(rounds / float(max(1, int(job.rounds))), "round %d: lines moved up to %.2f px" % (rounds, moved))
        if rnd and moved < SETTLE_PX:
            break
    if not means:
        raise MlError("No line matched a mean line: nothing is refined.")
    return _finish(job, work, means, u, words_kinds, rounds, settle, n_kinds, rf, half, (min_match, min_amp, level, smooth),
                   cut)


def _own_gaps(prof: np.ndarray, y_rel: np.ndarray, level: float = EDGE_LEVEL) -> np.ndarray:
    """Per line the centre minus the top read on the line's own profile (its ground out): the middle of the two places
    where the profile, smoothed by 1 px and read at 0.1 px, crosses EDGE_LEVEL of its height, less the top; NaN where
    a side has no crossing. Noisy at the foot of a line."""
    from scipy.ndimage import gaussian_filter1d
    reach = (prof.shape[1] - 1) // 2
    sm = gaussian_filter1d(prof, 1.0, axis=1, mode="nearest")
    fine_u = np.arange(-reach + 1, reach - 1, 0.1)
    n = len(prof)
    out = np.full(n, np.nan)
    for i in range(n):                                                    # a loop over lines (hundreds)
        v = np.interp(fine_u + y_rel[i], np.arange(-reach, reach + 1), sm[i])
        centre_i = int(np.argmin(np.abs(fine_u)))
        lo, hi = max(0, centre_i - 100), min(len(v), centre_i + 101)
        ip = lo + int(np.argmax(v[lo:hi]))
        height = float(v[ip])
        if not height > 0:
            continue
        lvl = level * height
        left = np.flatnonzero(v[:ip] < lvl)
        right = np.flatnonzero(v[ip:] < lvl)
        if not len(left) or not len(right):
            continue
        out[i] = 0.5 * (fine_u[left[-1]] + fine_u[ip + right[0]]) - fine_u[ip]
    return out


def _finish(job, work, means, u, words_kinds, rounds, settle, n_kinds, rf, half, args=(MIN_MATCH, MIN_AMP, EDGE_LEVEL, 0.0),
            cut=None):
    min_match, min_amp, level, smooth = args
    px_x, px_y = float(job.pitch_px[0]), float(job.pitch_px[1])
    inv = None
    if job.matrix is not None:
        a = np.asarray(job.matrix, dtype=np.float64)
        if a.shape != (2, 2) or abs(float(np.linalg.det(a))) < 1e-300:
            raise MlError("The placement's matrix is 2 x 2 and invertible, not %r." % (job.matrix,))
        inv = np.linalg.inv(a)
    mean_lines = []
    for kd in sorted(means):
        tmean, top, centre, height, n = means[kd]
        mean_lines.append(MeanLine(kd, u.copy(), tmean.copy(), top, centre, height, n,
                                   "mean line %d: %d lines; its top at %+.2f px, its centre at %+.2f px (%.2f px %s)"
                                   % (kd, n, top, centre, abs(centre - top), "below the top" if centre > top
                                      else "above the top")))
    out_sites, points, words = [], [], []
    all_moves, all_found, n_all, n_without = [], [], 0, 0
    gaps_all = []
    n_low_match = n_low_amp = 0
    gap_kind = {kd: [] for kd in means}
    for s, w in zip(job.sites, work):
        n = w.n
        st = w.start
        sel = np.flatnonzero(w.ok)
        top_of = np.array([means[int(k)][1] if int(k) in means else 0.0 for k in w.kind])
        ctr_of = np.array([means[int(k)][2] if int(k) in means else 0.0 for k in w.kind])
        y_top = np.where(w.ok, w.y0 + w.y, np.nan)                      # the matched top: the template's top is at it
        # the matched shift put the mean line's TOP at y0 + y; the centre is the mean line's, carried over
        y_ctr = y_top + (ctr_of - top_of)
        if job.centre_by in ("own", "mix") and len(sel):
            own = _own_gaps(_site_strips(s, w, cut)[0][sel], w.y[sel], level)
            carried = (ctr_of - top_of)[sel]
            if job.centre_by == "own":
                gap = np.where(np.isfinite(own), own, carried)
            else:
                gap = carried + MIX_SHARE * np.where(np.isfinite(own), own - carried, 0.0)
            y_ctr = y_ctr.copy()
            y_ctr[sel] = y_top[sel] + gap
        bound_x = 0.5 * px_x
        xfound = np.isfinite(w.mid) & (np.abs(np.where(np.isfinite(w.mid), w.mid, 0.0) - st[:, 0]) < bound_x)
        fd = w.ok & w.found & xfound
        peak = st.copy()
        centre = st.copy()
        peak[fd] = np.column_stack([w.mid[fd], y_top[fd]])
        centre[fd] = np.column_stack([w.mid[fd], y_ctr[fd]])
        used = peak if job.point == "peak" else centre
        other = centre if job.point == "peak" else peak
        csv = np.asarray(s.csv_px, dtype=np.float64).reshape(-1, 2)
        if len(csv) != n:
            raise MlError("Site %d: %d csv positions for %d level-2 points." % (int(s.site), len(csv), n))
        move = used - csv
        units = (move @ inv.T) if inv is not None else np.full((n, 2), np.nan)
        gap = np.where(fd, centre[:, 1] - peak[:, 1], np.nan)
        gap_u = np.full(n, np.nan)
        if inv is not None:
            gap_u = np.where(fd, np.column_stack([np.zeros(n), centre[:, 1] - peak[:, 1]]) @ inv.T[:, 1], np.nan)
        mt = np.where(w.ok, w.match, np.nan)
        lost = int(w.ok.sum()) - int(fd.sum())
        d = np.hypot(move[fd, 0], move[fd, 1])
        wd = "site %d: %d positions, %d refined" % (int(s.site), n, int(fd.sum()))
        if len(d):
            wd += ", moved median %.1f px (max %.1f), match %.2f to %.2f" % (
                float(np.median(d)), float(d.max()), float(np.nanmin(mt[fd])), float(np.nanmax(mt[fd])))
        if lost:
            wd += "; %d not found (kept at level 2)" % lost
        n_nan = n - int(np.isfinite(st).all(axis=1).sum())
        if n_nan:
            wd += "; %d without a level-2 point" % n_nan
        if n - int(w.ok.sum()) - n_nan:
            wd += "; %d placed by the grid (not measured, kept at the grid)" % (n - int(w.ok.sum()) - n_nan)
        words.append(wd)
        out_sites.append(rf.RefinedSite(int(s.site), None if s.keys is None else np.asarray(s.keys), csv, st, used,
                                        move, units, mt, fd, wd))
        points.append(LinesPoints(int(s.site), peak, centre, gap, gap_u, w.kind.copy(), np.where(w.ok, w.amp, np.nan),
                                  float(job.strip_half)))
        all_moves.append(move)
        all_found.append(fd)
        n_all += n
        n_without += n - int(w.ok.sum())
        gaps_all.append(gap[fd])
        n_low_match += int((w.ok & (w.match < min_match)).sum())
        n_low_amp += int((w.ok & (w.amp < min_amp)).sum())
        for kd in gap_kind:
            gap_kind[kd].append(gap[fd & (w.kind == kd)])
    g = np.concatenate(gaps_all) if gaps_all else np.zeros(0)
    g = g[np.isfinite(g)]
    by_kind = {}
    for kd, parts in gap_kind.items():
        v = np.concatenate(parts) if parts else np.zeros(0)
        v = v[np.isfinite(v)]
        by_kind[kd] = (float(v.mean()) if len(v) else float("nan"), float(v.std()) if len(v) else float("nan"),
                       int(len(v)))
    gm = float(g.mean()) if len(g) else float("nan")
    gs = float(g.std()) if len(g) else float("nan")
    sentence = _sentence(n_all, int(sum(int(f.sum()) for f in all_found)), gm, gs, by_kind, job.centre_by)
    sentence += (" Least match %.2f: %d of the %d lines match worse (a higher value finds fewer lines); least height "
                 "%.2f of the mean line's: %d are lower (a line under either is kept at level 2); the centre is read "
                 "at %.2f of the line's height (a higher level moves it toward the top; the counts stay)%s." % (
                     min_match, n_low_match, n_all - n_without, min_amp, n_low_amp, level,
                     "" if not smooth > 0 else "; the match is made on strips smoothed by %.1f px, the points are "
                     "read on the unsmoothed mean line" % smooth))
    summary = rf._summary(np.vstack(all_moves), np.concatenate(all_found), n_all, n_without)
    first = mean_lines[0]
    mean = rf.MeanStructure(np.tile(first.profile[:, None], (1, 2 * max(1, int(round(job.strip_half))) + 1)),
                            (float(max(1, int(round(job.strip_half)))), float(-first.u[0])),
                            (float(max(1, int(round(job.strip_half)))), float(first.centre - first.u[0])),
                            (float(max(1, int(round(job.strip_half)))),
                             float((first.centre if job.point == "centre" else first.peak) - first.u[0])),
                            int(first.n), job.channel, words_kinds + "; " + first.words)
    lines = LinesResult(points, mean_lines, job.point, job.centre_by, float(job.strip_half), n_kinds, gm, gs, by_kind,
                        sentence, min_match, min_amp, level, smooth, n_low_match, n_low_amp,
                        getattr(job, "polarity_x", None), getattr(job, "polarity_y", None),
                        None if getattr(job, "x_pitch", None) is None else float(job.x_pitch))
    args = {"window": float(job.window), "rounds": int(job.rounds), "centre_by": str(job.centre_by),
            "strip_half": float(job.strip_half)}
    return rf.RefineResult(out_sites, mean, rounds, settle, summary, words, lines, args)


def _sentence(n: int, n_found: int, mean: float, sd: float, by_kind: dict, centre_by: str = "mean") -> str:
    """'600 lines (598 found): the centre lies 0.7 px above the peak ...' (rows grow downward: a negative gap is above).
    With two kinds each is told; with `centre_by` 'mean' the gap is the mean line's, carried to every line of its kind
    (the spread between lines is then 0 by construction and is not told), else the average and the spread (sd)."""
    if not n_found or not mean == mean:
        return "%d lines: none found, no comparison." % n

    def where(v):
        return "%.1f px %s" % (abs(v), "above" if v < 0 else "below") if abs(v) >= 0.05 else "0.0 px from"

    names = {0: "first lines of a pair", 1: "second lines"}
    if len(by_kind) > 1:
        s = "%d lines (%d found): the centre lies %s" % (n, n_found, "; ".join(
            "%s the peak on %s" % (where(v[0]), names.get(k, "kind %d" % k)) for k, v in sorted(by_kind.items())))
        if centre_by != "mean":
            s += " (sd %s px)" % ", ".join("%.1f" % v[1] for _k, v in sorted(by_kind.items()))
    else:
        s = "%d lines (%d found): the centre lies %s the peak" % (n, n_found, where(mean))
        if centre_by != "mean":
            s += " on average, sd %.1f px" % sd
    if centre_by == "mean":
        s += (" - the mean line's gap carried to each line of its kind; read on one line's own profile, the foot of a "
              "line is too noisy to tell the gap line by line")
    return s + "."
