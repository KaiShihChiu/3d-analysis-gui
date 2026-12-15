"""A Tk interpreter dies on the thread that made it.

Tcl aborts the whole process ("Tcl_AsyncDelete: async handler deleted by the wrong thread") when
an interpreter is deleted from another thread than the one that created it. Python deletes the
interpreter (the `_tkinter` app object behind `root.tk`) when its last reference goes. After a
root is destroyed, that last reference often sits in a garbage cycle (a widget whose bound method
is stored on itself, a chart's photo list, a tab and its callbacks), and the cyclic collector runs
in whatever thread happens to allocate when its threshold is reached: a job thread, the job
dispatcher, the window watcher of the checks. Found in W3-ui-flow: the role's check died that way
after tests/ui/test_background.py, whose chart cycle was collected by the next test's watcher.

`keep(root)` holds a reference to the interpreter of every root this process makes, so no cycle
ever holds its last one. `release()`, called on the thread that made roots, collects garbage there
and lets go of each interpreter that nothing else holds any more: it is then deleted at once, on
the right thread. What is still kept is let go at interpreter exit, on the main thread.
"""
import gc
import sys
import threading

_kept = []          # [(thread ident, tkapp)]
_lock = threading.Lock()


def keep(root):
    """Hold the interpreter of `root` (a tkinter.Tk) until `release` finds it free on its own thread.
    Call it on the thread that made the root, right after making it. Returns the root."""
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
            else:
                keep_list.append((ident, app))
        _kept[:] = keep_list
        app = None
    return freed


def kept_count():
    with _lock:
        return len(_kept)
