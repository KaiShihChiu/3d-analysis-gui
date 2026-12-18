"""Tick values and tick labels: round numbers, never fewer than three on a numeric axis, and labels
thinned (first, last, every k-th) so that no two overlap.

Two past defects are answered here. A small plot fell from seven grid lines to three and then to
none, because the count of ticks was tied to the room for their labels: here the ticks (and the
grid lines drawn at them) are chosen first and never number fewer than `min_count`, and the labels
are thinned afterwards on their own. And an axis of 600 categories drew 600 labels over each other:
here labels are kept at a round stride (1, 2, 5, 10, 20, 25, 50 ...) anchored on the index, with
the first and the last always shown.

Pure functions over floats and lists; no tkinter, no numpy.
"""
import heapq
import math
from typing import Callable, List, Optional, Sequence, Tuple

_MANTISSAS = (1.0, 2.0, 2.5, 5.0)
STRIDES = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000)
"""The strides labels are thinned to: every k-th, k a round number."""


def is_finite(v) -> bool:
    """True for a real, finite number (False for None, text, NaN and the infinities)."""
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def pad_range(lo: float, hi: float, frac: float = 0.05) -> Tuple[float, float]:
    """(lo, hi) widened by `frac` of the span at both ends; a single value gets a tenth of its
    size (or 1) around it; a non-finite end gives (0, 1). Guarantees lo < hi."""
    if not (is_finite(lo) and is_finite(hi)):
        return 0.0, 1.0
    lo, hi = float(lo), float(hi)
    if hi < lo:
        lo, hi = hi, lo
    span = hi - lo
    if span <= 0:
        d = abs(lo) * 0.1 or 1.0
        return lo - d, hi + d
    return lo - span * frac, hi + span * frac


def _count(lo: float, hi: float, step: float) -> int:
    eps = step * 1e-9
    return int(math.floor((hi + eps) / step) - math.ceil((lo - eps) / step) + 1)


def nice_step(lo: float, hi: float, target: float = 6.0, min_count: int = 3) -> float:
    """The round step (1, 2, 2.5 or 5 times a power of ten) whose ticks inside lo..hi number
    nearest to `target` and never fewer than `min_count` (2.5 is slightly penalised; on a tie the
    coarser step wins). lo == hi or a non-finite end is treated as a range around the value."""
    if not (is_finite(lo) and is_finite(hi)):
        lo, hi = 0.0, 1.0
    lo, hi = float(lo), float(hi)
    if lo > hi:
        lo, hi = hi, lo
    if hi - lo <= 0:
        lo, hi = pad_range(lo, hi, 0.0)
    span = hi - lo
    target = max(float(min_count), float(target), 1.0)
    exp = int(math.floor(math.log10(span / target)))
    best, best_score = None, None
    for e in (exp - 2, exp - 1, exp, exp + 1, exp + 2):
        for m in _MANTISSAS:
            step = m * 10.0 ** e
            c = _count(lo, hi, step)
            if c < min_count:
                continue
            score = abs(c - target) + (0.3 if m == 2.5 else 0.0)
            if best is None or score < best_score - 1e-12 or (abs(score - best_score) <= 1e-12 and step > best):
                best, best_score = step, score
    if best is None:                       # cannot happen for min_count <= 20; kept as a guard
        best = 10.0 ** (exp - 2)
    return best


def _clean(v: float, step: float) -> float:
    """`v` without float noise such as 0.30000000000000004, rounded to the step's precision."""
    if abs(v) < step * 1e-9:
        return 0.0
    dec = max(0, -int(math.floor(math.log10(step))) + 2)
    return round(v, min(dec, 15))


def nice_ticks(lo: float, hi: float, target: float = 6.0, min_count: int = 3) -> List[float]:
    """Round values inside [lo, hi], about `target` of them and at least `min_count`. lo > hi is
    swapped; a non-finite end gives []; lo == hi gives the one value."""
    if not (is_finite(lo) and is_finite(hi)):
        return []
    lo, hi = float(lo), float(hi)
    if lo > hi:
        lo, hi = hi, lo
    if lo == hi:
        return [lo]
    step = nice_step(lo, hi, target, min_count)
    eps = step * 1e-9
    first = int(math.ceil((lo - eps) / step))
    last = int(math.floor((hi + eps) / step))
    if last - first > 2000:                # an absurd target
        return [lo, hi]
    return [_clean(i * step, step) for i in range(first, last + 1)]


def whole_step(lo: float, hi: float, target: float = 6.0, min_count: int = 3) -> int:
    """The whole step (1, 2, 5, 10, 20, 25, 50 ...) for an axis of whole numbers (a count): ticks
    nearest to `target`, at least `min_count` of them when the range holds that many whole numbers."""
    lo, hi = (float(lo), float(hi)) if lo <= hi else (float(hi), float(lo))
    possible = int(math.floor(hi + 1e-9) - math.ceil(lo - 1e-9) + 1)
    need = max(1, min(int(min_count), possible))
    target = max(float(need), float(target))
    best, best_score = 1, None
    for s in STRIDES + (20000, 25000, 50000, 100000, 200000, 250000, 500000, 1000000):
        c = _count(lo, hi, float(s))
        if c < need:
            break
        score = abs(c - target)
        if best_score is None or score <= best_score:
            best, best_score = s, score
    if best_score is None:
        return 1
    return best


def whole_ticks(lo: float, hi: float, target: float = 6.0, min_count: int = 3) -> List[float]:
    """Whole numbers inside [lo, hi] at a whole step: never a half on an axis of counts."""
    if not (is_finite(lo) and is_finite(hi)):
        return []
    lo, hi = (float(lo), float(hi)) if lo <= hi else (float(hi), float(lo))
    step = whole_step(lo, hi, target, min_count)
    first = int(math.ceil(lo / step - 1e-9))
    last = int(math.floor(hi / step + 1e-9))
    return [float(i * step) for i in range(first, last + 1)]


def _decimals(step: float) -> int:
    if step <= 0 or not math.isfinite(step):
        return 0
    exp = math.floor(math.log10(step))
    mant = step / (10.0 ** exp)
    dec = -exp
    if abs(mant - 2.5) < 1e-6:
        dec += 1
    return int(max(0, dec))


def format_tick(value: float, step: float) -> str:
    """The label of a tick: as many decimals as the step needs, scientific notation for very large
    or very small magnitudes, never "-0"."""
    if not is_finite(value):
        return ""
    value = float(value)
    step = abs(float(step)) if is_finite(step) else 0.0
    if step > 0 and abs(value) < step * 1e-6:
        value = 0.0
    mag = max(abs(value), step)
    if mag >= 1e6 or (0 < mag < 1e-3):
        if value == 0:
            return "0"
        exp_v = math.floor(math.log10(abs(value)))
        digits = 1
        if step > 0:
            digits = max(1, min(6, exp_v - int(math.floor(math.log10(step))) + 1))
        mant, ex = (("%." + str(digits - 1) + "e") % value).split("e")
        if "." in mant:
            mant = mant.rstrip("0").rstrip(".")
        return "%se%d" % (mant, int(ex))
    dec = _decimals(step) if step > 0 else 3
    s = ("%." + str(min(dec, 10)) + "f") % value
    if s.startswith("-") and float(s) == 0:
        s = s[1:]
    return s


def fmt_value(v, digits: int = 4) -> str:
    """A value for a hover tip or a legend: `digits` significant digits, "NaN" and "inf" by name."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    if not math.isfinite(f):
        return "NaN" if f != f else ("inf" if f > 0 else "-inf")
    s = ("{:.%dg}" % digits).format(f)
    return "0" if s == "-0" else s


def tick_step_of(values: Sequence[float]) -> float:
    """The step between ticks made by `nice_ticks` or `whole_ticks` (1.0 for fewer than two)."""
    if len(values) < 2:
        return 1.0
    return abs(values[1] - values[0]) or 1.0


def thin_numeric(values: Sequence[float], positions: Sequence[float], sizes: Sequence[float],
                 gap: float, lo_px: Optional[float] = None, hi_px: Optional[float] = None) -> List[int]:
    """The indices of the ticks that keep their label. `positions` are the ticks' pixels along the
    axis, `sizes` each label's extent along the axis (its width on an x axis, its height on a y
    axis). Kept: every k-th tick, k the smallest for which neighbouring labels stand `gap` apart,
    counted from zero in tick steps (so the kept values are the rounder ones: 0, 10, 20 and not 5,
    15, 25); a label that would leave lo_px..hi_px is not kept. At least one label is kept when
    there is a tick whose label fits the limits."""
    n = len(values)
    if n == 0:
        return []
    step = tick_step_of(values)
    ranks = [int(round(v / step)) for v in values]

    def inside(i):
        a, b = positions[i] - sizes[i] / 2.0, positions[i] + sizes[i] / 2.0
        return (lo_px is None or a >= lo_px - 0.5) and (hi_px is None or b <= hi_px + 0.5)

    def clear(idx):
        for a, b in zip(idx, idx[1:]):
            if abs(positions[b] - positions[a]) < (sizes[a] + sizes[b]) / 2.0 + gap:
                return False
        return True

    for k in range(1, n + 1):
        idx = [i for i in range(n) if ranks[i] % k == 0 and inside(i)]
        if idx and clear(idx):
            return idx
    for i in range(n):                     # no multiple of a stride fits: the first label that does
        if inside(i):
            return [i]
    return []


def thin_stride(need_px: float, spacing_px: float) -> int:
    """The round stride at which labels needing `need_px` each stand on positions `spacing_px`
    apart without touching."""
    raw = max(1, int(math.ceil(need_px / max(spacing_px, 1e-9) - 1e-9)))
    for s in STRIDES:
        if s >= raw:
            return s
    return raw


def thin_indices(lo: int, hi: int, stride: int, ok: Optional[Callable[[int], bool]] = None) -> List[int]:
    """Positions lo..hi kept at `stride`, anchored on the index (multiples of the stride), with
    the first and the last position in view among them: each is added when a stride's distance
    lies between it and the nearest kept one, else it takes that one's place. `ok(i)` False keeps
    an end out (its label has no room at the canvas edge), and the multiple it would have replaced
    stays. Guarantees that any two kept positions are at least `stride` apart."""
    if hi < lo:
        return []
    stride = max(1, int(stride))
    idx = [i for i in range(lo, hi + 1) if i % stride == 0]
    if not idx:
        return [lo]
    if idx[0] != lo and (ok is None or ok(lo)):
        if idx[0] - lo >= stride:
            idx.insert(0, lo)
        else:
            idx[0] = lo
    if idx[-1] != hi and (ok is None or ok(hi)):
        if hi - idx[-1] >= stride:
            idx.append(hi)
        elif len(idx) > 1:
            idx[-1] = hi
    return idx


def category_labels(names: Sequence[str], lo: int, hi: int, slot_px: float, size_of: Callable[[str], float],
                    cut: Callable[[str, float], str], max_px: float, gap: float,
                    along: bool = True, line_px: float = 0.0,
                    room_of: Optional[Callable[[int], float]] = None) -> List[Tuple[int, str]]:
    """(index, label) for the categories lo..hi of an axis whose slots are `slot_px` wide. Along
    the text (`along`, an x axis) a name is cut to its room with `cut(name, px)` (an ellipsis):
    the room is the slot when all are labelled, `stride` slots when the labels are thinned, never
    more than `max_px` nor than `room_of(index)` (what the canvas leaves around that slot's centre).
    Across the text (a y axis) every label needs `line_px`. Then the first, the last and every k-th
    are kept (`thin_indices`), k the round stride at which they stand `gap` apart; an end whose
    label would be cut by the canvas edge is not kept. Guarantees no two labels overlap and no label
    wider than its room."""
    n = len(names)
    lo, hi = max(0, lo), min(n - 1, hi)
    if n == 0 or hi < lo:
        return []
    slot_px = max(slot_px, 1e-9)
    need = min(3, hi - lo + 1)             # an axis keeps three labels, or all it has
    mid = (lo + hi) // 2
    if not along:
        stride = thin_stride(line_px + gap, slot_px)
        idx = thin_indices(lo, hi, stride)
        if len(idx) < need:                # closer lines (they may touch, never overlap) before fewer labels
            for s in sorted((s for s in STRIDES if s < stride), reverse=True):
                if s * slot_px >= line_px and len(thin_indices(lo, hi, s)) >= need:
                    idx = thin_indices(lo, hi, s)
                    break
            else:
                if min(mid - lo, hi - mid) * slot_px >= line_px:
                    idx = [lo, mid, hi]
        return [(i, cut(str(names[i]), max_px)) for i in idx]
    # the widest name in view decides: cut to the cap, then to the slot when slots are wide enough
    # to read a cut name (four characters and the ellipsis), else thinned
    widest = max((size_of(cut(str(names[i]), max_px)) for i in _longest(names, lo, hi)), default=0.0)
    readable = size_of("Wwww") + gap
    if widest + gap <= slot_px:
        stride, room = 1, slot_px - gap
    elif slot_px >= readable:
        stride, room = 1, slot_px - gap
    else:
        stride = thin_stride(min(widest, max_px) + gap, slot_px)
        room = min(max_px, stride * slot_px - gap)
    room = min(max_px, room)

    def attempt(stride, room, positions=None):
        def fits(i):                       # an end: only when the canvas leaves room for its label
            return room_of is None or size_of(cut(str(names[i]), room)) <= room_of(i)

        out = []
        for i in (positions or thin_indices(lo, hi, stride, fits if stride > 1 else None)):
            t = cut(str(names[i]), room)
            if room_of is not None and size_of(t) > room_of(i):
                t = cut(str(names[i]), room_of(i))
                if positions is None and stride > 1 and len(t) < 5:
                    continue               # the edge leaves "p..." of a thinned label: better none
            if t:
                out.append((i, t))
        # the first or last kept label may stand nearer than a stride to its neighbour: drop the inner one
        kept = []
        for i, t in out:
            if kept and (i - kept[-1][0]) * slot_px < (size_of(t) + size_of(kept[-1][1])) / 2.0 + gap:
                if i == hi and len(kept) > 1:
                    kept[-1] = (i, t)
                continue
            kept.append((i, t))
        return kept

    # an axis keeps three labels (or all it has): when whole names at this stride leave fewer, the
    # names are cut shorter at a smaller stride rather than the axis left with one or two labels
    best = attempt(stride, room)
    if len(best) >= need:
        return best
    for s in sorted((s for s in STRIDES if s < stride), reverse=True):
        r = min(max_px, s * slot_px - gap)
        if r <= 0:
            break
        got = attempt(s, r)
        if len(got) > len(best):
            best = got
        if len(best) >= need:
            return best
    # no round stride holds three: the first, the middle and the last, each cut to half the axis
    r = min(max_px, min(mid - lo, hi - mid) * slot_px - gap)
    if hi - lo >= 2 and r > 0:
        got = attempt(1, r, [lo, mid, hi])
        if len(got) > len(best):
            best = got
    return best


def _longest(names: Sequence[str], lo: int, hi: int, count: int = 6) -> List[int]:
    """The indices of the `count` names of lo..hi with the most characters: the widest name is
    among them for any ordinary font, and measuring six names costs six round trips to Tk where
    measuring 600 would cost more than the draw."""
    return heapq.nlargest(count, range(lo, hi + 1), key=lambda i: len(str(names[i])))
