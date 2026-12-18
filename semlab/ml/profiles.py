"""Positions placed on a SEM image by profiles (decisions D-52, D-53 level 2; plan item W8-ml-profiles).

The owner's way: a ROI of the image, its y and x projection profiles (the mean of each row and of each column), one
peak of each pinned to a csv row and a csv column, the rest from the csv's spacing. The csv's positions are
approximate (the owner, 2026-12-17), so the csv is matched to the peaks BY ORDER: the csv's distinct rows (and
columns) are counted, row k is the k-th peak from the pinned one, and the csv's spacing only says how many peaks a
gap skips. No tilt is searched for: rows and columns run along the image's axes.

Reading order:
- `roi_profiles(image, roi)`: the two mean profiles of a ROI and the guess bright or dark (`Profiles`);
- `profile_peaks(profile, polarity)`: peak centres to a fraction of a pixel, the pitch, how regular (`Peaks`);
- `csv_axis(values)`: the csv's distinct rows along one axis, their pitch and how many pitches each lies from the
  first (`CsvAxis`);
- `scale_from_pitch(pitch_px, csv_pitch)`: pixels per csv unit and the words the tab prints (`PitchScale`);
- `propose_orientation(peaks_y, peaks_x, positions)`: the scale and the turn of 90 (`Orientation`, `by`): told by the
  pitches where the profiles' pitches differ, else by the counts (the profile holding as many peaks as the csv has
  rows is the rows' one), else by the extents, else not; `shared_turn` gives a care area that cannot tell its turn
  that of another care area of the csv;
- the csv's rows on the image's lines (W8-ml-refine): one scale for both axes (`_fit_scale`), the rows' steps read on
  the image by order at the least cost (`_order_lines`: a row a pitch off, a row on a line without a peak and a
  line with a peak passed over each cost about as much), the flip by the cost of each way with the comb moved
  freely (`_sign_by_fit`), never by the csv's spacing alone (a spacing of 1.8 pitches is a gap or two rows 0.4 out);
- the scale (W8-ml-pin-scale, E-521): the csv's rows of both axes fitted on the lines they took by order, one scale
  (`one_scale`: the csv is the side with the error, so never the pixels fitted on the csv), and the owner's pixel
  size (1 or 0.5 nm/px, csv in um or mm: `candidate_scales`) taken where the fit cannot tell it from its own;
- `comb_fit(peaks, values, sign, scale)`: the candidates one pitch apart for one axis (`CombFit`);
- `pin(...)`: the placement from a pick on each profile and a csv position (`Pin`: the placement the store takes,
  the ticks and their distances, the flip as decided by the fit or said undecided, the grid points of level 2);
- `grid_points(...)`: the pixel of (row i, column j) as the crossing of the matched row peak and column peak
  (level 2 of D-53; level 3, the match against the mean structure, is `semlab.ml.refine`);
- `fit_sites(job)` [process]: the other sites of a csv and care area fitted within half a pitch (`SitesFit`).

One arithmetic: semlab.data and semlab.ml do not import each other (docs/spec/architecture.md), so every pixel
reported here is computed by the caller's placement arithmetic, passed as `arith`: an object with `place`,
`Placement` and `site_centre` (the module `semlab.data.placement` itself, or `arithmetic_of(that module)` for a
job, whose fields pickle by reference). A placement made here is `arith.Placement(...)`, the record
`Workspace.set_placement` stores; a site's own offset is the (x, y) `Workspace.set_site_offset` stores.

Pixels: (col, row) of pixel centres, (0, 0) the centre of the top-left pixel, row growing down. A profile's sample
i is the image row (or column) roi.top + i (roi.left + i). numpy and scipy only."""
import math
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np

from .errors import MlError
from .lazyimg import image_of

POLARITIES = ("bright", "dark")
MIN_PITCH_PX = 3.0          # peaks closer than this are not a pitch
# A repeating structure: the profile's autocorrelation at its pitch at least MIN_REPEAT (0.25: a row of structures
# missing lowers it; qa's pads read 0.78 or more), at least MIN_PEAKS peaks, and the peaks on a comb: their rms
# distance from it at most COMB_SPREAD of the pitch (qa's pads: 0.0045). Smoothed noise profiles gave 3 or 4
# peaks within 0.003 to 0.05 of a pitch 45 times in 600 under a looser rule (3 peaks, 0.06): tests/ml/test_profiles.
MIN_REGULARITY = 0.5        # the words' reference: a profile alike period by period
MIN_REPEAT = 0.25
COMB_SPREAD = 0.02
MIN_PEAKS = 4
SCALE_AGREE = 0.03          # two scales within 3 % of each other are one (square pixels)
OFF_PEAK = 0.25             # a csv row farther than this many pitches from its peak is marked
SITE_OK_MATCHED = 0.75      # a site is listed as sitting well when this share of its rows and columns find a peak
SITE_RMS = 0.35             # ... and the csv sits within this rms share of a pitch from them (D-53: the csv's error,
                            # under half a pitch as a rule, is the csv's; qa's placed_approx reads 0.28 at most)


# ------------------------------------------------------------------------------------------- the arithmetic

@dataclass(frozen=True)
class Arithmetic:
    """The placement arithmetic of the caller (semlab.data.placement's `place`, `Placement`, `site_centre`), as
    function references that pickle into a process job."""
    place: Any
    Placement: Any
    site_centre: Any


def arithmetic_of(module) -> Arithmetic:
    """`Arithmetic` of a module (or object) with `place`, `Placement` and `site_centre`."""
    for name in ("place", "Placement", "site_centre"):
        if not hasattr(module, name):
            raise MlError("The placement arithmetic needs %s (pass semlab.data.placement)." % name)
    return Arithmetic(module.place, module.Placement, module.site_centre)


def _unit_matrix(arith, rotation: float, flip: str) -> np.ndarray:
    """A of scale 1 (the turn and flip only), through the caller's Placement."""
    return np.asarray(arith.Placement(1.0, 1.0, float(rotation), str(flip)).matrix(), dtype=np.float64)


def _axes_of(arith, rotation: float, flip: str) -> Tuple[int, float, int, float]:
    """(csv axis along the image's rows, its sign, csv axis along the image's columns, its sign) of an axis-aligned
    turn and flip: the image row grows with sign * k * the csv coordinate of that axis (0: x, 1: y)."""
    a = _unit_matrix(arith, rotation, flip)
    if abs(abs(a[1, 0]) + abs(a[1, 1]) - 1.0) > 1e-9 or abs(a[0, 0] * a[1, 0] + a[0, 1] * a[1, 1]) > 1e-9:
        raise MlError("Profiles place by turns of 90 degrees only, not %g." % float(rotation))
    ar = int(np.argmax(np.abs(a[1])))
    ac = int(np.argmax(np.abs(a[0])))
    return ar, float(np.sign(a[1, ar])), ac, float(np.sign(a[0, ac]))


_TURNS = ((0.0, "none"), (90.0, "none"), (180.0, "none"), (270.0, "none"),
          (0.0, "x"), (90.0, "x"), (180.0, "x"), (270.0, "x"))


def _orientation_of(arith, ar: int, sr: float, ac: int, sc: float) -> Tuple[float, str]:
    """The (rotation, flip) whose axes and signs are these (flip 'none' first, then 'x')."""
    for rot, fl in _TURNS:
        if _axes_of(arith, rot, fl) == (ar, sr, ac, sc):
            return rot, fl
    raise MlError("No turn and flip has these axes.")  # pragma: no cover - the eight cover every case


# ------------------------------------------------------------------------------------------------ profiles

@dataclass(frozen=True)
class Profiles:
    """The two mean profiles of a ROI. `y`: one value per image row (the mean over the ROI's columns), its sample i
    is image row roi[1] + i; `x`: one per image column, sample i is column roi[0] + i. `roi`: (left, top, right,
    bottom), right and bottom excluded. `polarity_guess`: 'bright' when the structures are likely brighter than the
    ground (the ROI's gray levels lean up: the ground is most of the area), 'dark' otherwise; `skew`: that lean."""
    y: np.ndarray
    x: np.ndarray
    roi: Tuple[int, int, int, int]
    polarity_guess: str
    skew: float

    @property
    def y_start(self) -> int:
        return int(self.roi[1])

    @property
    def x_start(self) -> int:
        return int(self.roi[0])


def _roi(image: np.ndarray, roi) -> Tuple[int, int, int, int]:
    h, w = image.shape
    if roi is None:
        return 0, 0, int(w), int(h)
    try:
        left, top, right, bottom = (int(round(float(v))) for v in roi)
    except (TypeError, ValueError):
        raise MlError("A ROI is (left, top, right, bottom) in pixels, not %r." % (roi,))
    left, top = max(0, left), max(0, top)
    right, bottom = min(int(w), right), min(int(h), bottom)
    if right - left < 2 or bottom - top < 2:
        raise MlError("The ROI %r leaves less than 2 x 2 pixels of the %d x %d image." % (roi, w, h))
    return left, top, right, bottom


def roi_profiles(image, roi: Optional[Sequence[float]] = None) -> Profiles:
    """The y and x mean profiles of `image` (2-D, any number type; sumExternal as read) inside `roi` (left, top,
    right, bottom in pixels, right and bottom excluded; None: the whole image: cut the data bar off before, with
    `read_channel(crop_bottom=)`). NaN pixels are left out of the means."""
    a = np.asarray(image)
    if a.ndim != 2:
        raise MlError("An image is 2-D, not of shape %s." % (a.shape,))
    left, top, right, bottom = _roi(a, roi)
    sub = a[top:bottom, left:right]
    if sub.dtype.kind not in "fiub":
        raise MlError("An image holds numbers, not %s." % (sub.dtype,))
    # the means in float64 without a float64 copy of the image (a 2048 px image is 4 M pixels)
    floating = sub.dtype.kind == "f"
    if floating and np.isnan(sub).any():
        ok = ~np.isnan(sub)
        z = np.where(ok, sub, 0.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            y = z.sum(axis=1, dtype=np.float64) / ok.sum(axis=1)
            x = z.sum(axis=0, dtype=np.float64) / ok.sum(axis=0)
    else:
        y = sub.mean(axis=1, dtype=np.float64)
        x = sub.mean(axis=0, dtype=np.float64)
    # the lean of the gray levels from a sample of at most about 65,000 pixels
    step = max(1, int(math.sqrt(sub.size / 65536.0)))
    v = np.asarray(sub[::step, ::step], dtype=np.float64).ravel()
    v = v[np.isfinite(v)]
    skew = 0.0
    if v.size > 2:
        sd = float(v.std())
        if sd > 0:
            skew = float(np.mean(((v - v.mean()) / sd) ** 3))
    return Profiles(y, x, (left, top, right, bottom), "bright" if skew >= 0 else "dark", skew)


# --------------------------------------------------------------------------------------------------- peaks

@dataclass(frozen=True)
class Peaks:
    """The peaks of one profile. `centres`: in image pixels (start + sample), to a fraction of a pixel, ascending;
    `heights`: the smoothed profile at each (bright up); `lattice`: each peak's count of pitches from the first
    (a gap in the structures skips numbers); `pitch_px`: the spacing (NaN when none); `regularity`: the profile's
    autocorrelation at that pitch (1: every period alike; below MIN_REGULARITY: no repeating structure);
    `spread_px`: the rms distance of the peaks from a comb of that pitch; `polarity`: 'bright' (peaks are the
    structures) or 'dark' (the profile turned over); `found`: a repeating structure was found; `words`: one line."""
    centres: np.ndarray
    heights: np.ndarray
    lattice: np.ndarray
    pitch_px: float
    regularity: float
    spread_px: float
    polarity: str
    found: bool
    words: str
    start: int = 0
    n_samples: int = 0

    def nearest(self, px: float) -> int:
        """The index of the peak nearest pixel `px` (the snap of a click); -1 when there is none."""
        if not len(self.centres):
            return -1
        return int(np.argmin(np.abs(self.centres - float(px))))


def _detrend(p: np.ndarray) -> np.ndarray:
    n = len(p)
    t = np.arange(n, dtype=np.float64)
    good = np.isfinite(p)
    if good.sum() < 2:
        return np.zeros(n)
    q = np.where(good, p, np.interp(t, t[good], p[good]))
    tm = t - t.mean()
    slope = float((tm * (q - q.mean())).sum() / (tm * tm).sum())
    return q - q.mean() - slope * tm


def _smooth(q: np.ndarray, sigma: float) -> np.ndarray:
    if sigma < 0.5:
        return q.copy()
    r = int(math.ceil(3.0 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(q, r, mode="edge"), k, mode="valid")


def _autocorr(q: np.ndarray) -> np.ndarray:
    """Autocorrelation of q per lag 0..n-1, each lag's sum over its overlap divided by the overlap, over lag 0."""
    n = len(q)
    m = 1
    while m < 2 * n:
        m *= 2
    f = np.fft.rfft(q, m)
    ac = np.fft.irfft(f * np.conj(f), m)[:n]
    ac = ac / (n - np.arange(n))
    return ac / ac[0] if ac[0] > 0 else np.zeros(n)


def _parabola(y0: float, y1: float, y2: float) -> float:
    """The vertex of the parabola through (-1, y0), (0, y1), (1, y2), in [-0.5, 0.5]."""
    den = y0 - 2.0 * y1 + y2
    if den >= 0:
        return 0.0
    return float(min(0.5, max(-0.5, 0.5 * (y0 - y2) / den)))


# a structure's centre is the middle of its extent at this share of its height: on qa's pads (a dot on the rim
# toward +x) the bias along x was 0.8 px at the profile's maximum, 0.35 at half height, 0.2 at 0.2, 0.15 at 0.1
EDGE_LEVEL = 0.15


def _crossing(q: np.ndarray, start: int, stop: int, level: float) -> float:
    """Where q, walked from `start` toward `stop` (one step at a time), first falls below `level`: the fractional
    sample by linear interpolation; NaN when it never does."""
    step = 1 if stop > start else -1
    i = start
    while i != stop:
        j = i + step
        if q[j] < level:
            a, b = q[i], q[j]
            t = (a - level) / (a - b) if a != b else 0.0
            return i + step * t
        i = j
    return float("nan")


def _extent_centres(q: np.ndarray, idx: np.ndarray, pitch: float) -> np.ndarray:
    """Per peak the middle of its extent: the two places where the profile, walked out from the bump's top, falls
    below EDGE_LEVEL of the way from that side's valley to the top. A structure's own marks (a dot on its rim, a
    core darker than its rim) shift its profile's maximum, not its feet. NaN where a side has no valley (a
    structure cut by the ROI's edge)."""
    n = len(q)
    out = np.full(len(idx), np.nan)
    reach = int(math.ceil(pitch))
    bounds = [max(0, int(idx[0]) - reach)] + [int(v) for v in ((idx[:-1] + idx[1:]) // 2)] + \
             [min(n - 1, int(idx[-1]) + reach)]
    for m, i in enumerate(idx):                         # a loop over peaks (tens)
        lo, hi = bounds[m], bounds[m + 1]
        lv = int(lo + np.argmin(q[lo:i + 1]))
        rv = int(i + np.argmin(q[i:hi + 1]))
        if lv >= i or rv <= i:
            continue
        if lv == 0 or rv == n - 1:                      # its valley is the profile's end: cut by the ROI
            continue
        top_i = int(lv + np.argmax(q[lv:rv + 1]))
        top = float(q[top_i])
        left = _crossing(q, top_i, lv, float(q[lv]) + EDGE_LEVEL * (top - float(q[lv])))
        right = _crossing(q, top_i, rv, float(q[rv]) + EDGE_LEVEL * (top - float(q[rv])))
        out[m] = 0.5 * (left + right)
    return out


def _pitch(q: np.ndarray, min_pitch: float) -> Tuple[float, float]:
    """(pitch in samples, autocorrelation there) of a detrended profile; (NaN, 0) when no lag repeats."""
    n = len(q)
    ac = _autocorr(q)
    lo, hi = int(math.ceil(min_pitch)), n // 2
    if hi - lo < 2:
        return float("nan"), 0.0
    seg = ac[lo - 1:hi + 2]
    i = np.arange(1, len(seg) - 1)
    is_max = (seg[i] > seg[i - 1]) & (seg[i] >= seg[i + 1])
    lags = i[is_max] + lo - 1
    if not len(lags):
        return float("nan"), 0.0
    vals = ac[lags]
    best = float(vals.max())
    if best <= 0:
        return float("nan"), best
    # the fundamental: the shortest repeat within half of the best whose multiple the best repeat is (a lattice with
    # a missing line repeats more strongly at twice its pitch: qa's placed_approx LOT08_W01 LE500 read 0.42 at its
    # pitch of 64 px and 0.64 at 128); else the first within 0.8 of the best, as before
    lbest = float(lags[int(np.argmax(vals))])
    first = int(lags[np.flatnonzero(vals >= 0.8 * best)[0]])
    for lag, v in zip(lags, vals):
        if v >= max(MIN_REPEAT, 0.5 * best) and lag < first:
            m = lbest / float(lag)
            if abs(m - round(m)) <= 0.1:
                first = int(lag)
                break
    d = _parabola(ac[first - 1], ac[first], ac[first + 1]) if first + 1 < n else 0.0
    return first + d, float(ac[first])


def profile_peaks(profile, polarity: str = "bright", start: int = 0, min_pitch: float = MIN_PITCH_PX,
                  pitch: Optional[float] = None) -> Peaks:
    """The peaks of `profile` (a `Profiles.y` or `.x`; `start`: the image pixel of its sample 0, `Profiles.y_start`
    or `.x_start`). `polarity`: 'bright' (structures brighter than the ground: the peaks are maxima) or 'dark' (the
    profile is turned over); preset it from `Profiles.polarity_guess`.

    The pitch is the first lag where the profile's autocorrelation is within 0.8 of its highest repeat; the profile
    is smoothed by a Gaussian of a fifth of that pitch (one bump per structure, also where a structure's core is
    darker than its rim) and each maximum's centre is the vertex of the parabola through its three samples. A peak
    less prominent than a quarter of the typical one is left out. The centre given is the middle of the bump's
    extent at EDGE_LEVEL of its height (`_extent_centres`; the parabola's vertex for a structure cut by the ROI's
    edge). No repeating structure (autocorrelation below MIN_REPEAT at the pitch, fewer than MIN_PEAKS peaks, or
    peaks off a comb by more than COMB_SPREAD of the pitch): `found` False, no peak, and the words say so.

    `pitch` (px; None: found as above): the pitch given by hand, used in place of the autocorrelation's (between
    `min_pitch` and half the profile's length); the repeat check on the autocorrelation is then not made (the user
    knows), the autocorrelation at the given pitch is still `regularity`, and the comb check still is."""
    from scipy.signal import find_peaks
    if polarity not in POLARITIES:
        raise MlError("A polarity is 'bright' or 'dark', not %r." % (polarity,))
    p = np.asarray(profile, dtype=np.float64).ravel()
    n = len(p)
    empty = np.zeros(0)

    def none(words, pitch=float("nan"), reg=0.0):
        return Peaks(empty, empty, np.zeros(0, dtype=np.int64), pitch, reg, float("nan"), polarity, False, words,
                     int(start), n)

    if n < 2 * MIN_PEAKS * min_pitch / 2 or not np.isfinite(p).any():
        return none("The profile is too short for a repeating structure (%d pixels)." % n)
    q = _detrend(p)
    if polarity == "dark":
        q = -q
    if not (float(np.abs(q).max()) > 0):
        return none("The profile is flat: no structure in the ROI.")
    given = pitch is not None
    if given:
        pitch = float(pitch)
        if not (min_pitch <= pitch <= n / 2.0):
            raise MlError("A pitch given by hand is between %.0f and %.0f px (half the profile), not %r." % (
                min_pitch, n / 2.0, pitch))
        ac = _autocorr(q)
        reg = float(ac[int(round(pitch))])
    else:
        pitch, reg = _pitch(q, min_pitch)

    def irregular():
        return none("No repeating structure in the profile (the best repeat agrees to %.2f, below %.2f): nothing "
                    "is proposed." % (reg, MIN_REPEAT), pitch, reg)

    if not (pitch == pitch) or (reg < MIN_REPEAT and not given):
        return irregular()
    sm = _smooth(q, pitch / 5.0)
    idx, props = find_peaks(sm, distance=max(1.0, 0.6 * pitch), prominence=0.0)
    if len(idx):
        prom = props["prominences"]
        typical = float(np.median(np.sort(prom)[len(prom) // 2:]))
        keep = prom >= 0.25 * typical
        idx = idx[keep]
    if len(idx) < MIN_PEAKS:
        return none("Fewer than %d peaks in the profile: no pitch." % MIN_PEAKS, pitch, reg)
    sub = np.array([_parabola(sm[i - 1], sm[i], sm[i + 1]) for i in idx])
    feet = _extent_centres(_smooth(q, min(1.0, pitch / 20.0)), idx, pitch)
    centres = np.where(np.isfinite(feet), feet, idx + sub) + float(start)
    heights = sm[idx]
    # each peak's count of pitches from the first, and the pitch as the slope of the peaks on those counts
    lat = np.round((centres - centres[0]) / pitch).astype(np.int64)
    if len(np.unique(lat)) < 2:
        return none("The peaks do not repeat.", pitch, reg)
    lm = lat - lat.mean()
    slope = float((lm * (centres - centres.mean())).sum() / (lm * lm).sum())
    lat = np.round((centres - centres[0]) / slope).astype(np.int64)
    resid = centres - (centres.mean() + slope * (lat - lat.mean()))
    spread = float(np.sqrt(np.mean(resid ** 2)))
    if not (spread <= COMB_SPREAD * slope and len(np.unique(lat)) == len(lat)):
        return none("The %d peaks of the profile do not sit on a comb (%.2f of the pitch off): no repeating "
                    "structure, nothing is proposed." % (len(centres), spread / slope), pitch, reg)
    words = "%d peaks, pitch %.1f px, regular to %.2f (%s structures)" % (len(centres), slope, reg, polarity)
    return Peaks(centres, heights, lat, slope, reg, spread, polarity, True, words, int(start), n)


# ------------------------------------------------------------------------------------------------- the csv

@dataclass(frozen=True)
class CsvAxis:
    """The csv's distinct rows along one axis (its columns for x). `values`: each row's coordinate (the mean of its
    positions), ascending; `steps`: how many pitches each lies from the first (a gap skips numbers); `pitch`: the
    spacing in csv units (NaN for one row); `labels`: per position, its row (index into values; -1 for NaN)."""
    values: np.ndarray
    steps: np.ndarray
    pitch: float
    labels: np.ndarray

    @property
    def even(self) -> bool:
        """True when the steps read the same from either end (no gap tells which way the axis runs)."""
        s = self.steps
        return bool(np.array_equal(np.sort(s[-1] - s), s))

    def row_of(self, value: float) -> int:
        """The row nearest a csv coordinate."""
        return int(np.argmin(np.abs(self.values - float(value))))


def csv_axis(values, labels=None) -> CsvAxis:
    """The rows of csv coordinates `values` (one axis of the positions). `labels`: each position's row as the data
    layer counts it (site_positions' ROW for y, COL for x: the position grid of contracts 1.6; -1 for none), which
    holds where the csv's positions are approximate; None: the values sorted and split where two neighbours are
    farther apart than half the smallest clear gap (a gap above a tenth of the largest). The rows' steps (how
    many pitches from the first) come from their mean coordinates either way."""
    v = np.asarray(values, dtype=np.float64).ravel()
    ok = np.isfinite(v)
    if not ok.any():
        raise MlError("The positions have no coordinate on this axis.")
    if labels is not None:
        return _axis_of_labels(v, np.asarray(labels).astype(np.int64).ravel())
    labels = np.full(len(v), -1, dtype=np.int64)
    order = np.argsort(v[ok], kind="mergesort")
    sv = v[ok][order]
    gaps = np.diff(sv)
    if len(gaps) and float(gaps.max()) > 0:
        clear = gaps[gaps > 0.1 * float(gaps.max())]
        tol = 0.5 * float(clear.min())
        cut = np.flatnonzero(gaps > tol)
    else:
        cut = np.zeros(0, dtype=np.int64)
    lab_sorted = np.zeros(len(sv), dtype=np.int64)
    for c in cut:
        lab_sorted[c + 1:] += 1
    nrow = int(lab_sorted[-1]) + 1
    centres = np.bincount(lab_sorted, weights=sv, minlength=nrow) / np.bincount(lab_sorted, minlength=nrow)
    lab_ok = np.empty(len(sv), dtype=np.int64)
    lab_ok[order] = lab_sorted
    labels[np.flatnonzero(ok)] = lab_ok
    return _axis_steps(centres, labels)


def _axis_of_labels(v: np.ndarray, lab: np.ndarray) -> CsvAxis:
    """CsvAxis from given row labels: rows renumbered 0.. by their mean coordinate."""
    if len(lab) != len(v):
        raise MlError("One row label per position: %d labels for %d positions." % (len(lab), len(v)))
    ok = (lab >= 0) & np.isfinite(v)
    if not ok.any():
        raise MlError("No position has a row on this axis.")
    uniq, inv = np.unique(lab[ok], return_inverse=True)
    means = np.bincount(inv, weights=v[ok]) / np.bincount(inv)
    order = np.argsort(means, kind="mergesort")
    rank = np.empty(len(order), dtype=np.int64)
    rank[order] = np.arange(len(order))
    labels = np.full(len(v), -1, dtype=np.int64)
    labels[np.flatnonzero(ok)] = rank[inv]
    return _axis_steps(means[order], labels)


def _axis_steps(centres: np.ndarray, labels: np.ndarray) -> CsvAxis:
    """The steps of rows at `centres` (ascending): the pitch is the median spacing of neighbouring rows (a gap is
    the rarer case); a spacing is one step below 5/3 of the pitch and floor(spacing / pitch + 1/3) steps from
    there: the csv's rows may each be a third of a pitch out (D-53), so two neighbours read up to 5/3 pitches
    apart, and a gap of one missing row (2 pitches) is read as one only where the error leaves it above 5/3."""
    nrow = len(centres)
    if nrow < 2:
        return CsvAxis(centres, np.zeros(1, dtype=np.int64), float("nan"), labels)
    d = np.diff(centres)
    pitch0 = float(np.median(d))
    if not pitch0 > 0:
        raise MlError("Two csv rows at one place: the rows are not told apart.")
    inc = np.maximum(1, np.floor(d / pitch0 + 1.0 / 3.0))
    steps = np.concatenate([[0], np.cumsum(inc)]).astype(np.int64)
    sm = steps - steps.mean()
    pitch = float((sm * (centres - centres.mean())).sum() / (sm * sm).sum()) if (sm * sm).sum() > 0 else pitch0
    return CsvAxis(centres, steps, pitch, labels)


def csv_axes(positions) -> List[CsvAxis]:
    """[the csv's columns (x), its rows (y)] of a site's positions: from site_positions' COL and ROW when the frame
    has them (contracts 1.6), else from the coordinates (`csv_axis`)."""
    xy = _xy(positions)
    cols = getattr(positions, "columns", ())
    if "ROW" in cols and "COL" in cols:
        return [csv_axis(xy[:, 0], np.asarray(positions["COL"])), csv_axis(xy[:, 1], np.asarray(positions["ROW"]))]
    return [csv_axis(xy[:, 0]), csv_axis(xy[:, 1])]


def _xy(positions) -> np.ndarray:
    if hasattr(positions, "columns"):
        for c in ("WAFERXREL", "WAFERYREL"):
            if c not in positions.columns:
                raise MlError("The positions need the columns WAFERXREL and WAFERYREL.")
        return np.column_stack([np.asarray(positions["WAFERXREL"], dtype=np.float64),
                                np.asarray(positions["WAFERYREL"], dtype=np.float64)])
    a = np.asarray(positions, dtype=np.float64)
    if a.ndim != 2 or a.shape[1] != 2:
        raise MlError("Positions are n x 2 (x, y), not of shape %s." % (a.shape,))
    return a


# ----------------------------------------------------------------------------------------------- the scale

NM_PER_UNIT = {"um": 1e3, "mm": 1e6}


@dataclass(frozen=True)
class PitchScale:
    """Pixels per csv unit from a profile's pitch: `px_per_unit` = pitch_px / csv_pitch; `unit`: the csv unit
    that gives the pixel size nearest 1 nm (the owner's 1 or 0.5 nm per pixel; 'um' or 'mm'); `nm_per_px`: that
    pixel size; `words`: 'pitch 24.0 px; csv pitch 0.024 -> 1000 px per unit (csv in um at 1 nm/px)'."""
    pitch_px: float
    csv_pitch: float
    px_per_unit: float
    unit: str
    nm_per_px: float
    words: str


def _g(v: float) -> str:
    return "%.4g" % v if v == v else "?"


def scale_from_pitch(pitch_px: float, csv_pitch: float, nm_per_px: Optional[float] = None,
                     unit: Optional[str] = None) -> PitchScale:
    """The scale a profile's pitch gives. `nm_per_px` and `unit` (typed, from a tag) are only a check: the words
    say how far the scale they give is from the pitch's."""
    pitch_px, csv_pitch = float(pitch_px), float(csv_pitch)
    if not (pitch_px > 0 and csv_pitch > 0):
        raise MlError("A scale from the pitch needs a pitch in pixels and a csv pitch, not %r and %r."
                      % (pitch_px, csv_pitch))
    k = pitch_px / csv_pitch
    best = min(NM_PER_UNIT, key=lambda u: abs(math.log10(NM_PER_UNIT[u] / k)))
    nm = NM_PER_UNIT[best] / k
    words = "pitch %.1f px; csv pitch %s -> %s px per unit (csv in %s at %s nm/px)" % (
        pitch_px, _g(csv_pitch), _g(k), best, _g(nm))
    if nm_per_px is not None:
        u = unit or best
        if u not in NM_PER_UNIT:
            raise MlError("A csv unit is 'um' or 'mm', not %r." % (u,))
        k2 = NM_PER_UNIT[u] / float(nm_per_px)
        words += "; the pixel size %s nm with csv in %s gives %s px per unit (%+.1f %%)" % (
            _g(float(nm_per_px)), u, _g(k2), 100.0 * (k2 / k - 1.0))
    return PitchScale(pitch_px, csv_pitch, k, best, nm, words)


# ------------------------------------------------------------------------------- csv rows on the image's lines

# The csv's positions are approximate (D-53: under half a pitch as a rule), so the gaps of a csv axis cannot be read
# from its own spacing (a spacing of 1.8 pitches is a row each 0.4 out or a missing row). They are read with the
# image: its lines (the peaks' lattice: a missing line of structures is a missing number) and one scale for both
# axes (square pixels). A row costs its squared distance from its line in pitches, and PEN_NO_PEAK when that line has
# no peak; rows keep their order (two rows never share a line).
PEN_NO_PEAK = 1.0
PEN_SKIP = 0.5              # a line with a peak passed over between two csv rows (a gap in the csv where the image
                            # has structures is rare; a scale twice the true one passes every other line)
FLIP_MARGIN = 0.5           # one way of an axis is told when the other costs this much more
TURN_MARGIN = 0.5           # one turn is told by the pitches when the other costs this much more
SCALE_RANGE = (0.6, 1.6)    # the scale is searched within these times the one from the csv's median spacing
EXTENT_LINES = 2            # the extents tell the turn when one profile holds this many lines more


@dataclass(frozen=True)
class _Lines:
    """The lines of a profile's peaks: line j lies at base + pitch * j (the peaks' lattice numbers); `present`: the
    lines with a peak; `centre`: line -> its peak's centre."""
    base: float
    pitch: float
    present: frozenset
    centre: dict


def _lines(peaks: Peaks) -> _Lines:
    lat = peaks.lattice.astype(np.float64)
    base = float(np.mean(peaks.centres - peaks.pitch_px * lat))
    return _Lines(base, float(peaks.pitch_px), frozenset(int(v) for v in peaks.lattice),
                  {int(l): float(c) for l, c in zip(peaks.lattice, peaks.centres)})


def _order_lines(t: np.ndarray, present: frozenset, fixed: Optional[Tuple[int, int]] = None
                 ) -> Tuple[np.ndarray, float]:
    """Per row (its place `t` in lines) the line it takes, rows in the order of t on strictly growing lines, at the
    least cost (dynamic programming over each row's five nearest lines; the cost of `_axis_costs`: squared
    distance, PEN_NO_PEAK for a line without a peak, PEN_SKIP per line with a peak passed over); `fixed`: (row,
    line) pinned. A loop over rows (tens) of five by five steps."""
    n = len(t)
    order = np.argsort(t, kind="mergesort")
    cands, costs = [], []
    for k in order:
        k = int(k)
        if fixed is not None and k == fixed[0]:
            js = [int(fixed[1])]
        else:
            r = int(math.floor(float(t[k]) + 0.5))
            js = list(range(r - 2, r + 3))
        tk = float(t[k])
        cands.append(js)
        costs.append([(tk - j) ** 2 + (0.0 if j in present else PEN_NO_PEAK) for j in js])
    inf = float("inf")
    acc = [costs[0]]
    back = [[-1] * len(cands[0])]
    for i in range(1, n):
        a, b = [], []
        pj, pa = cands[i - 1], acc[i - 1]
        for j, c in zip(cands[i], costs[i]):
            best, bi = inf, -1
            for m in range(len(pj)):
                if pj[m] < j:
                    v = pa[m] + PEN_SKIP * sum(1 for x in range(pj[m] + 1, j) if x in present)
                    if v < best:
                        best, bi = v, m
            a.append(best + c)
            b.append(bi)
        acc.append(a)
        back.append(b)
    m = int(np.argmin(acc[-1]))
    total = float(acc[-1][m])
    if not total < inf:                                # a pin the order cannot meet: the nearest lines
        lines = np.floor(t + 0.5).astype(np.int64)
        if fixed is not None:
            lines[fixed[0]] = fixed[1]
        return lines, inf
    got = [0] * n
    for i in range(n - 1, -1, -1):
        got[i] = cands[i][m]
        m = back[i][m]
    out = np.empty(n, dtype=np.int64)
    out[order] = got
    return out, total


def _best_order(t0: np.ndarray, present: frozenset, fixed: Optional[Tuple[int, int]] = None
                ) -> Tuple[np.ndarray, float]:
    """`_order_lines` with the rows moved together by up to half a pitch (the csv's error of the pinned row, or
    of the whole site, is not known): the least cost of eleven moves."""
    best = None
    for d in np.linspace(-0.5, 0.5, 11):               # a loop over eleven moves
        lines, c = _order_lines(t0 + d, present, fixed)
        if best is None or c < best[1] - 1e-12:
            best = (lines, c)
    return best


def _way_cost(u: np.ndarray, sign: float, k: float, lines: _Lines) -> float:
    """The least cost of csv rows `u` (csv units) on the lines one way (`sign`) at scale `k`, the comb moved
    freely in steps of a twentieth of a pitch: each row on its nearest line (two on one line cost PEN_NO_PEAK)."""
    t = sign * k * (u - u.mean()) / lines.pitch
    pres = np.array(sorted(lines.present), dtype=np.float64)
    a = np.arange(pres[0] - t.max() - 1.0, pres[-1] - t.min() + 1.0, 0.05)
    tt = t[None, :] + a[:, None]
    j = np.floor(tt + 0.5)
    r = tt - j
    has = np.isin(j, pres)
    js = np.sort(j, axis=1)
    cost = (r * r).sum(axis=1) + PEN_NO_PEAK * ((~has).sum(axis=1) + (np.diff(js, axis=1) == 0).sum(axis=1))
    return float(cost.min())


def _axis_costs(u: np.ndarray, lines: _Lines, ks: np.ndarray, offsets: Optional[np.ndarray] = None,
                signs: Tuple[float, ...] = (1.0, -1.0)) -> Tuple[np.ndarray, np.ndarray]:
    """Per scale in `ks`: (the least cost of the csv rows `u` on the image's lines, either way and anywhere along
    the profile, the place of the rows' middle in lines where it is least). The cost: each row's squared distance
    from its nearest line in pitches, PEN_NO_PEAK per row on a line without a peak and per two rows on one line,
    PEN_SKIP per line WITH a peak passed over between two rows (a gap of the csv where the image has its gap too is
    free; a scale twice the true one passes over every other line). `offsets`: the places tried (default: every
    tenth of a pitch over the peaks); `signs`: the ways tried."""
    pres = np.array(sorted(lines.present), dtype=np.int64)
    lo, hi = int(pres[0]), int(pres[-1])
    mask = np.zeros(hi - lo + 1, dtype=bool)
    mask[pres - lo] = True
    cnt = np.concatenate([[0], np.cumsum(mask)])         # cnt[m]: lines with a peak among the first m
    a = np.arange(lo - 0.5, hi + 0.5 + 1e-9, 0.1) if offsets is None else np.asarray(offsets, dtype=np.float64)
    um = u - u.mean()
    best = np.full(len(ks), np.inf)
    where = np.zeros(len(ks))
    for c0 in range(0, len(ks), 16):                    # chunks of scales (memory: scales x places x rows)
        kk = ks[c0:c0 + 16]
        t = np.outer(kk, um) / lines.pitch
        for sgn in signs:
            tt = sgn * t[:, None, :] + a[None, :, None]
            j = np.floor(tt + 0.5)
            r = tt - j
            ji = j.astype(np.int64) - lo
            inside = (ji >= 0) & (ji < len(mask))
            has = np.zeros(ji.shape, dtype=bool)
            has[inside] = mask[ji[inside]]
            js = np.sort(ji, axis=2)
            c1 = np.clip(js[..., :-1] + 1, 0, len(mask))
            c2 = np.clip(js[..., 1:], 0, len(mask))
            skipped = np.clip(cnt[c2] - cnt[c1], 0, None).sum(axis=2)
            coll = (np.diff(js, axis=2) == 0).sum(axis=2)
            cost = (r * r).sum(axis=2) + PEN_NO_PEAK * ((~has).sum(axis=2) + coll) + PEN_SKIP * skipped
            i = np.argmin(cost, axis=1)
            cm = cost[np.arange(len(kk)), i]
            better = cm < best[c0:c0 + 16]
            best[c0:c0 + 16] = np.where(better, cm, best[c0:c0 + 16])
            where[c0:c0 + 16] = np.where(better, a[i], where[c0:c0 + 16])
    return best, where


def _fit_scale(us: Sequence[np.ndarray], lines: Sequence[_Lines]) -> Tuple[float, float]:
    """(pixels per csv unit, its cost): the one scale that puts the csv's rows of both axes on the image's lines
    (square pixels; `_axis_costs`), searched within SCALE_RANGE of the scale the csv's median spacings give, in
    steps of 0.5 % and then 0.02 %."""
    pairs = [(np.asarray(u, dtype=np.float64), ln) for u, ln in zip(us, lines) if len(u) >= 2 and ln.pitch > 0]
    k0s = [ln.pitch / float(np.median(np.diff(u))) for u, ln in pairs if float(np.median(np.diff(u))) > 0]
    if not k0s:
        return float("nan"), float("nan")
    k0 = float(np.exp(np.mean(np.log(k0s))))
    ks = k0 * np.exp(np.arange(math.log(SCALE_RANGE[0]), math.log(SCALE_RANGE[1]), 0.005))
    total = np.zeros(len(ks))
    for u, ln in pairs:
        total += _axis_costs(u, ln, ks)[0]
    i = int(np.argmin(total))
    k1 = float(ks[i])
    ks2 = k1 * np.exp(np.arange(-0.006, 0.0061, 0.0002))
    total2 = np.zeros(len(ks2))
    for u, ln in pairs:
        _c, at = _axis_costs(u, ln, np.array([k1]))
        total2 += _axis_costs(u, ln, ks2, at[0] + np.arange(-0.2, 0.2001, 0.01))[0]
    i2 = int(np.argmin(total2))
    return float(ks2[i2]), float(total2[i2])


def _ordered(axis: CsvAxis, lines: _Lines, sign: float, k: float, row0: int, line0: int) -> Tuple[CsvAxis, float]:
    """The csv axis with its steps read on the image: row `row0` pinned to line `line0`, the others by order at
    scale k (`_best_order`)."""
    u = axis.values
    if len(u) < 2:
        return axis, 0.0
    t0 = line0 + sign * k * (u - u[row0]) / lines.pitch
    got, cost = _best_order(t0, lines.present, (int(row0), int(line0)))
    steps = (sign * (got - got[0])).astype(np.int64)
    sm = steps - steps.mean()
    pitch = float((sm * (u - u.mean())).sum() / (sm * sm).sum()) if (sm * sm).sum() > 0 else axis.pitch
    return CsvAxis(u, steps, pitch, axis.labels), cost


def _free_steps(u: np.ndarray, lines: _Lines, k: float) -> np.ndarray:
    """The steps of csv rows `u` (ascending) read on the image's lines at scale k without a pick: the way and place
    of least cost (`_axis_costs`, one way at a time), the rows then on lines by order (`_best_order`); steps grow
    with u. Rows that the lines cannot take (cost inf) keep the nearest lines."""
    u = np.asarray(u, dtype=np.float64)
    if len(u) < 2:
        return np.zeros(len(u), dtype=np.int64)
    best = None
    for sgn in (1.0, -1.0):
        c, where = _axis_costs(u, lines, np.array([k]), signs=(sgn,))
        if best is None or c[0] < best[0] - 1e-12:
            best = (float(c[0]), sgn, float(where[0]))
    _c, sgn, where = best
    t = sgn * k * (u - u.mean()) / lines.pitch + where
    got, _cost = _best_order(t, lines.present)
    return (sgn * (got - got[0])).astype(np.int64)


# --------------------------------------------------------------------- the one scale (the csv fitted on the lines)

# The csv is the noisy side (D-53: each row out by up to half a pitch) and the peaks are exact, so the scale is never a
# fit of pixels on csv coordinates (the csv's error sits in the fit's x and pulls the slope low: 0.45 % to 6.84 % on
# placed_approx, E-521). The csv's rows are fitted on the lines they took by order: u = a_axis + (pitch_px * step) / k,
# one k for both axes (square pixels), the least squares over every row of both axes. That fit is right on average but
# a csv whose rows are each 0.17 pitch out still reads 1 to 4 % off on 6 to 12 rows (the rows' errors lean with the
# row number by chance). The owner's images are 1 or 0.5 nm per pixel and the csv in um or mm (brief, answer 2), so
# the scale those give is taken where the fit cannot tell it from the fit's own (within SNAP_SE standard errors of the
# fit, at least SNAP_FLOOR and at most SNAP_CAP); else the fit stands and the words say so.
PIXEL_SIZES = (1.0, 0.5)    # nm per pixel the owner's images have (a tag or a typed size replaces them)
SNAP_SE = 3.0
SNAP_FLOOR = 0.005          # a candidate within 0.5 % of the fit is the fit (the bar of D-52)
SNAP_CAP = 0.2              # never farther than 20 % (the candidates lie a factor 2 apart)


@dataclass(frozen=True)
class OneScale:
    """The scale of a pick or a proposal. `px_per_unit`: the scale used; `fitted`: the csv's rows and columns fitted
    on the lines they took (one scale, both axes); `se_rel`: the fit's relative standard error (NaN with too few
    rows); `by_axis`: the fit of each axis alone (as `parts` were given; NaN for one row); `candidate`: the pixel size
    (nm per pixel) and csv unit whose scale is taken, or None when the fit stands; `words`."""
    px_per_unit: float
    fitted: float
    se_rel: float
    by_axis: Tuple[float, ...]
    candidate: Optional[Tuple[float, str]]
    words: str


def candidate_scales(pixel_sizes: Optional[Sequence[float]] = None) -> List[Tuple[float, float, str]]:
    """(px per unit, nm per px, unit) of every csv unit (um, mm) at every pixel size (None: PIXEL_SIZES)."""
    sizes = PIXEL_SIZES if pixel_sizes is None else tuple(float(v) for v in pixel_sizes)
    return [(NM_PER_UNIT[u] / nm, nm, u) for nm in sizes if nm > 0 for u in sorted(NM_PER_UNIT)]


def one_scale(parts: Sequence[Tuple[np.ndarray, np.ndarray, float]], names: Sequence[str] = (),
              pixel_sizes: Optional[Sequence[float]] = None) -> OneScale:
    """The one scale of csv rows on the image's lines. `parts`: per axis (the rows' csv coordinates, their steps on
    the lines (growing with the coordinate), the lines' pitch in pixels); `names`: per axis its name in the words
    ('rows', 'columns'). The csv's coordinate is fitted on the lines' pixels (u = a_axis + x / k with x = pitch_px *
    step; each axis its own intercept, one slope), never the pixels on the csv; then the nearest candidate scale
    (`candidate_scales(pixel_sizes)`; () for none) is taken when within max(SNAP_FLOOR, SNAP_SE * se) of the fit and
    SNAP_CAP."""
    sxy = sxx = 0.0
    n_pts, n_ax = 0, 0
    keep, by_axis = [], []
    for u, steps, pitch_px in parts:
        u = np.asarray(u, dtype=np.float64)
        x = float(pitch_px) * np.asarray(steps, dtype=np.float64)
        if len(u) < 2 or not float(pitch_px) > 0 or not np.ptp(x) > 0:
            by_axis.append(float("nan"))
            continue
        xm, um = x - x.mean(), u - u.mean()
        a, b = float((xm * um).sum()), float((xm * xm).sum())
        by_axis.append(b / a if a > 0 else float("nan"))
        sxy += a
        sxx += b
        n_pts += len(u)
        n_ax += 1
        keep.append((xm, um))
    if not (sxy > 0 and sxx > 0):
        return OneScale(float("nan"), float("nan"), float("nan"), tuple(by_axis), None,
                        "No two csv rows on the peaks' lines: the scale is not fitted.")
    c = sxy / sxx                                      # csv units per pixel
    k_fit = 1.0 / c
    dof = n_pts - n_ax - 1
    if dof > 0:
        rss = float(sum(((um - c * xm) ** 2).sum() for xm, um in keep))
        se_rel = math.sqrt(rss / dof / sxx) / c
    else:
        se_rel = float("nan")
    names = list(names) + [""] * (len(by_axis) - len(names))
    told = [(n, k) for n, k in zip(names, by_axis) if n and k == k]
    words = "The csv's %s on the peaks' lines give %s px per unit" % (
        " and ".join(n for n, _k in told) or "rows", _g(k_fit))
    if se_rel == se_rel:
        words += " (standard error %.2f %%)" % (100.0 * se_rel)
    if len(told) == 2:
        (n1, k1_), (n2, k2_) = told
        apart = abs(k1_ / k2_ - 1.0)
        words += "; the %s alone give %s, the %s %s" % (n1, _g(k1_), n2, _g(k2_))
        if apart > SCALE_AGREE:
            words += (" (%.1f %% apart, more than the %.0f %% of one scale: the csv's own error moves each; one "
                      "scale is kept from both, the pixels being square)" % (100.0 * apart, 100.0 * SCALE_AGREE))
    win = min(SNAP_CAP, max(SNAP_FLOOR, SNAP_SE * se_rel)) if se_rel == se_rel else SNAP_FLOOR
    cands = candidate_scales(pixel_sizes)
    near = min(cands, key=lambda t: abs(math.log(t[0] / k_fit))) if cands else None
    if near is not None and abs(math.log(near[0] / k_fit)) <= win:
        k, cand = float(near[0]), (float(near[1]), near[2])
        words += ". Taken: %s px per unit (csv in %s at %s nm/px), %+.2f %% from the fit, within its %.1f %%." % (
            _g(k), near[2], _g(near[1]), 100.0 * (near[0] / k_fit - 1.0), 100.0 * win)
    else:
        k, cand = k_fit, None
        if near is not None:
            words += (". Taken as fitted: the nearest pixel size (%s nm/px, csv in %s: %s px per unit) is %+.1f %% "
                      "from it, more than its %.1f %%." % (_g(near[1]), near[2], _g(near[0]),
                                                           100.0 * (near[0] / k_fit - 1.0), 100.0 * win))
        else:
            words += ". Taken as fitted."
    return OneScale(float(k), float(k_fit), float(se_rel), tuple(by_axis), cand, words)


# ------------------------------------------------------------------------------------------ the orientation

@dataclass(frozen=True)
class Orientation:
    """What the profiles say before any pick. `turn`: 90.0 when the y profile holds the csv's columns, 0.0 when
    its rows, None when they cannot tell; `by`: what told it ('pitch': the two pitches fit the csv's rows and
    columns one way only; 'counts': each profile holds as many peaks as the csv has rows or columns; 'extents':
    one way the image cannot hold the csv's rows, or one profile holds EXTENT_LINES lines more, as the csv's rows
    against its columns; '' when not told); `rotation`, `flip`: the turn to start from (`turn` or 0, flip 'none':
    which way each axis runs is told by `pin`, never here); `scale_y_profile`, `scale_x_profile`: the PitchScale
    of each profile under `rotation` (None without peaks); `px_per_unit`: the one scale (NaN for none); `words`:
    one line per point."""
    turn: Optional[float]
    rotation: float
    flip: str
    scale_y_profile: Optional[PitchScale]
    scale_x_profile: Optional[PitchScale]
    px_per_unit: float
    words: List[str]
    by: str = ""


def _inside(peaks: Peaks) -> bool:
    """The profile's peaks end a pitch or more inside both of its ends (its structures end in the image)."""
    lo = peaks.start - 0.5 + peaks.pitch_px
    hi = peaks.start + peaks.n_samples - 0.5 - peaks.pitch_px
    return bool(peaks.centres[0] >= lo and peaks.centres[-1] <= hi)


def _turn_by_counts(peaks_y: Peaks, peaks_x: Peaks, n_rows: int, n_cols: int) -> Tuple[Optional[float], str, str]:
    """(turn, by, words) of a square pitch from the counts (the owner, 2026-12-17: "row has 30 while col has
    20"): the profile that holds as many peaks as the csv has rows is the rows' profile; where the image holds
    more, the extents may tell; else None."""
    ny, nx = len(peaks_y.centres), len(peaks_x.centres)
    seen = "the y profile holds %d peaks and the x profile %d; the csv has %d rows and %d columns" % (
        ny, nx, n_rows, n_cols)
    if n_rows == n_cols:
        return None, "", ("The csv's rows and columns have one pitch and one count (%s): the profiles cannot tell a "
                          "turn of 90; another care area of the csv or the user decides." % seen)
    if (ny, nx) == (n_rows, n_cols):
        return 0.0, "counts", "No turn, by the counts: %s." % seen
    if (ny, nx) == (n_cols, n_rows):
        return 90.0, "counts", "Turn 90 by the counts: %s." % seen
    fit0 = ny >= n_rows and nx >= n_cols
    fit90 = ny >= n_cols and nx >= n_rows
    if fit0 and not fit90:
        return 0.0, "extents", "No turn, by the extents: %s, so turned the image could not hold them." % seen
    if fit90 and not fit0:
        return 90.0, "extents", "Turn 90 by the extents: %s, so unturned the image could not hold them." % seen
    if fit0 and fit90 and abs(ny - nx) >= EXTENT_LINES and (_inside(peaks_y) or _inside(peaks_x)):
        turn = 0.0 if (ny > nx) == (n_rows > n_cols) else 90.0
        return turn, "extents", ("%s by the extents: %s, and the longer way of the structures is the csv's %s." % (
            "No turn" if turn == 0.0 else "Turn 90", seen, "rows" if n_rows > n_cols else "columns"))
    return None, "", ("The csv's rows and columns have one pitch and neither the counts nor the extents tell the "
                      "turn (%s): another care area of the csv or the user decides." % seen)


def propose_orientation(peaks_y: Peaks, peaks_x: Peaks, positions,
                        pixel_sizes: Optional[Sequence[float]] = None) -> Orientation:
    """The turn of 90 and the scale (D-52 points 1 and 6). Where the profiles' pitches differ, the turn under which
    one scale puts the csv's rows and columns on both combs (`_fit_scale`); where they are one pitch, the counts
    and extents (`_turn_by_counts`). The scale is the one scale of both axes under the turn taken: the csv's rows
    fitted on the lines that search gave them (`one_scale`, with `pixel_sizes` as `pin`'s)."""
    ax_x, ax_y = csv_axes(positions)
    words = []
    if not peaks_y.found and not peaks_x.found:
        return Orientation(None, 0.0, "none", None, None, float("nan"),
                           ["No repeating structure in either profile: nothing is proposed."])
    py = peaks_y.pitch_px if peaks_y.found else float("nan")
    px_ = peaks_x.pitch_px if peaks_x.found else float("nan")
    fits = {}
    for t, (ay, axx) in ((0.0, (ax_y, ax_x)), (90.0, (ax_x, ax_y))):
        us, ls = [], []
        for pk, a in ((peaks_y, ay), (peaks_x, axx)):
            if pk.found:
                us.append(a.values)
                ls.append(_lines(pk))
        fits[t] = _fit_scale(us, ls)
    turn, by = None, ""
    if not (peaks_y.found and peaks_x.found):
        words.append("One profile has no peaks: the turn is not told.")
    elif abs(py / px_ - 1.0) > SCALE_AGREE:
        c0, c90 = fits[0.0][1], fits[90.0][1]
        if c0 + TURN_MARGIN < c90:
            turn, by = 0.0, "pitch"
            words.append("No turn: the y profile's pitch (%.1f px) and the x profile's (%.1f px) fit the csv's rows "
                         "and columns with one scale (cost %.2f; turned %.2f)." % (py, px_, c0, c90))
        elif c90 + TURN_MARGIN < c0:
            turn, by = 90.0, "pitch"
            words.append("Turn 90 proposed: the y profile's pitch (%.1f px) fits the csv's columns and the x "
                         "profile's (%.1f px) its rows (cost %.2f; unturned %.2f)." % (py, px_, c90, c0))
        else:
            words.append("Neither way do the two profiles give one scale clearly (y profile %.1f px, x profile %.1f "
                         "px; cost %.2f unturned, %.2f turned): the turn is not proposed." % (py, px_, c0, c90))
    else:
        turn, by, w = _turn_by_counts(peaks_y, peaks_x, len(ax_y.values), len(ax_x.values))
        words.append(w)
    rot = turn if turn is not None else 0.0
    k = fits[rot][0]
    if k == k and k > 0:
        # the cost search gave the lines; the scale is the csv fitted on them (one_scale), as the pin's
        ay, axx = (ax_y, ax_x) if rot == 0.0 else (ax_x, ax_y)
        parts, nm = [], []
        for pk, a in ((peaks_y, ay), (peaks_x, axx)):
            if pk.found:
                ln = _lines(pk)
                parts.append((a.values, _free_steps(a.values, ln, k), ln.pitch))
                nm.append("rows" if a is ax_y else "columns")
        os_ = one_scale(parts, nm, pixel_sizes)
        if os_.px_per_unit == os_.px_per_unit:
            k = os_.px_per_unit
            words.append(os_.words)
    sy = scale_from_pitch(py, py / k) if py == py and k == k and k > 0 else None
    sx = scale_from_pitch(px_, px_ / k) if px_ == px_ and k == k and k > 0 else None
    for s, name in ((sy, "y profile"), (sx, "x profile")):
        if s is not None:
            words.append("%s: %s" % (name, s.words))
    words.append("Which way the csv's rows and columns run (a flip, a turn of 180) is told by the pick (pin), never "
                 "by the counts.")
    return Orientation(turn, rot, "none", sy, sx, float(k) if k == k else float("nan"), words, by)


def shared_turn(orientations: Sequence[Orientation]) -> Optional[float]:
    """The turn the care areas of one csv agree on (their images come from one stage): the decided ones' turn
    when they agree, None when none decides or two disagree."""
    told = sorted(set(o.turn for o in orientations if o.turn is not None))
    return told[0] if len(told) == 1 else None


# ------------------------------------------------------------------------------------------------- the comb

@dataclass(frozen=True)
class CombCandidate:
    """One placement of the csv's rows on the peaks: `shift`: in peaks from the pinned (0) one; `on_peaks`: rows
    that find a peak; `n_rows`; `first_peak_px`: where the csv's first row sits."""
    shift: int
    on_peaks: int
    n_rows: int
    first_peak_px: float


@dataclass(frozen=True)
class CombFit:
    """The rows of one csv axis on the peaks of one profile. `peak_of_row`: per csv row the matched peak centre
    (NaN when its peak is missing or off the profile); `tick_px`: per row where the csv puts it (the csv's own
    coordinate under the fitted scale and offset); `distance_px`: tick minus peak; `scale`: pixels per csv unit
    (the fitted or given one, positive); `intercept`: pixel = intercept + sign * scale * value; `missing_inside`:
    rows whose peak is missing where the profile would show a whole structure (half a pitch inside its ends);
    `off_profile`: rows that fall off the profile; `candidates`: the
    comb moved one peak at a time (arrow keys) as long as every row stays on the profile."""
    sign: float
    peak_of_row: np.ndarray
    tick_px: np.ndarray
    distance_px: np.ndarray
    scale: float
    intercept: float
    missing_inside: int
    off_profile: int
    candidates: List[CombCandidate] = field(default_factory=list)
    line_of_row: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.int64))  # the peaks' lattice number


def _match(peaks: Peaks, axis: CsvAxis, row0: int, peak0: int, sign: float, shift: int = 0
           ) -> Tuple[np.ndarray, int, int]:
    """Per csv row the peak its order gives (row0 on peak0 moved by `shift` peaks; row k is (steps[k] - steps[row0])
    pitches from it in the direction `sign`), the rows whose peak is missing where the profile would show a whole
    structure (half a pitch or more inside its ends), and the rows off the profile."""
    lat_of = {int(l): float(c) for l, c in zip(peaks.lattice, peaks.centres)}
    l0 = int(peaks.lattice[peak0])
    target = l0 + shift + (sign * (axis.steps - axis.steps[row0])).astype(np.int64)
    out = np.array([lat_of.get(int(t), np.nan) for t in target])
    at = float(peaks.centres[peak0]) + peaks.pitch_px * (target - l0)
    lo, hi = peaks.start - 0.5, peaks.start + peaks.n_samples - 0.5
    seen = (at >= lo + 0.5 * peaks.pitch_px) & (at <= hi - 0.5 * peaks.pitch_px)
    on = (at >= lo) & (at <= hi)
    missing = int((np.isnan(out) & seen).sum())
    past = int((~on).sum())
    return out, missing, past


def comb_fit(peaks: Peaks, axis: CsvAxis, row0: int, peak0: int, sign: float, scale: Optional[float] = None
             ) -> CombFit:
    """Csv rows `axis` on `peaks` by order, csv row `row0` pinned to peak index `peak0`, rows running in the
    direction `sign` (+1: down the rows or right along the columns as the csv coordinate grows). The scale
    (pixels per csv unit) is fitted from the matched rows when not given (two rows or more): the csv's coordinates
    on their peaks' pixels (the csv is the side with the error, so pixels fitted on the csv would read it low), and
    the intercept puts the rows' mean on their peaks' mean."""
    if not peaks.found:
        raise MlError("The profile has no peaks to pin to: %s" % peaks.words)
    if not 0 <= int(peak0) < len(peaks.centres):
        raise MlError("No peak %r in the profile." % (peak0,))
    if not 0 <= int(row0) < len(axis.values):
        raise MlError("No csv row %r on this axis." % (row0,))
    got, missing, past = _match(peaks, axis, int(row0), int(peak0), float(sign))
    ok = np.isfinite(got)
    u = axis.values
    if scale is None:
        gm = got[ok] - got[ok].mean() if ok.any() else got[ok]
        if ok.sum() >= 2 and np.ptp(u[ok]) > 0 and abs(float((gm * (u[ok] - u[ok].mean())).sum())) > 0:
            um = u[ok] - u[ok].mean()
            scale = abs(float((gm * gm).sum() / (gm * um).sum()))
        elif axis.pitch == axis.pitch and peaks.pitch_px == peaks.pitch_px:
            scale = peaks.pitch_px / axis.pitch
        else:
            raise MlError("One csv row on this axis and no scale given: the scale comes from the other axis.")
    scale = float(scale)
    if ok.any():
        icpt = float(np.mean(got[ok] - sign * scale * u[ok]))
    else:
        icpt = float(peaks.centres[int(peak0)] - sign * scale * u[int(row0)])
    tick = icpt + sign * scale * u
    cands = []
    for s in range(-len(peaks.centres), len(peaks.centres) + 1):
        g, _m, p = _match(peaks, axis, int(row0), int(peak0), float(sign), s)
        if p:
            continue
        on = int(np.isfinite(g).sum())
        first = float(g[0]) if np.isfinite(g[0]) else float("nan")
        cands.append(CombCandidate(int(s), on, len(u), first))
    line = int(peaks.lattice[int(peak0)]) + (sign * (axis.steps - axis.steps[int(row0)])).astype(np.int64)
    return CombFit(float(sign), got, tick, tick - got, scale, icpt, missing, past, cands, line)


# --------------------------------------------------------------------------------------------------- the pin

@dataclass(frozen=True)
class Pin:
    """A placement from one pick on each profile. `placement`: arith.Placement (scale_x, scale_y: pixels per csv
    unit along the csv's x and y; rotation, flip; offset_x, offset_y: of the picked site, its own offset included:
    store it with set_placement on the first site, `fit_sites` gives the others' own offsets); `rows`, `cols`:
    the CombFit of the y profile (image rows) and of the x profile (image columns); `row_axis`, `col_axis`: which
    csv axis each is (0: x, 1: y); `placed_px`: n x 2 pixels of the positions under the placement (arith.place);
    `grid_px`: n x 2, level 2 of D-53 (the crossing of each position's row peak and column peak; NaN where a peak
    is missing); `flip_decided`: True when the fit told which way both axes run, False when the given way stands;
    `flip_words`; `words`: the sentences of the tab (D-52 point 2 as D-53 says it; the last says the scale);
    `scale`: how the scale was found (`OneScale`; None when it was given)."""
    placement: Any
    rotation: float
    flip: str
    rows: CombFit
    cols: CombFit
    row_axis: int
    col_axis: int
    centre: Tuple[float, float]
    image_size: Tuple[int, int]
    placed_px: np.ndarray
    grid_px: np.ndarray
    flip_decided: bool
    flip_words: str
    words: List[str]
    scale: Optional[OneScale] = None


def _sign_by_fit(lines: _Lines, axis: CsvAxis, k: float, sign: float) -> Tuple[float, Optional[bool]]:
    """(sign, decided): the way the axis runs as the fit tells it: each way's least cost with the comb moved
    freely (`_way_cost`: not from the pick, so a pick at an edge is no evidence); decided when one way costs
    FLIP_MARGIN more (a csv gap that the image's gaps fit one way only). An even csv on an even image costs the
    same both ways."""
    if len(axis.values) < 2 or not k > 0:
        return sign, None
    c1 = _way_cost(axis.values, sign, k, lines)
    c2 = _way_cost(axis.values, -sign, k, lines)
    if c2 > c1 + FLIP_MARGIN:
        return sign, True
    if c1 > c2 + FLIP_MARGIN:
        return -sign, True
    return sign, None


def _no_peak_words(fit: CombFit, lines: _Lines, name: str, profile: str) -> Optional[str]:
    """'csv rows 29, 30 have no peak on the y profile: the pick may be 2 peaks too far down (...)', None when every
    row has its peak."""
    miss = np.flatnonzero(~np.isfinite(fit.peak_of_row))
    if not len(miss):
        return None
    s = "csv %s %s %s no peak on the %s" % (name if len(miss) > 1 else name[:-1],
                                           ", ".join(str(int(i) + 1) for i in miss[:6]) + (" ..." if len(miss) > 6
                                                                                         else ""),
                                           "have" if len(miss) > 1 else "has", profile)
    lat = np.array(sorted(lines.present))
    # the rows' lines by order from the pick, moved by m peaks
    for m in sorted(range(-len(lat), len(lat) + 1), key=lambda v: (abs(v), v)):
        if m and np.isin(fit.line_of_row + m, lat).all():
            way = ("down", "up") if profile == "y profile" else ("right", "left")
            s += ": the pick may be %d peak%s too far %s (%d %s puts every one on a peak)" % (
                abs(m), "s" if abs(m) > 1 else "", way[0] if m < 0 else way[1], abs(m), way[1] if m < 0 else way[0])
            break
    return s + "."


def _rows_words(fit: CombFit, axis: CsvAxis, peaks: Peaks, name: str) -> str:
    d = np.abs(fit.distance_px[np.isfinite(fit.distance_px)])
    n = len(axis.values)
    s = "%d %s" % (n, name)
    if len(d):
        s += "; the csv sits %.1f to %.1f px from the peaks (pitch %.1f px)" % (float(d.min()), float(d.max()),
                                                                               peaks.pitch_px)
        far = int((d > OFF_PEAK * peaks.pitch_px).sum())
        if far:
            s += ", %d farther than %.2f of a pitch" % (far, OFF_PEAK)
    lack = n - int(np.isfinite(fit.peak_of_row).sum())
    if lack:
        s += "; %d without a peak" % lack
    return s


def pin(peaks_y: Peaks, peaks_x: Peaks, positions, row_peak_px: float, col_peak_px: float, csv_point,
        image_size: Sequence[int], arith, rotation: float = 0.0, flip: str = "none", decide_flip: bool = True,
        scale: Optional[float] = None, pixel_sizes: Optional[Sequence[float]] = None) -> Pin:
    """The placement from the user's pick (D-52): `row_peak_px`, a click on the y profile (snapped to the nearest
    peak), and `col_peak_px` on the x profile, pinned to the csv row and column of `csv_point` (an int: the index
    of the position clicked in the position plot, its ROW and COL; or (x, y) csv units: the rows nearest; under a
    turn of 90 the y profile's peak takes its column). `positions`: the site's every position in the care area
    (n x 2, or site_positions' frame, whose ROW and COL are then the rows); `image_size`: (width, height) of the
    file (before any crop); `rotation`, `flip`: the turn to start from (`propose_orientation`); with `decide_flip` the fit
    turns an axis round when the csv's uneven spacing fits one way only (else the given way stands and the words
    say it is undecided). `scale`: pixels per csv unit for both axes; None: one scale for both axes from the csv's
    rows and columns fitted on the lines they took by order, the candidate of `pixel_sizes` (nm per pixel; None: the
    owner's 1 and 0.5; (): none) taken where the fit cannot tell it from its own (`one_scale`, `Pin.scale`)."""
    xy = _xy(positions)
    w, h = int(image_size[0]), int(image_size[1])
    ar, sr, ac, sc = _axes_of(arith, rotation, flip)
    axes = csv_axes(positions)
    pr, pc = peaks_y.nearest(row_peak_px), peaks_x.nearest(col_peak_px)
    if pr < 0 or pc < 0:
        raise MlError("A pick needs peaks on both profiles: %s" % (peaks_y.words if pr < 0 else peaks_x.words))
    if isinstance(csv_point, (int, np.integer)):
        i = int(csv_point)
        if not 0 <= i < len(xy) or axes[ar].labels[i] < 0 or axes[ac].labels[i] < 0:
            raise MlError("No position %r with a row and a column to pin." % (csv_point,))
        r0, c0 = int(axes[ar].labels[i]), int(axes[ac].labels[i])
    else:
        pt = np.asarray(csv_point, dtype=np.float64).ravel()
        r0, c0 = axes[ar].row_of(pt[ar]), axes[ac].row_of(pt[ac])
    ly, lx = _lines(peaks_y), _lines(peaks_x)
    # one scale for both axes (square pixels), from the csv's rows on both combs; the rows' steps are then read on
    # the image by order (the csv's own spacing cannot tell a gap from a row out by half a pitch)
    if scale is not None:
        k1 = float(scale)
    else:
        k1 = _fit_scale([axes[ar].values, axes[ac].values], [ly, lx])[0]
        if not k1 == k1:
            k1 = float(np.mean([p / a.pitch for p, a in ((peaks_y.pitch_px, axes[ar]), (peaks_x.pitch_px, axes[ac]))
                                if a.pitch == a.pitch and a.pitch > 0] or [float("nan")]))
    told = []
    if decide_flip:
        sr2, dr = _sign_by_fit(ly, axes[ar], k1, sr)
        sc2, dc = _sign_by_fit(lx, axes[ac], k1, sc)
        told = [dr, dc]
        sr, sc = sr2, sc2
    rot, fl = _orientation_of(arith, ar, sr, ac, sc)
    names = {0: "columns", 1: "rows"}
    if k1 == k1 and k1 > 0:
        axes = list(axes)
        axes[ar] = _ordered(axes[ar], ly, sr, k1, r0, int(peaks_y.lattice[pr]))[0]
        axes[ac] = _ordered(axes[ac], lx, sc, k1, c0, int(peaks_x.lattice[pc]))[0]
    # the scale: the csv's rows of both axes fitted on the lines they took by order (never the pixels on the csv,
    # whose error would pull it low), then the owner's pixel size where the fit cannot tell it from its own (one_scale)
    if scale is not None:
        ks = None
        k_one = float(scale)
    else:
        ks = one_scale([(axes[ar].values, axes[ar].steps, ly.pitch), (axes[ac].values, axes[ac].steps, lx.pitch)],
                       [names[ar], names[ac]], pixel_sizes)
        k_one = ks.px_per_unit if ks.px_per_unit == ks.px_per_unit else None
    fr = comb_fit(peaks_y, axes[ar], r0, pr, sr, k_one)
    fc = comb_fit(peaks_x, axes[ac], c0, pc, sc, k_one)
    k = {ar: fr.scale, ac: fc.scale}
    if k_one is None:
        for a, f, other in ((ar, fr, fc), (ac, fc, fr)):
            if len(axes[a].values) < 2:
                k[a] = other.scale
    # the offsets through the caller's arithmetic: the positions placed with offset 0, then moved onto the peaks
    centre = tuple(float(v) for v in arith.site_centre(xy))
    p0 = arith.Placement(float(k[0]), float(k[1]), float(rot), fl, 0.0, 0.0)
    base = np.asarray(arith.place(xy, p0, (w, h), centre), dtype=np.float64)
    lab_r, lab_c = axes[ar].labels, axes[ac].labels
    want_r = np.where(lab_r >= 0, fr.peak_of_row[np.maximum(lab_r, 0)], np.nan)
    want_c = np.where(lab_c >= 0, fc.peak_of_row[np.maximum(lab_c, 0)], np.nan)
    dr_ = want_r - base[:, 1]
    dc_ = want_c - base[:, 0]
    if not (np.isfinite(dr_).any() and np.isfinite(dc_).any()):
        raise MlError("No csv row or column found its peak: pick again.")
    oy, ox = float(np.nanmean(dr_)), float(np.nanmean(dc_))
    placement = arith.Placement(float(k[0]), float(k[1]), float(rot), fl, ox, oy)
    placed = np.asarray(arith.place(xy, placement, (w, h), centre), dtype=np.float64)
    grid = grid_points(fr.peak_of_row, fc.peak_of_row, lab_r, lab_c)
    if not decide_flip:
        decided, fw = False, "The turn and flip are the ones given."
    elif all(t is True for t in told):
        decided = True
        fw = "Decided by the fit: rotation %g, flip %s (the csv's gaps fit one way only)." % (rot, fl)
    else:
        decided = False
        which = [names[a] for a, t in ((ar, told[0]), (ac, told[1])) if t is not True]
        fw = ("Undecided: the csv's %s fit the image's peaks both ways (no gap tells which way they run), so a flip "
              "(or a turn of 180) cannot be told from the profiles; rotation %g, flip %s stand until the placement "
              "score or the user decides."
              % (" and ".join(which), rot, fl))
    words = [_rows_words(fr, axes[ar], peaks_y, "csv %s on the y profile" % names[ar]),
             _rows_words(fc, axes[ac], peaks_x, "csv %s on the x profile" % names[ac]), fw]
    for f, a, lines, prof in ((fr, ar, ly, "y profile"), (fc, ac, lx, "x profile")):
        w_ = _no_peak_words(f, lines, names[a], prof)
        if w_:
            words.append(w_)
    sw = ks.words if ks is not None else "The scale is the one given: %s px per unit." % _g(float(scale))
    words.append(sw)
    return Pin(placement, float(rot), fl, fr, fc, ar, ac, centre, (w, h), placed, grid, decided, fw, words, ks)


def grid_points(row_peaks: np.ndarray, col_peaks: np.ndarray, row_labels: np.ndarray,
                col_labels: np.ndarray) -> np.ndarray:
    """Level 2 of D-53: n x 2 (col, row) per position, the crossing of the peak its csv row matched by order
    (`row_peaks[row_labels]`, a CombFit's `peak_of_row` and a CsvAxis's `labels`) and the peak its column matched;
    NaN where a peak is missing or a position has no row. `Pin.grid_px` and `SiteFit.grid_px` are made by it."""
    rl, cl = np.asarray(row_labels, dtype=np.int64), np.asarray(col_labels, dtype=np.int64)
    rp, cp = np.asarray(row_peaks, dtype=np.float64), np.asarray(col_peaks, dtype=np.float64)
    return np.column_stack([np.where(cl >= 0, cp[np.maximum(cl, 0)], np.nan),
                            np.where(rl >= 0, rp[np.maximum(rl, 0)], np.nan)])


def _nearest_within(centres: np.ndarray, want: np.ndarray, half: float) -> np.ndarray:
    """Per wanted pixel the nearest peak centre within `half`, NaN where none."""
    if not len(centres):
        return np.full(len(want), np.nan)
    j = np.clip(np.searchsorted(centres, want), 1, len(centres) - 1) if len(centres) > 1 else np.zeros(len(want),
                                                                                                         dtype=int)
    if len(centres) > 1:
        left, right = centres[j - 1], centres[j]
        best = np.where(np.abs(want - left) <= np.abs(want - right), left, right)
    else:
        best = np.full(len(want), centres[0])
    return np.where(np.abs(best - want) <= half, best, np.nan)


# ----------------------------------------------------------------------------------------- the other sites

@dataclass(frozen=True)
class SiteInput:
    """One site for `fit_sites`: its number, its image (2-D, the channel shown, data bar cut off) and its every
    position in the care area (n x 2 csv units, or site_positions' frame: its ROW and COL are then the rows)."""
    site: int
    image: np.ndarray
    positions: np.ndarray


@dataclass(frozen=True)
class SitesJob:
    """`fit_sites`' request: the pinned `placement` (arith.Placement), the file's `image_size` (width, height), the
    `roi` and `polarity` of the profiles, the `sites`, and the caller's arithmetic (`arithmetic_of`)."""
    placement: Any
    image_size: Tuple[int, int]
    roi: Optional[Tuple[int, int, int, int]]
    polarity: str
    sites: List[SiteInput]
    arith: Arithmetic


@dataclass(frozen=True)
class SiteFit:
    """One site's own offset (`offset`: x, y pixels added to the care area's placement: `set_site_offset`), NaN
    when it cannot be fitted; `rows_on`, `n_rows`, `cols_on`, `n_cols`: csv rows and columns that found a peak
    by order; `rms_px`, `worst_px`: their distance from the peaks after the shift (what the csv's positions are
    worth); `ok`: it sits well (every row and column but a quarter found a peak, rms at most OFF_PEAK of a pitch);
    `grid_px`: level 2
    of D-53 under that offset; `words`."""
    site: int
    offset: Tuple[float, float]
    rows_on: int
    n_rows: int
    cols_on: int
    n_cols: int
    rms_px: float
    worst_px: float
    ok: bool
    grid_px: np.ndarray
    words: str


@dataclass(frozen=True)
class SitesFit:
    """`fit_sites`' answer: `sites` in the order asked, and one line `words` ('8 sites: 7 sit well, 1 off')."""
    sites: List[SiteFit]
    words: str


def _comb_shift(peaks: Peaks, axis: CsvAxis, expected: np.ndarray, sign: float) -> Tuple[float, np.ndarray]:
    """The site's rows on its peaks by order (D-53), moved as a whole: (the shift, per row its peak, NaN: none).
    Each row's place is where the placement puts it (`expected`, pixels); the rows take lines by order at the
    least cost with the whole comb moved by up to half a pitch (`_best_order`), so a row out by more than half a
    pitch keeps its own line when its neighbours hold theirs (`axis`, `sign`: kept for the callers)."""
    if not len(peaks.centres) or not np.isfinite(expected).any():
        return float("nan"), np.full(len(expected), np.nan)
    lines = _lines(peaks)
    ok = np.isfinite(expected)
    got = np.full(len(expected), np.nan)
    if ok.sum() >= 1:
        t0 = (expected[ok] - lines.base) / lines.pitch
        lab, _cost = _best_order(t0, lines.present)
        got[np.flatnonzero(ok)] = [lines.centre.get(int(j), np.nan) for j in lab]
    on = np.isfinite(got)
    if not on.any():
        return float("nan"), got
    return float(np.mean(got[on] - expected[on])), got


def _fit_one(job: SitesJob, s: SiteInput) -> SiteFit:
    arith = job.arith
    xy = _xy(s.positions)
    nan2 = np.full((len(xy), 2), np.nan)
    prof = roi_profiles(image_of(s.image), job.roi)    # a function reads the file here
    py = profile_peaks(prof.y, job.polarity, prof.y_start)
    px = profile_peaks(prof.x, job.polarity, prof.x_start)
    if not (py.found and px.found):
        why = py.words if not py.found else px.words
        return SiteFit(int(s.site), (float("nan"), float("nan")), 0, 0, 0, 0, float("nan"), float("nan"), False,
                       nan2, "site %d: not fitted: %s" % (int(s.site), why))
    ar, sr, ac, sc = _axes_of(arith, job.placement.rotation, job.placement.flip)
    axes = csv_axes(s.positions)
    centre = arith.site_centre(xy)
    placed = np.asarray(arith.place(xy, job.placement, job.image_size, centre), dtype=np.float64)
    out = []
    for peaks, a, sign, col in ((px, ac, sc, 0), (py, ar, sr, 1)):
        ax = axes[a]
        lab = ax.labels
        ok = lab >= 0
        n = len(ax.values)
        exp = np.bincount(lab[ok], weights=placed[ok, col], minlength=n) / np.maximum(
            np.bincount(lab[ok], minlength=n), 1)
        d, got = _comb_shift(peaks, ax, exp, sign)
        res = got - exp - d
        out.append((d, got, res, n, lab))
    (dx, gx, rx, nc, lc), (dy, gy, ry, nr, lr) = out
    res = np.concatenate([rx[np.isfinite(rx)], ry[np.isfinite(ry)]])
    rows_on, cols_on = int(np.isfinite(gy).sum()), int(np.isfinite(gx).sum())
    rms = float(np.sqrt(np.mean(res ** 2))) if len(res) else float("nan")
    worst = float(np.abs(res).max()) if len(res) else float("nan")
    pitch = min(py.pitch_px, px.pitch_px)
    ok = bool(rows_on >= SITE_OK_MATCHED * nr and cols_on >= SITE_OK_MATCHED * nc and rms == rms
              and rms <= SITE_RMS * pitch)
    grid = grid_points(gy, gx, lr, lc)
    words = "site %d: offset (%+.1f, %+.1f) px; %d of %d rows and %d of %d columns on peaks, %.1f px rms%s" % (
        int(s.site), dx, dy, rows_on, nr, cols_on, nc, rms, "" if ok else " - off: step to it and pick")
    return SiteFit(int(s.site), (dx, dy), rows_on, nr, cols_on, nc, rms, worst, ok, grid, words)


def fit_sites(job: SitesJob, cancel=None, progress=None) -> SitesFit:
    """[process] The other sites of a csv and care area (D-52 point 5): each site's profiles in the job's ROI, its
    rows and columns placed by the pinned placement and moved within half a pitch onto its peaks; the move is the
    site's own offset (relative to the pinned site, whose own is about 0). `cancel`, `progress`: plain callables
    (cancel() True stops between sites with MlError's Cancelled; progress(fraction, text))."""
    from .errors import Cancelled
    if job.polarity not in POLARITIES:
        raise MlError("A polarity is 'bright' or 'dark', not %r." % (job.polarity,))
    out = []
    n = len(job.sites)
    for i, s in enumerate(job.sites):                  # a loop over sites (images)
        if cancel is not None and cancel():
            raise Cancelled("The fit of the sites was cancelled.")
        out.append(_fit_one(job, s))
        if progress is not None:
            progress((i + 1) / float(max(1, n)), "site %d" % int(s.site))
    good = sum(1 for f in out if f.ok)
    words = "%d sites: %d sit well" % (len(out), good)
    if good < len(out):
        words += ", %d off (%s)" % (len(out) - good, ", ".join(str(f.site) for f in out if not f.ok))
    return SitesFit(out, words)
