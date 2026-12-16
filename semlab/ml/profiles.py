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
- `propose_orientation(peaks_y, peaks_x, positions)`: the scale and the turn of 90 the pitches show (`Orientation`);
  `shared_turn` gives a care area whose pitches cannot tell the turn that of another care area of the csv;
- `comb_fit(peaks, values, sign, scale)`: the candidates one pitch apart for one axis (`CombFit`);
- `pin(...)`: the placement from a pick on each profile and a csv position (`Pin`: the placement the store takes,
  the ticks and their distances, the flip as decided by the fit or said undecided, the grid points of level 2);
- `grid_points(...)`: the pixel of (row i, column j) as the crossing of the matched row peak and column peak
  (level 2 of D-53; the match against the mean structure, level 3, is W8-ml-refine's);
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
    first = int(lags[np.flatnonzero(vals >= 0.8 * best)[0]])
    d = _parabola(ac[first - 1], ac[first], ac[first + 1]) if first + 1 < n else 0.0
    return first + d, float(ac[first])


def profile_peaks(profile, polarity: str = "bright", start: int = 0, min_pitch: float = MIN_PITCH_PX) -> Peaks:
    """The peaks of `profile` (a `Profiles.y` or `.x`; `start`: the image pixel of its sample 0, `Profiles.y_start`
    or `.x_start`). `polarity`: 'bright' (structures brighter than the ground: the peaks are maxima) or 'dark' (the
    profile is turned over); preset it from `Profiles.polarity_guess`.

    The pitch is the first lag where the profile's autocorrelation is within 0.8 of its highest repeat; the profile
    is smoothed by a Gaussian of a fifth of that pitch (one bump per structure, also where a structure's core is
    darker than its rim) and each maximum's centre is the vertex of the parabola through its three samples. A peak
    less prominent than a quarter of the typical one is left out. The centre given is the middle of the bump's
    extent at EDGE_LEVEL of its height (`_extent_centres`; the parabola's vertex for a structure cut by the ROI's
    edge). No repeating structure (autocorrelation below MIN_REPEAT at the pitch, fewer than MIN_PEAKS peaks, or
    peaks off a comb by more than COMB_SPREAD of the pitch): `found` False, no peak, and the words say so."""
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
    pitch, reg = _pitch(q, min_pitch)

    def irregular():
        return none("No repeating structure in the profile (the best repeat agrees to %.2f, below %.2f): nothing "
                    "is proposed." % (reg, MIN_REPEAT), pitch, reg)

    if not (pitch == pitch) or reg < MIN_REPEAT:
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


# ------------------------------------------------------------------------------------------ the orientation

@dataclass(frozen=True)
class Orientation:
    """What the pitches say before any pick. `turn`: 90.0 when the y profile's pitch fits the csv's column (x)
    pitch and not its row (y) pitch, 0.0 when the other way, None when they cannot tell (one pitch for both, a
    profile without peaks, or neither fits); `rotation`, `flip`: the turn to start from (`turn` or 0, flip 'none':
    which way each axis runs is told by `pin`, never by the pitches); `scale_y_profile`, `scale_x_profile`: the
    PitchScale of each profile under `rotation` (None without peaks); `px_per_unit`: their mean (NaN for none);
    `words`: one line per point."""
    turn: Optional[float]
    rotation: float
    flip: str
    scale_y_profile: Optional[PitchScale]
    scale_x_profile: Optional[PitchScale]
    px_per_unit: float
    words: List[str]


def propose_orientation(peaks_y: Peaks, peaks_x: Peaks, positions) -> Orientation:
    """The turn of 90 the pitches show and the scale (D-52 points 1 and 6)."""
    xy = _xy(positions)
    ax_x, ax_y = csv_axes(positions)
    words = []
    if not peaks_y.found and not peaks_x.found:
        return Orientation(None, 0.0, "none", None, None, float("nan"),
                           ["No repeating structure in either profile: nothing is proposed."])

    def ratio(py, cy, px_, cx):
        ks = [a / b for a, b in ((py, cy), (px_, cx)) if a == a and b == b and b > 0]
        return ks

    py = peaks_y.pitch_px if peaks_y.found else float("nan")
    px_ = peaks_x.pitch_px if peaks_x.found else float("nan")
    straight = ratio(py, ax_y.pitch, px_, ax_x.pitch)       # y profile = csv rows (y), x profile = csv x
    turned = ratio(py, ax_x.pitch, px_, ax_y.pitch)          # y profile = csv x (a turn of 90)

    def agree(ks):
        return len(ks) == 2 and abs(ks[0] / ks[1] - 1.0) <= SCALE_AGREE

    turn = None
    if agree(straight) and not agree(turned):
        turn = 0.0
    elif agree(turned) and not agree(straight):
        turn = 90.0
    if turn is None:
        if agree(straight) and agree(turned):
            words.append("The csv's rows and columns have one pitch (%s and %s): the profiles cannot tell a turn "
                         "of 90; another care area of the csv or the user decides." % (_g(ax_y.pitch),
                                                                                         _g(ax_x.pitch)))
        elif len(straight) < 2:
            words.append("One profile has no peaks or the csv one row: the turn is not told by the pitches.")
        else:
            words.append("Neither way do the two profiles give one scale (y profile %s px, x profile %s px; csv "
                         "pitches %s and %s): the turn is not proposed." % (_g(py), _g(px_), _g(ax_y.pitch),
                                                                             _g(ax_x.pitch)))
    elif turn == 90.0:
        words.append("Turn 90 proposed: the y profile's pitch (%.1f px) fits the csv's column pitch (%s), not its "
                     "row pitch (%s)." % (py, _g(ax_x.pitch), _g(ax_y.pitch)))
    else:
        words.append("No turn: the y profile's pitch (%.1f px) fits the csv's row pitch (%s)." % (py, _g(ax_y.pitch)))
    rot = turn if turn is not None else 0.0
    cy, cx = (ax_x.pitch, ax_y.pitch) if rot == 90.0 else (ax_y.pitch, ax_x.pitch)
    sy = scale_from_pitch(py, cy) if py == py and cy == cy and cy > 0 else None
    sx = scale_from_pitch(px_, cx) if px_ == px_ and cx == cx and cx > 0 else None
    ks = [s.px_per_unit for s in (sy, sx) if s is not None]
    for s, name in ((sy, "y profile"), (sx, "x profile")):
        if s is not None:
            words.append("%s: %s" % (name, s.words))
    words.append("Which way the csv's rows and columns run (a flip, a turn of 180) is told by the pick (pin).")
    return Orientation(turn, rot, "none", sy, sx, float(np.mean(ks)) if ks else float("nan"), words)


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
    (pixels per csv unit) is fitted from the matched rows when not given (two rows or more), and the intercept
    puts the rows' mean on their peaks' mean."""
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
        if ok.sum() >= 2 and np.ptp(u[ok]) > 0:
            um = u[ok] - u[ok].mean()
            scale = abs(float((um * (got[ok] - got[ok].mean())).sum() / (um * um).sum()))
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
    return CombFit(float(sign), got, tick, tick - got, scale, icpt, missing, past, cands)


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
    `flip_words`; `words`: the sentences of the tab (D-52 point 2 as D-53 says it)."""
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


def _sign_by_fit(peaks: Peaks, axis: CsvAxis, row0: int, peak0: int, sign: float) -> Tuple[float, Optional[bool]]:
    """(sign, decided): the way the axis runs as the fit tells it. Decided only when the csv's steps are uneven
    and one way leaves rows where the profile shows no structure while the other does not (rows off the profile
    are no evidence)."""
    if axis.even or len(axis.values) < 2:
        return sign, None
    _g1, m1, _p1 = _match(peaks, axis, row0, peak0, sign)
    _g2, m2, _p2 = _match(peaks, axis, row0, peak0, -sign)
    if m1 == 0 and m2 > 0:
        return sign, True
    if m2 == 0 and m1 > 0:
        return -sign, True
    return sign, None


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
        scale: Optional[float] = None) -> Pin:
    """The placement from the user's pick (D-52): `row_peak_px`, a click on the y profile (snapped to the nearest
    peak), and `col_peak_px` on the x profile, pinned to the csv row and column of `csv_point` (an int: the index
    of the position clicked in the position plot, its ROW and COL; or (x, y) csv units: the rows nearest; under a
    turn of 90 the y profile's peak takes its column). `positions`: the site's every position in the care area
    (n x 2, or site_positions' frame, whose ROW and COL are then the rows); `image_size`: (width, height) of the
    file (before any crop); `rotation`, `flip`: the turn to start from (`propose_orientation`); with `decide_flip` the fit
    turns an axis round when the csv's uneven spacing fits one way only (else the given way stands and the words
    say it is undecided). `scale`: pixels per csv unit for both axes; None: fitted from each axis's rows (one row:
    from the other axis)."""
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
    told = []
    if decide_flip:
        sr2, dr = _sign_by_fit(peaks_y, axes[ar], r0, pr, sr)
        sc2, dc = _sign_by_fit(peaks_x, axes[ac], c0, pc, sc)
        told = [dr, dc]
        sr, sc = sr2, sc2
    rot, fl = _orientation_of(arith, ar, sr, ac, sc)
    names = {0: "columns", 1: "rows"}
    fr = comb_fit(peaks_y, axes[ar], r0, pr, sr, scale)
    fc = comb_fit(peaks_x, axes[ac], c0, pc, sc, scale)
    k = {ar: fr.scale, ac: fc.scale}
    if scale is None:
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
        fw = ("Undecided: the csv's %s are evenly spaced, so a flip (or a turn of 180) cannot be told from the "
              "profiles; rotation %g, flip %s stand until the placement score or the user decides."
              % (" and ".join(which), rot, fl))
    words = [_rows_words(fr, axes[ar], peaks_y, "csv %s on the y profile" % names[ar]),
             _rows_words(fc, axes[ac], peaks_x, "csv %s on the x profile" % names[ac]), fw]
    if fr.missing_inside or fc.missing_inside:
        words.append("%d csv rows or columns land where the profile has no peak: check the pick."
                     % (fr.missing_inside + fc.missing_inside))
    return Pin(placement, float(rot), fl, fr, fc, ar, ac, centre, (w, h), placed, grid, decided, fw, words)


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
    The csv's first row starts on the peak nearest where the placement puts it and the comb is moved one peak at a
    time; of the moves that put the most rows on peaks, the one whose mean move is smallest is taken, so the
    shift lies within half a pitch whatever the csv's error of each row."""
    if not len(peaks.centres) or not np.isfinite(expected).any():
        return float("nan"), np.full(len(expected), np.nan)
    j0 = peaks.nearest(float(expected[0]))
    best = None
    for s in range(-2, 3):                             # a loop over five moves of the comb
        got, _m, _p = _match(peaks, axis, 0, j0, sign, s)
        ok = np.isfinite(got)
        if not ok.any():
            continue
        d = float(np.mean(got[ok] - expected[ok]))
        key = (-int(ok.sum()), abs(d))
        if best is None or key < best[0]:
            best = (key, d, got)
    if best is None:
        return float("nan"), np.full(len(expected), np.nan)
    return best[1], best[2]


def _fit_one(job: SitesJob, s: SiteInput) -> SiteFit:
    arith = job.arith
    xy = _xy(s.positions)
    nan2 = np.full((len(xy), 2), np.nan)
    prof = roi_profiles(s.image, job.roi)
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
              and rms <= OFF_PEAK * pitch)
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
