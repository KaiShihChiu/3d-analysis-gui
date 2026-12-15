"""StallMonitor: how long the Tk thread was busy, measured as the lateness of a repeating timer.

`schedule` is `widget.after`. Every `interval_ms` the monitor asks to be called again and records how
late the call arrived. A late tick means the thread that runs the timers was busy (a callback, a
redraw, a held GIL). No tkinter import: any `after`-like function works, which is how the tests drive it.
"""
import math
import time
from typing import Any, Callable, Dict, List, Optional, Tuple


def percentile(sorted_values: List[float], q: float) -> float:
    """Nearest-rank percentile of an ascending list; 0.0 when it is empty."""
    n = len(sorted_values)
    if n == 0:
        return 0.0
    rank = int(math.ceil(q / 100.0 * n))
    return float(sorted_values[min(n - 1, max(0, rank - 1))])


class StallMonitor:
    def __init__(self, schedule: Callable[[int, Callable[[], None]], Any], interval_ms: int = 10,
                 cancel: Optional[Callable[[Any], None]] = None) -> None:
        """`cancel` (optional, e.g. `widget.after_cancel`) lets `stop` drop the pending tick, so none
        fires into a window destroyed after the monitor stopped."""
        self._schedule = schedule
        self._cancel = cancel
        self.interval_ms = max(1, int(interval_ms))
        self._late = []          # type: List[float]
        self._due = []           # type: List[float]
        self._running = False
        self._gen = 0
        self._expected = 0.0
        self._pending = None     # type: Any

    @property
    def running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._gen += 1
        self._arm(self._gen)

    def stop(self) -> None:
        self._running = False
        self._gen += 1
        if self._cancel is not None and self._pending is not None:
            try:
                self._cancel(self._pending)
            except Exception:  # noqa: BLE001 - the window may already be gone
                pass
        self._pending = None

    def reset(self) -> None:
        self._late = []
        self._due = []

    def _arm(self, gen: int) -> None:
        self._expected = time.perf_counter() + self.interval_ms / 1000.0
        self._pending = self._schedule(self.interval_ms, lambda: self._tick(gen))

    def _tick(self, gen: int) -> None:
        self._pending = None
        if not self._running or gen != self._gen:
            return
        late_ms = (time.perf_counter() - self._expected) * 1000.0
        self._late.append(late_ms if late_ms > 0.0 else 0.0)
        self._due.append(self._expected)
        self._arm(gen)

    def samples(self) -> List[float]:
        return list(self._late)

    def timed_samples(self) -> List[Tuple[float, float]]:
        """(due time in perf_counter seconds, lateness in ms) of each tick: which gap fell when."""
        return list(zip(self._due, self._late))

    def report_of(self, late: List[float]) -> Dict[str, float]:
        """`report` over a chosen part of the samples (say, the ticks outside tab switches)."""
        saved = self._late
        try:
            self._late = list(late)
            return self.report()
        finally:
            self._late = saved

    def report(self) -> Dict[str, float]:
        """n, max_ms, p50_ms, p95_ms, p99_ms, over_50ms, over_100ms over the ticks since start/reset."""
        s = sorted(self._late)
        return {
            "n": float(len(s)),
            "max_ms": float(s[-1]) if s else 0.0,
            "p50_ms": percentile(s, 50),
            "p95_ms": percentile(s, 95),
            "p99_ms": percentile(s, 99),
            "over_50ms": float(sum(1 for v in s if v > 50.0)),
            "over_100ms": float(sum(1 for v in s if v > 100.0)),
        }

    @staticmethod
    def format_report(rep: Dict[str, float]) -> str:
        return ("stall report: n=%d  p50=%.1f ms  p95=%.1f ms  p99=%.1f ms  max=%.1f ms  "
                ">50ms=%d  >100ms=%d" % (rep["n"], rep["p50_ms"], rep["p95_ms"], rep["p99_ms"],
                                         rep["max_ms"], rep["over_50ms"], rep["over_100ms"]))
