"""Every position refined on the image before anything is read there (decision D-53 level 3; plan item W8-ml-refine).

The csv gives only an approximate position (the owner, 2026-12-17: under half a pitch as a rule). Level 2
(`profiles.grid_points`) puts each position at the crossing of its row's peak and its column's peak, matched by
order. Level 3, here: the **mean structure** of a care area and channel (the average of the patches at those points,
each patch scaled to mean 0 and spread 1, since every file has its own gain), then around each crossing, within less
than half a pitch, the place where the image matches the mean structure best by normalised correlation, to a fraction
of a pixel. The mean structure is built again from the places found and the search repeated until the places stop
moving (at most `rounds`). Each round the places are moved so that the mean structure's geometric centre (the middle
of its extent at `profiles.EDGE_LEVEL` of its height along x and y: a dot or a bright spot on the rim does not move
it) sits on its middle pixel: the default best point is the structure's centre, the owner's coordinate.

**The best point** is the owner's to name once on the mean structure (`best_point`: a pixel (col, row) of
`MeanStructure.image`); every position's refined point is that same point of its own structure.

The bound: the search reaches WINDOW (0.4) of the pitch from the level-2 point and a refined point that ends half a
pitch or more from it is not taken, so no point can reach a neighbouring structure. A structure whose best match is
below `min_match`, or whose best place is on the window's edge (no maximum inside), is reported not found and kept
at level 2.

**The kind `lines`** (`RefineJob.kind`, D-57; `semlab.ml.fswrefine.refine_lines`, `semlab.ml.fswlines` for levels 1 and 2)
is for lines between bars, where a position is a line, not a grid structure: no mean structure is built. Each line is
read on a strip profile between its two bars (the strip's width is `strip_half`), matched to the mean line of its kind
inside `window` of the smallest spacing between the csv's rows (under half, so no point reaches the other line of a
pair), and TWO best points come from one job, the peak top and the geometric centre, both kept in `RefineResult.lines`
(`point` and `centre_by` choose which is in use). A line not matched (below `min_match`, default 0.5 for this kind, or on
the window's edge) stays at level 2. The grid path above is unchanged.

Reading order: `RefineSite`, `RefineJob` (the request), `refine_positions(job)` [process] -> `RefineResult`
(`RefinedSite` per site, `MeanStructure`, `summary`); `mean_structure(images, points, pitch_px)` alone for a picture.

Pixels: (col, row) of pixel centres, (0, 0) the centre of the top-left pixel, as in profiles. numpy and scipy only;
semlab.data is not imported (the move in csv units comes from the placement's matrix, passed in)."""
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .errors import Cancelled, MlError
from .lazyimg import image_of
from .profiles import EDGE_LEVEL, POLARITIES, _crossing

WINDOW = 0.4                # the search reaches this share of the pitch from the level-2 point
BOUND = 0.5                 # a refined point this share of a pitch or more from its level-2 point is not taken
MIN_MATCH = 0.6             # below this normalised correlation a structure is not found
ROUNDS = 3
SETTLE_PX = 0.1             # the rounds stop when no place moves more than this
CHUNK = 64                  # positions matched at once (memory: CHUNK x the search region)
SUB = 4                # positions whose search regions are summed together (cache-sized blocks)


@dataclass(frozen=True)
class RefineSite:
    """One site of a care area: `image` (2-D, the channel, data bar cut off; the same pixels as the level-2
    points), `start_px` (n x 2, level 2: `Pin.grid_px` or `SiteFit.grid_px`; NaN where a position has none),
    `csv_px` (n x 2, level 1: the csv's own position on the image, `arith.place` of the placement with the site's
    own offset), `keys` (n, any ids of the positions, e.g. site_positions' SRCROW; passed through)."""
    site: int
    image: np.ndarray
    start_px: np.ndarray
    csv_px: np.ndarray
    keys: Optional[np.ndarray] = None
    rows: Optional[np.ndarray] = None            # kind 'lines': each position's csv row (any ids; None: from start_px)
    measured: Optional[np.ndarray] = None        # kind 'lines' (W15): n bools, False = `start_px` is placed by the grid, not
                                                 # measured: not read, not in the mean line, kept as it is with found False
                                                 # (as a position whose match fails); None: every finite start is read


@dataclass(frozen=True)
class RefineJob:
    """`refine_positions`' request: the `sites` of one csv, care area and channel; `pitch_px` (along the image's x,
    along its y: the profiles' pitches); `polarity` ('bright' or 'dark': the structures against the ground, for the
    centre only); `best_point` (col, row on the mean structure's picture; None: its centre); `matrix` (2 x 2 pixels
    per csv unit, the placement's `matrix()`; None: no move in csv units); `channel` (its name, kept with the
    result); `rounds`, `window`, `min_match` as the module says.

    `kind` ('grid': the mean structure above; 'lines': lines between bars, D-57, `semlab.ml.fswrefine`), and for 'lines'
    only: `strip_half` (the strip's half width in pixels, default 4), `point` (the best point in use: 'peak' top or
    geometric 'centre'; both are found by one job and kept in `RefineResult.lines`), `centre_by` ('mean' | 'own' |
    'mix': how the centre is taken); for 'lines' `window` is the share of the smallest spacing between the csv's rows
    the match reaches (under 0.5), and `rounds` is read as it is. Also for 'lines' only, three arguments with today's
    constants as defaults (`semlab.ml.fswrefine`): `min_match` (0 to 0.99, default 0.5), `min_amp` (0 to 1, default 0.3),
    `centre_level` (0.02 to 0.9, default 0.15: changes the centre only), and `smooth_px` (0 to 6 px, default none: the
    strips and the mean line are smoothed for the match only; the points are read on the unsmoothed mean line)."""
    sites: List[RefineSite]
    pitch_px: Tuple[float, float]
    polarity: str = "bright"
    best_point: Optional[Tuple[float, float]] = None
    matrix: Optional[np.ndarray] = None
    channel: str = ""
    rounds: int = ROUNDS
    window: float = WINDOW
    min_match: Optional[float] = None            # None: the kind's own (grid 0.6, lines 0.5)
    kind: str = "grid"
    strip_half: float = 4.0
    point: str = "peak"
    centre_by: str = "mean"
    min_amp: Optional[float] = None              # 'lines' only: the least height as a share of the mean line's (None: 0.3; 0 to 1)
    centre_level: Optional[float] = None         # 'lines' only: the geometric centre's level (None: 0.15; 0.02 to 0.9)
    smooth_px: Optional[float] = None            # 'lines' only: a Gaussian (0 to 6 px) the match is made on (None: none)
    # 'lines' only, W11: what the placing ran with, handed back in `LinesResult` so that the store's fingerprint has it
    # (a refinement does not read them): the polarity of the x gaps ('dark') and of the y lines ('bright'), the x pitch
    # given by hand (px; None: found). None: not said.
    polarity_x: Optional[str] = None
    polarity_y: Optional[str] = None
    x_pitch: Optional[float] = None


@dataclass(frozen=True)
class MeanStructure:
    """The mean structure: `image` ((2 hy + 1) x (2 hx + 1), about one pitch each way; the mean of the patches each
    scaled to mean 0 and spread 1); `origin` (col, row on it: where a position's matched point sits, its middle
    pixel); `centre` (the structure's geometric centre on it); `best_point` (the point named, default `centre`);
    `n_used`: patches averaged; `channel`; `words`."""
    image: np.ndarray
    origin: Tuple[float, float]
    centre: Tuple[float, float]
    best_point: Tuple[float, float]
    n_used: int
    channel: str
    words: str


@dataclass(frozen=True)
class RefinedSite:
    """One site's positions (in the order given): `refined_px` (n x 2: the best point of its own structure; the
    level-2 point where not found; NaN without one), `level2_px`, `csv_px`, `move_px` (refined minus the csv's
    position: dx, dy in pixels), `move_units` (the same in csv units through the matrix; NaN without one), `match`
    (the best normalised correlation, NaN without a level-2 point), `found`, `keys`, `words`."""
    site: int
    keys: Optional[np.ndarray]
    csv_px: np.ndarray
    level2_px: np.ndarray
    refined_px: np.ndarray
    move_px: np.ndarray
    move_units: np.ndarray
    match: np.ndarray
    found: np.ndarray
    words: str


@dataclass(frozen=True)
class RefineResult:
    """`sites` (in the order asked), `mean` (the final MeanStructure), `rounds` run, `settle_px` (per round the
    largest move of a found place from the round before), `summary` ('1800 positions: median 3.3 px, max 11.2; 3
    not found': the moves from the csv's positions of the found ones), `words` (one line per site)."""
    sites: List[RefinedSite]
    mean: MeanStructure
    rounds: int
    settle_px: List[float]
    summary: str
    words: List[str]
    lines: Optional[Any] = None                 # kind 'lines': `fswrefine.LinesResult` (both point sets, mean lines)
    # W11 (E-577): the arguments the refinement ran with, a plain mapping of numbers and text, for the store's
    # fingerprint: the kind grid's own (polarity, window, min_match, rounds), the kind lines' (window, rounds,
    # centre_by, strip_half: the others are `lines.min_match` ... and kept by their own names)
    args: Dict[str, Any] = field(default_factory=dict)


# ------------------------------------------------------------------------------------------------ the pieces

def _halves(pitch_px: Sequence[float]) -> Tuple[int, int]:
    px, py = (float(v) for v in pitch_px)
    if not (px > 2 and py > 2):
        raise MlError("A pitch of more than 2 pixels each way is needed to refine, not %r." % (tuple(pitch_px),))
    return int(math.floor(0.5 * px)), int(math.floor(0.5 * py))


def _padded(image, margin: int) -> np.ndarray:
    a = np.asarray(image, dtype=np.float32)
    if a.ndim != 2:
        raise MlError("An image is 2-D, not of shape %s." % (a.shape,))
    fill = float(np.nanmedian(a[::4, ::4])) if a.size else 0.0
    out = np.pad(a, margin, mode="constant", constant_values=fill)
    if np.isnan(out).any():
        out = np.where(np.isnan(out), fill, out)
    return out


def _patches(padded: np.ndarray, margin: int, pts: np.ndarray, hx: int, hy: int) -> np.ndarray:
    """N x (2 hy + 1) x (2 hx + 1) patches centred on `pts` (col, row; to a fraction of a pixel, bilinear), each
    scaled to mean 0 and spread 1 (a flat patch stays 0)."""
    from scipy.ndimage import map_coordinates
    dy = np.arange(-hy, hy + 1, dtype=np.float64)
    dx = np.arange(-hx, hx + 1, dtype=np.float64)
    n = len(pts)
    co = np.empty((2, n, len(dy), len(dx)))                      # the coordinates made in place, once (W14)
    co[0] = (pts[:, 1, None, None] + margin) + dy[None, :, None]
    co[1] = (pts[:, 0, None, None] + margin) + dx[None, None, :]
    p = map_coordinates(padded, co.reshape(2, -1), order=1, mode="nearest").reshape(n, len(dy), len(dx))
    p = p - p.mean(axis=(1, 2), keepdims=True)
    sd = np.sqrt((p * p).mean(axis=(1, 2), keepdims=True))
    return np.where(sd > 0, p / np.where(sd > 0, sd, 1.0), 0.0)


def _extent_middle(q: np.ndarray) -> float:
    """The middle of the central bump's extent at EDGE_LEVEL of its height (as `profiles._extent_centres`); NaN
    when a side has no fall."""
    n = len(q)
    lo, hi = n // 4, n - n // 4
    top = int(lo + np.argmax(q[lo:hi]))
    lv = int(np.argmin(q[:top + 1]))
    rv = int(top + np.argmin(q[top:]))
    if lv >= top or rv <= top:
        return float("nan")
    t = float(q[top])
    left = _crossing(q, top, lv, float(q[lv]) + EDGE_LEVEL * (t - float(q[lv])))
    right = _crossing(q, top, rv, float(q[rv]) + EDGE_LEVEL * (t - float(q[rv])))
    return 0.5 * (left + right)


def _centre_of(image: np.ndarray, polarity: str) -> Tuple[float, float]:
    """The geometric centre (col, row) of a mean structure: the middle of its x and y profiles' extents; its middle
    pixel where a profile shows no bump."""
    m = -image if polarity == "dark" else image
    h, w = m.shape
    cx = _extent_middle(m.mean(axis=0))
    cy = _extent_middle(m.mean(axis=1))
    return (cx if cx == cx else float(w // 2), cy if cy == cy else float(h // 2))


def _mean_of(padded: List[np.ndarray], margin: int, pts: List[np.ndarray], hx: int, hy: int
              ) -> Tuple[np.ndarray, int]:
    total = np.zeros((2 * hy + 1, 2 * hx + 1))
    n = 0
    for img, p in zip(padded, pts):                    # a loop over sites (images)
        if len(p):
            total += _patches(img, margin, p, hx, hy).sum(axis=0)
            n += len(p)
    return (total / n if n else total), n


def _structure(image: np.ndarray, n: int, hx: int, hy: int, polarity: str, best_point, channel: str
               ) -> MeanStructure:
    origin = (float(hx), float(hy))
    centre = _centre_of(image, polarity)
    best = centre if best_point is None else (float(best_point[0]), float(best_point[1]))
    if not (0 <= best[0] <= 2 * hx and 0 <= best[1] <= 2 * hy):
        raise MlError("The best point %r is not on the mean structure (%d x %d pixels)." % (best_point, 2 * hx + 1,
                                                                                         2 * hy + 1))
    words = ("mean structure of %d patches (%d x %d px)%s; its centre (%.1f, %.1f); the best point (%.1f, %.1f)%s"
             % (n, 2 * hx + 1, 2 * hy + 1, " of " + channel if channel else "", centre[0], centre[1], best[0],
                best[1], " (the centre)" if best_point is None else ""))
    return MeanStructure(image, origin, centre, best, int(n), channel, words)


def mean_structure(images: Sequence[np.ndarray], points: Sequence[np.ndarray], pitch_px: Sequence[float],
                   polarity: str = "bright", best_point: Optional[Tuple[float, float]] = None,
                   channel: str = "") -> MeanStructure:
    """The mean structure of a care area and channel: the average of the patches (about one pitch each way) at
    `points` (per image n x 2 (col, row), level 2; NaN rows left out), each scaled to mean 0 and spread 1. Its
    `centre` is the structure's geometric centre, `best_point` the one named (default the centre)."""
    if polarity not in POLARITIES:
        raise MlError("A polarity is 'bright' or 'dark', not %r." % (polarity,))
    hx, hy = _halves(pitch_px)
    margin = hx + hy + 2
    pads, pts = [], []
    for img, p in zip(images, points):
        p = np.asarray(p, dtype=np.float64).reshape(-1, 2)
        pads.append(_padded(img, margin))
        pts.append(p[np.isfinite(p).all(axis=1)])
    m, n = _mean_of(pads, margin, pts, hx, hy)
    if not n:
        raise MlError("No position has a level-2 point: there is no mean structure.")
    return _structure(m, n, hx, hy, polarity, best_point, channel)


class _Matcher(object):
    """The normalised correlation of a template ((2 hy + 1) x (2 hx + 1)) with the image at every whole-pixel move
    of up to (rx, ry) from fixed integer centres (col, row). The search regions do not change from round to round,
    so their FFTs (float32) and window norms (integral images of the region less its mean, float64) are made once,
    in chunks of CHUNK positions, kept while they fit CACHE_BYTES; each round multiplies by the template's FFT."""

    CACHE_BYTES = 400 * 2 ** 20      # the cache of ALL sites together (W14: never one per site)

    def __init__(self, padded: np.ndarray, margin: int, centres: np.ndarray, hx: int, hy: int, rx: int, ry: int,
                 cache: Optional[dict] = None, keep: bool = False):
        """`cache` is the site's own dict, handed in by the job so that the matcher (and the padded image it holds)
        can be dropped between rounds; `keep` says whether this site's chunks are put in it."""
        from scipy.fft import next_fast_len
        self.padded, self.margin, self.centres = padded, margin, centres
        self.hx, self.hy, self.rx, self.ry = hx, hy, rx, ry
        th, tw = 2 * hy + 1, 2 * hx + 1
        self.h, self.w = 2 * ry + th, 2 * rx + tw
        self.fs = (next_fast_len(self.h, real=True), next_fast_len(self.w, real=True))
        self.keep = keep
        self.cache = {} if cache is None else cache

    def cache_bytes(self) -> int:
        """What this site's cache would hold if every chunk were kept."""
        per = self.fs[0] * (self.fs[1] // 2 + 1) * 8 + (2 * self.ry + 1) * (2 * self.rx + 1) * 8
        return len(self.centres) * per

    def _chunk(self, c0: int):
        from scipy.fft import rfft2
        if c0 in self.cache:
            return self.cache[c0]
        th, tw = 2 * self.hy + 1, 2 * self.hx + 1
        ry, rx = self.ry, self.rx
        c = self.centres[c0:c0 + CHUNK]
        rows = (c[:, 1] - ry - self.hy + self.margin)[:, None] + np.arange(self.h)[None, :]
        cols = (c[:, 0] - rx - self.hx + self.margin)[:, None] + np.arange(self.w)[None, :]
        n = len(c)
        f = np.empty((n, self.fs[0], self.fs[1] // 2 + 1), dtype=np.complex64)
        var = np.empty((n, 2 * ry + 1, 2 * rx + 1))
        s1 = np.zeros((SUB, self.h + 1, self.w + 1))
        s2 = np.zeros((SUB, self.h + 1, self.w + 1))

        def box(s, k):
            return (s[:k, th:th + 2 * ry + 1, tw:tw + 2 * rx + 1] - s[:k, :2 * ry + 1, tw:tw + 2 * rx + 1]
                    - s[:k, th:th + 2 * ry + 1, :2 * rx + 1] + s[:k, :2 * ry + 1, :2 * rx + 1])

        area = float(th * tw)
        top = 0.0
        for j in range(0, n, SUB):          # blocks of SUB positions: the same sums, in cache (per position alone)
            k = min(SUB, n - j)
            reg = self.padded[rows[j:j + k, :, None], cols[j:j + k, None, :]]
            reg = reg - reg.mean(axis=(1, 2), keepdims=True, dtype=np.float64).astype(np.float32)
            f[j:j + k] = rfft2(reg, s=self.fs)
            r64 = reg.astype(np.float64)
            sq = r64 * r64
            top = max(top, float(sq.max()))
            np.cumsum(np.cumsum(r64, axis=1), axis=2, out=s1[:k, 1:, 1:])
            np.cumsum(np.cumsum(sq, axis=1), axis=2, out=s2[:k, 1:, 1:])
            b1 = box(s1, k)
            var[j:j + k] = box(s2, k) - b1 * b1 / area
        floor = 1e-12 * top * area + 1e-30
        norm = np.sqrt(np.maximum(var, floor))
        if self.keep:
            self.cache[c0] = (f, norm)
        return f, norm

    def ncc(self, template: np.ndarray) -> np.ndarray:
        """N x (2 ry + 1) x (2 rx + 1)."""
        from scipy.fft import irfft2, rfft2
        t0 = template - template.mean()
        tn = float(np.sqrt((t0 * t0).sum()))
        if not tn > 0:
            raise MlError("The mean structure is flat: nothing to match.")
        ft = np.conj(rfft2(t0.astype(np.float32), s=self.fs))
        out = np.empty((len(self.centres), 2 * self.ry + 1, 2 * self.rx + 1))
        for c0 in range(0, len(self.centres), CHUNK):  # chunks of positions
            f, norm = self._chunk(c0)
            num = irfft2(f * ft, s=self.fs)[:, :2 * self.ry + 1, :2 * self.rx + 1]
            out[c0:c0 + len(norm)] = num / (norm * tn)
        return out


def _vertex(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> np.ndarray:
    """Per element the vertex of the parabola through (-1, a), (0, b), (1, c), within [-0.5, 0.5]."""
    den = a - 2.0 * b + c
    with np.errstate(invalid="ignore", divide="ignore"):
        v = np.where(den < 0, 0.5 * (a - c) / np.where(den < 0, den, -1.0), 0.0)
    return np.clip(v, -0.5, 0.5)


def _best(ncc: np.ndarray, rx: int, ry: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(move (dx, dy) from the centre to a fraction of a pixel, the best value, inside: the best is not on the
    window's edge)."""
    n = len(ncc)
    flat = ncc.reshape(n, -1)
    i = np.argmax(flat, axis=1)
    iy, ix = np.unravel_index(i, ncc.shape[1:])
    val = flat[np.arange(n), i]
    inside = (iy > 0) & (iy < 2 * ry) & (ix > 0) & (ix < 2 * rx)
    k = np.arange(n)
    jy0, jy1 = np.clip(iy - 1, 0, 2 * ry), np.clip(iy + 1, 0, 2 * ry)
    jx0, jx1 = np.clip(ix - 1, 0, 2 * rx), np.clip(ix + 1, 0, 2 * rx)
    fy = np.where(inside, _vertex(ncc[k, jy0, ix], val, ncc[k, jy1, ix]), 0.0)
    fx = np.where(inside, _vertex(ncc[k, iy, jx0], val, ncc[k, iy, jx1]), 0.0)
    return np.column_stack([ix - rx + fx, iy - ry + fy]), val, inside


# ----------------------------------------------------------------------------------------------------- the job

def _summary(moves: np.ndarray, found: np.ndarray, n: int, without: int) -> str:
    d = np.hypot(moves[:, 0], moves[:, 1])[found]
    d = d[np.isfinite(d)]
    s = "%d positions" % n
    if len(d):
        s += ": median %.1f px, max %.1f" % (float(np.median(d)), float(d.max()))
    lost = n - int(found.sum()) - without
    s += "; %d not found" % lost
    if without:
        s += "; %d without a level-2 point" % without
    return s


def refine_positions(job: RefineJob, cancel=None, progress=None) -> RefineResult:
    """[process] Level 3 of D-53 for one csv, care area and channel (the module says how). `cancel`, `progress`:
    plain callables (cancel() True stops between rounds with Cancelled; progress(fraction, text))."""
    if job.kind == "lines":
        from .fswrefine import refine_lines
        return refine_lines(job, cancel, progress)
    if job.kind != "grid":
        raise MlError("A kind of structure is 'grid' or 'lines', not %r." % (job.kind,))
    if job.polarity not in POLARITIES:
        raise MlError("A polarity is 'bright' or 'dark', not %r." % (job.polarity,))
    if not 0 < float(job.window) < BOUND:
        raise MlError("The search window is under half a pitch (0 < window < %.1f), not %r." % (BOUND, job.window))
    hx, hy = _halves(job.pitch_px)
    rx = max(1, int(math.floor(float(job.window) * float(job.pitch_px[0]))))
    ry = max(1, int(math.floor(float(job.window) * float(job.pitch_px[1]))))
    margin = hx + hy + rx + ry + 2
    # W14 (E-645): no site's padded image is kept between steps: each step reads the image (a function reads its file)
    # as a local inside its loop over sites; the FFT cache of the search regions is kept only while all sites' caches
    # together fit CACHE_BYTES (a small job), else a round makes them again. The sums run in the same order as before.
    starts, oks = [], []
    for s in job.sites:
        st = np.asarray(s.start_px, dtype=np.float64).reshape(-1, 2)
        starts.append(st)
        oks.append(np.isfinite(st).all(axis=1))
    if not any(o.any() for o in oks):
        raise MlError("No position has a level-2 point: nothing is refined.")
    # round 0: the mean at level 2
    places = [st[o].copy() for st, o in zip(starts, oks)]
    found = [np.ones(int(o.sum()), dtype=bool) for o in oks]
    match = [np.full(int(o.sum()), np.nan) for o in oks]
    total = np.zeros((2 * hy + 1, 2 * hx + 1))
    n_used = 0
    for s, p in zip(job.sites, places):                 # a loop over sites (images)
        if len(p):
            total += _patches(_padded(image_of(s.image), margin), margin, p, hx, hy).sum(axis=0)
            n_used += len(p)
    m = total / n_used if n_used else total
    bases = [np.floor(st[o] + 0.5).astype(np.int64) for st, o in zip(starts, oks)]
    caches = [{} for _ in bases]
    budget = [float(_Matcher.CACHE_BYTES)]
    keeps = [None] * len(bases)
    min_match = MIN_MATCH if job.min_match is None else float(job.min_match)
    settle = []
    rounds = 0
    for rnd in range(max(1, int(job.rounds))):         # a loop over rounds (two or three)
        if cancel is not None and cancel():
            raise Cancelled("The refinement was cancelled.")
        new = []
        total = np.zeros((2 * hy + 1, 2 * hx + 1))
        n_used = 0
        for i, (s, b) in enumerate(zip(job.sites, bases)):   # a loop over sites (images)
            if not len(b):
                new.append(np.zeros((0, 2)))
                continue
            pad = _padded(image_of(s.image), margin)
            mt_ = _Matcher(pad, margin, b, hx, hy, rx, ry, caches[i], bool(keeps[i]))
            if keeps[i] is None:
                need = mt_.cache_bytes()
                keeps[i] = mt_.keep = need <= budget[0]
                if keeps[i]:
                    budget[0] -= need
            mv, val, inside = _best(mt_.ncc(m), rx, ry)
            new.append(b + mv)
            match[i] = val
            found[i] = inside & (val >= min_match)
            # the mean again from the found places (taken before the move below), on the image in hand
            if found[i].any():
                total += _patches(pad, margin, new[i][found[i]], hx, hy).sum(axis=0)
                n_used += int(found[i].sum())
            del mt_, pad
        # every place then moved so that the mean's geometric centre is its middle pixel (the small picture moved
        # with them, not built again)
        m = total / n_used if n_used else total
        c = _centre_of(m, job.polarity)
        shift = np.array([c[0] - hx, c[1] - hy])
        new = [p + shift for p in new]
        from scipy.ndimage import shift as _nd_shift
        m = _nd_shift(m, (-shift[1], -shift[0]), order=1, mode="nearest")
        moved = max([float(np.abs(p - q)[f].max()) for p, q, f in zip(new, places, found) if f.any()] or [0.0])
        settle.append(moved)
        places = new
        rounds = rnd + 1
        if progress is not None:
            progress(rounds / float(max(1, int(job.rounds))), "round %d: places moved up to %.2f px" % (rounds, moved))
        if moved < SETTLE_PX:
            break
    if not n_used:
        raise MlError("No structure matched the mean structure: nothing is refined.")
    mean = _structure(m, n_used, hx, hy, job.polarity, job.best_point, job.channel)
    off = np.array([mean.best_point[0] - hx, mean.best_point[1] - hy])
    inv = None
    if job.matrix is not None:
        a = np.asarray(job.matrix, dtype=np.float64)
        if a.shape != (2, 2) or abs(float(np.linalg.det(a))) < 1e-300:
            raise MlError("The placement's matrix is 2 x 2 and invertible, not %r." % (job.matrix,))
        inv = np.linalg.inv(a)
    pitch = np.array([float(job.pitch_px[0]), float(job.pitch_px[1])])
    out, words = [], []
    all_moves, all_found, n_all, n_without = [], [], 0, 0
    for s, st, o, p, f, v in zip(job.sites, starts, oks, places, found, match):
        n = len(st)
        refined = st.copy()
        fd = np.zeros(n, dtype=bool)
        mt = np.full(n, np.nan)
        idx = np.flatnonzero(o)
        cand = p + off
        # the bound: a point half a pitch or more from its level-2 point is not taken
        near = (np.abs(cand - st[o]) < BOUND * pitch[None, :]).all(axis=1)
        ok = f & near
        refined[idx[ok]] = cand[ok]
        fd[idx[ok]] = True
        mt[idx] = v
        csv = np.asarray(s.csv_px, dtype=np.float64).reshape(-1, 2)
        if len(csv) != n:
            raise MlError("Site %d: %d csv positions for %d level-2 points." % (int(s.site), len(csv), n))
        move = refined - csv
        units = (move @ inv.T) if inv is not None else np.full((n, 2), np.nan)
        lost = int(o.sum()) - int(fd.sum())
        d = np.hypot(move[fd, 0], move[fd, 1])
        w = "site %d: %d positions, %d refined" % (int(s.site), n, int(fd.sum()))
        if len(d):
            w += ", moved median %.1f px (max %.1f), match %.2f to %.2f" % (
                float(np.median(d)), float(d.max()), float(np.nanmin(mt[fd])), float(np.nanmax(mt[fd])))
        if lost:
            w += "; %d not found (kept at level 2)" % lost
        if n - int(o.sum()):
            w += "; %d without a level-2 point" % (n - int(o.sum()))
        words.append(w)
        out.append(RefinedSite(int(s.site), None if s.keys is None else np.asarray(s.keys), csv, st, refined, move,
                               units, mt, fd, w))
        all_moves.append(move)
        all_found.append(fd)
        n_all += n
        n_without += n - int(o.sum())
    summary = _summary(np.vstack(all_moves), np.concatenate(all_found), n_all, n_without)
    args = {"polarity": str(job.polarity), "window": float(job.window), "rounds": int(job.rounds),
            "min_match": float(MIN_MATCH if job.min_match is None else job.min_match)}
    return RefineResult(out, mean, rounds, settle, summary, words, None, args)
