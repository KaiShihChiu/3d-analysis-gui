"""Two ways a worker thread crashes a Tk program: it calls a widget directly, or the garbage collector
deletes a Tk interpreter from it. `call_in_tk` is the only door into the Tk thread; `keep` and
`release` make sure an interpreter is deleted on the thread that made it.

**Calling in.** Tk is not thread safe: a widget method called from a worker thread corrupts the
interpreter or raises "main thread is not in main loop". `call_in_tk(root, fn, *args)` may be called
from any thread; it only appends to a queue. The Tk thread empties the queue from an `after` loop
started by `install(root)` (the application shell and `JobManager(root)` both install it), a few
calls per turn inside a time budget, so a flood of calls never stalls the window.

**Deleting.** Tcl aborts the whole process ("Tcl_AsyncDelete: async handler deleted by the wrong
thread") when an interpreter is deleted from another thread than the one that created it. Python
deletes the interpreter when its last reference goes, and after a root is destroyed that last
reference often sits in a garbage cycle, which the cyclic collector frees in whatever thread happens
to allocate: a job thread, a watcher. `keep(root)` holds a reference to the interpreter of every
root, so no cycle ever holds the last one; `release()`, called on the thread that made the roots,
collects garbage there and lets go of each interpreter nothing else holds: it is then deleted at
once, on the right thread.
"""
import gc
import queue
import sys
import threading
import time

DRAIN_MS = 15            # how often the Tk thread looks at the queue
DRAIN_BUDGET_MS = 4.0    # the most one look may take

_kept = []               # [(thread ident, tkapp)]
_lock = threading.Lock()
_queues = {}             # id(tkapp) -> _Calls


class _Calls(object):
    # no reference to the root here: the registry must not keep a closed window alive
    __slots__ = ("queue", "after_id", "installed", "errors")

    def __init__(self):
        self.queue = queue.Queue()
        self.after_id = None
        self.installed = False
        self.errors = []


def _calls_of(root, make=True):
    key = id(root.tk)
    with _lock:
        calls = _queues.get(key)
        if calls is None and make:
            calls = _queues[key] = _Calls()
        return calls


def install(root):
    """Start emptying `call_in_tk`'s queue of `root` from the Tk thread. Call it on the thread that
    made the root; calling it again does nothing. Returns the root."""
    calls = _calls_of(root)
    if calls.installed:
        return root
    calls.installed = True

    def turn():
        calls.after_id = None
        if not calls.installed:
            return
        drain(root)
        try:
            calls.after_id = root.after(DRAIN_MS, turn)
        except Exception:  # noqa: BLE001 - the window is gone
            calls.installed = False
    calls.after_id = root.after(DRAIN_MS, turn)
    return root


def uninstall(root):
    """Stop the loop `install` started and forget the queue (the shell's close does this)."""
    calls = _calls_of(root, make=False)
    if calls is None:
        return
    calls.installed = False
    if calls.after_id is not None:
        try:
            root.after_cancel(calls.after_id)
        except Exception:  # noqa: BLE001
            pass
        calls.after_id = None
    with _lock:
        _queues.pop(id(root.tk), None)


def call_in_tk(root, fn, *args):
    """Have the Tk thread call `fn(*args)` soon. Safe from any thread, never blocks, never touches
    Tk here. The call runs within about 15 ms once `install(root)` (or a JobManager or shell on that
    root) is in place; before that it waits in the queue. An exception of `fn` is written to stderr
    and kept in `call_errors(root)`; it never stops the loop."""
    _calls_of(root).queue.put((fn, args))


def drain(root, budget_ms=DRAIN_BUDGET_MS):
    """Run the calls waiting for `root`, on the Tk thread, until the queue is empty or the budget is
    spent. Returns how many ran. `JobManager.poll` and the installed loop call it."""
    calls = _calls_of(root, make=False)
    if calls is None:
        return 0
    deadline = time.perf_counter() + budget_ms / 1000.0
    n = 0
    while True:
        try:
            fn, args = calls.queue.get_nowait()
        except queue.Empty:
            break
        n += 1
        try:
            fn(*args)
        except Exception as exc:  # noqa: BLE001 - one call must not stop the others
            import traceback
            text = traceback.format_exc()
            calls.errors.append(text)
            sys.stderr.write("tkkit: call_in_tk %r failed: %s\n%s" % (fn, exc, text))
        if time.perf_counter() >= deadline:
            break
    return n


def pending_calls(root):
    """How many calls wait in `root`'s queue (approximate)."""
    calls = _calls_of(root, make=False)
    return 0 if calls is None else calls.queue.qsize()


def call_errors(root):
    """The traceback texts of the calls that raised, oldest first."""
    calls = _calls_of(root, make=False)
    return [] if calls is None else list(calls.errors)


def keep(root):
    """Hold the interpreter of `root` until `release` finds it free on its own thread. Call it on
    the thread that made the root, right after making it. Returns the root."""
    app = getattr(root, "tk", None)
    if app is None:
        return root
    me = threading.get_ident()
    with _lock:
        if not any(a is app for _, a in _kept):
            _kept.append((me, app))
    return root


def release():
    """On this thread: collect garbage, then drop every kept interpreter made here that nothing else
    references (it is deleted now, here). Returns how many were let go."""
    me = threading.get_ident()
    gc.collect()
    freed = 0
    with _lock:
        keep_list = []
        for ident, app in _kept:
            # three references: the list's tuple, the loop name `app` and getrefcount's argument
            if ident == me and sys.getrefcount(app) <= 3:
                freed += 1
                _queues.pop(id(app), None)
            else:
                keep_list.append((ident, app))
        _kept[:] = keep_list
        app = None
    return freed


def kept_count():
    """How many interpreters are held now (a test reads it to see that closed windows are let go)."""
    with _lock:
        return len(_kept)
