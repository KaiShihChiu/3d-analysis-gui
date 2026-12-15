"""Tick placement and tick labels. Pure functions, no tkinter."""
import math
from typing import List

import numpy as np

_STEPS = (1.0, 2.0, 2.5, 5.0, 10.0)


def _finite(v) -> bool:
    try:
        return math.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def _count(lo: float, hi: float, step: float) -> int:
    eps = step * 1e-9
    return int(math.floor((hi + eps) / step) - math.ceil((lo - eps) / step) + 1)


def tick_step(lo: float, hi: float, n: int = 6) -> float:
    """The nice step (1, 2, 2.5 or 5 times a power of ten) whose ticks inside lo..hi number closest
    to `n`, at least two where possible (2.5 is slightly penalised; on a tie the finer step wins, as
    the axes drop to fewer ticks themselves when labels would overlap)."""
    lo, hi = (float(lo), float(hi)) if _finite(lo) and _finite(hi) else (0.0, 1.0)
    if lo > hi:
        lo, hi = hi, lo
    span = hi - lo
    n = max(1, int(n))
    if span <= 0 or not math.isfinite(span):
        mag = abs(lo) if lo != 0 else 1.0
        span = mag * 0.2
        lo, hi = lo - span / 2, hi + span / 2
    raw = span / n
    exp = int(math.floor(math.log10(raw)))
    best, best_score = None, None
    for e in (exp - 1, exp, exp + 1):
        for s in _STEPS[:-1]:
            step = s * 10.0 ** e
            c = _count(lo, hi, step)
            if c < min(2, n):
                continue
            score = abs(c - n) + (0.3 if s == 2.5 else 0.0)
            if best is None or score < best_score - 1e-12 or (abs(score - best_score) <= 1e-12 and step < best):
                best, best_score = step, score
    if best is None:
        base = 10.0 ** exp
        for s in _STEPS:
            if raw <= s * base * (1 + 1e-9):
                return s * base
        return 10.0 * base
    return best


WHOLE_EACH_MAX = 12      # up to this many distinct whole values, each one gets its own tick
_WHOLE_STEPS = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000)


def all_whole(values) -> bool:
    """True when there is at least one finite value and every finite value is a whole number."""
    a = np.asarray(values, dtype=float).ravel()
    a = a[np.isfinite(a)]
    return bool(len(a)) and bool(np.all(a == np.floor(a))) and bool(np.all(np.abs(a) < 1e15))


def whole_ticks(lo: float, hi: float, length: float, min_px: float, values=None) -> List[float]:
    """Ticks of an axis whose data are whole numbers (a count, the number of wafers): never a half.
    Up to `WHOLE_EACH_MAX` distinct `values` inside lo..hi: those values, each once, when they stand
    `min_px` apart on `length` pixels. Otherwise multiples of a whole step (1, 2, 5, 10, 20, 25...)
    at least `min_px` apart."""
    if not (_finite(lo) and _finite(hi)) or length <= 0:
        return []
    lo, hi = (float(lo), float(hi)) if lo <= hi else (float(hi), float(lo))
    if hi == lo:
        return [float(round(lo))] if lo == round(lo) else []
    px = length / (hi - lo)
    if values is not None:
        eps = (hi - lo) * 1e-9
        vals = sorted(set(float(v) for v in values if _finite(v) and lo - eps <= float(v) <= hi + eps))
        if 0 < len(vals) <= WHOLE_EACH_MAX and \
                all((b - a) * px >= min_px for a, b in zip(vals, vals[1:])):
            return vals
    step = _WHOLE_STEPS[-1]
    for s in _WHOLE_STEPS:
        if s * px >= min_px:
            step = s
            break
    else:
        while step * px < min_px:
            step *= 10
    first = int(math.ceil(lo / step - 1e-9))
    last = int(math.floor(hi / step + 1e-9))
    return [float(i * step) for i in range(first, last + 1)]


def nice_ticks(lo: float, hi: float, n: int = 6) -> List[float]:
    """Round values inside [lo, hi] (both ends included within a rounding tolerance), about `n` of
    them. lo > hi is swapped; lo == hi gives one tick; a non-finite end gives []."""
    if not (_finite(lo) and _finite(hi)):
        return []
    lo, hi = float(lo), float(hi)
    if lo > hi:
        lo, hi = hi, lo
    if lo == hi:
        return [lo]
    step = tick_step(lo, hi, n)
    eps = step * 1e-9
    first = math.ceil((lo - eps) / step)
    last = math.floor((hi + eps) / step)
    if last - first > 1000:  # guard against an absurd n
        return [lo, hi]
    out = []
    for k in range(int(first), int(last) + 1):
        v = k * step
        if abs(v) < step * 1e-9:
            v = 0.0
        out.append(float(_round_sig(v, step)))
    return out


def _round_sig(v: float, step: float) -> float:
    """Remove float noise such as 0.30000000000000004 by rounding to the step's precision."""
    if step <= 0:
        return v
    dec = max(0, -int(math.floor(math.log10(step))) + 2)
    return round(v, min(dec, 15))


def _decimals(step: float) -> int:
    if step <= 0 or not math.isfinite(step):
        return 0
    exp = math.floor(math.log10(step))
    mant = step / (10.0 ** exp)
    dec = -exp
    if abs(mant - 2.5) < 1e-6:
        dec += 1
    return max(0, dec)


def format_tick(value: float, step: float) -> str:
    """The label of a tick: as many decimals as the step needs; scientific notation for very large
    or very small magnitudes; never "-0"."""
    if not _finite(value):
        return ""
    value = float(value)
    step = abs(float(step)) if _finite(step) else 0.0
    if step > 0 and abs(value) < step * 1e-6:
        value = 0.0
    mag = max(abs(value), step)
    if mag >= 1e6 or (0 < mag < 1e-3):
        # mantissa precision from the step relative to the value's magnitude
        if value == 0:
            return "0"
        exp_v = math.floor(math.log10(abs(value)))
        digits = 1
        if step > 0:
            digits = max(1, min(6, exp_v - int(math.floor(math.log10(step))) + 1))
        s = ("%." + str(digits - 1) + "e") % value
        mant, ex = s.split("e")
        if "." in mant:
            mant = mant.rstrip("0").rstrip(".")
        return "%se%d" % (mant, int(ex))
    dec = _decimals(step) if step > 0 else 3
    s = ("%." + str(min(dec, 10)) + "f") % value
    if s.startswith("-") and float(s) == 0:
        s = s[1:]
    return s
