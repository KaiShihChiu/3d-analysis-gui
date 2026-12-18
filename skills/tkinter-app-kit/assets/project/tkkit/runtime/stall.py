"""A window that freezes for a moment is felt by its user but leaves no number behind, so nobody can
say whether a change made it better or worse. A StallMonitor measures every freeze of the Tk thread.

    monitor = StallMonitor(root, interval_ms=5)
    monitor.start()
    ...                                  # the session, a test's walk through the tabs
    report = monitor.stop()
    print(report)                        # stall report: n=812  p50=0.4 ms  p95=6.1 ms  ...
    assert report.ok()                   # p99 under 50 ms and nothing over 100 ms

Every `interval_ms` the monitor asks the root to call it again and records how late the call
arrived. A late tick means the thread that runs the timers was busy: a callback, a redraw, a wait
for the GIL behind a worker thread. The report gives the percentiles of that lateness, how many
ticks were over 50 and over 100 ms, and the worst ticks with the time they fell at, so a stall can
be matched to what the program did then.

The first argument is a Tk widget (its `after` and `after_cancel` are used) or any function
`schedule(ms, fn)`; no tkinter is imported here, which is how a test drives the monitor with a
clock of its own.
"""
import math
import time

__all__ = ["StallMonitor", "StallReport", "percentile", "P99_BUDGET_MS", "MAX_BUDGET_MS", "WORST_KEPT"]

P99_BUDGET_MS = 50.0       # the Tk thread's budget: p99 of the stalls under this
MAX_BUDGET_MS = 100.0      # and no stall over this
WORST_KEPT = 5             # the report names this many of the latest ticks


def percentile(sorted_values, q):
    """Nearest-rank percentile `q` (0..100) of an ascending list; 0.0 when it is empty."""
    n = len(sorted_values)
    if n == 0:
        return 0.0
    rank = int(math.ceil(q / 100.0 * n))
    return float(sorted_values[min(n - 1, max(0, rank - 1))])


class StallReport(object):
    """The lateness of a monitor's ticks, in milliseconds: `n` ticks, `p50`, `p95`, `p99`, `max`,
    the counts `over_50` and `over_100`, and `worst`: the latest ticks as (seconds since the
    monitor started, lateness in ms), the worst first. A plain value: it does not change after it
    was made."""

    __slots__ = ("n", "p50", "p95", "p99", "max", "over_50", "over_100", "worst")

    def __init__(self, late_ms=(), timed=()):
        s = sorted(float(v) for v in late_ms)
        self.n = len(s)
        self.p50 = percentile(s, 50)
        self.p95 = percentile(s, 95)
        self.p99 = percentile(s, 99)
        self.max = float(s[-1]) if s else 0.0
        self.over_50 = sum(1 for v in s if v > 50.0)
        self.over_100 = sum(1 for v in s if v > 100.0)
        ranked = sorted(((float(late), float(at)) for at, late in timed), reverse=True)
        self.worst = [(at, late) for late, at in ranked[:WORST_KEPT] if late > 0.0]

    def ok(self, p99_ms=P99_BUDGET_MS, max_ms=MAX_BUDGET_MS):
        """Whether the Tk thread kept its budget: p99 under `p99_ms` and no tick over `max_ms`."""
        return self.p99 < p99_ms and self.max <= max_ms

    def as_dict(self):
        """The report as plain data (for a log, a JSON file, an HTML report)."""
        return {"n": self.n, "p50": self.p50, "p95": self.p95, "p99": self.p99, "max": self.max,
                "over_50": self.over_50, "over_100": self.over_100,
                "worst": [list(pair) for pair in self.worst]}

    def __str__(self):
        text = ("stall report: n=%d  p50=%.1f ms  p95=%.1f ms  p99=%.1f ms  max=%.1f ms  "
                ">50ms=%d  >100ms=%d" % (self.n, self.p50, self.p95, self.p99, self.max,
                                         self.over_50, self.over_100))
        if self.worst and self.worst[0][1] > 50.0:
            text += "  worst: " + ", ".join("%.1f ms at %.2f s" % (late, at) for at, late in self.worst
                                           if late > 50.0)
        return text

    def __repr__(self):
        return "<StallReport %s>" % str(self)[len("stall report: "):]


class StallMonitor(object):
    """How long the Tk thread was held, measured as the lateness of a repeating timer.

    Guarantees: it costs one short callback per interval; `stop` drops its pending tick, so none
    fires into a window destroyed afterwards; a tick of an older start never counts after a
    restart.

    `root`: a Tk widget, or a function `schedule(ms, fn)` returning an id (then `cancel` is the
    function that drops such an id, or None). `clock` is the time source in seconds (a test gives
    its own).
    """

    def __init__(self, root, interval_ms=5, cancel=None, clock=None):
        if hasattr(root, "after"):
            self._schedule = root.after
            self._cancel = cancel if cancel is not None else root.after_cancel
        else:
            self._schedule = root
            self._cancel = cancel
        self._clock = clock or time.perf_counter
        self.interval_ms = max(1, int(interval_ms))
        self._late = []
        self._due = []
        self._running = False
        self._gen = 0
        self._expected = 0.0
        self._pending = None
        self._t0 = self._clock()

    @property
    def running(self):
        """True between `start` and `stop`."""
        return self._running

    def start(self):
        """Begin measuring (the ticks of an earlier run stay until `reset`). Twice does nothing."""
        if self._running:
            return
        self._running = True
        self._gen += 1
        if not self._late:
            self._t0 = self._clock()
        self._arm(self._gen)

    def stop(self):
        """Stop measuring, drop the pending tick and return the StallReport of the ticks so far."""
        self._running = False
        self._gen += 1
        pending, self._pending = self._pending, None
        if self._cancel is not None and pending is not None:
            try:
                self._cancel(pending)
            except Exception:  # noqa: BLE001 - the window may already be gone
                pass
        return self.report()

    def reset(self):
        """Forget the ticks recorded so far (measuring goes on if it was running)."""
        self._late = []
        self._due = []
        self._t0 = self._clock()

    def _arm(self, gen):
        self._expected = self._clock() + self.interval_ms / 1000.0
        self._pending = self._schedule(self.interval_ms, lambda: self._tick(gen))

    def _tick(self, gen):
        if not self._running or gen != self._gen:
            return
        self._pending = None
        late_ms = (self._clock() - self._expected) * 1000.0
        self._late.append(late_ms if late_ms > 0.0 else 0.0)
        self._due.append(self._expected - self._t0)
        self._arm(gen)

    def samples(self):
        """The lateness of every tick in ms, in the order they arrived."""
        return list(self._late)

    def timed_samples(self):
        """(seconds since the monitor started at which the tick was due, lateness in ms) of each
        tick: which stall fell when."""
        return list(zip(self._due, self._late))

    def report(self, late_ms=None):
        """The StallReport of the ticks so far, or of a chosen part of the samples (say, the ticks
        outside tab switches) when `late_ms` is given."""
        if late_ms is not None:
            return StallReport(late_ms)
        return StallReport(self._late, zip(self._due, self._late))
