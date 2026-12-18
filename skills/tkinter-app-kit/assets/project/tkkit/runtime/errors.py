"""An exception in a Tk callback is printed by Tk and lost: the window goes on, the test that
caused it passes. A recorder keeps every one, so the application can show it and a test can fail.

    from tkkit.runtime import errors
    rec = errors.record(root)            # installs root.report_callback_exception
    ...
    assert rec.errors == []              # every window test, at its end

Each entry names the callback that raised (the first function of the traceback outside tkinter, or,
when the callback failed before its first line - a lambda called with an argument it does not take -
the wrapped function with its file and line) and holds the traceback text. Errors that do not come
through Tk (a bus subscriber, a job callback) are added with `add(where, exc)`, so one list answers
"did anything fail in this window". A reporter that was installed on the root before (a test
harness with a list of its own) is still called for every exception.

A bound callback takes `event=None`: Tk passes an event to a binding, other code calls the same
function with none.
"""
import os
import sys
import traceback

ATTR = "_tkkit_errors"


class CallbackErrors(object):
    """The exceptions raised in the Tk callbacks of one root, oldest first.

    Guarantee: an exception in a binding, an `after` callback or a widget command is never lost;
    it is in `errors`, on stderr, and passed to `on_error(text, exc)` when one is given.
    """

    def __init__(self, root, on_error=None, stream=None):
        self.errors = []
        self.on_error = on_error
        self.stream = stream             # where each error is written; None: sys.stderr
        self._root = root
        self._before = getattr(root, "report_callback_exception", None)
        # a reporter somebody installed on this root before (a test harness that keeps its own
        # list) still hears every exception; Tk's own default, which only prints, is not called
        mine = getattr(root, "__dict__", {}).get("report_callback_exception")
        self._chain = mine if callable(mine) else None
        self._recorder_before = getattr(root, ATTR, None)
        root.report_callback_exception = self._report
        setattr(root, ATTR, self)

    def _report(self, exc_type, exc, tb):
        all_frames = [fr for fr, _line in traceback.walk_tb(tb)]
        frames = [fr for fr in all_frames if not _in_tkinter(fr.f_code.co_filename)]
        name = frames[0].f_code.co_name if frames else "?"
        if not frames:
            # it failed before its first line (a lambda called with an argument it does not take):
            # the function tkinter was about to call names it, with its file and line. Innermost
            # first: `after` wraps the callback once more than a binding does.
            for fr in reversed(all_frames):
                fn = fr.f_locals.get("func")
                if fn is None:
                    fn = getattr(fr.f_locals.get("self"), "func", None)
                code = getattr(fn, "__code__", None)
                if fn is None or (code is not None and _in_tkinter(code.co_filename)):
                    continue
                name = getattr(fn, "__qualname__", repr(fn))
                if code is not None:
                    name += " (%s:%d)" % (code.co_filename, code.co_firstlineno)
                break
        text = "Tk callback %s: %s" % (name, "".join(traceback.format_exception(exc_type, exc, tb)))
        self._keep(text, exc, quiet=self._chain is not None)
        if self._chain is not None:
            try:
                self._chain(exc_type, exc, tb)
            except Exception:  # noqa: BLE001 - the recorder must not raise into Tk
                pass

    def add(self, where, exc, text=None):
        """Record an error that did not come through Tk (`where` names its source). `text`
        defaults to the traceback of the exception being handled."""
        if text is None:
            text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        self._keep("%s: %s" % (where, text), exc)

    def _keep(self, text, exc, quiet=False):
        self.errors.append(text)
        if not quiet:                    # the earlier reporter writes it: once is enough
            (self.stream or sys.stderr).write("tkkit: %s\n" % text.rstrip())
        if self.on_error is not None:
            try:
                self.on_error(text, exc)
            except Exception:  # noqa: BLE001 - the recorder must not raise into Tk
                pass

    def clear(self):
        """Forget what was recorded (a test that raised on purpose)."""
        del self.errors[:]

    def uninstall(self):
        """Give the root its former reporter back and let go of it."""
        root, self._root = self._root, None
        if root is None:
            return
        try:
            if self._before is not None:
                root.report_callback_exception = self._before
            if getattr(root, ATTR, None) is self:
                if self._recorder_before is not None:
                    setattr(root, ATTR, self._recorder_before)     # the recorder it stood over
                else:
                    delattr(root, ATTR)
        except Exception:  # noqa: BLE001 - the root is gone
            pass
        self._before = self._recorder_before = self._chain = None
        self.on_error = None


def _in_tkinter(filename):
    """Whether a source file belongs to the tkinter package itself (by its folder, not by the word:
    a project may well have "tkinter" in its own path)."""
    global _TKINTER_DIR
    if _TKINTER_DIR is None:
        import tkinter
        _TKINTER_DIR = os.path.normcase(os.path.dirname(os.path.abspath(tkinter.__file__))) + os.sep
    return os.path.normcase(os.path.abspath(filename)).startswith(_TKINTER_DIR)


_TKINTER_DIR = None


def record(root, on_error=None, stream=None):
    """The recorder of `root`, installed on first call (one per root). Returns it. `on_error` and
    `stream`, when given, replace those of a recorder that is already there."""
    rec = getattr(root, ATTR, None)
    if rec is None:
        rec = CallbackErrors(root, on_error=on_error, stream=stream)
    else:
        if on_error is not None:
            rec.on_error = on_error
        if stream is not None:
            rec.stream = stream
    return rec


def errors_of(root):
    """The recorded error texts of `root` ([] when no recorder is installed)."""
    rec = getattr(root, ATTR, None)
    return [] if rec is None else list(rec.errors)
