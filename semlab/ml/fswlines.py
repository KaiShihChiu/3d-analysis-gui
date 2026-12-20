"""Lines between bars, the owner's "FSW" structure: levels 1 and 2 of D-53 and the direction (decision D-57; plan item
W10-ml-fsw-lines). Level 3 of this kind is `semlab.ml.fswrefine` (the `lines` kind of `refine.refine_positions`).

The structure (owner, 2026-12-17): long bright bars along y; in every gap between two bars thin lines cross from bar to
bar, two to a pitch at unequal spacing, far darker than the bars (about 1 : 5). One csv row is one line. The csv's
columns are the DARK gaps of the x profile while its rows are the BRIGHT lines of the y profile (a polarity per axis).
Today's `profiles` read one peak per structure on one comb; here the y profile holds two lines to a pitch, so its
peaks come from a finer smoothing (`line_peaks`) and the csv's rows are laid on them as a **rigid comb**.

The rigid comb (the owner: "the csv's spacing is still right: if it holds thirty rows and twenty columns, the image
must hold that many structures. Each structure's place is a little off ... that is why we analyse the image"): the csv's
grid, its counts and spacings (one csv row = the mean coordinate of the row), is laid on the image's peaks by ONE
offset per axis and one scale for both; nothing moves row by row. A count that does not hold (30 rows asked, 29 lines
in the ROI) is said, not worked around. A comb moved by one line costs the unequal spacings (a, b, a, b ...), so it
fits one way; the comb read from the other end has the same spacings (a, b, ... a is its own mirror), so which way
each axis runs is NOT told by the spacings: `propose_direction` decides it by the D-51 score against a csv feature
that follows the line's brightness, or says it cannot tell. Never silently.

Two ROIs, one per projection (the owner, second round): the x projection reads the rows of its ROI over the columns of
its ROI (the gaps are the minima); the y projection reads the gap columns only (the bars, constant along y, would
drown the lines): each gap's middle +- `GAP_HALF` of the x pitch inside the y ROI. Neither is told to avoid the
anchor pattern at the image's side: a ROI that leaves it out does; without a ROI the y projection reads the gaps
only (the anchor is no gap) and the x profile finds it neither dark nor on the comb: `x_gaps`.

Pixels: (col, row) of pixel centres, (0, 0) the centre of the top-left pixel. numpy and scipy only; semlab.data is
not imported (the placement arithmetic comes in as an argument, `profiles.arithmetic_of`)."""
import math
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np

from . import profiles as pf
from .errors import Cancelled, MlError
from .lazyimg import image_of

GAP_HALF = 0.2              # the y projection reads each gap's middle +- this share of the x pitch (gap: 34 of 59 px)
TREND_SHARE = 0.5           # the y profile's slow trend: a Gaussian of this share of the pitch, taken out
SMOOTH_SHARE = 1.0 / 30.0   # the line peaks are read after a Gaussian of this share of the pitch (49 px: 1.6 px)
MIN_PROMINENCE = 0.45       # a line less prominent than this share of the typical one is left out. Measured on qa's fsw
                            # preset (seeds 5, 7, 101): a real line's prominence is 0.73 or more of the typical one's, the
                            # ground's noise bumps 0.09 to 0.24, 0.34 once half the columns are staggered and pooled
                            # (0.3 let one in, seed 5: "31 lines" for 30 rows); 0.45 sits between with room each side
TOOTH_SHARE = 0.25          # a tooth of the comb finds its line within this share of the smallest spacing
COMB_STARTS = 8             # the comb search moves this many best candidate offsets onto their lines (E-608)
PEN_EXTRA = 0.5           # a line inside the comb's span that no tooth reaches costs this (as profiles.PEN_SKIP)
SCALE_STEP = 0.004          # the scale searched in steps of 0.4 % ...
SCALE_REACH = 0.16          # ... within 16 % of each candidate scale (and of the one the ends of the comb give)
FLIP_MARGIN = pf.FLIP_MARGIN  # the spacings tell a way when the other costs this much more
SCORE_HALF = 3             # the direction's ROI box: (2 * 3 + 1)^2 pixels at each line
SCORE_SHUFFLES = 400
DIRECTION_RATIO = 0.5       # a way is told when the other way's |r| is under this share of the best's
POLARITIES = pf.POLARITIES


# ------------------------------------------------------------------------------------------------ the profiles

def x_gaps(image, roi: Optional[Sequence[float]] = None, polarity: str = "dark",
           pitch: Optional[float] = None) -> Tuple[pf.Profiles, pf.Peaks]:
    """The x projection of `roi` (default: the whole image, the data bar cut off by the caller) and its peaks: the
    dark gaps between the bars (`polarity` 'dark'; the csv's columns). Today's `profiles.profile_peaks`, one polarity
    per axis. The bars (bright, 21 of them) are the same profile read 'bright'. The anchor pattern, bright and not
    periodic with the bars, is neither a gap nor on the comb: a ROI that leaves it out reads the same gaps. `pitch`:
    the x pitch given by hand (None: found), `profiles.profile_peaks`'."""
    prof = pf.roi_profiles(image, roi)
    return prof, pf.profile_peaks(prof.x, polarity, prof.x_start, pitch=pitch)


@dataclass(frozen=True)
class LinePeaks:
    """The lines of a y profile. `centres`: pixel rows of the peaks (to a fraction of a pixel), ascending; `heights`:
    above the trend; `pitch_px`: the profile's repeat (a pair of lines; NaN when none); `spacings_px`: between
    neighbouring peaks; `found`; `words`; `start`, `n_samples`: the profile's first pixel row and length."""
    centres: np.ndarray
    heights: np.ndarray
    pitch_px: float
    spacings_px: np.ndarray
    found: bool
    words: str
    start: int = 0
    n_samples: int = 0


def y_profile(image, gap_centres: Sequence[float], x_pitch: float, roi: Optional[Sequence[float]] = None,
              half: float = GAP_HALF) -> Tuple[np.ndarray, int, int]:
    """(profile, first pixel row, number of columns read): the mean along x of the gap columns inside `roi` (default:
    the whole image), per image row. Each gap contributes its middle +- `half` of the x pitch."""
    a = np.asarray(image)
    h, w = a.shape
    left, top, right, bottom = pf._roi(a, roi)
    cols = np.zeros(w, dtype=bool)
    r = max(1, int(round(half * float(x_pitch))))
    for g in gap_centres:                                # a loop over gaps (tens)
        c = int(round(float(g)))
        cols[max(left, c - r):min(right, c + r + 1)] = True
    cols[:left] = False
    cols[right:] = False
    n = int(cols.sum())
    if not n:
        raise MlError("No gap lies in the y projection's ROI %r: nothing to read the lines in." % (roi,))
    sub = a[top:bottom][:, cols]
    return sub.mean(axis=1, dtype=np.float64), int(top), n


@dataclass(frozen=True)
class ColumnOffsets:
    """How far each gap column's lines sit below the others' (D-57, columns that do not line up). `offsets` (px, one per
    gap left to right, + = lower on the image; the zero is the largest group of columns that agree within a pixel, the
    first column's when two groups tie), `match` (each column's best normalised correlation with the others' pooled
    profile; NaN when not matched), `weak` (too weak to match: it takes its neighbours' offset), `used` (some offset
    is `COLUMN_USE_PX` or more, so the columns are shifted by their offsets before they are pooled and the level-2
    points of a column carry its offset), `largest` (the largest |offset|, px), `repeat_px` (the lines' repeat the
    matching stays under half of; NaN when none was found), `gaps` (the gaps' middles, image columns), `words`."""
    offsets: np.ndarray
    match: np.ndarray
    weak: np.ndarray
    used: bool
    largest: float
    repeat_px: float
    gaps: np.ndarray
    words: str


COLUMN_USE_PX = 2.0         # offsets all under this: the pooled profile of the columns as they are. The peaks are read
                            # after a Gaussian of 1.6 px and the refinement's window reaches 8 px, so a column 1 px off
                            # costs nothing; at 2 px the pooled line is as wide as its smoothing and a half-and-half
                            # stagger puts level 2 a pixel off
COLUMN_WEAK = 0.35          # a column whose best correlation with the others is under this is too weak to match
COLUMN_ROUNDS = 3           # the reference profile is the mean of the shifted columns, found again this many times
COLUMN_SAME_PX = 1.0        # offsets within this are one group of columns
SMOOTH_MAX = 6.0            # the user's smoothing for finding and aligning: 0 to this many pixels


def gap_profiles(image, gap_centres: Sequence[float], x_pitch: float, roi: Optional[Sequence[float]] = None,
                 half: float = GAP_HALF) -> Tuple[np.ndarray, int]:
    """(gaps x rows, first pixel row): per gap the mean along x of its middle +- `half` of the x pitch inside `roi`, per
    image row (the pieces `y_profile` pools). A gap outside the ROI leaves NaN."""
    a = np.asarray(image)
    left, top, right, bottom = pf._roi(a, roi)
    r = max(1, int(round(half * float(x_pitch))))
    out = np.full((len(gap_centres), bottom - top), np.nan)
    for i, g in enumerate(gap_centres):                  # a loop over gaps (tens)
        c = int(round(float(g)))
        lo, hi = max(left, c - r), min(right, c + r + 1)
        if hi > lo:
            out[i] = a[top:bottom, lo:hi].mean(axis=1, dtype=np.float64)
    return out, int(top)


def _sigma(smooth_px: Optional[float], repeat: float) -> float:
    """The Gaussian (px) the lines are found after: `smooth_px` (0 to `SMOOTH_MAX`; 0 none) or, None, `SMOOTH_SHARE` of the
    repeat (at least 1 px)."""
    if smooth_px is None:
        return max(1.0, SMOOTH_SHARE * repeat)
    s = float(smooth_px)
    if not (0.0 <= s <= SMOOTH_MAX):
        raise MlError("The smoothing is 0 to %g pixels (0: none), not %r." % (SMOOTH_MAX, smooth_px))
    return s


def _flat_profiles(g: np.ndarray, polarity: str, repeat: float, smooth_px: Optional[float] = None) -> np.ndarray:
    """Each gap's profile with its trend out, signed so that lines go up, smoothed and scaled to its own spread."""
    from scipy.ndimage import gaussian_filter1d
    sig = _sigma(smooth_px, repeat)
    out = np.zeros_like(g)
    for i, p in enumerate(g):                            # a loop over gaps (tens)
        q = pf._detrend(p)
        if polarity == "dark":
            q = -q
        q = q - gaussian_filter1d(q, max(4.0, TREND_SHARE * repeat), mode="nearest")
        if sig > 0:
            q = gaussian_filter1d(q, sig, mode="nearest")
        s = float(q.std())
        out[i] = q / s if s > 0 else 0.0
    return out


def _lags_of(flat: np.ndarray, ref: np.ndarray, reach: int) -> Tuple[np.ndarray, np.ndarray]:
    """Per gap (offset in px to a fraction, normalised correlation there): the lag in [-reach, reach] where the gap's
    flat profile, moved up by the lag, best matches `ref`; one FFT product for all gaps, a parabola for the fraction. A
    best at the end of the lags has NaN for the offset."""
    n = flat.shape[1]
    m = 1
    while m < 2 * n:
        m *= 2
    fa = np.fft.rfft(flat, m, axis=1)
    fr = np.fft.rfft(ref, m)
    c = np.fft.irfft(fa * np.conj(fr)[None, :], m, axis=1)         # c[i, lag] = sum_t flat_i[t + lag] ref[t]
    lags = np.arange(-reach, reach + 1)
    cc = c[:, lags % m]
    norm = np.sqrt((flat * flat).sum(axis=1) * float((ref * ref).sum()))
    with np.errstate(invalid="ignore", divide="ignore"):
        cc = cc / norm[:, None]
    k = np.arange(len(flat))
    j = np.argmax(cc, axis=1)
    inside = (j > 0) & (j < len(lags) - 1)
    jl, jr = np.clip(j - 1, 0, len(lags) - 1), np.clip(j + 1, 0, len(lags) - 1)
    frac = np.array([pf._parabola(cc[i, a], cc[i, b], cc[i, d]) for i, (a, b, d) in enumerate(zip(jl, j, jr))])
    off = np.where(inside, lags[j] + frac, np.nan)
    return off, cc[k, j]


def _shifted(g: np.ndarray, off: np.ndarray) -> np.ndarray:
    """Each gap's raw profile moved up by its offset: row y of the result is the gap's row y + offset (linear; the ends
    repeat their edge row)."""
    n = g.shape[1]
    t = np.arange(n, dtype=np.float64)
    out = np.empty_like(g)
    for i in range(len(g)):                              # a loop over gaps (tens)
        out[i] = np.interp(t + (0.0 if not np.isfinite(off[i]) else float(off[i])), t, g[i])
    return out


def _cols_words(idx: Sequence[int]) -> str:
    """'columns 2, 4, 6' (numbered from 1, left to right); a long run is cut: 'columns 2, 4, 6, 8, 10 ... 20'."""
    nums = [int(i) + 1 for i in idx]
    if len(nums) == 1:
        return "column %d" % nums[0]
    if len(nums) > 8:
        return "columns %s ... %d (%d columns)" % (", ".join(str(v) for v in nums[:5]), nums[-1], len(nums))
    return "columns %s" % ", ".join(str(v) for v in nums)


def column_offsets(image, gap_centres: Sequence[float], x_pitch: float, roi: Optional[Sequence[float]] = None,
                   polarity: str = "bright", half: float = GAP_HALF,
                   smooth_px: Optional[float] = None) -> Tuple[ColumnOffsets, np.ndarray]:
    """(`ColumnOffsets`, the gaps' pooled profile as it is to be read): a y offset per gap column found by matching its
    own profile against the pooled one, within less than half the lines' repeat (the pair of lines makes it unique
    there), to a fraction of a pixel. The reference is the mean of the columns each moved by its offset, found afresh
    `COLUMN_ROUNDS` times from the first one's profile (the strongest). Offsets all under `COLUMN_USE_PX`: the pooled
    profile is today's (`y_profile`) and the words say the columns line up. Otherwise the pooled profile is the mean of
    the columns moved by their offsets and the words say which columns sit where. A column under `COLUMN_WEAK` is too
    weak to match: it is said and takes its neighbours' offset. The zero is the largest group of columns within a pixel
    of each other (the first column's on a tie)."""
    gaps = np.asarray(gap_centres, dtype=np.float64)
    yp, top, _n = y_profile(image, gaps, x_pitch, roi, half)
    ng = len(gaps)
    nan = np.full(ng, np.nan)

    def result(off, match, weak, used, largest, repeat, words, pooled):
        return ColumnOffsets(off, match, weak, used, largest, repeat, gaps.copy(), words), pooled

    if ng < 3:
        return result(np.zeros(ng), nan, np.zeros(ng, dtype=bool), False, 0.0, float("nan"),
                      "Columns not matched: %d gap%s." % (ng, "" if ng == 1 else "s"), yp)
    g, _top = gap_profiles(image, gaps, x_pitch, roi, half)
    if not np.isfinite(g).all() or g.shape[1] < 60:
        return result(np.zeros(ng), nan, np.zeros(ng, dtype=bool), False, 0.0, float("nan"),
                      "Columns not matched: a gap lies outside the ROI.", yp)
    # the lines' repeat: the median over the columns' own profiles (a stagger blurs the pooled one)
    reps = []
    for p in g:
        q = pf._detrend(p)
        if polarity == "dark":
            q = -q
        pitch, reg = pf._pitch(q, pf.MIN_PITCH_PX)
        if pitch == pitch and reg >= pf.MIN_REPEAT:
            reps.append(pitch)
    if len(reps) < max(2, ng // 2):
        return result(np.zeros(ng), nan, np.zeros(ng, dtype=bool), False, 0.0, float("nan"),
                      "Columns not matched: their own profiles show no repeating lines.", yp)
    repeat = float(np.median(reps))
    reach = max(2, int(math.ceil(0.5 * repeat)) - 2)           # under half the repeat
    flat = _flat_profiles(g, polarity, repeat, smooth_px)
    ref = flat[int(np.argmax(g.std(axis=1)))]
    off = np.zeros(ng)
    match = nan
    for _ in range(COLUMN_ROUNDS):
        off, match = _lags_of(flat, ref, reach)
        weak = ~np.isfinite(off) | ~(match >= COLUMN_WEAK)
        if weak.all():
            break
        strong = ~weak
        al = _flat_aligned(flat[strong], off[strong])
        ref = al.mean(axis=0)
        s = float(ref.std())
        ref = ref / s if s > 0 else ref
    weak = ~np.isfinite(off) | ~(match >= COLUMN_WEAK)
    if weak.sum() > ng - 2:
        return result(np.zeros(ng), match, weak, False, 0.0, repeat,
                      "Columns not matched: %d of %d are too weak to match." % (int(weak.sum()), ng), yp)
    # the zero: the largest group of strong columns within COLUMN_SAME_PX, the first column's when two tie
    sidx = np.flatnonzero(~weak)
    best, best_n = None, -1
    for i in sidx:                                       # a loop over columns (tens)
        members = sidx[np.abs(off[sidx] - off[i]) <= COLUMN_SAME_PX]
        if len(members) > best_n:
            best, best_n = members, len(members)
    zero = float(np.mean(off[best]))
    off = off - zero
    # a weak column takes its neighbours' offset: the nearer strong ones' mean when they agree, else the left one's
    for i in np.flatnonzero(weak):
        left = [j for j in range(i - 1, -1, -1) if not weak[j]]
        right = [j for j in range(i + 1, ng) if not weak[j]]
        a = off[left[0]] if left else None
        b = off[right[0]] if right else None
        off[i] = a if b is None else b if a is None else (0.5 * (a + b) if abs(a - b) <= COLUMN_SAME_PX else a)
    largest = float(np.abs(off).max())
    used = largest >= COLUMN_USE_PX
    wk = ""
    if weak.any():
        wk = "; %s too weak to match, taking the neighbours' offset" % _cols_words(np.flatnonzero(weak))
    if not used:
        words = "Columns line up (largest offset %.1f px)%s." % (largest, wk)
        return result(off, match, weak, False, largest, repeat, words, yp)
    # the groups of columns
    order = np.argsort(off, kind="mergesort")
    groups, cur = [], [int(order[0])]
    for i in order[1:]:
        if off[i] - off[cur[-1]] <= COLUMN_SAME_PX:
            cur.append(int(i))
        else:
            groups.append(cur)
            cur = [int(i)]
    groups.append(cur)
    parts, main = [], []
    for grp in groups:
        d = float(np.mean(off[grp]))
        if abs(d) < COLUMN_SAME_PX:
            main = sorted(grp)
            continue
        parts.append("%s %s %.1f px %s" % (_cols_words(sorted(grp)), "sits" if len(grp) == 1 else "sit", abs(d),
                                           "lower" if d > 0 else "higher"))
    words = "Columns do not line up (largest offset %.1f px): %s than the main group (%s)%s; the pooled profile is " \
            "read after each column is moved by its offset." % (largest, "; ".join(parts), _cols_words(main), wk)
    pooled = _shifted(g, off).mean(axis=0)
    return result(off, match, weak, True, largest, repeat, words, pooled)


def _flat_aligned(flat: np.ndarray, off: np.ndarray) -> np.ndarray:
    return _shifted(flat, off)


def line_peaks(profile, polarity: str = "bright", start: int = 0, smooth_px: Optional[float] = None) -> LinePeaks:
    """The peaks of a y profile that holds two lines to a pitch: its slow trend (a Gaussian of `TREND_SHARE` of the
    pitch) is taken out, a Gaussian of `SMOOTH_SHARE` of it smooths the rest (today's `profile_peaks` smooths with a
    fifth of the pitch and merges a pair), and every maximum at least `MIN_PROMINENCE` of the typical one's height
    is a line, to a fraction of a pixel (a parabola through three samples). No regular repeat: not found.
    `smooth_px`: the user's Gaussian (0 to 6 px, 0 none) in place of that share of the pitch; it serves FINDING the lines
    only: their reported points are read again by `semlab.ml.fswrefine`."""
    from scipy.ndimage import gaussian_filter1d
    from scipy.signal import find_peaks
    if polarity not in POLARITIES:
        raise MlError("A polarity is 'bright' or 'dark', not %r." % (polarity,))
    p = np.asarray(profile, dtype=np.float64).ravel()
    n = len(p)
    empty = np.zeros(0)

    def none(words, pitch=float("nan")):
        return LinePeaks(empty, empty, pitch, empty, False, words, int(start), n)

    if n < 60 or not np.isfinite(p).all():
        return none("The profile is too short or holds NaN for lines (%d pixels)." % n)
    q = pf._detrend(p)
    if polarity == "dark":
        q = -q
    if not float(np.abs(q).max()) > 0:
        return none("The profile is flat: no lines in the ROI.")
    pitch, reg = pf._pitch(q, pf.MIN_PITCH_PX)
    if not (pitch == pitch) or reg < pf.MIN_REPEAT:
        return none("No repeating lines in the y profile (the best repeat agrees to %.2f, below %.2f)." % (
            reg if reg == reg else 0.0, pf.MIN_REPEAT))
    flat = q - gaussian_filter1d(q, max(4.0, TREND_SHARE * pitch), mode="nearest")
    sig = _sigma(smooth_px, pitch)
    sm = gaussian_filter1d(flat, sig, mode="nearest") if sig > 0 else flat
    idx, props = find_peaks(sm, distance=max(2.0, 0.12 * pitch), prominence=0.0)
    if len(idx):
        prom = props["prominences"]
        typical = float(np.median(np.sort(prom)[len(prom) // 2:]))
        idx = idx[prom >= MIN_PROMINENCE * typical]
    if len(idx) < pf.MIN_PEAKS:
        return none("Fewer than %d lines in the y profile." % pf.MIN_PEAKS, pitch)
    sub = np.array([pf._parabola(sm[i - 1], sm[i], sm[i + 1]) if 0 < i < n - 1 else 0.0 for i in idx])
    centres = idx + sub + float(start)
    sp = np.diff(centres)
    words = "%d lines in the y profile (the repeat is %.1f px; spacings %s px)" % (
        len(centres), pitch, _spacing_words(sp))
    return LinePeaks(centres, sm[idx], float(pitch), sp, True, words, int(start), n)


def read_curve(profile, direction: str = "y", polarity: Optional[str] = None, smooth_px: Optional[float] = None,
               x_pitch: Optional[float] = None) -> np.ndarray:
    """The curve the peaks of a pooled profile are found on (what a profile csv or picture can show as "the curve the
    peaks are read on"), the profile's length, float64, turned so that the peaks are its MAXIMA (a 'dark' profile is
    turned over: its values are the negative of the detrended profile's). The arguments are the ones the proposal used.

    `direction` 'y' (the lines; `polarity` default 'bright'; the pooled profile of `y_profile` or `column_offsets`):
    `line_peaks`' own curve: the profile's linear trend out (`profiles._detrend`), the slow trend out (a Gaussian of
    `TREND_SHARE` of the pitch), then a Gaussian of `smooth_px` (None: `SMOOTH_SHARE` of the pitch; 0: none). Its
    local maxima are the peaks, a parabola through three samples gives each to a fraction of a pixel (within 0.5 px of
    the sample); `LinePeaks.heights` are this curve's values there. `x_pitch` is not used.
    `direction` 'x' (the gaps; `polarity` default 'dark'; `x_gaps`' profile): `profiles.profile_peaks`' curve: the
    linear trend out, then a Gaussian of a fifth of the pitch (`x_pitch`, the pitch given by hand, else the found one;
    `smooth_px` is not used: the owner's smoothing serves the lines only). Its local maxima are the peaks found, but
    a reported centre of an x peak is the middle of the bump's extent at `profiles.EDGE_LEVEL` of its height, on a
    lighter smoothing (`min(1, pitch / 20)` px): up to 1.03 px from the maximum on qa's fsw gaps (the test allows 1.5).

    Other curves the refinement reads and this does not return: the sub-pixel step of each peak (the same curve,
    three samples); the x extent middle just named; the level-3 refinement (`fswrefine`), which matches each line's
    own strip against a mean line and reports the line's top, not a maximum of any pooled profile; `smooth_px`
    of `fswrefine` is the match's smoothing of the strips, a different curve.

    NaN everywhere (no maxima to speak of) where the proposal finds no peaks to read: a profile with fewer than 60
    samples (y) or too short for two peaks (x), with NaN in it (y), flat, or without a repeat (the autocorrelation under
    `profiles.MIN_REPEAT` at the pitch). A direction or polarity not known, or a smoothing out of 0 to 6, raises
    `MlError`. Cost: 0.4 ms (y) and 0.3 ms (x) for 2000 samples (an autocorrelation by FFT, one or two Gaussians)."""
    from scipy.ndimage import gaussian_filter1d
    if direction not in ("x", "y"):
        raise MlError("A direction is 'x' or 'y', not %r." % (direction,))
    pol = polarity if polarity is not None else ("bright" if direction == "y" else "dark")
    if pol not in POLARITIES:
        raise MlError("A polarity is 'bright' or 'dark', not %r." % (polarity,))
    p = np.asarray(profile, dtype=np.float64).ravel()
    n = len(p)
    nan = np.full(n, np.nan)
    if direction == "y":
        if smooth_px is not None:
            _sigma(smooth_px, 1.0)                                       # the range
        if n < 60 or not np.isfinite(p).all():
            return nan
        q = pf._detrend(p)
        if pol == "dark":
            q = -q
        if not float(np.abs(q).max()) > 0:
            return nan
        pitch, reg = pf._pitch(q, pf.MIN_PITCH_PX)
        if not (pitch == pitch) or reg < pf.MIN_REPEAT:
            return nan
        flat = q - gaussian_filter1d(q, max(4.0, TREND_SHARE * pitch), mode="nearest")
        sig = _sigma(smooth_px, pitch)
        return gaussian_filter1d(flat, sig, mode="nearest") if sig > 0 else flat
    if n < 2 * pf.MIN_PEAKS * pf.MIN_PITCH_PX / 2 or not np.isfinite(p).any():
        return nan
    q = pf._detrend(p)
    if pol == "dark":
        q = -q
    if not float(np.abs(q).max()) > 0:
        return nan
    if x_pitch is not None:
        pitch = float(x_pitch)
        if not (pf.MIN_PITCH_PX <= pitch <= n / 2.0):
            raise MlError("A pitch given by hand is between %.0f and %.0f px (half the profile), not %r." % (
                pf.MIN_PITCH_PX, n / 2.0, x_pitch))
    else:
        pitch, reg = pf._pitch(q, pf.MIN_PITCH_PX)
        if not (pitch == pitch) or reg < pf.MIN_REPEAT:
            return nan
    return pf._smooth(q, pitch / 5.0)


def _spacing_words(sp: np.ndarray) -> str:
    """'20.6 and 28.4' for spacings that alternate between two groups, else 'about 24.5'."""
    if not len(sp):
        return "none"
    lo, hi = np.sort(sp)[: max(1, len(sp) // 4)], np.sort(sp)[-max(1, len(sp) // 4):]
    if float(np.median(hi)) > 1.2 * float(np.median(lo)):
        small = sp[sp < 0.5 * (float(np.median(lo)) + float(np.median(hi)))]
        large = sp[sp >= 0.5 * (float(np.median(lo)) + float(np.median(hi)))]
        return "%.1f and %.1f" % (float(np.median(small)), float(np.median(large)))
    return "about %.1f" % float(np.median(sp))


# ------------------------------------------------------------------------------------------------ the rigid comb

@dataclass(frozen=True)
class RigidComb:
    """The csv's rows of one axis on one profile's peaks: `offset` (pixel = offset + sign * scale * (u - mean u)),
    `sign`, `scale`, `peak_of_row` (per csv row the peak its tooth reached, NaN where none), `cost`, `on_peaks`,
    `n_rows`, `n_peaks`, `extra` (peaks inside the comb's span that no tooth reached), `distance_px` (tooth minus its
    peak), `tick_px` (where the comb puts each row)."""
    offset: float
    sign: float
    scale: float
    peak_of_row: np.ndarray
    cost: float
    on_peaks: int
    n_rows: int
    n_peaks: int
    extra: int
    distance_px: np.ndarray
    tick_px: np.ndarray


def _nearest(pos: np.ndarray, peaks: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Per entry of `pos` (any shape) the distance to its nearest peak (peaks ascending) and that peak's index."""
    flat = pos.ravel()
    m = len(peaks)
    j = np.searchsorted(peaks, flat)
    jl, jr = np.clip(j - 1, 0, m - 1), np.clip(j, 0, m - 1)
    dl, dr = np.abs(flat - peaks[jl]), np.abs(flat - peaks[jr])
    left = dl <= dr
    return np.where(left, dl, dr).reshape(pos.shape), np.where(left, jl, jr).reshape(pos.shape)


def _comb_costs(a: np.ndarray, t: np.ndarray, peaks: np.ndarray, tau: float) -> np.ndarray:
    """The cost of the comb with teeth at a + t for each offset in `a`: each tooth its squared distance from its
    nearest peak over tau squared, at most 1; PEN_EXTRA per peak inside the comb's span that no tooth reaches."""
    pos = a[:, None] + t[None, :]
    d, _j = _nearest(pos, peaks)
    near = d <= tau
    cost = (np.minimum(d, tau) ** 2).sum(axis=1) / (tau * tau)
    lo = np.searchsorted(peaks, pos.min(axis=1) - tau)
    hi = np.searchsorted(peaks, pos.max(axis=1) + tau, side="right")
    return cost + PEN_EXTRA * np.maximum(0, (hi - lo) - near.sum(axis=1))


def _comb_search(t: np.ndarray, peaks: np.ndarray, tau: float) -> Tuple[float, float]:
    """(offset, cost) of the best rigid comb of relative teeth `t`: every offset that puts a tooth on a peak (to 2 px)
    is tried, then the best one's offset is moved by the mean distance of the teeth that reached a peak."""
    cand = np.unique(np.round((peaks[None, :] - t[:, None]).ravel() / 2.0) * 2.0)
    cost = _comb_costs(cand, t, peaks, tau)
    # A candidate is up to 1 px off the true offset, and with many teeth that costs more than a comb that lost two teeth
    # at its end (E-608: 76 teeth, tau 4.8 px: 76 * (1/4.8)^2 = 3.3 against 2 for the two lost). So the best few
    # candidates, each one more than a tooth apart, are all moved onto their lines and the best moved one is taken.
    order = np.argsort(cost, kind="stable")
    picked: List[float] = []
    for i in order:
        if all(abs(float(cand[i]) - p) > tau for p in picked):
            picked.append(float(cand[i]))
            if len(picked) >= COMB_STARTS:
                break
    best_a, best_c = float(picked[0]), float("inf")
    for a in picked:
        for _ in range(2):
            d, j = _nearest(a + t, peaks)
            near = d <= tau
            if not near.any():
                break
            a += float(np.mean(peaks[j][near] - (a + t)[near]))
        c = float(_comb_costs(np.array([a]), t, peaks, tau)[0])
        if c < best_c - 1e-9:
            best_a, best_c = a, c
    return best_a, best_c


def rigid_comb(u: np.ndarray, peaks: np.ndarray, scale: float, sign: float, tau: Optional[float] = None) -> RigidComb:
    """The csv rows `u` (their csv coordinates) laid as one rigid comb at `scale` pixels per unit, `sign` (+1: the pixel
    grows with the coordinate) on the `peaks` (ascending pixels). One offset; each tooth reaches a peak within `tau`
    (default `TOOTH_SHARE` of the smallest spacing between rows) or none."""
    u = np.asarray(u, dtype=np.float64)
    peaks = np.asarray(peaks, dtype=np.float64)
    um = u - u.mean()
    t = float(sign) * float(scale) * um
    if tau is None:
        d = np.diff(np.sort(u))
        tau = TOOTH_SHARE * float(scale) * (float(d.min()) if len(d) and float(d.min()) > 0 else 1.0)
    if not len(peaks):
        return RigidComb(float("nan"), float(sign), float(scale), np.full(len(u), np.nan), float("inf"), 0, len(u), 0,
                         0, np.full(len(u), np.nan), np.full(len(u), np.nan))
    a, cost = _comb_search(t, peaks, tau)
    d, j = _nearest(a + t, peaks)
    near = d <= tau
    got = np.where(near, peaks[j], np.nan)
    lo = int(np.searchsorted(peaks, (a + t).min() - tau))
    hi = int(np.searchsorted(peaks, (a + t).max() + tau, side="right"))
    return RigidComb(a, float(sign), float(scale), got, cost, int(near.sum()), len(u), len(peaks),
                     max(0, (hi - lo) - int(near.sum())), np.where(near, a + t - peaks[j], np.nan), a + t)


def _tau_of(u: np.ndarray, scale: float) -> float:
    d = np.diff(np.sort(np.asarray(u, dtype=np.float64)))
    return TOOTH_SHARE * float(scale) * (float(d.min()) if len(d) and float(d.min()) > 0 else 1.0)


def _scales_to_try(u_rows: np.ndarray, peaks_y: np.ndarray, pixel_sizes) -> np.ndarray:
    """The scales (pixels per csv unit) the comb is tried at: the pixel sizes' candidates, and the one the comb's two
    ends give when the profile holds as many lines as the csv has rows; each +- SCALE_REACH in steps of SCALE_STEP."""
    base = [c[0] for c in pf.candidate_scales(pixel_sizes)]
    if len(peaks_y) == len(u_rows) and np.ptp(u_rows) > 0:
        base.append(float(peaks_y[-1] - peaks_y[0]) / float(np.ptp(u_rows)))
    rel = np.exp(np.arange(-SCALE_REACH, SCALE_REACH + 1e-9, SCALE_STEP))
    return np.unique(np.round(np.concatenate([b * rel for b in base]), 3))


def fit_scale(u_rows, peaks_y, u_cols=None, peaks_x=None, pixel_sizes=None) -> Tuple[float, float]:
    """(pixels per csv unit, the comb's cost) of one site's rows (and columns): the scale at which the rows' comb costs
    least on the y lines (both ways of the sign; the columns' comb on the x gaps adds its cost)."""
    u_rows = np.asarray(u_rows, dtype=np.float64)
    peaks_y = np.asarray(peaks_y, dtype=np.float64)
    ks = _scales_to_try(u_rows, peaks_y, pixel_sizes)
    best = (float("inf"), float("nan"))
    for k in ks:                                         # a loop over scales (a few hundred)
        c = 0.0
        tau = _tau_of(u_rows, k)
        for sg in (1.0, -1.0):
            c_s = _comb_search(sg * k * (u_rows - u_rows.mean()), peaks_y, tau)[1]
            c = c_s if sg == 1.0 else min(c, c_s)
        if u_cols is not None and peaks_x is not None and len(peaks_x):
            uc = np.asarray(u_cols, dtype=np.float64)
            c += min(_comb_search(sg * k * (uc - uc.mean()), np.asarray(peaks_x, dtype=np.float64),
                                  _tau_of(uc, k))[1] for sg in (1.0, -1.0))
        if c < best[0] - 1e-9:
            best = (c, float(k))
    return best[1], best[0]


# ------------------------------------------------------------------------------------------------ the direction

@dataclass(frozen=True)
class Direction:
    """Which way each axis runs, and how that was told (never silently). `sign_y`, `sign_x`: +1 when the image's
    rows (columns) grow with the csv coordinate that holds the rows (columns: y and x unless the turn is 90), -1
    against it (the data layer's flip 'none' is sign_y -1: the csv's y grows up the image); `decided_y`,
    `decided_x`; `by`: 'given' (the caller's), 'spacings' (one way fits the
    csv's gaps better by FLIP_MARGIN), 'score' (the D-51 score against the check feature), '' (not told: the signs
    are the default and the words say it cannot tell); `scores`: {(sign_y, sign_x): (|r|, chance_p99)} of the four
    ways when the score was read (pairs, as `semlab.data` `set_direction` takes them); `check`; `words`;
    `chance_95`: {(sign_y, sign_x): the 95th percentile of the way's |r| under shuffles}, the level the other way
    must stay below to be called decided (same keys as `scores`; {} when the score was not read)."""
    sign_y: float
    sign_x: float
    decided_y: bool
    decided_x: bool
    by: str
    scores: dict
    check: str
    words: str
    chance_95: dict = field(default_factory=dict)


@dataclass(frozen=True)
class LinesSite:
    """One site for `propose_lines`: `image` (2-D, the channel; data bar cut off), `positions` (the site's every
    position in the care area, n x 2 csv units, or site_positions' frame whose ROW and COL are the rows), `values`
    (n, or n x 1: the check feature at each position, for the direction; None: none), `roi_x`, `roi_y` (this site's own
    ROIs; None: the job's)."""
    site: int
    image: np.ndarray
    positions: Any
    values: Optional[np.ndarray] = None
    roi_x: Optional[Tuple[int, int, int, int]] = None
    roi_y: Optional[Tuple[int, int, int, int]] = None


@dataclass(frozen=True)
class LinesJob:
    """`propose_lines`' request: the `sites` of one csv and care area, the file's `image_size` (width, height), the
    caller's arithmetic (`profiles.arithmetic_of`), `roi_x` and `roi_y` (one per projection; None: the whole image,
    the data bar cut off; a site's own wins), `polarity_x` ('dark': the gaps are the csv's columns) and `polarity_y`
    ('bright': the lines are its rows), `sign_y`, `sign_x` (None: decided, `Direction`), `check` (the feature's name;
    its values are the sites' `values`), `pixel_sizes` (as `profiles.one_scale`'s), `shuffles`, `seed`, `x_pitch`
    (px between two gaps, the x pitch given by hand for the gaps' search, between `profiles.MIN_PITCH_PX` and half
    the x profile's width; None: found), `match_columns` (False: the columns are pooled as they are, no matching),
    `smooth_px` (None: today's share of the pitch; 0 to 6 px: the Gaussian the y profile's lines are found and the
    columns aligned after)."""
    sites: List[LinesSite]
    image_size: Tuple[int, int]
    arith: pf.Arithmetic
    roi_x: Optional[Tuple[int, int, int, int]] = None
    roi_y: Optional[Tuple[int, int, int, int]] = None
    polarity_x: str = "dark"
    polarity_y: str = "bright"
    sign_y: Optional[float] = None
    sign_x: Optional[float] = None
    check: str = ""
    pixel_sizes: Optional[Sequence[float]] = None
    shuffles: int = SCORE_SHUFFLES
    seed: int = 0
    x_pitch: Optional[float] = None
    match_columns: bool = True
    smooth_px: Optional[float] = None


@dataclass(frozen=True)
class LinesFit:
    """`propose_lines`' answer: `placement` (arith.Placement of the first site that was fitted, its own offset
    included; None when no site was), `rotation`, `flip`, `scale` (`profiles.OneScale`), `direction`, `sites` (one
    `profiles.SiteFit` each: its own offset relative to the first, the level-2 grid points `grid_px` (col, row) per
    position, NaN where a tooth found no line), `combs` (per site (rows, columns) `RigidComb` under the direction taken,
    None for a site not fitted), `counts_ok`, `words` (one line per point, the counts first, then each site's words on
    its columns), `columns` (per site its `ColumnOffsets`: the offsets, whether they were used, the words; None for a
    site not fitted; the level-2 points of `sites` carry the offsets of their column when used), `counts` (W11, per
    site, None for a site not fitted: (csv rows, lines the y profile shows, csv columns, gaps the x profile shows):
    what the per-site gate's count check reads), `rows` (W11, per site: each position's csv row label, -1 without one:
    what the refinement of the kind lines is given as `RefineSite.rows`)."""
    placement: Any
    rotation: float
    flip: str
    scale: Optional[pf.OneScale]
    direction: Direction
    sites: List[pf.SiteFit]
    combs: List[Optional[Tuple[RigidComb, RigidComb]]]
    counts_ok: bool
    words: List[str]
    columns: List[Optional[ColumnOffsets]] = field(default_factory=list)
    counts: List[Optional[Tuple[int, int, int, int]]] = field(default_factory=list)
    rows: List[Optional[np.ndarray]] = field(default_factory=list)


@dataclass
class _Read:
    """What one site's profiles gave (internal)."""
    site: LinesSite
    x_peaks: Optional[pf.Peaks] = None
    lines: Optional[LinePeaks] = None
    axes: Optional[Tuple[pf.CsvAxis, pf.CsvAxis]] = None     # (rows' axis, columns' axis)
    why: str = ""
    n_cols_read: int = 0
    columns: Optional[ColumnOffsets] = None


def _read_site(job: LinesJob, s: LinesSite, ar: int, ac: int) -> _Read:
    r = _Read(s)
    csv = pf.csv_axes(s.positions)
    r.axes = (csv[ar], csv[ac])
    roi_x = s.roi_x if s.roi_x is not None else job.roi_x
    roi_y = s.roi_y if s.roi_y is not None else job.roi_y
    img = image_of(s.image)                                # a function reads the file here; the array goes with this call
    _prof, px = x_gaps(img, roi_x, job.polarity_x, job.x_pitch)
    r.x_peaks = px
    if not px.found:
        r.why = "the x profile: %s" % px.words
        return r
    yp, top, ncol = y_profile(img, px.centres, px.pitch_px, roi_y)
    r.n_cols_read = ncol
    if job.match_columns:
        r.columns, yp = column_offsets(img, px.centres, px.pitch_px, roi_y, job.polarity_y,
                                       smooth_px=job.smooth_px)
    r.lines = line_peaks(yp, job.polarity_y, top, job.smooth_px)
    if not r.lines.found:
        r.why = "the y profile: %s" % r.lines.words
    return r


def _words_counts(site: int, r: _Read) -> Tuple[List[str], bool]:
    """The counts the csv asks of the image: its rows against the lines, its columns against the gaps."""
    ok = True
    out = []
    n_rows, n_cols = len(r.axes[0].values), len(r.axes[1].values)
    nl, ng = len(r.lines.centres), len(r.x_peaks.centres)
    if nl != n_rows:
        ok = False
        out.append("site %d: the csv has %d rows but the y profile of the ROI shows %d lines (%s): the comb is laid "
                   "as it is, the rows without a line are not placed" % (
                       site, n_rows, nl, "one too few" if nl == n_rows - 1 else
                       "one too many" if nl == n_rows + 1 else "not the same number"))
    if ng != n_cols:
        ok = False
        out.append("site %d: the csv has %d columns but the x profile of the ROI shows %d gaps: the comb is laid "
                   "as it is, the columns without a gap are not placed" % (site, n_cols, ng))
    return out, ok


def _grid_of(r: _Read, row: RigidComb, col: RigidComb) -> np.ndarray:
    """The level-2 points (col, row) per position: the comb's lines and gaps; where the columns were found not to line
    up (`ColumnOffsets.used`) each point's row carries its column's offset."""
    ar, ac = r.axes
    g = np.array(pf.grid_points(row.peak_of_row, col.peak_of_row, ar.labels, ac.labels), dtype=np.float64)
    co = r.columns
    if co is not None and co.used:
        cx = col.peak_of_row
        off = np.zeros(len(cx))
        ok = np.isfinite(cx)
        if ok.any():
            near = np.argmin(np.abs(cx[ok][:, None] - co.gaps[None, :]), axis=1)
            off[ok] = co.offsets[near]
        lab = ac.labels
        g[:, 1] += np.where(lab >= 0, off[np.maximum(lab, 0)], 0.0)
    return g


def propose_direction(job: LinesJob, reads: List[_Read], scale: float, combs_of) -> Direction:
    """Which way each axis runs. The csv's spacings tell where the way costs FLIP_MARGIN more than the other (an
    uneven csv); this structure's rows read a, b, a, b ... a and its columns even from either end, so they do not. Then
    the D-51 score does (`placement_score`, check feature `job.check`, values of every site): the level-2 points of
    each of the four ways (row way x column way) are read at a small ROI and correlated with the feature; the way that
    is above chance and whose axis-flipped neighbours lose (|r| under DIRECTION_RATIO of the best and under chance) is
    told. With no feature, no site fitted, or no way above chance: not told ('cannot tell'), the data layer's default
    stands (flip none: the csv's y grows up the image) and the words say so. `combs_of(read, sy, sx)` gives a site's
    (rows' comb, columns' comb) for a way."""
    from .placescore import ScoreJob, ScoreSite, placement_score
    if job.sign_y is not None and job.sign_x is not None:
        return Direction(float(job.sign_y), float(job.sign_x), True, True, "given", {}, job.check,
                         "The direction is the one given (rows %s, columns %s)." % (_way(job.sign_y), _way(job.sign_x)))
    default = (-1.0, 1.0)
    sy0 = float(job.sign_y) if job.sign_y is not None else default[0]
    sx0 = float(job.sign_x) if job.sign_x is not None else default[1]
    good = [r for r in reads if r.lines is not None and r.lines.found and r.x_peaks is not None and r.x_peaks.found]
    # 1. the spacings
    cost = {}
    for sy in (1.0, -1.0):
        for sx in (1.0, -1.0):
            cost[(sy, sx)] = sum(combs_of(r, sy, sx)[0].cost + combs_of(r, sy, sx)[1].cost for r in good)
    told_y = job.sign_y is not None
    told_x = job.sign_x is not None
    by = "given" if (told_y or told_x) else ""
    sy_, sx_ = sy0, sx0
    if not told_y:
        cp, cm = cost[(1.0, sx0)], cost[(-1.0, sx0)]
        if abs(cp - cm) >= FLIP_MARGIN * len(good) and good:
            sy_, told_y, by = (1.0 if cp < cm else -1.0), True, "spacings"
    if not told_x:
        cp, cm = cost[(sy_, 1.0)], cost[(sy_, -1.0)]
        if abs(cp - cm) >= FLIP_MARGIN * len(good) and good:
            sx_, told_x, by = (1.0 if cp < cm else -1.0), True, "spacings"
    if told_y and told_x:
        return Direction(sy_, sx_, True, True, by, {}, job.check,
                         "Told by %s: rows %s, columns %s." % (by, _way(sy_), _way(sx_)))
    # 2. the score
    have = [r for r in good if r.site.values is not None]
    if not job.check or not have:
        why = "no check feature was given" if not job.check else "no site has the feature's values"
        return Direction(sy_, sx_, told_y, told_x, by, {}, job.check,
                         "Cannot tell which way the csv's %s run: the spacings read the same from either end and %s. "
                         "The default stands (rows %s, columns %s): the user decides." % (
                             " and ".join(n for n, t in (("rows", told_y), ("columns", told_x)) if not t), why,
                             _way(sy_), _way(sx_)))
    scores = {}
    chance95 = {}
    pitch = (float(np.median([r.x_peaks.pitch_px for r in have])), float(np.median([r.lines.pitch_px for r in have])))
    for sy in (1.0, -1.0):
        for sx in (1.0, -1.0):
            sites = []
            for r in have:
                cr, cc = combs_of(r, sy, sx)
                vals = np.asarray(r.site.values, dtype=np.float64).reshape(-1, 1)
                sites.append(ScoreSite(r.site.site, r.site.image, _grid_of(r, cr, cc), vals))
            sc = placement_score(ScoreJob(sites, [job.check], pitch, job.check, SCORE_HALF, "site", job.shuffles,
                                          job.seed))
            scores[(sy, sx)] = (float(sc.score) if sc.score == sc.score else 0.0, float(sc.chance_p99))
            chance95[(sy, sx)] = float(sc.chance)
    best = max(scores, key=lambda k: scores[k][0])
    rb, c99 = scores[best]
    c95 = chance95[best]
    tag = ", ".join("rows %s columns %s |r| %.2f" % (_way(k[0]), _way(k[1]), v[0]) for k, v in sorted(scores.items()))
    if not rb > c99:
        w = ("Cannot tell which way the csv's rows and columns run: the four ways score |r| %.2f at most with %s, "
             "not above chance (%.2f, 99th percentile of %d shuffles). The default stands (rows %s, columns %s): "
             "the user decides." % (rb, job.check, c99, job.shuffles, _way(sy_), _way(sx_)))
        return Direction(sy_, sx_, told_y, told_x, by, scores, job.check, w + " [" + tag + "]", chance95)
    sy_b, sx_b = best
    other_y = scores[(-sy_b, sx_b)][0]
    other_x = scores[(sy_b, -sx_b)][0]
    lim = max(c95, DIRECTION_RATIO * rb)
    dec_y = told_y or other_y < lim
    dec_x = told_x or other_x < lim
    sy_f = sy_ if told_y else (sy_b if dec_y else sy_)
    sx_f = sx_ if told_x else (sx_b if dec_x else sx_)
    parts = []
    parts.append("rows %s (|r| %.2f against %.2f the other way)" % (_way(sy_b), rb, other_y) if dec_y and not told_y
                 else "rows: cannot tell (%.2f against %.2f)" % (rb, other_y) if not told_y else
                 "rows %s (told by the spacings)" % _way(sy_f))
    parts.append("columns %s (|r| %.2f against %.2f the other way)" % (_way(sx_b), rb, other_x) if dec_x and not told_x
                 else "columns: cannot tell (%.2f against %.2f)" % (rb, other_x) if not told_x else
                 "columns %s (told by the spacings)" % _way(sx_f))
    w = "Told by the placement score against %s (chance %.2f, 99th percentile of %d shuffles): %s." % (
        job.check, c99, job.shuffles, "; ".join(parts))
    if not (dec_y and dec_x):
        w += " The way not told stays the default (%s): the user decides." % _way(sy_ if not dec_y else sx_)
    return Direction(sy_f, sx_f, dec_y, dec_x, by or "score", scores, job.check, w + " [" + tag + "]", chance95)


def _way(sign: float) -> str:
    return "with the csv's coordinate" if sign > 0 else "against the csv's coordinate"


# ------------------------------------------------------------------------------------------------ levels 1 and 2

def _turn_by_counts(reads: List[_Read]) -> Tuple[int, int]:
    """(row axis, column axis) of the csv (0: x, 1: y): the csv's rows (y) are the y profile's lines and its columns
    the x profile's gaps unless the counts say the other way (the csv's y holds as many values as the x profile has
    gaps and its x as many as the y profile has lines, and not the first way)."""
    r = next((q for q in reads if q.lines is not None and q.x_peaks is not None and q.x_peaks.found), None)
    if r is None:
        return 1, 0
    csv = pf.csv_axes(r.site.positions)
    n_lines, n_gaps = len(r.lines.centres), len(r.x_peaks.centres)
    if (len(csv[1].values), len(csv[0].values)) != (n_lines, n_gaps) and \
            (len(csv[0].values), len(csv[1].values)) == (n_lines, n_gaps):
        return 0, 1
    return 1, 0


def _orientation(arith, ar: int, sr: float, ac: int, sc: float) -> Tuple[float, str]:
    """The (rotation, flip) whose axes and signs are these, the simplest first: no turn before a turn, 'none' before a
    flip of x before a flip of y (`profiles._orientation_of` names a flip of y as a turn of 180 and a flip of x)."""
    for rot in (0.0, 90.0, 180.0, 270.0):
        for fl in ("none", "x", "y"):
            if pf._axes_of(arith, rot, fl) == (ar, sr, ac, sc):
                return rot, fl
    raise MlError("No turn and flip has these axes.")  # pragma: no cover - the twelve cover every case


def _unfitted(r: _Read) -> pf.SiteFit:
    n = len(pf._xy(r.site.positions))
    return pf.SiteFit(r.site.site, (float("nan"), float("nan")), 0, 0, 0, 0, float("nan"), float("nan"), False,
                      np.full((n, 2), np.nan), "site %d: not fitted: %s" % (r.site.site, r.why))


def propose_lines(job: LinesJob, cancel=None, progress=None) -> LinesFit:
    """[process] Levels 1 and 2 of D-53 for the lines kind: per site the x gaps and the y lines (a polarity per axis, a
    ROI per projection), the csv's grid laid on them as a rigid comb (one offset per axis, one scale for both: the
    scale searched on the first site's lines at the pixel sizes' candidates and +- SCALE_REACH of them, then the csv
    fitted on the lines of every site and snapped to a candidate pixel size where the fit cannot tell it,
    `profiles.one_scale`), the direction (`propose_direction`), and the placement the data layer stores, each site's own
    offset relative to the first fitted site. A count that does not hold (rows against lines, columns against gaps) is
    said in `words`; the comb is laid as it is and a tooth without a line gives NaN. `cancel`, `progress`: plain
    callables."""
    if job.polarity_x not in POLARITIES or job.polarity_y not in POLARITIES:
        raise MlError("A polarity is 'bright' or 'dark', not %r and %r." % (job.polarity_x, job.polarity_y))
    if not job.sites:
        raise MlError("No site to fit.")
    _sigma(job.smooth_px, 1.0)                           # the range
    words: List[str] = []
    probe = [_read_site(job, s, 1, 0) for s in job.sites]
    ar, ac = _turn_by_counts(probe)
    reads = probe if (ar, ac) == (1, 0) else [_read_site(job, s, ar, ac) for s in job.sites]
    if (ar, ac) == (0, 1):
        words.append("Turn 90 by the counts: the csv's x holds as many values as the y profile has lines.")
    good = [r for r in reads if not r.why]
    counts_ok = True
    for r in reads:
        if r.why:
            words.append("site %d: not fitted: %s" % (r.site.site, r.why))
        else:
            w, ok = _words_counts(r.site.site, r)
            words.extend(w)
            counts_ok = counts_ok and ok
    for r in reads:
        if r.columns is not None and not r.why:
            words.append("site %d: %s" % (r.site.site, r.columns.words))
    if not good:
        return LinesFit(None, 0.0, "none", None,
                        Direction(-1.0, 1.0, False, False, "", {}, job.check, "No site was fitted."),
                        [_unfitted(r) for r in reads], [None] * len(reads), False, words, [None] * len(reads), [None] * len(reads),
                        [None] * len(reads))
    if cancel is not None and cancel():
        raise Cancelled("The fit of the lines was cancelled.")
    # the scale: searched on the first fitted site, then the csv fitted on the lines of every site
    r0 = good[0]
    k0, _c = fit_scale(r0.axes[0].values, r0.lines.centres, r0.axes[1].values, r0.x_peaks.centres, job.pixel_sizes)
    if progress is not None:
        progress(0.4, "scale %.6g px per unit" % k0)

    def laid(r: _Read, k: float, sy: float, sx: float) -> Tuple[RigidComb, RigidComb]:
        return (rigid_comb(r.axes[0].values, r.lines.centres, k, sy),
                rigid_comb(r.axes[1].values, r.x_peaks.centres, k, sx))

    parts, names = [], []
    for r in good:
        cy, cx = laid(r, k0, 1.0, 1.0)
        for comb, ax, nm in ((cy, r.axes[0], "rows"), (cx, r.axes[1], "columns")):
            ok = np.isfinite(comb.peak_of_row)
            if ok.sum() >= 2:
                parts.append((ax.values[ok], comb.peak_of_row[ok], 1.0))
                names.append(nm if nm not in names else "")      # the words name each axis once
    os_ = pf.one_scale(parts, names, job.pixel_sizes)
    k = os_.px_per_unit if os_.px_per_unit == os_.px_per_unit and os_.px_per_unit > 0 else k0
    words.append(os_.words)
    cache = {}

    def combs_of(r: _Read, sy: float, sx: float):
        key = (r.site.site, sy, sx)
        if key not in cache:
            cache[key] = laid(r, k, sy, sx)
        return cache[key]

    direction = propose_direction(job, reads, k, combs_of)
    words.append(direction.words)
    sy, sx = direction.sign_y, direction.sign_x
    rot, flip = _orientation(job.arith, ar, sy, ac, sx)
    # the placement and each site's own offset, through the caller's arithmetic
    w, h = int(job.image_size[0]), int(job.image_size[1])
    fits, combs = [], []
    placement = None
    first_off = None
    for r in reads:
        if r.why:
            fits.append(_unfitted(r))
            combs.append(None)
            continue
        cy, cx = combs_of(r, sy, sx)
        combs.append((cy, cx))
        xy = pf._xy(r.site.positions)
        centre = tuple(float(v) for v in job.arith.site_centre(xy))
        p0 = job.arith.Placement(k, k, float(rot), flip, 0.0, 0.0)
        base = np.asarray(job.arith.place(xy, p0, (w, h), centre), dtype=np.float64)
        want_r = np.where(r.axes[0].labels >= 0, cy.peak_of_row[np.maximum(r.axes[0].labels, 0)], np.nan)
        want_c = np.where(r.axes[1].labels >= 0, cx.peak_of_row[np.maximum(r.axes[1].labels, 0)], np.nan)
        d_row = want_r - base[:, 1]
        d_col = want_c - base[:, 0]
        if not (np.isfinite(d_row).any() and np.isfinite(d_col).any()):
            fits.append(pf.SiteFit(r.site.site, (float("nan"), float("nan")), 0, cy.n_rows, 0, cx.n_rows,
                                   float("nan"), float("nan"), False, np.full((len(xy), 2), np.nan),
                                   "site %d: no tooth found a line" % r.site.site))
            continue
        off = (float(np.nanmean(d_col)), float(np.nanmean(d_row)))
        if first_off is None:
            first_off = off
            placement = job.arith.Placement(k, k, float(rot), flip, off[0], off[1])
        own = (off[0] - first_off[0], off[1] - first_off[1])
        res = np.concatenate([(d_col - off[0])[np.isfinite(d_col)], (d_row - off[1])[np.isfinite(d_row)]])
        rms = float(np.sqrt(np.mean(res ** 2))) if len(res) else float("nan")
        worst = float(np.abs(res).max()) if len(res) else float("nan")
        miss_r, miss_c = cy.n_rows - cy.on_peaks, cx.n_rows - cx.on_peaks
        ok = not (miss_r or miss_c)
        wd = "site %d: offset (%+.1f, %+.1f) px; %d of %d rows on lines and %d of %d columns on gaps, %.1f px rms%s" % (
            r.site.site, own[0], own[1], cy.on_peaks, cy.n_rows, cx.on_peaks, cx.n_rows, rms,
            "" if ok else " - %d row%s and %d column%s without a line or gap" % (
                miss_r, "" if miss_r == 1 else "s", miss_c, "" if miss_c == 1 else "s"))
        fits.append(pf.SiteFit(r.site.site, own, cy.on_peaks, cy.n_rows, cx.on_peaks, cx.n_rows, rms, worst, ok,
                               _grid_of(r, cy, cx), wd))
        words.append(wd)
    counts = [None if r.why else (len(r.axes[0].values), len(r.lines.centres), len(r.axes[1].values),
                                  len(r.x_peaks.centres)) for r in reads]
    return LinesFit(placement, float(rot), flip, os_, direction, fits, combs, counts_ok, words,
                    [None if r.why else r.columns for r in reads], counts,
                    [None if r.why else np.asarray(r.axes[0].labels) for r in reads])
