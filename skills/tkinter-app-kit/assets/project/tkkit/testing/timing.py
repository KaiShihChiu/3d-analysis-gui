"""A timing test on a shared machine is noisy. A rule that fails on every miss makes people loosen
the budgets; a rule that never fails hides regressions; a miss measured while something else held
the machine proves nothing either way. One rule judges every measured number:

    met        the value is within its budget (recorded when the machine was quiet)
    not shown  a miss while the machine was loaded: the test skips, nothing is recorded
               (a failure under TKKIT_STRICT=1, where nothing may skip)
    noted      a miss on a quiet machine, inside the median + 5 standard deviations of this
               measurement's own quiet readings, or with fewer than 5 of them: printed, logged,
               recorded; the test passes
    outlier    a miss beyond that limit: the test fails and the reading is not recorded, so a
               lasting regression keeps failing until its key is removed from the history on purpose
    not measured  there is no number (a stub, a missing premise): said by `not_measured`, skipped,
               counted apart and never as met

A budget check is the last statement of its test (the `budget-last` scan): a not-shown verdict
skips the test, and an assert after it would not run. `median_of` measures three times.

    out, seconds, baselines = timed(build, rows)
    check_budget(self, seconds, 1.0, "the table of 30,000 rows", baselines, key="table.build_30k")

    before = harness.idle_lateness(root)             # a Tk measurement: the idle loop is the baseline
    report = measure(...)
    after = harness.idle_lateness(root)
    check_readings(self, report["p99"] < 50, "stall while jobs run", [before, after],
                   readings=[("ui.stall_jobs.p99", report["p99"], 50.0)])

A baseline is how loaded the machine is: the whole machine's CPU use (`cpu_pct`) and the lateness
of 1 ms sleeps (`late_p95_ms`), taken with no window (`quiet_baseline`), or the lateness of an idle
Tk loop (`tk_p95_ms`, from `harness.idle_lateness`). Other programs load a shared machine in bursts
of a few seconds, and a baseline before and one after say nothing of the seconds between: a
`LoadSampler` reads, from a thread and four times a second while the measurement runs, the CPU
that other programs use (the machine's, less this process and the processes it started). Its
reading goes into the list of baselines; `timed` and `median_of` put it there themselves:

    before = harness.idle_lateness(root)
    with timing.LoadSampler() as load:
        report = measure(...)
    after = harness.idle_lateness(root)
    check_readings(self, ok, "...", [before, after, load.reading()], readings=[...])

A measurement whose worst half second had other programs over the quiet line was taken under
load: a miss is not shown, and a met value is not recorded. Quiet readings are kept per machine in
`.budget_history.json` at the project root (TKKIT_BUDGET_HISTORY names another file), 30 per key.
Every verdict, met ones too, is appended to the file TKKIT_BUDGET_LOG names; the check prints them
as BUDGET lines, so a passing timing test leaves its numbers.

Durations are printed in milliseconds below one second (`duration_text`): a 13 ms reading against
a 16 ms budget is not "0.01 s (budget 0.02 s)".

Standard library only; no window is made here.
"""
import json
import os
import sys
import threading
import time
import unittest

STRICT = os.environ.get("TKKIT_STRICT", "") not in ("", "0")


def _cpu_loaded_pct(n_cpu=None):
    """The whole machine's CPU use over which it is not quiet. One suite running beside ours is one
    busy core: on 16 logical CPUs that is 6 % of the machine, which a fixed 30 % would read as
    quiet. So: an idle floor of 8 % plus two cores' worth, and never over 30. 16 CPUs: 20.5; 8 CPUs
    or fewer: 30."""
    n = n_cpu or os.cpu_count() or 1
    return min(30.0, 8.0 + 200.0 / n)


CPU_LOADED_PCT = _cpu_loaded_pct()
# p95 lateness of 1 ms sleeps over this: the scheduler is held by other work. Windows' default timer
# tick is 15.6 ms, so a quiet machine reads about 15 ms; more than two ticks late is load.
SLEEP_LATE_LOADED_MS = 32.0
# p95 lateness of an idle Tk loop over this (a quiet machine reads about 6-7 ms)
TK_IDLE_LOADED_MS = 15.0

LOAD_SAMPLE_S = 0.25      # how often a LoadSampler reads the machine while a measurement runs
LOAD_WINDOW = 2           # samples whose mean is judged: half a second of load, not one late sample
LOAD_SAMPLE_MIN_S = 0.1   # the last, shorter interval of a measurement is a sample from this length on
LOAD_FIND_EVERY = 4       # samples between two looks for processes this one has started

OUTLIER_SD = 5.0          # a miss fails beyond the median + this many standard deviations
HISTORY_MIN = 5           # fewer quiet readings than this judge nothing: a miss is noted
HISTORY_KEEP = 30         # the last quiet readings kept per measurement
SD_FLOOR = 0.05           # of the median: readings that agree to the digit give no zero spread


def _skip(reason):
    if STRICT:
        raise AssertionError("TKKIT_STRICT: " + reason)
    print()             # unittest's "skipped '...'" then starts a line, where the check finds it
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
    """How loaded the machine is right now: the whole machine's CPU use (`cpu_pct`, NaN where it
    cannot be read) and the p95 lateness of 1 ms sleeps (`late_p95_ms`) while this process only
    sleeps."""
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


class _Machine(object):
    """What a LoadSampler reads: (idle, total, own) CPU time of the machine in seconds, `own` being
    this process and the processes it started; None where the machine cannot be read."""

    def __init__(self):
        from . import watch
        self.tree = watch.TreeCpu()
        self.calls = 0

    def __call__(self):
        times = _system_times()
        if times is None:
            return None
        if self.calls % LOAD_FIND_EVERY == 0:
            self.tree.find()
        self.calls += 1
        return times[0] / 1e7, times[1] / 1e7, self.tree.seconds()

    def close(self):
        self.tree.close()


class LoadSampler(object):
    """The load of other programs while a measurement runs, read from a thread every `every_s`
    seconds: the machine's CPU use less that of this process and the processes it started (a
    measurement on a process pool is not its own load). Cheap: one system call a sample, and a
    look at the process list once a second.

        with timing.LoadSampler() as load:
            work()
        baselines = [before, after, load.reading()]

    `reading()` (and `stop()`) give a baseline for `check_budget` and `check_readings`:
    {"during": True, "samples": n, "seconds": measured, "cpu_pct": the worst half second of other
    programs' CPU use, "cpu_mean_pct": their mean, "own_pct": this process tree's mean}. With no
    sample (a measurement shorter than a tenth of a second, a machine that cannot be read) it says
    so and is not load. `read` and `thread=False` are for tests: a `read()` returning (idle, total,
    own) and `sample()` called by hand."""

    def __init__(self, every_s=LOAD_SAMPLE_S, read=None, thread=True):
        self.every_s = float(every_s)
        self._read = read
        self._threaded = bool(thread)
        self._machine = None
        self._stop = threading.Event()
        self._last = None
        self._last_at = 0.0
        self._t0 = 0.0
        self._others, self._own = [], []
        self._result = None
        self.thread = None

    def start(self):
        if self._read is None:
            self._machine = self._read = _Machine()
        self._t0 = self._last_at = time.perf_counter()
        self._last = self._read()
        if self._threaded:
            self.thread = threading.Thread(target=self._run, name="tkkit-load-sampler", daemon=True)
            self.thread.start()
        return self

    def _run(self):
        while not self._stop.wait(self.every_s):
            self.sample()

    def sample(self):
        """Read the machine once: the interval since the last reading is one sample."""
        now = self._read()
        last, self._last, self._last_at = self._last, now, time.perf_counter()
        if now is None or last is None:
            return
        idle, total, own = (now[i] - last[i] for i in range(3))
        if total <= 0:
            return
        mine = max(0.0, 100.0 * own / total)
        busy = 100.0 * (1.0 - idle / total)
        self._others.append(min(100.0, max(0.0, busy - mine)))
        self._own.append(mine)

    def stop(self):
        """End the sampling and return the reading (the same one however often it is asked)."""
        if self._result is not None:
            return self._result
        seconds = time.perf_counter() - self._t0
        if self.thread is not None:
            self._stop.set()
            self.thread.join(5.0)
            if time.perf_counter() - self._last_at >= LOAD_SAMPLE_MIN_S:
                self.sample()               # the end of the measurement, shorter than an interval
        if self._machine is not None:
            self._machine.close()
        others, n = self._others, len(self._others)
        width = min(LOAD_WINDOW, n)
        worst = max(sum(others[i:i + width]) / width for i in range(n - width + 1)) if n else 0.0
        self._result = {"during": True, "samples": n, "seconds": round(seconds, 3), "cpu_pct": worst,
                        "cpu_mean_pct": sum(others) / n if n else 0.0,
                        "own_pct": sum(self._own) / n if n else 0.0}
        return self._result

    reading = stop

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        return False


def is_loaded(baseline):
    """True when a baseline does not show a quiet machine: CPU over the limit, sleeps late, or (a
    Tk baseline) the idle loop late. A CPU figure that could not be read (NaN) counts as loaded: a
    miss is then not shown, never a failure. A LoadSampler's reading is loaded when the worst half
    second of other programs' CPU use was over the same limit; one without a sample says nothing."""
    if baseline.get("during"):
        return baseline.get("samples", 0) > 0 and not (baseline.get("cpu_pct", float("nan")) <= CPU_LOADED_PCT)
    cpu = baseline.get("cpu_pct", float("nan"))
    if not (cpu <= CPU_LOADED_PCT):
        return True
    if baseline.get("late_p95_ms", 0.0) > SLEEP_LATE_LOADED_MS:
        return True
    return baseline.get("tk_p95_ms", 0.0) > TK_IDLE_LOADED_MS


def duration_text(seconds):
    """A duration as it is printed: milliseconds below one second ("0.42 ms", "13.1 ms", "250 ms"),
    seconds from there ("2.10 s")."""
    ms = float(seconds) * 1000.0
    if ms >= 1000.0:
        return "%.2f s" % (ms / 1000.0)
    return ("%.0f ms" if ms >= 99.95 else "%.1f ms" if ms >= 9.995 else "%.2f ms") % ms


def baseline_text(baselines):
    """'baseline CPU 12/14 % (quiet under 20.5), sleep lateness p95 6.1/7.0 ms; other programs
    during the measurement up to 34 % of the CPU (mean 12 %, 9 sample(s) in 2.30 s)'."""
    around = [b for b in baselines if not b.get("during")]
    late = ["%.1f" % b.get("tk_p95_ms", b.get("late_p95_ms", float("nan"))) for b in around]
    kind = "idle Tk loop" if any("tk_p95_ms" in b for b in around) else "sleep"
    text = "baseline CPU %s %% (quiet under %.1f), %s lateness p95 %s ms" % (
        "/".join("%.0f" % b.get("cpu_pct", float("nan")) for b in around), CPU_LOADED_PCT,
        kind, "/".join(late))
    for b in baselines:
        if not b.get("during"):
            continue
        took = duration_text(b.get("seconds", 0.0))
        if not b.get("samples"):
            text += "; other programs during the measurement: no sample (it took %s)" % took
        else:
            text += "; other programs during the measurement up to %.0f %% of the CPU (mean %.0f %%, %d sample(s) in %s)" % (
                b["cpu_pct"], b.get("cpu_mean_pct", float("nan")), b["samples"], took)
    return text


def history_path():
    """Where the quiet readings are kept: TKKIT_BUDGET_HISTORY, else `.budget_history.json` at the
    project root (git-ignored; delete it, or one key of it, to start a measurement again after a
    change that is meant to be slower)."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.environ.get("TKKIT_BUDGET_HISTORY") or os.path.join(
        os.path.dirname(os.path.dirname(here)), ".budget_history.json")


def history():
    """The quiet readings on file: {key: [value, ...]} ({} when there is none or it is unreadable)."""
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
        data = history()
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
    """The verdict of one measured number against its budget (same unit, smaller is better). `key`
    names the measurement and must not change from run to run ("ui.stall_jobs.p99"); `what` is the
    text printed and logged. Returns "met", "not shown" or "noted"; an outlier fails `testcase`
    here. Met and noted readings of a quiet machine are recorded; a not-shown one and an outlier
    are not. Every verdict goes to the BUDGET log."""
    loaded = any(is_loaded(b) for b in baselines)
    if value <= budget:
        if not loaded:
            _remember(key, value)
        budget_log(testcase, "met", what)
        return "met"
    if loaded:
        budget_log(testcase, "not shown", what)
        return "not shown"
    past = history().get(key, [])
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


def check_budget(testcase, seconds, budget_s, what, baselines, key=None):
    """One duration against its budget: within it passes; a miss on a loaded machine is a budget
    not shown (skipped with the load named; a failure under TKKIT_STRICT); a miss on a quiet
    machine is judged by `judge_reading`. Prints the measurement and the baselines either way."""
    text = "%s: %s (budget %s); %s" % (what, duration_text(seconds), duration_text(budget_s),
                                       baseline_text(baselines))
    print("\n  " + text, end="")
    if key is None:
        key = "%s: %s" % (testcase.id() if hasattr(testcase, "id") else testcase, what)
    verdict = judge_reading(testcase, key, seconds, budget_s, text, baselines)
    if verdict == "not shown":
        _skip("budget not shown: %s missed on a loaded machine (%s)" % (what, text))


def check_readings(testcase, ok, what, baselines, readings=None):
    """A budget made of several numbers (a stall report's p99 and max, say). `ok` is whether it
    was met; `readings` names the numbers as [(stable key, value, budget), ...]. Met passes. A miss
    on a loaded machine is not shown (skipped). A miss on a quiet machine: each reading goes
    through `judge_reading` (noted or an outlier); without `readings` it fails. Readings of a met
    budget on a quiet machine are recorded too, so the history holds the ordinary values. The
    verdict and the baselines are printed either way: no outcome is silent."""
    text = baseline_text(baselines)
    loaded = any(is_loaded(b) for b in baselines)
    if loaded or not readings:              # quiet with readings: judge_reading logs each number
        budget_log(testcase, "met" if ok else ("not shown" if loaded else "missed"),
                   "%s; %s" % (what, text))
    if readings and not loaded:
        verdicts = []
        for key, value, budget in readings:
            if ok and value > budget:       # a strict "<" met at the limit: nothing to judge
                value = budget
            verdicts.append(judge_reading(
                testcase, key, float(value), float(budget),
                "%s = %.4g (budget %g): %s; %s" % (key, value, budget, what, text), baselines))
        if not ok:
            print("\n  [budget noted] %s; %s (%s)" % (what, text, ", ".join(
                "%s %s" % (r[0], v) for r, v in zip(readings, verdicts))), end="")
            return
    if ok:
        print("\n  [budget met] %s; %s" % (what, text), end="")
        return
    if loaded:
        print("\n  [budget not shown] %s; %s" % (what, text), end="")
        _skip("budget not shown: %s missed on a loaded machine (%s)" % (what, text))
    testcase.fail("%s missed on a quiet machine (%s)" % (what, text))


def budget_log(testcase, verdict, text):
    """With TKKIT_BUDGET_LOG set (the check sets it), append one verdict to that file as
    `<test id> [<verdict>] <text>`; the check prints each as a BUDGET line."""
    path = os.environ.get("TKKIT_BUDGET_LOG")
    if not path:
        return
    try:
        name = testcase.id() if hasattr(testcase, "id") else str(testcase)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("%s [%s] %s\n" % (name, verdict, text.replace("\n", " ")))
    except OSError:
        pass


def parse_budget_line(line):
    """A line of the BUDGET log as {"test", "verdict", "text"}; None when it is not one."""
    line = line.strip()
    if line.startswith("BUDGET "):
        line = line[7:]
    a, b = line.find(" ["), line.find("] ")
    if a < 1 or b < a:
        return None
    return {"test": line[:a], "verdict": line[a + 2:b], "text": line[b + 2:]}


def timed(fn, *args, **kw):
    """(result, seconds, [baseline before, baseline after, the load during]) of one call."""
    before = quiet_baseline()
    with LoadSampler() as load:
        t0 = time.perf_counter()
        out = fn(*args, **kw)
        dt = time.perf_counter() - t0
    return out, dt, [before, quiet_baseline(), load.reading()]


def median_of(fn, *args, **kw):
    """One sample is not a measurement: a collector pass or a first-use cache decides it. Calls
    `fn(*args, **kw)` `repeat` times (keyword `repeat`, default 3), with a garbage collection
    before each call so none lands inside one, and returns (last result, median seconds,
    [baseline before, baseline after, the load during], [every sample in seconds]). Every sample is
    printed, so the spread is in the output beside the verdict."""
    import gc
    repeat = max(1, int(kw.pop("repeat", 3)))
    before = quiet_baseline()
    samples, out = [], None
    with LoadSampler() as load:
        for _ in range(repeat):
            gc.collect()
            t0 = time.perf_counter()
            out = fn(*args, **kw)
            samples.append(time.perf_counter() - t0)
    v = sorted(samples)
    n = len(v)
    median = v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])
    print("\n  %d sample(s): %s; median %s" % (n, ", ".join(duration_text(s) for s in samples),
                                              duration_text(median)), end="")
    return out, median, [before, quiet_baseline(), load.reading()], samples


def not_measured(testcase, what, why):
    """A budget whose number does not exist yet (the feature is a stub, the machine lacks what the
    measurement needs) is not met and not missed: it is not measured, and must never be counted
    green. This logs the verdict "not measured" (the check prints the BUDGET line and counts it;
    the report shows it apart from the met ones) and skips the test with the reason; under
    TKKIT_STRICT=1 it fails."""
    text = "%s: not measured (%s)" % (what, why)
    print("\n  [budget not measured] " + text, end="")
    budget_log(testcase, "not measured", text)
    _skip("budget not measured: " + text)
