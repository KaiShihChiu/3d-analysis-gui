"""Fake jobs for `python -m semlab --demo-jobs` and for the tests: they take time the way real jobs do.

The process functions are module-level so the process pool can pickle them (Windows spawns workers).
"""
import time
from typing import Any, Tuple


def thread_work(ctx: Any, seconds: float = 5.0, fail: bool = False, step_s: float = 0.02) -> int:
    """A thread job shaped like real I/O plus vectorised numpy: short GIL-releasing steps, progress
    and a cancel check between them."""
    import numpy as np
    rng = np.random.RandomState(0)
    a = rng.random_sample(100000)
    t0 = time.perf_counter()
    steps = 0
    while True:
        elapsed = time.perf_counter() - t0
        if elapsed >= seconds:
            break
        ctx.check()
        a = np.sort(a + 1e-9)            # vectorised; numpy releases the GIL while sorting
        steps += 1
        ctx.progress(elapsed / seconds, "step %d" % steps)
        time.sleep(step_s)
    if fail:
        raise RuntimeError("demo job failed on purpose after %d steps" % steps)
    return steps


def busy_cpu(seconds: float = 3.0) -> int:
    """A process job: a pure-Python loop that holds the GIL of its own process."""
    t0 = time.perf_counter()
    n = 0
    while time.perf_counter() - t0 < seconds:
        for _ in range(2000):
            n += 1
    return n


def map_item(spec: Tuple[int, float, bool]) -> int:
    """One process map item: `(index, seconds, fail)`; returns index squared."""
    index, seconds, fail = spec
    busy_cpu(seconds)
    if fail:
        raise ValueError("item %d failed on purpose" % index)
    return index * index


def priority() -> int:
    """The priority class (Windows) or niceness (elsewhere) of the calling process."""
    import os
    import sys
    if sys.platform == "win32":
        from semlab.runtime.jobs import win_kernel32
        k32 = win_kernel32()
        return int(k32.GetPriorityClass(k32.GetCurrentProcess()))
    return os.nice(0)


def square(x: int) -> int:
    return x * x


def fail_on(x: int) -> int:
    if x < 0:
        raise ValueError("negative item %d" % x)
    return x * 10
