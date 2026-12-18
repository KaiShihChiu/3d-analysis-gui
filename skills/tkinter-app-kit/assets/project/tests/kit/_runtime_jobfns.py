"""Functions the runtime tests run in the process pool (not a test module).

A process job's function is sent to another process by name, so it must be a top-level function of
an importable module: these are the ones of tests/kit/test_runtime_jobs.py.
"""
import os
import time


def square(x):
    """x * x, computed in a pool worker."""
    return x * x


def pid_and_sum(values):
    """(the worker's process id, the sum of `values`): shows the work ran in another process."""
    return os.getpid(), sum(values)


def fail(message):
    """Raise ValueError(message) in the pool worker."""
    raise ValueError(message)


def square_or_fail(x):
    """x * x, but ValueError for x == 3 (one item of a map that fails)."""
    if x == 3:
        raise ValueError("item three")
    return x * x


def environment(names):
    """name -> value of the named environment variables in the pool worker (None when not set)."""
    return dict((name, os.environ.get(name)) for name in names)


def slow_square(x):
    """x * x after 50 ms (a map slow enough to be cancelled half way)."""
    time.sleep(0.05)
    return x * x
