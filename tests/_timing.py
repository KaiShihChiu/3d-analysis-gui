"""The shared budget check of the package tests (inbox E-38, E-132; rule R-1).

A timing budget passes within the budget and is skipped as "budget not shown" when the machine was
loaded while it was measured (a failure under SEMLAB_E2E_STRICT, where nothing may skip). A miss on
a quiet machine fails only when it is an outlier (the owner, 2026-12-17: "if a delay has not reached
the median +- 5 standard deviations there is no need to work on it for now; do the features
first"): beyond the median + 5 standard deviations of the quiet readings recorded for the same
measurement. Inside that it is "noted": printed, logged as a BUDGET line, and the test passes
(`judge_reading`). No window is made: the baseline is the machine's CPU use and the lateness of 1 ms
sleeps. The functions are the ones qa built in tests/e2e/_support.py; main keeps this copy where the
tests of every package can import it:

    from tests._timing import quiet_baseline, check_budget, timed

    out, seconds, baselines = timed(build, df)
    check_budget(self, seconds, 1.0, "the STR table of 30,000 rows", baselines)

Standard library only.
"""
import json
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


def check_budget(testcase, seconds, budget_s, what, baselines, key=None):
    """Within the budget passes; a miss on a loaded machine is a budget not shown: skipped with the
    load named (a failure under SEMLAB_E2E_STRICT); a miss on a quiet machine is judged by
    `judge_reading`: noted inside the median + 5 standard deviations of the measurement's own quiet
    readings, a failure beyond. Prints the measurement and the baselines either way."""
    text = "%s: %.2f s (budget %.2f s); baseline CPU %s %%, sleep lateness p95 %s ms" % (
        what, seconds, budget_s, "/".join("%.0f" % b["cpu_pct"] for b in baselines),
        "/".join("%.1f" % b["late_p95_ms"] for b in baselines))
    print("\n  " + text, end="")
    if key is None:
        key = "%s: %s" % (testcase.id() if hasattr(testcase, "id") else testcase, what)
    verdict = judge_reading(testcase, key, seconds, budget_s, text, baselines)
    if verdict == "not shown":
        _skip("budget not shown: %s missed on a loaded machine (%s)" % (what, text))


OUTLIER_SD = 5.0          # the owner's number
HISTORY_MIN = 5           # fewer quiet readings than this judge nothing: a miss is noted
HISTORY_KEEP = 30         # the last quiet readings kept per measurement
SD_FLOOR = 0.05           # of the median: readings that agree to the digit give no zero spread


def history_path():
    """Where the quiet readings are kept: SEMLAB_BUDGET_HISTORY, else `.budget_history.json` at the
    repository's root (git-ignored; delete it, or one key of it, to start a measurement again after
    a change that is meant to be slower)."""
    return os.environ.get("SEMLAB_BUDGET_HISTORY") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".budget_history.json")


def _history():
    try:
        with open(history_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _remember(key, value):
    """Append one quiet reading. Another process may write at the same time, so the file is read
    again and replaced whole; an error loses the reading, never the test."""
    try:
        data = _history()
        data[key] = (list(data.get(key, [])) + [float(value)])[-HISTORY_KEEP:]
        tmp = "%s.%d.tmp" % (history_path(), os.getpid())
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=0, sort_keys=True)
        os.replace(tmp, history_path())
    except OSError:
        pass


def outlier_limit(readings):
    """median + 5 standard deviations of the readings (None with fewer than HISTORY_MIN)."""
    v = sorted(float(x) for x in readings)
    n = len(v)
    if n < HISTORY_MIN:
        return None
    median = v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])
    mean = sum(v) / n
    sd = (sum((x - mean) ** 2 for x in v) / (n - 1)) ** 0.5
    return median + OUTLIER_SD * max(sd, SD_FLOOR * abs(median))


def judge_reading(testcase, key, value, budget, what, baselines):
    """The verdict of one measured number against its budget (both in the same unit, smaller is
    better), by the owner's rule of 2026-12-17. `key` names the measurement and must not change
    from run to run ("ui.stall_real_jobs.p99"). `what` is the text printed and logged.

    - "met": value <= budget. Recorded when the machine was quiet.
    - "not shown": a miss while any baseline was loaded. Not recorded; the caller skips or goes on.
    - "noted": a miss on a quiet machine inside the median + 5 sd of the quiet readings recorded
      for this key, or with fewer than HISTORY_MIN of them. Recorded. The test passes.
    - an outlier (beyond that limit) fails the test here and is not recorded, so a lasting
      regression keeps failing until somebody removes the key from the history on purpose.
    Returns the verdict word; every verdict goes to the BUDGET log."""
    loaded = any(is_loaded(b) for b in baselines)
    if value <= budget:
        if not loaded:
            _remember(key, value)
        budget_log(testcase, "met", what)
        return "met"
    if loaded:
        budget_log(testcase, "not shown", what)
        return "not shown"
    past = _history().get(key, [])
    limit = outlier_limit(past)
    if limit is None or value <= limit:
        _remember(key, value)
        more = ("%d quiet readings so far, %d needed to judge" % (len(past), HISTORY_MIN)
                if limit is None else "outlier limit %.4g from %d quiet readings" % (limit, len(past)))
        budget_log(testcase, "noted", "%s; over the budget, inside median + 5 sd (%s)" % (what, more))
        print("\n  noted, not failed: %s (%s)" % (key, more), end="")
        return "noted"
    budget_log(testcase, "outlier", "%s; beyond median + 5 sd (limit %.4g from %d quiet readings)"
               % (what, limit, len(past)))
    testcase.fail("%s missed on a quiet machine and is an outlier: beyond median + 5 sd of its own "
                  "%d quiet readings (limit %.4g)" % (what, len(past), limit))


def budget_log(testcase, verdict, text):
    """With SEMLAB_BUDGET_LOG set (the role checks set it, checks/_common.py), every verdict of a budget is
    appended to that file, met ones too, and the check prints them as BUDGET lines: a passing timing test
    leaves its numbers (qa's request after W6-qa-after-scope; tests/ui/helpers.py does the same for its
    own budgets)."""
    path = os.environ.get("SEMLAB_BUDGET_LOG")
    if not path:
        return
    try:
        name = testcase.id() if hasattr(testcase, "id") else str(testcase)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("%s [%s] %s\n" % (name, verdict, text))
    except OSError:
        pass


def timed(fn, *args, **kw):
    """(result, seconds, [baseline before, baseline after])."""
    before = quiet_baseline()
    t0 = time.perf_counter()
    out = fn(*args, **kw)
    dt = time.perf_counter() - t0
    return out, dt, [before, quiet_baseline()]
