"""The shared budget check of the package tests (inbox E-38, E-132; rule R-1).

A timing budget passes within the budget, fails on a quiet machine, and is skipped as "budget not
shown" when the machine was loaded while it was measured (a failure under SEMLAB_E2E_STRICT, where
nothing may skip). No window is made: the baseline is the machine's CPU use and the lateness of 1 ms
sleeps. The functions are the ones qa built in tests/e2e/_support.py; main keeps this copy where the
tests of every package can import it:

    from tests._timing import quiet_baseline, check_budget, timed

    out, seconds, baselines = timed(build, df)
    check_budget(self, seconds, 1.0, "the STR table of 30,000 rows", baselines)

Standard library only.
"""
import os
import sys
import time
import unittest

STRICT = os.environ.get("SEMLAB_E2E_STRICT", "") not in ("", "0")


def _cpu_loaded_pct(n_cpu=None):
    """The whole machine's CPU use over which it is not quiet. One suite running beside ours is one
    busy core: on 16 logical CPUs that is 6 % of the machine, which a fixed 30 % read as quiet
    (builder-ml, W4-budgets-data-ml: a plot budget missed by 10 % at a baseline of 22 and 25 % and
    was failed as "quiet"). So: the idle floor seen on the owner's machine (8 to 17 %, taken as 8)
    plus two cores' worth, and never over 30. 16 CPUs: 20.5; 8 CPUs or fewer: 30."""
    n = n_cpu or os.cpu_count() or 1
    return min(30.0, 8.0 + 200.0 / n)


CPU_LOADED_PCT = _cpu_loaded_pct()
# p95 lateness of 1 ms sleeps over this: the scheduler is held by other work. Windows' default timer
# tick is 15.6 ms, so a quiet machine reads about 15 ms; more than two ticks late is load.
SLEEP_LATE_LOADED_MS = 32.0


def _skip(reason):
    if STRICT:
        raise AssertionError("SEMLAB_E2E_STRICT: " + reason)
    raise unittest.SkipTest(reason)


def _system_times():
    """(idle, total) CPU time of the machine (Windows GetSystemTimes); None elsewhere."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    i, k, u = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
        return None

    def v(f):
        return (f.dwHighDateTime << 32) | f.dwLowDateTime
    return v(i), v(k) + v(u)


def quiet_baseline(seconds=0.5):
    """How loaded the machine is right now: the whole machine's CPU use (`cpu_pct`, NaN off Windows)
    and the p95 lateness of 1 ms sleeps (`late_p95_ms`) while this process only sleeps."""
    t0 = _system_times()
    late = []
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        a = time.perf_counter()
        time.sleep(0.001)
        late.append((time.perf_counter() - a) * 1000.0 - 1.0)
    t1 = _system_times()
    cpu = float("nan")
    if t0 and t1 and t1[1] > t0[1]:
        cpu = 100.0 * (1.0 - (t1[0] - t0[0]) / float(t1[1] - t0[1]))
    late.sort()
    p95 = late[int(0.95 * (len(late) - 1))] if late else float("nan")
    return {"cpu_pct": cpu, "late_p95_ms": p95}


def is_loaded(baseline):
    """True when a baseline does not show a quiet machine. A CPU figure that could not be read (NaN,
    off Windows) counts as loaded, as in qa's check: a miss is then not shown, never a failure."""
    return (not (baseline["cpu_pct"] <= CPU_LOADED_PCT)
            or baseline["late_p95_ms"] > SLEEP_LATE_LOADED_MS)


def check_budget(testcase, seconds, budget_s, what, baselines):
    """Within the budget passes; a miss fails only when every baseline taken around the measurement
    was quiet; a miss on a loaded machine is a budget not shown: skipped with the load named (a
    failure under SEMLAB_E2E_STRICT). Prints the measurement and the baselines either way."""
    text = "%s: %.2f s (budget %.2f s); baseline CPU %s %%, sleep lateness p95 %s ms" % (
        what, seconds, budget_s, "/".join("%.0f" % b["cpu_pct"] for b in baselines),
        "/".join("%.1f" % b["late_p95_ms"] for b in baselines))
    print("\n  " + text, end="")
    if seconds <= budget_s:
        return
    if any(is_loaded(b) for b in baselines):
        _skip("budget not shown: %s missed on a loaded machine (%s)" % (what, text))
    testcase.fail("%s missed on a quiet machine" % text)


def timed(fn, *args, **kw):
    """(result, seconds, [baseline before, baseline after])."""
    before = quiet_baseline()
    t0 = time.perf_counter()
    out = fn(*args, **kw)
    dt = time.perf_counter() - t0
    return out, dt, [before, quiet_baseline()]
