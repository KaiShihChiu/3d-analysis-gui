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
in the ROI) is said, not worked around. W15: more lines found than rows is no refusal either: the comb is the best run
on the found lines, the program says which found lines it used, and the user may leave out any found line and shift the
comb by whole lines (`lay_axis`, `LinesJob.leave_out_y` ...); a row left without a line gets no point, none is guessed. A comb moved by one line costs the unequal spacings (a, b, a, b ...), so it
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
MATCH_SHARE = 0.4           # a line the user leaves out is the found one nearest the stored place, within this share of the
                            # smallest csv spacing (in pixels at the scale)
TIE_COST = 1.0              # more lines found than rows: runs that reach as many rows as the best comb and cost at most this
                            # (a tooth) more compete; the one on the higher lines wins
HEIGHT_TIE = 0.05           # runs whose mean line height is within this share of the highest are taken as alike
MAX_SCALE_RUNS = 6         # more lines found than rows: the scale the ends of a run give is tried for this many runs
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


# ------------------------------------------------------------------------------------------------ the user's say

USED, LEFT_OUT, NOT_USED = 0, 1, 2     # `AxisReading.status`: a tooth reached it; the user left it out; found, no tooth
MEASURED, GRID, NONE = 0, 1, 2         # `AxisReading.row_state`: on a found line; placed by the comb's own spacing; no place


@dataclass(frozen=True)
class AxisReading:
    """What one site's axis made of the peaks found (`lay_axis`): `axis` ('lines' or 'gaps'), `peaks_px` (the found peaks,
    ascending pixels), `q_px` (each peak minus the middle of the program's own comb, the comb of the best run with
    nothing left out and no shift: the number the user's choice is stored as, `leave_out`), `status` (per peak USED,
    LEFT_OUT by the user or NOT_USED: found but no row of the csv is there), `row_of_peak` (per peak the csv row of the
    tooth that reached it, -1 without), `n_found`, `n_asked` (the csv's rows or columns), `n_used`, `n_left_out`
    (the user's), `n_not_used`, `n_no_line` (csv rows or columns with no line or gap: they get no point), `shift` (whole
    lines moved, the user's), `runs` (how many runs of lines fit equally well, 1: one; the program took the one on the
    higher lines), `words` ('30 of 32 lines used; left out: 1st and 32nd from the top (yours)').

    W15 (comb by hand): `place_px` (per csv row, in the comb's order: where the row lies on the image along this axis: the
    found line's own place where a tooth reached one, else the comb's tick (placed by the grid), NaN where even the tick lies
    outside the image), `row_state` (per csv row MEASURED, GRID or NONE: draw the three differently), `n_grid` (rows placed
    by the grid), `n_no_line` is now the rows with no place at all (outside the image), `start`, `start_row` and `count` (the
    user's; None when not set), `places` (fewer lines than rows: how many places the comb fits equally well, the program's
    own is one of them; 1 otherwise)."""
    axis: str
    peaks_px: np.ndarray
    q_px: np.ndarray
    status: np.ndarray
    row_of_peak: np.ndarray
    n_found: int
    n_asked: int
    n_used: int
    n_left_out: int
    n_not_used: int
    n_no_line: int
    shift: int
    runs: int
    words: str
    place_px: Optional[np.ndarray] = None
    row_state: Optional[np.ndarray] = None
    n_grid: int = 0
    start: Optional[float] = None
    count: Optional[int] = None
    start_row: int = 0
    places: int = 1


def _ordinal(n: int) -> str:
    return "%d%s" % (n, "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def _ordinals(ns: Sequence[int]) -> str:
    """'1st', '1st and 2nd', '1st, 2nd and 30th'; a run of three or more in a row is '3rd to 9th'."""
    ns = [int(n) for n in ns]
    parts, i = [], 0
    while i < len(ns):
        j = i
        while j + 1 < len(ns) and ns[j + 1] == ns[j] + 1:
            j += 1
        if j - i >= 2:
            parts.append("%s to %s" % (_ordinal(ns[i]), _ordinal(ns[j])))
        else:
            parts.extend(_ordinal(n) for n in ns[i:j + 1])
        i = j + 1
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _rebuild(comb: RigidComb, a: float, tick: np.ndarray, t: np.ndarray, got: np.ndarray, peaks: np.ndarray,
             tau: float) -> RigidComb:
    """The comb of offset `a`, teeth at `tick` (relative teeth `t`) with `got` the peak each tooth stands on (NaN: none)."""
    valid = np.isfinite(got)
    on = int(valid.sum())
    lo = int(np.searchsorted(peaks, tick.min() - tau))
    hi = int(np.searchsorted(peaks, tick.max() + tau, side="right"))
    cost = float(_comb_costs(np.array([a]), t, peaks, tau)[0]) if len(peaks) else float("inf")
    return RigidComb(a, comb.sign, comb.scale, got, cost, on, comb.n_rows, comb.n_peaks, max(0, (hi - lo) - on),
                     np.where(valid, tick - got, np.nan), tick)


def _shift_comb(comb: RigidComb, peaks: np.ndarray, j: int, tau: float, fill: bool = False) -> RigidComb:
    """The comb moved by `j` whole peaks (+: towards higher pixels): each tooth that reached a peak takes the peak `j`
    places on in `peaks` (NaN past the last or the first). The offset is then the mean distance of the teeth from their
    new peaks (the rigid comb's own move), so on lines that are not evenly spaced the distances say what the shift cost.
    `fill` False (what the search of runs uses): a tooth with no peak stays without. `fill` True (the user's shift, W15):
    a tooth that has no peak by that rule (one that had none, one pushed past the last peak) takes the peak its place on
    the moved comb is within a tooth's reach of (not one another tooth stands on), else it is left to the grid; with no
    tooth on a peak to measure the move by, the comb moves by `j` times the median spacing of the peaks."""
    if not j or not np.isfinite(comb.offset):
        return comb
    reached = np.isfinite(comb.peak_of_row)
    idx = np.searchsorted(peaks, np.where(reached, comb.peak_of_row, 0.0))
    new = idx + int(j)
    valid = reached & (new >= 0) & (new < len(peaks))
    got = np.where(valid, peaks[np.clip(new, 0, max(len(peaks) - 1, 0))], np.nan)
    t = comb.tick_px - comb.offset
    if valid.any():
        a = comb.offset + float(np.mean(got[valid] - comb.tick_px[valid]))
    elif fill and len(peaks) > 1:
        a = comb.offset + int(j) * float(np.median(np.diff(peaks)))
    else:
        a = comb.offset
    tick = a + t
    if fill:
        got = _take_near(tick, peaks, got, tau)
    return _rebuild(comb, a, tick, t, got, peaks, tau)


def _take_near(tick: np.ndarray, peaks: np.ndarray, got: np.ndarray, tau: float) -> np.ndarray:
    """`got` (NaN: no peak) where a tooth with none takes the peak nearest its place within `tau`, unless a tooth stands there."""
    rest = ~np.isfinite(got)
    if not rest.any() or not len(peaks):
        return got
    d, jn = _nearest(tick, peaks)
    taken = np.searchsorted(peaks, got[~rest])
    take = rest & (d <= tau) & ~np.isin(jn, taken)
    return np.where(take, peaks[jn], got)


def _start_comb(comb: RigidComb, peaks: np.ndarray, at_px: float, row: int, tau: float) -> RigidComb:
    """The comb moved so that its tooth number `row` (0: the first, the lowest pixel, whatever csv row that is; counted up
    the image) stands at `at_px` (a pixel of the image), every tooth then takes the peak within a tooth's reach of its place,
    and the offset is made the mean distance of those teeth from their peaks (two rounds, as the search does)."""
    if not np.isfinite(comb.offset) or not len(peaks):
        return comb
    t = comb.tick_px - comb.offset
    a = float(at_px) - float(np.sort(t)[min(int(row), len(t) - 1)])
    for _ in range(2):
        d, jn = _nearest(a + t, peaks)
        near = d <= tau
        if not near.any():
            break
        a += float(np.mean(peaks[jn][near] - (a + t)[near]))
    tick = a + t
    d, jn = _nearest(tick, peaks)
    got = np.where(d <= tau, peaks[jn], np.nan)
    return _rebuild(comb, a, tick, t, got, peaks, tau)


def _count_comb(comb: RigidComb, peaks: np.ndarray, n: int, tau: float) -> RigidComb:
    """Only the first `n` teeth that stand on a peak, from the lowest pixel up, keep it; the others are left to the grid."""
    reached = np.isfinite(comb.peak_of_row)
    if int(reached.sum()) <= n or not np.isfinite(comb.offset):
        return comb
    order = np.argsort(comb.tick_px, kind="mergesort")
    keep = np.zeros(len(reached), dtype=bool)
    keep[order] = np.cumsum(reached[order]) <= n
    got = np.where(keep & reached, comb.peak_of_row, np.nan)
    return _rebuild(comb, comb.offset, comb.tick_px, comb.tick_px - comb.offset, got, peaks, tau)


def _best_block(best: RigidComb, peaks: np.ndarray, n: int, tau: float) -> Tuple[RigidComb, int]:
    """Fewer peaks than rows and every peak reached: the block of consecutive teeth that stands on the peaks can start at any
    of the n - m + 1 teeth, and on evenly spaced lines the cost of each differs by noise only, so each site's own noise
    draws another block (the same stored place would then be another line on each site). The blocks that reach every
    peak at a cost within TIE_COST of the best compete; the one with as many teeth before the first peak as after the last
    (the ROI drawn with a margin each side) wins, the first of two alike: the same block on every site. Returns that comb and
    how many blocks fit. It is the REFERENCE the user's places are measured from (`AutoComb.ref_offset`); the proposal is
    still the comb of the search (`best`), unchanged."""
    m = len(peaks)
    free = n - m
    order = np.argsort(best.tick_px, kind="mergesort")
    own = int(np.flatnonzero(np.isfinite(best.peak_of_row[order]))[0])
    fit = []
    for i0 in range(free + 1):
        c = best if i0 == own else _start_comb(best, peaks, float(peaks[0]), i0, tau)
        if c.on_peaks == m and c.cost <= best.cost + TIE_COST and not (
                np.abs(c.distance_px[np.isfinite(c.distance_px)]) > tau).any():
            fit.append((i0, c))
    if len(fit) <= 1:
        return best, 1
    pick = min(fit, key=lambda f: (abs(2 * f[0] - free), f[0]))
    return (best if pick[0] == own else pick[1]), len(fit)


def _best_run(u: np.ndarray, peaks: np.ndarray, heights: np.ndarray, scale: float, sign: float) -> Tuple[RigidComb, int]:
    """(`rigid_comb`, 1) when the peaks are no more than the rows. With more peaks than rows the comb can lie on more
    than one run of lines (the cost of a run on evenly spaced lines differs by noise only): the runs that reach as many
    rows as the best comb, each tooth within a tooth's reach, at a cost within TIE_COST of it compete, and the one whose
    lines stand highest wins (a line at the ROI's edge is the weaker one); runs within HEIGHT_TIE of the highest are alike
    and the most centred of them wins (the same run on every site, not one drawn by each site's noise). Returns it and
    the number of runs that fit."""
    best = rigid_comb(u, peaks, scale, sign)
    n, m = len(u), len(peaks)
    if m <= n or not np.isfinite(best.offset) or best.on_peaks == 0:
        return best, 1
    tau = _tau_of(u, scale)
    h = np.asarray(heights, dtype=np.float64)

    def height(c: RigidComb) -> float:
        got = c.peak_of_row[np.isfinite(c.peak_of_row)]
        return float(np.mean(h[np.searchsorted(peaks, got)])) if len(got) and len(h) == m else 0.0

    found = [(best, height(best))]
    reach = m - best.on_peaks
    for j in range(-reach, reach + 1):                                 # a loop over shifts (a few)
        if j == 0:
            continue
        c = _shift_comb(best, peaks, j, tau)
        if c.on_peaks != best.on_peaks or c.cost > best.cost + TIE_COST:
            continue
        if (np.abs(c.distance_px[np.isfinite(c.distance_px)]) > tau).any():
            continue
        found.append((c, height(c)))
    if len(found) == 1:
        return best, 1
    top = max(f[1] for f in found)
    # runs whose lines stand within HEIGHT_TIE of the highest are alike (noise): of those the one with as many lines beyond
    # it on one side as on the other (the ROI drawn with a margin each side), else the first; the same on every site
    alike = [f[0] for f in found if f[1] >= top - HEIGHT_TIE * abs(top)]

    def room(c: RigidComb) -> Tuple[int, int]:
        got = np.searchsorted(peaks, c.peak_of_row[np.isfinite(c.peak_of_row)])
        before, after = int(got.min()), int(m - 1 - got.max())
        return abs(before - after), before

    return min(alike, key=room), len(found)


@dataclass(frozen=True)
class AutoComb:
    """The program's own comb of one axis (`auto_axis`): `comb`, `runs` (how many runs of lines fit equally, more lines than
    rows), `ref_offset` (the offset the user's places are measured from: `comb.offset`, except with fewer lines than rows,
    where the comb's block of teeth on the lines is drawn by each site's noise among as many that fit as well, and the
    reference is the most central block, the same on every site), `places` (how many blocks fit as well; 1)."""
    comb: RigidComb
    runs: int
    ref_offset: float
    places: int = 1


def auto_axis(u, peaks, heights, scale: float, sign: float) -> AutoComb:
    """The program's own comb of one axis: `lay_axis`'s start, without the user's say. It is what a change of the say does not
    change, so a caller that re-lays often keeps it (`lay_axis(auto=...)`)."""
    u = np.asarray(u, dtype=np.float64)
    peaks = np.asarray(peaks, dtype=np.float64)
    heights = np.asarray(heights, dtype=np.float64) if heights is not None else np.zeros(len(peaks))
    if len(heights) != len(peaks):
        heights = np.zeros(len(peaks))
    comb, runs = _best_run(u, peaks, heights, scale, sign)
    n, m = len(u), len(peaks)
    if m < n and m > 0 and np.isfinite(comb.offset) and comb.on_peaks == m:
        ref, places = _best_block(comb, peaks, n, _tau_of(u, scale))
        return AutoComb(comb, runs, float(ref.offset), int(places))
    return AutoComb(comb, runs, float(comb.offset))


def lay_axis(u, peaks, heights, scale: float, sign: float, leave_out: Sequence[float] = (), shift: int = 0,
             axis: str = "lines", start: Optional[float] = None, count: Optional[int] = None,
             extent: Optional[float] = None, auto=None, start_row: int = 0) -> Tuple[RigidComb, AxisReading]:
    """One axis of one site: the csv rows `u` as a rigid comb on the found `peaks` (ascending pixels, `heights` each one's
    height), `scale` pixels per unit, `sign` as `rigid_comb`. The comb the program proposes is `rigid_comb` (more peaks
    than rows: the best run, `_best_run`). The user's say on top of it, both plain numbers, the same for every site of a
    csv and care area:
    `leave_out`: places (pixels from the middle of the program's own comb, `AxisReading.q_px`) of found lines or gaps that
    are not to be used, anywhere along the axis (not only at its ends). Each is the found peak nearest it within
    MATCH_SHARE of the smallest csv spacing; a place no peak is near leaves nothing out. The comb is laid again on the
    peaks that are left. Pixels from the comb's middle hold on every site because each site's comb lies where its own
    lines are: a site 5 px or 15 px off the others has the same places;
    `start` and `start_row` (W15): the place (as `leave_out`, pixels from the middle of the program's own comb) of a found
    peak, and the number of the comb's tooth that stands on it, counted up the image from the first (the lowest pixel: the
    csv's first row when `sign` is +1, its last when -1; 0 the first). The comb is laid with that tooth there and every
    other tooth takes the peak within a tooth's reach of its place: 'the first row sits on this line' is `start_row` 0, 'the
    ROI misses the first two rows, the first line is row 3' is `start_row` 2. None: the program's own run;
    `shift`: whole lines (gaps) the comb is then moved: +1 one found line further down the image (right), -1 up (left); a
    tooth with no peak by that move takes the one its place now lies at, else is left to the grid;
    `count` (W15): at most this many teeth, from the first one that stands on a peak, keep a peak (the rows or columns used);
    the others are left to the grid. None: all.
    The peaks left out are passed over. A row or column without a peak is PLACED BY THE GRID (`row_state` GRID): its tooth's
    place on the comb, not a measured value (`place_px`); NaN (`row_state` NONE) only where that place lies outside the image
    (`extent` pixels along this axis; None: not asked). The scale and the direction are not touched by the user's say.
    `auto` (the result of `auto_axis` for the same arguments): given, the program's own comb is not searched again, so that
    a change of the say costs no search.
    Returns (the RigidComb as laid, its `n_peaks` the lines found whatever was left out, its `peak_of_row` NaN where no
    peak was reached (grid or none); the `AxisReading`)."""
    from dataclasses import replace
    u = np.asarray(u, dtype=np.float64)
    peaks = np.asarray(peaks, dtype=np.float64)
    heights = np.asarray(heights, dtype=np.float64) if heights is not None else np.zeros(len(peaks))
    if len(heights) != len(peaks):
        heights = np.zeros(len(peaks))
    au = auto if auto is not None else auto_axis(u, peaks, heights, scale, sign)
    auto, runs, ref = au.comb, au.runs, au.ref_offset
    comb, kept = auto, peaks
    q = peaks - ref if len(peaks) else np.zeros(0)
    drop = np.zeros(len(peaks), dtype=bool)
    tol = MATCH_SHARE * (_tau_of(u, scale) / TOOTH_SHARE)
    for v in leave_out:
        v = float(v)
        if len(q) and np.isfinite(v) and np.isfinite(q).any():
            i = int(np.nanargmin(np.abs(q - v)))
            if abs(float(q[i]) - v) <= tol:
                drop[i] = True
    if drop.any():
        kept = peaks[~drop]
        comb, runs = _best_run(u, kept, heights[~drop], scale, sign)
    tau = _tau_of(u, scale)
    if start is not None:
        comb = _start_comb(comb, kept, float(ref) + float(start), int(start_row), tau) if np.isfinite(ref) else comb
    if shift:
        comb = _shift_comb(comb, kept, int(shift), tau, fill=True)
    if count is not None:
        comb = _count_comb(comb, kept, int(count), tau)
    comb = replace(comb, n_peaks=len(peaks))
    got = comb.peak_of_row[np.isfinite(comb.peak_of_row)]
    status = np.full(len(peaks), NOT_USED, dtype=np.int8)
    status[np.isin(peaks, got)] = USED
    status[drop] = LEFT_OUT
    row_of = np.full(len(peaks), -1, dtype=np.int64)
    for i in np.flatnonzero(np.isfinite(comb.peak_of_row)):
        row_of[int(np.searchsorted(peaks, comb.peak_of_row[i]))] = int(i)
    n_used, n_out, n_not = int((status == USED).sum()), int(drop.sum()), int((status == NOT_USED).sum())
    reached = np.isfinite(comb.peak_of_row)
    tick = comb.tick_px
    inside = np.isfinite(tick) if extent is None else (np.isfinite(tick) & (tick >= 0) & (tick <= float(extent) - 1.0))
    state = np.where(reached, MEASURED, np.where(inside, GRID, NONE)).astype(np.int8)
    place = np.where(reached, comb.peak_of_row, np.where(inside, tick, np.nan))
    rd = AxisReading(axis, peaks, q, status, row_of, len(peaks), len(u), n_used, n_out, n_not, int((state == NONE).sum()),
                     int(shift), int(runs), "", place, state, int((state == GRID).sum()),
                     None if start is None else float(start), None if count is None else int(count), int(start_row), int(au.places) if drop.sum() == 0 else 1)
    return comb, replace(rd, words=_axis_words(rd, comb))


def _axis_words(rd: AxisReading, comb: RigidComb) -> str:
    gaps = rd.axis == "gaps"
    noun, rows, side = ("gaps", "columns", "left") if gaps else ("lines", "rows", "top")
    one = noun[:-1]
    w = "%d of %d %s used" % (rd.n_used, rd.n_found, noun)
    out = []
    for st, who in ((LEFT_OUT, "yours"), (NOT_USED, "the program's: no %s of the csv is there" % rows[:-1])):
        at = np.flatnonzero(rd.status == st) + 1
        if len(at):
            out.append("%s from the %s (%s)" % (_ordinals(at), side, who))
    if out:
        w += "; left out: " + "; ".join(out)
    order = np.argsort(comb.tick_px, kind="mergesort")
    for st, n, text in ((GRID, rd.n_grid, "of %d %s by the grid, not measured" % (rd.n_asked, rows)),
                        (NONE, rd.n_no_line, "%s outside the image get no point" % rows)):
        if n:
            at = np.flatnonzero(rd.row_state[order] == st) + 1
            w += "; %d %s" % (n, text)
            if n <= 6:                                          # which ones, when they are few (`row_state` says it for any)
                w += " (%s from the %s)" % (_ordinals(at), side)
    if rd.start is not None:
        w += "; %s %d set on a %s (yours)" % (rows[:-1], rd.start_row + 1, one)
    if rd.count is not None:
        w += "; at most %d %s used (yours)" % (rd.count, rows)
    if rd.shift:
        w += "; moved %d %s %s (yours)" % (abs(rd.shift), one if abs(rd.shift) == 1 else noun,
                                          ("right" if gaps else "down") if rd.shift > 0 else ("left" if gaps else "up"))
    if rd.runs > 1:
        w += "; %d runs of %s fit as well, the one on the higher %s is taken" % (rd.runs, noun, noun)
    return w


def _tau_of(u: np.ndarray, scale: float) -> float:
    d = np.diff(np.sort(np.asarray(u, dtype=np.float64)))
    return TOOTH_SHARE * float(scale) * (float(d.min()) if len(d) and float(d.min()) > 0 else 1.0)


def _scales_to_try(u_rows: np.ndarray, peaks_y: np.ndarray, pixel_sizes) -> np.ndarray:
    """The scales (pixels per csv unit) the comb is tried at: the pixel sizes' candidates, and the one the comb's two
    ends give when the profile holds as many lines as the csv has rows; each +- SCALE_REACH in steps of SCALE_STEP."""
    base = [c[0] for c in pf.candidate_scales(pixel_sizes)]
    if len(peaks_y) == len(u_rows) and np.ptp(u_rows) > 0:
        base.append(float(peaks_y[-1] - peaks_y[0]) / float(np.ptp(u_rows)))
    elif len(u_rows) > 1 and np.ptp(u_rows) > 0 and 0 < len(peaks_y) - len(u_rows) < MAX_SCALE_RUNS:
        n = len(u_rows)                                   # more lines than rows: the ends of each run of n lines
        for j in range(len(peaks_y) - n + 1):
            base.append(float(peaks_y[j + n - 1] - peaks_y[j]) / float(np.ptp(u_rows)))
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
    columns aligned after).

    W15, the user's say (plain numbers, the same for every site of the csv and care area; `lay_axis` says what they do):
    `leave_out_y`, `leave_out_x` (places of found lines / gaps to leave out: pixels from the middle of the program's own
    comb, as `AxisReading.q_px` gives them; any line, not only at the ends), `shift_y`, `shift_x` (whole lines / gaps the
    comb is moved after that: + down (right), - up (left)). More lines found than the csv has rows is no refusal.

    W15, the comb by hand (`lay_axis` says what they do; None: the program's own): `start_y`, `start_x` (the place, pixels from
    the middle of the program's own comb, of a found peak) with `start_row_y`, `start_row_x` (the number, 0 the first, counted
    up the image, of the comb's tooth, the csv row or column, that stands on it), `count_y`, `count_x` (at most this many rows
    / columns keep a measured line or gap; the others are placed by the grid)."""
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
    leave_out_y: Sequence[float] = ()
    shift_y: int = 0
    leave_out_x: Sequence[float] = ()
    shift_x: int = 0
    start_y: Optional[float] = None
    count_y: Optional[int] = None
    start_x: Optional[float] = None
    count_x: Optional[int] = None
    start_row_y: int = 0
    start_row_x: int = 0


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
    what the refinement of the kind lines is given as `RefineSite.rows`).

    W15 (the counts need not be equal): `counts_ok` stays what it was (every count equal); `placed_all` (every fitted site
    gave every csv row a line and every column a gap: nothing is left without a point; False with no site fitted),
    `readings` (per site, None for one not fitted: (lines' `AxisReading`, gaps' `AxisReading`): which found peaks were
    used, left out by the user or not used), `say_words` (per fitted site one sentence: '30 of 32 lines used; left out:
    1st and 32nd from the top (yours); 20 of 20 gaps used'), `used_counts` (per site like `counts`, but the lines (gaps)
    that count are the found ones when no more than the rows (columns), and the rows (columns) when more were found and
    every row (column) has one: what the per-site gate reads), `say` ({'leave_out_y', 'shift_y', 'leave_out_x',
    'shift_x', 'start_y', 'start_row_y', 'count_y', 'start_x', 'start_row_x', 'count_x'}: the user's say the fit was made with).

    W15, the comb by hand: `positioned_all` (every fitted site has a place for every csv row and column: on a line or gap
    or placed by the grid; False when a place lies outside the image or no site was fitted; what the UI goes on with),
    `measured` (per site, None for one not fitted: n bools, True where the position's row AND column stand on a found
    line / gap; False where a point of `sites[i].grid_px` is placed by the grid, or NaN), `grid_counts` (per site (rows,
    columns) placed by the grid), `basis` (what `relay_lines` needs to lay the comb again on the peaks already read; opaque).
    `placed_all` keeps its meaning (every row and column stands on a found line or gap, none placed by the grid)."""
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
    placed_all: bool = False
    readings: List[Optional[Tuple[AxisReading, AxisReading]]] = field(default_factory=list)
    say_words: List[str] = field(default_factory=list)
    used_counts: List[Optional[Tuple[int, int, int, int]]] = field(default_factory=list)
    say: dict = field(default_factory=dict)
    positioned_all: bool = False
    measured: List[Optional[np.ndarray]] = field(default_factory=list)
    grid_counts: List[Optional[Tuple[int, int]]] = field(default_factory=list)
    basis: Any = None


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
    if nl > n_rows:
        ok = False
        out.append("site %d: the csv has %d rows and the y profile of the ROI shows %d lines: up to %d of them are used (the "
                   "best run under the csv's spacings), the others are left out" % (site, n_rows, nl, n_rows))
    elif nl != n_rows:
        ok = False
        out.append("site %d: the csv has %d rows but the y profile of the ROI shows %d lines (%s): the comb is laid "
                   "as it is, rows without a line are placed by the grid" % (
                       site, n_rows, nl, "one too few" if nl == n_rows - 1 else "not the same number"))
    if ng > n_cols:
        ok = False
        out.append("site %d: the csv has %d columns and the x profile of the ROI shows %d gaps: up to %d of them are used (the "
                   "best run under the csv's spacings), the others are left out" % (site, n_cols, ng, n_cols))
    elif ng != n_cols:
        ok = False
        out.append("site %d: the csv has %d columns but the x profile of the ROI shows %d gaps: the comb is laid "
                   "as it is, columns without a gap are placed by the grid" % (site, n_cols, ng))
    return out, ok


def _grid_of(r, row: RigidComb, col: RigidComb, fill=None) -> np.ndarray:
    """The level-2 points (col, row) per position: the comb's lines and gaps; where the columns were found not to line
    up (`ColumnOffsets.used`) each point's row carries its column's offset. `fill` (W15: (rows' `AxisReading.place_px`,
    columns'), None: only the lines and gaps the teeth stand on): the places of the rows and columns that no tooth reached
    are the comb's own (placed by the grid) and NaN only where they lie outside the image. `r` has `axes` and `columns`."""
    ar, ac = r.axes
    g = np.array(pf.grid_points(row.peak_of_row if fill is None else fill[0],
                                col.peak_of_row if fill is None else fill[1], ar.labels, ac.labels), dtype=np.float64)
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
    # W15: neither way is exact (the ROI holds more than the csv asks): the way whose counts the image covers
    if (len(csv[1].values), len(csv[0].values)) != (n_lines, n_gaps) and \
            (len(csv[0].values), len(csv[1].values)) != (n_lines, n_gaps):
        straight = len(csv[1].values) <= n_lines and len(csv[0].values) <= n_gaps
        turned = len(csv[0].values) <= n_lines and len(csv[1].values) <= n_gaps
        if turned and not straight:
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


MAX_SHIFT = 40
SAY_KEYS = ("leave_out_y", "shift_y", "start_y", "start_row_y", "count_y",
            "leave_out_x", "shift_x", "start_x", "start_row_x", "count_x")
_NO_SAY = {"leave_out_y": (), "shift_y": 0, "start_y": None, "start_row_y": 0, "count_y": None,
           "leave_out_x": (), "shift_x": 0, "start_x": None, "start_row_x": 0, "count_x": None}


def _check_say(d) -> dict:
    """The user's say as plain numbers from a mapping with the keys of SAY_KEYS (a missing one is 'not set'):
    {'leave_out_y': tuple of floats, 'shift_y': int, 'start_y': float or None, 'count_y': int or None, ... x};
    MlError for what is not a number, a shift of more than MAX_SHIFT lines, or a count under 1."""
    out = {}
    for ax in ("y", "x"):
        noun = "lines" if ax == "y" else "gaps"
        lo, sh = d.get("leave_out_" + ax, ()), d.get("shift_" + ax, 0)
        st, ct, sr = d.get("start_" + ax), d.get("count_" + ax), d.get("start_row_" + ax, 0)
        try:
            vals = tuple(float(v) for v in (lo if lo is not None else ()))
        except (TypeError, ValueError):
            raise MlError("The places of the %s to leave out are numbers (pixels from the comb's middle), not %r." % (noun, lo))
        if not all(math.isfinite(v) for v in vals):
            raise MlError("The places of the %s to leave out are finite numbers." % noun)
        if isinstance(sh, bool) or not isinstance(sh, (int, np.integer)) and not (isinstance(sh, float) and sh == int(sh)):
            raise MlError("A shift is a whole number of %s, not %r." % (noun, sh))
        if abs(int(sh)) > MAX_SHIFT:
            raise MlError("A shift is at most %d %s, not %r." % (MAX_SHIFT, noun, sh))
        if st is not None:
            try:
                st = float(st)
            except (TypeError, ValueError):
                raise MlError("The start of the %s is a place in pixels from the comb's middle (or None), not %r." % (noun, st))
            if isinstance(d.get("start_" + ax), bool) or not math.isfinite(st):
                raise MlError("The start of the %s is a finite number (or None), not %r." % (noun, d.get("start_" + ax)))
        if isinstance(sr, bool) or not isinstance(sr, (int, np.integer)) and not (isinstance(sr, float) and sr == int(sr)):
            raise MlError("The number of the %s the start sits on is a whole number, not %r." % (
                "row" if ax == "y" else "column", sr))
        if not 0 <= int(sr) <= 10000:
            raise MlError("The number of the %s the start sits on is 0 or more, not %r." % ("row" if ax == "y" else "column", sr))
        if ct is not None:
            if isinstance(ct, bool) or not isinstance(ct, (int, np.integer)) and not (isinstance(ct, float) and ct == int(ct)):
                raise MlError("The number of %s used is a whole number (or None), not %r." % ("rows" if ax == "y" else "columns", ct))
            if int(ct) < 1:
                raise MlError("At least one %s is used, not %r." % ("row" if ax == "y" else "column", ct))
            ct = int(ct)
        out["leave_out_" + ax] = vals
        out["shift_" + ax] = int(sh)
        out["start_" + ax] = st
        out["start_row_" + ax] = int(sr)
        out["count_" + ax] = ct
    return {k: out[k] for k in SAY_KEYS}


def _say_of(job: LinesJob) -> dict:
    """The user's say of a job as plain numbers (`_check_say` of the job's eight fields)."""
    return _check_say({k: getattr(job, k) for k in SAY_KEYS})


@dataclass
class _Basis:
    """What one site's reading leaves for laying the comb again (no image in it): the csv's axes, the peaks and their heights,
    the positions, and the program's own combs once made (`auto`)."""
    site: int
    unfitted: Optional[pf.SiteFit] = None
    xy: Optional[np.ndarray] = None
    centre: Optional[Tuple[float, float]] = None
    axes: Optional[Tuple[pf.CsvAxis, pf.CsvAxis]] = None
    columns: Optional[ColumnOffsets] = None
    lines_peaks: Optional[np.ndarray] = None
    lines_heights: Optional[np.ndarray] = None
    gaps_peaks: Optional[np.ndarray] = None
    gaps_heights: Optional[np.ndarray] = None
    auto: Optional[tuple] = None


@dataclass
class _Frame:
    """What a whole fit decided and a new say does not change: the scale, the signs, the turn and flip, the arithmetic, the
    image's size, the direction, and the words that came before the sites' own."""
    k: float
    sy: float
    sx: float
    rot: float
    flip: str
    arith: Any
    size: Tuple[int, int]
    os_: Any
    direction: Direction
    words: List[str]


def _basis_of(r: _Read, arith) -> _Basis:
    if r.why:
        return _Basis(int(r.site.site), unfitted=_unfitted(r))
    xy = pf._xy(r.site.positions)
    return _Basis(int(r.site.site), None, xy, tuple(float(v) for v in arith.site_centre(xy)), r.axes, r.columns,
                  np.asarray(r.lines.centres, dtype=np.float64), np.asarray(r.lines.heights, dtype=np.float64),
                  np.asarray(r.x_peaks.centres, dtype=np.float64), np.asarray(r.x_peaks.heights, dtype=np.float64))


def _lay_basis(b: _Basis, k: float, sy: float, sx: float, say: dict, size: Tuple[int, int], auto=None):
    """(rows' comb, columns' comb, lines' reading, gaps' reading, the program's own combs (kept in `b.auto` by the caller))."""
    w, h = int(size[0]), int(size[1])
    au = auto if auto is not None else b.auto
    if au is None:
        au = (auto_axis(b.axes[0].values, b.lines_peaks, b.lines_heights, k, sy),
              auto_axis(b.axes[1].values, b.gaps_peaks, b.gaps_heights, k, sx))
    cy, ry = lay_axis(b.axes[0].values, b.lines_peaks, b.lines_heights, k, sy, say["leave_out_y"], say["shift_y"], "lines",
                      say["start_y"], say["count_y"], h, au[0], say["start_row_y"])
    cx, rx = lay_axis(b.axes[1].values, b.gaps_peaks, b.gaps_heights, k, sx, say["leave_out_x"], say["shift_x"], "gaps",
                      say["start_x"], say["count_x"], w, au[1], say["start_row_x"])
    return cy, cx, ry, rx, au


def _lay_sites(fr: _Frame, bases: List[_Basis], say: dict) -> LinesFit:
    """The comb of every site laid on the peaks already read under the user's `say`, and everything that follows from the combs:
    the placement and each site's own offset through the caller's arithmetic, the level-2 points, the words, the counts.
    `propose_lines` ends with this and `relay_lines` is this alone: no search, no image."""
    w, h = int(fr.size[0]), int(fr.size[1])
    k = fr.k
    words = list(fr.words)
    fits, combs, readings, say_words, measured, grid_counts = [], [], [], [], [], []
    placement = None
    first_off = None
    for b in bases:
        if b.unfitted is not None:
            fits.append(b.unfitted)
            combs.append(None)
            readings.append(None)
            measured.append(None)
            grid_counts.append(None)
            continue
        cy, cx, ry, rx, b.auto = _lay_basis(b, k, fr.sy, fr.sx, say, fr.size)
        combs.append((cy, cx))
        readings.append((ry, rx))
        grid_counts.append((int(ry.n_grid), int(rx.n_grid)))
        say_words.append("site %d: %s; %s" % (b.site, ry.words, rx.words))
        lr, lc = b.axes[0].labels, b.axes[1].labels
        measured.append((lr >= 0) & (lc >= 0) & (ry.row_state[np.maximum(lr, 0)] == MEASURED)
                        & (rx.row_state[np.maximum(lc, 0)] == MEASURED))
        p0 = fr.arith.Placement(k, k, float(fr.rot), fr.flip, 0.0, 0.0)
        base = np.asarray(fr.arith.place(b.xy, p0, (w, h), b.centre), dtype=np.float64)
        want_r = np.where(lr >= 0, cy.peak_of_row[np.maximum(lr, 0)], np.nan)
        want_c = np.where(lc >= 0, cx.peak_of_row[np.maximum(lc, 0)], np.nan)
        d_row = want_r - base[:, 1]
        d_col = want_c - base[:, 0]
        if not (np.isfinite(d_row).any() and np.isfinite(d_col).any()):
            fits.append(pf.SiteFit(b.site, (float("nan"), float("nan")), 0, cy.n_rows, 0, cx.n_rows,
                                   float("nan"), float("nan"), False, np.full((len(b.xy), 2), np.nan),
                                   "site %d: no tooth found a line" % b.site))
            continue
        off = (float(np.nanmean(d_col)), float(np.nanmean(d_row)))
        if first_off is None:
            first_off = off
            placement = fr.arith.Placement(k, k, float(fr.rot), fr.flip, off[0], off[1])
        own = (off[0] - first_off[0], off[1] - first_off[1])
        res = np.concatenate([(d_col - off[0])[np.isfinite(d_col)], (d_row - off[1])[np.isfinite(d_row)]])
        rms = float(np.sqrt(np.mean(res ** 2))) if len(res) else float("nan")
        worst = float(np.abs(res).max()) if len(res) else float("nan")
        miss_r, miss_c = cy.n_rows - cy.on_peaks, cx.n_rows - cx.on_peaks
        ok = not (miss_r or miss_c)
        wd = "site %d: offset (%+.1f, %+.1f) px; %d of %d rows on lines and %d of %d columns on gaps, %.1f px rms%s" % (
            b.site, own[0], own[1], cy.on_peaks, cy.n_rows, cx.on_peaks, cx.n_rows, rms,
            "" if ok else " - %d row%s and %d column%s without a line or gap" % (
                miss_r, "" if miss_r == 1 else "s", miss_c, "" if miss_c == 1 else "s"))
        g = _grid_of(b, cy, cx, (ry.place_px, rx.place_px))
        n_grid_pos = int((np.isfinite(g).all(axis=1) & ~measured[-1]).sum())
        if n_grid_pos:
            wd += "; %d position%s placed by the grid, not measured" % (n_grid_pos, "" if n_grid_pos == 1 else "s")
        fits.append(pf.SiteFit(b.site, own, cy.on_peaks, cy.n_rows, cx.on_peaks, cx.n_rows, rms, worst, ok, g, wd))
        words.append(wd)
    counts, used_counts, rows = [], [], []
    for b, c, rd in zip(bases, combs, readings):
        if b.unfitted is not None or c is None:
            counts.append(None)
            used_counts.append(None)
            rows.append(None)
            continue
        n_rows, n_lines, n_cols, n_gaps = (len(b.axes[0].values), len(b.lines_peaks), len(b.axes[1].values),
                                           len(b.gaps_peaks))
        counts.append((n_rows, n_lines, n_cols, n_gaps))
        rows.append(np.asarray(b.axes[0].labels))
        old_y = n_rows if n_lines > n_rows and c[0].on_peaks == n_rows else n_lines
        old_x = n_cols if n_gaps > n_cols and c[1].on_peaks == n_cols else n_gaps
        used_counts.append((n_rows, old_y if rd[0].n_grid == 0 else n_rows - rd[0].n_no_line,
                            n_cols, old_x if rd[1].n_grid == 0 else n_cols - rd[1].n_no_line))
    fitted = [(sf, b) for sf, b in zip(fits, bases) if b.unfitted is None]
    placed_all = bool(fits) and bool(fitted) and all(sf.ok for sf, _b in fitted)
    positioned_all = bool(fitted) and all(np.isfinite(np.asarray(sf.offset, dtype=float)).all() and rd[0].n_no_line == 0
                                          and rd[1].n_no_line == 0 for (sf, _b), rd in zip(fitted, [r for r in readings if r is not None]))
    return LinesFit(placement, float(fr.rot), fr.flip, fr.os_, fr.direction, fits, combs, _counts_ok(bases, counts), words,
                    [None if b.unfitted is not None else b.columns for b in bases], counts, rows, placed_all, readings,
                    say_words, used_counts, dict(say), positioned_all, measured, grid_counts, (fr, bases))


def _counts_ok(bases: List[_Basis], counts) -> bool:
    return all(c[0] == c[1] and c[2] == c[3] for c in counts if c is not None)


def relay_lines(fit: LinesFit, **say) -> LinesFit:
    """[process] The comb of every site laid again under another say, on the peaks the fit already read: no search for the
    peaks, the scale or the direction, and no image read (an image is not even in `fit`). `say` are the keys of the user's
    say (`leave_out_y`, `shift_y`, `start_y`, `count_y` and the four of x); a key not given keeps the fit's own value
    (`fit.say`), so `relay_lines(fit, shift_y=2)` moves only that. Returns a new `LinesFit` equal, field by field, to what
    `propose_lines` returns for the same say and the same direction given; the direction, the scale and the words about
    them are the fit's (they were told with the say the fit was made with). MlError for a fit that has no sites fitted or
    that `propose_lines` did not make, and for a say that is not numbers."""
    if fit.basis is None:
        raise MlError("No site was fitted (or this fit was not made by propose_lines): the comb cannot be laid again.")
    unknown = sorted(set(say) - set(SAY_KEYS))
    if unknown:
        raise MlError("Not a part of the say: %s (the parts are %s)." % (", ".join(unknown), ", ".join(SAY_KEYS)))
    d = dict(fit.say)
    d.update(say)
    fr, bases = fit.basis
    return _lay_sites(fr, bases, _check_say(d))


def propose_lines(job: LinesJob, cancel=None, progress=None) -> LinesFit:
    """[process] Levels 1 and 2 of D-53 for the lines kind: per site the x gaps and the y lines (a polarity per axis, a
    ROI per projection), the csv's grid laid on them as a rigid comb (one offset per axis, one scale for both: the
    scale searched on the first site's lines at the pixel sizes' candidates and +- SCALE_REACH of them, then the csv
    fitted on the lines of every site and snapped to a candidate pixel size where the fit cannot tell it,
    `profiles.one_scale`), the direction (`propose_direction`), and the placement the data layer stores, each site's own
    offset relative to the first fitted site. A count that does not hold (rows against lines, columns against gaps) is
    said in `words`; the comb is laid as it is and a row or column without a line is placed by the grid (W15, not
    measured; `LinesFit.measured` says which). `relay_lines` lays the comb again under another say without searching.
    `cancel`, `progress`: plain callables."""
    if job.polarity_x not in POLARITIES or job.polarity_y not in POLARITIES:
        raise MlError("A polarity is 'bright' or 'dark', not %r and %r." % (job.polarity_x, job.polarity_y))
    if not job.sites:
        raise MlError("No site to fit.")
    _sigma(job.smooth_px, 1.0)                           # the range
    say = _say_of(job)
    words: List[str] = []
    probe = [_read_site(job, s, 1, 0) for s in job.sites]
    ar, ac = _turn_by_counts(probe)
    reads = probe if (ar, ac) == (1, 0) else [_read_site(job, s, ar, ac) for s in job.sites]
    if (ar, ac) == (0, 1):
        words.append("Turn 90 by the counts: the csv's x holds as many values as the y profile has lines.")
    good = [r for r in reads if not r.why]
    for r in reads:
        if r.why:
            words.append("site %d: not fitted: %s" % (r.site.site, r.why))
        else:
            words.extend(_words_counts(r.site.site, r)[0])
    for r in reads:
        if r.columns is not None and not r.why:
            words.append("site %d: %s" % (r.site.site, r.columns.words))
    if not good:
        return LinesFit(None, 0.0, "none", None,
                        Direction(-1.0, 1.0, False, False, "", {}, job.check, "No site was fitted."),
                        [_unfitted(r) for r in reads], [None] * len(reads), False, words, [None] * len(reads), [None] * len(reads),
                        [None] * len(reads), False, [None] * len(reads), [], [None] * len(reads), dict(say),
                        False, [None] * len(reads), [None] * len(reads), None)
    if cancel is not None and cancel():
        raise Cancelled("The fit of the lines was cancelled.")
    # the scale: searched on the first fitted site, then the csv fitted on the lines of every site
    r0 = good[0]
    k0, _c = fit_scale(r0.axes[0].values, r0.lines.centres, r0.axes[1].values, r0.x_peaks.centres, job.pixel_sizes)
    if progress is not None:
        progress(0.4, "scale %.6g px per unit" % k0)
    bases = [_basis_of(r, job.arith) for r in reads]
    by_site = {b.site: b for b in bases}
    size = (int(job.image_size[0]), int(job.image_size[1]))

    def laid(r: _Read, k: float, sy: float, sx: float, with_say: bool = True):
        """(rows' comb, columns' comb, lines' reading, gaps' reading); the scale search is laid without the user's say."""
        return _lay_basis(by_site[int(r.site.site)], k, sy, sx, say if with_say else _NO_SAY, size)

    parts, names = [], []
    for r in good:
        cy, cx, _ry, _rx, _au = laid(r, k0, 1.0, 1.0, False)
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
        return cache[key][:2]

    direction = propose_direction(job, reads, k, combs_of)
    words.append(direction.words)
    sy, sx = direction.sign_y, direction.sign_x
    rot, flip = _orientation(job.arith, ar, sy, ac, sx)
    for b in bases:                                      # the program's own combs of the way taken, made while the direction was told
        if (b.site, sy, sx) in cache:
            b.auto = cache[(b.site, sy, sx)][4]
    fr = _Frame(k, sy, sx, float(rot), flip, job.arith, size, os_, direction, words)
    return _lay_sites(fr, bases, say)
