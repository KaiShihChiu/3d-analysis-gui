"""What runs off the Tk thread: top-level functions of plain data, no tkinter.

    loading     read a folder into a store (thread job)
    drawing     the arrays of the Explore charts (thread job)
    fitting     the plan of a fit (thread job); its blocks and its solve run in the process pool
    hostile     the worst data the window must stand, made in memory (thread job)

A thread job takes the job's context first: `ctx.check()` stops it when it is cancelled or
superseded, `ctx.progress(fraction, text)` says how far it is.
"""
import time

HOLD_MAX_S = 120.0          # a held job goes on by itself after this long


def wait_released(ctx, hold):
    """Stay here until `hold` (a threading.Event, or None for no hold) is set: how a test or a walk
    keeps a job in its running state for as long as it looks at the window. The job still stops
    when it is cancelled or superseded, and never waits longer than HOLD_MAX_S."""
    if hold is None:
        return
    end = time.monotonic() + HOLD_MAX_S
    while not hold.wait(0.02):
        ctx.check()
        if time.monotonic() > end:
            return
