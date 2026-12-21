"""The per-site gate of the image recipe (decision D-58; the owner, 2026-12-18: "該Die跳過 不用跳過整片", skip the die, not
the wafer; plan item W11-ml-recipe).

The csv's pooled proof (D-51, `placescore.placement_score`) stays the first gate: it judges what belongs to the csv as a
whole (direction, scale). When it passes, each site (a die's image) gets its own verdict from three checks:

1. **Its own score**: the correlation (|r|) of the check feature (a csv feature that follows the line's brightness, e.g.
   GLR_FSW_L0) with the mean gray level of a small box (`ROI_HALF`: 3 rows by 9 columns, as thin as the line) read at the site's refined points, over
   the positions found, against **its own chance level**: the 99th percentile of |r| over `SHUFFLES` shuffles of the
   values among the positions of the site (the same score, the link between position and value broken, the site's own n and
   own spread). Why the 99th and why the site's own: the pooled proof's chance_p99 is the same level (a site passes when it
   beats what 1 shuffle in 100 reaches), and a pooled chance would let a site with few positions pass on the others' n.
   A site with fewer than `MIN_N` positions read is skipped and says so (a score from so few means nothing: its chance
   level is above 0.7); between `MIN_N` and `ROUGH_N` it is judged, with a note that the score is rough.
2. **Its count check**: the rows and columns the csv has at the site against the lines and gaps the image shows
   (`LinesFit.counts`). A csv with 30 rows over an image with 28 lines cannot be laid on it: the rows have no line to read.
3. **Its share of lines found**: the refinement found `found_share` of the site's positions; under `MIN_FOUND` the features
   would be read mostly at placed, not refined, points.

Per site: `passed` / `skipped`, the reason in words, the numbers. `SiteGate` carries the names `semlab.data`'s
`set_site_gates` takes (`site`, `verdict`, `reason`, `score`, `chance`, `n`, `lines_found`, `lines_asked`), `lines_asked` =
the csv's rows at the site and `lines_found` = the lines the image shows (what the table "lines found of lines asked"
reads); the share of positions the refinement found is `found_share`.

semlab.data is not imported: images and values come in as arrays. numpy only."""
import math
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np

from .errors import Cancelled, MlError
from .lazyimg import image_of
from .placescore import _framed, _read, _sat

ROI_HALF = (1, 4)           # the box read at each refined point: (half along y, half along x) = 3 rows x 9 columns (the
                            # line is thin across and long along: the strip of the refinement, not a square)
SHUFFLES = 1000
CHANCE_PCT = 99.0
MIN_N = 12                  # fewer positions read than this: no score is meaningful, the site is skipped and says so
ROUGH_N = 30                # fewer than this: judged against its own chance, with a note
MIN_FOUND = 0.9             # least share of the site's positions the refinement found
_CHUNK = 1000000            # numbers drawn at once for the shuffles
_VAR_REL = 1e-12            # a variance from sums below this share of the raw sum of squares is 0 (R-81)


@dataclass(frozen=True)
class GateSite:
    """One site for `site_gates`: `image` (2-D, the channel the points were refined on, data bar cut off), `points_px`
    (n x 2 (col, row): the refined points, `RefinedSite.refined_px`), `values` (n: the check feature at each position),
    `found` (n bools: the refinement found the position; None: every finite point), `counts` (`LinesFit.counts[i]`: csv
    rows, lines shown, csv columns, gaps shown; None: not known, no count check), `grid` (W15: n bools, True where the
    position is placed by the grid and not measured: it is not a position the refinement could have found, so it is out of
    the share found; None: none), `grid_counts` (rows, columns the site has placed by the grid: a site whose numbers are not
    those the other sites have, by the median, is skipped: the same comb sits on every die, so one with more rows of its
    own placed by the grid has lost a line; None: not known)."""
    site: int
    image: np.ndarray
    points_px: np.ndarray
    values: np.ndarray
    found: Optional[np.ndarray] = None
    counts: Optional[Tuple[int, int, int, int]] = None
    grid: Optional[np.ndarray] = None
    grid_counts: Optional[Tuple[int, int]] = None


@dataclass(frozen=True)
class SiteGate:
    """One site's verdict. `verdict` 'passed' | 'skipped' (`passed`), `reason` (words: why skipped, or what it passed on),
    `score` (|r| of the check feature against the ROI mean, NaN when not read), `r` (signed), `chance` (the 99th
    percentile of |r| over the site's own shuffles; NaN when not read), `n` (positions read), `lines_found` (lines the
    image shows, None without counts), `lines_asked` (rows the csv has, None without counts), `found_share` (positions
    the refinement found / positions), `count_ok`, `small` ('' or 'few': n under MIN_N, 'rough': under ROUGH_N),
    `reasons` (each failing check on its own), `decided_by` ('gate'), `n_grid` (W15: positions placed by the grid, not
    measured: not scored, not counted in the share found)."""
    site: int
    verdict: str
    reason: str
    score: float
    r: float
    chance: float
    n: int
    lines_found: Optional[int]
    lines_asked: Optional[int]
    found_share: float
    count_ok: bool
    small: str = ""
    reasons: List[str] = field(default_factory=list)
    decided_by: str = "gate"
    n_grid: int = 0

    @property
    def passed(self) -> bool:
        return self.verdict == "passed"


def rect_means(image, half_y: int, half_x: int) -> np.ndarray:
    """The mean of the (2 half_y + 1) x (2 half_x + 1) box centred on every pixel (float64, the image's shape) from one
    summed-area table; NaN where the box leaves the image or holds a NaN (`placescore.box_means` for a box that is not
    square: a thin line is read by a box that is wider along it than across)."""
    a = np.asarray(image, dtype=np.float64)
    if a.ndim != 2:
        raise MlError("An image is 2-D, not of shape %s." % (a.shape,))
    hy, hx = int(half_y), int(half_x)
    if hy < 0 or hx < 0:
        raise MlError("A ROI half width is 0 or more pixels, not %r." % ((hy, hx),))
    rows, cols = a.shape
    out = np.full((rows, cols), np.nan)
    ky, kx = 2 * hy + 1, 2 * hx + 1
    if rows < ky or cols < kx:
        return out
    bad = ~np.isfinite(a)
    s = _sat(np.where(bad, 0.0, a) if bad.any() else a)
    box = s[ky:, kx:] - s[:-ky, kx:] - s[ky:, :-kx] + s[:-ky, :-kx]
    out[hy:rows - hy, hx:cols - hx] = box / float(ky * kx)
    if bad.any():
        nb = _sat(bad.astype(np.float64))
        nbox = nb[ky:, kx:] - nb[:-ky, kx:] - nb[ky:, :-kx] + nb[:-ky, :-kx]
        out[hy:rows - hy, hx:cols - hx][nbox > 0.5] = np.nan
    return out


def _z(v: np.ndarray) -> Tuple[np.ndarray, float]:
    """v less its mean over its spread norm (sum of squares = n * var); (z, sum of squares). A flat vector gives (0, 0)."""
    m = float(v.mean())
    d = v - m
    ss = float(d @ d)
    if not ss > _VAR_REL * max(float(v @ v), 1e-300):
        return np.zeros_like(v), 0.0
    return d, ss


def site_score(image, points_px, values, found=None, half: Tuple[int, int] = ROI_HALF, shuffles: int = SHUFFLES, seed: int = 0,
               boxed: Optional[np.ndarray] = None) -> Tuple[float, float, int, float]:
    """(r, chance, n, nan-share): the correlation of `values` with the (2 half + 1)^2 box mean read at `points_px` over
    the positions found and finite, and the `CHANCE_PCT`th percentile of |r| over `shuffles` shuffles of the values among
    those positions (seeded). NaN, NaN, n when n < 3 or a side is flat."""
    pts = np.asarray(points_px, dtype=np.float64).reshape(-1, 2)
    val = np.asarray(values, dtype=np.float64).ravel()
    if len(pts) != len(val):
        raise MlError("%d points for %d values." % (len(pts), len(val)))
    use = np.isfinite(pts).all(axis=1) & np.isfinite(val)
    if found is not None:
        use &= np.asarray(found, dtype=bool).ravel()
    if boxed is None:
        boxed = rect_means(image, half[0], half[1])
    fr = _framed(boxed)
    m = np.full(len(pts), np.nan)
    idx = np.flatnonzero(use)
    if len(idx):
        m[idx] = _read(fr, pts[idx, 0], pts[idx, 1])
    use &= np.isfinite(m)
    n = int(use.sum())
    if n < 3:
        return float("nan"), float("nan"), n, float("nan")
    a, sa = _z(m[use].astype(np.float64))
    b, sb = _z(val[use])
    if not (sa > 0 and sb > 0):
        return float("nan"), float("nan"), n, float("nan")
    den = math.sqrt(sa * sb)
    r = float(a @ b) / den
    rng = np.random.RandomState(int(seed))
    total = max(1, int(shuffles))
    step = max(1, _CHUNK // n)                         # shuffles at once: at most _CHUNK numbers (memory at 30,000 positions)
    null = np.empty(total)
    for k in range(0, total, step):                    # a loop over chunks of shuffles (one at 600 positions)
        m = min(step, total - k)
        perm = np.argsort(rng.random_sample((m, n)), axis=1)
        null[k:k + m] = np.abs(a[perm] @ b) / den
    chance = float(np.percentile(null, CHANCE_PCT))
    return r, chance, n, 0.0


def _verdict(g: GateSite, r: float, chance: float, n: int, n_pos: int, n_found: int, shuffles: int, n_grid: int = 0,
             grid_note: str = "") -> SiteGate:
    reasons: List[str] = []
    ok_count = True
    lines_found = lines_asked = None
    if g.counts is not None:
        rows, lines, cols, gaps = (int(v) for v in g.counts)
        lines_asked, lines_found = rows, lines
        if rows != lines:
            ok_count = False
            reasons.append("the csv has %d rows, the image shows %d lines" % (rows, lines))
        if cols != gaps:
            ok_count = False
            reasons.append("the csv has %d columns, the image shows %d gaps" % (cols, gaps))
    if grid_note:
        ok_count = False
        reasons.append(grid_note)
    share = float(n_found) / float(n_pos) if n_pos else 0.0
    if n_pos and share < MIN_FOUND:
        reasons.append("the refinement found %d of the %d positions (%.0f %%, under %.0f %%)" % (
            n_found, n_pos, 100.0 * share, 100.0 * MIN_FOUND))
    small = ""
    score = abs(r) if r == r else float("nan")
    if n < MIN_N:
        small = "few"
        reasons.append("only %d position%s read: too few for a score to mean anything (at least %d)" % (
            n, "" if n == 1 else "s", MIN_N))
    elif not score == score:
        reasons.append("the score cannot be taken: the check feature or the image is flat over the %d positions" % n)
    else:
        if n < ROUGH_N:
            small = "rough"
        if not score > chance:
            reasons.append("the score %.2f is not above chance %.2f" % (score, chance))
    if reasons:
        return SiteGate(int(g.site), "skipped", "; ".join(reasons), score, r, chance, n, lines_found, lines_asked, share,
                        ok_count, small, reasons, "gate", n_grid)
    words = "the score %.2f is above chance %.2f (99th percentile of %d shuffles within the site, %d positions)" % (
        score, chance, shuffles, n)
    if g.counts is not None:
        words += "; %d rows and %d columns as the image shows" % (g.counts[0], g.counts[2])
    words += "; %.0f %% of the positions found" % (100.0 * share)
    if n_grid:
        words += "; %d position%s placed by the grid, not measured: left out of the score and the share" % (
            n_grid, "" if n_grid == 1 else "s")
    if small == "rough":
        words += "; only %d positions: the score is rough" % n
    return SiteGate(int(g.site), "passed", words, score, r, chance, n, lines_found, lines_asked, share, True, small, [],
                    "gate", n_grid)


def site_gates(sites: Sequence[GateSite], roi_half: Tuple[int, int] = ROI_HALF, shuffles: int = SHUFFLES, seed: int = 0,
               cancel=None, progress=None) -> List[SiteGate]:
    """The verdict of each site (the module says how), in the order given. `seed` is added to the site's number so that
    every site has its own shuffles; the same seed gives the same verdicts. `cancel`, `progress`: plain callables."""
    out: List[SiteGate] = []
    gcs = [tuple(int(v) for v in g.grid_counts) for g in sites if g.grid_counts is not None]
    typical = None                                                 # what most sites have placed by the grid (rows, columns)
    if gcs:
        typical = (sorted(c[0] for c in gcs)[(len(gcs) - 1) // 2], sorted(c[1] for c in gcs)[(len(gcs) - 1) // 2])
    for k, g in enumerate(sites):                                  # a loop over sites
        if cancel is not None and cancel():
            raise Cancelled("The per-site gate was cancelled.")
        pts = np.asarray(g.points_px, dtype=np.float64).reshape(-1, 2)
        n_grid = 0 if g.grid is None else int(np.asarray(g.grid, dtype=bool).sum())
        n_pos = int(len(pts)) - n_grid
        note = ""
        if typical is not None and g.grid_counts is not None and tuple(int(v) for v in g.grid_counts) != typical:
            note = ("this die has %d rows and %d columns placed by the grid, the other dies %d and %d: a line or gap is "
                    "missing or extra here" % (tuple(int(v) for v in g.grid_counts) + typical))
        fnd = np.isfinite(pts).all(axis=1) if g.found is None else (np.asarray(g.found, dtype=bool).ravel()
                                                                    & np.isfinite(pts).all(axis=1))
        r, chance, n, _ = site_score(image_of(g.image), pts, g.values, fnd, roi_half, shuffles, int(seed) + int(g.site))
        out.append(_verdict(g, r, chance, n, n_pos, int(fnd.sum()), int(shuffles), n_grid, note))
        if progress is not None:
            progress((k + 1) / float(len(sites)), "gate of site %d: %s" % (int(g.site), out[-1].verdict))
    return out


def gate_words(gates: Sequence[SiteGate]) -> str:
    """'3 of 4 sites passed; skipped: site 3 (the score 0.01 is not above chance 0.10)'."""
    sk = [g for g in gates if not g.passed]
    s = "%d of %d sites passed" % (len(gates) - len(sk), len(gates))
    if sk:
        s += "; skipped: " + "; ".join("site %d (%s)" % (g.site, g.reason) for g in sk[:6]) + (" ..." if len(sk) > 6 else "")
    return s + "."
