"""Work done on the Tk thread freezes the window; this package is how work leaves it and comes back.

    from tkkit.runtime import JobManager, StallMonitor, call_in_tk

    JobManager      thread jobs and process jobs, latest-wins keys, cancel, progress, a polled
                    result queue with a time budget (tkkit.runtime.jobs)
    StallMonitor    how long the Tk thread was held, as the lateness of a repeating timer
                    (tkkit.runtime.stall)
    call_in_tk      the only door from another thread into the Tk thread (tkkit.runtime.tkthread)
    background      windows that are painted but never shown (tkkit.runtime.background)
    Debouncer       named one-shot timers that always release; Throttle for continuous gestures
                    (tkkit.runtime.debounce)
    WriteLedger     what a cancelled background writer really wrote (tkkit.runtime.ledger)
    errors          a recorder for exceptions in Tk callbacks (tkkit.runtime.errors: record(root))

Names are loaded on first use, so importing the package costs nothing.
"""

_NAMES = {
    "JobManager": "jobs", "Job": "jobs", "JobContext": "jobs", "Cancelled": "jobs",
    "QUEUED": "jobs", "RUNNING": "jobs", "DONE": "jobs", "ERROR": "jobs", "CANCELLED": "jobs",
    "fast_switch_interval": "jobs",
    "StallMonitor": "stall", "StallReport": "stall", "percentile": "stall",
    "call_in_tk": "tkthread", "install": "tkthread", "uninstall": "tkthread", "drain": "tkthread",
    "keep": "tkthread", "release": "tkthread",
    "make_background": "background", "follow": "background", "in_background": "background",
    "is_background": "background",
    "Debouncer": "debounce", "Throttle": "debounce",
    "WriteLedger": "ledger",
    "CallbackErrors": "errors",
}

__all__ = sorted(_NAMES)


def __getattr__(name):
    module = _NAMES.get(name)
    if module is None:
        raise AttributeError("module 'tkkit.runtime' has no attribute %r" % name)
    import importlib
    value = getattr(importlib.import_module("tkkit.runtime." + module), name)
    globals()[name] = value
    return value
