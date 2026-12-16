"""Errors of semlab.data. str(e) of a DataError is a message fit to show the user."""


class DataError(Exception):
    """Base of every error semlab.data raises on purpose."""


class SemCsvError(DataError):
    """Not a usable SEM csv (the message says which required column is missing)."""


class TemCsvError(DataError):
    """The TEM mapping does not fit the file."""


class WorkspaceError(DataError):
    """Database missing, locked beyond the timeout, or an id that does not exist."""


class AlignmentError(DataError):
    """Bad arguments to the alignment functions."""


class ConditionError(DataError, ValueError):
    """D-48 (W6-data-where-tidy): the collection's facts, a plan or rows read under one rows condition given with
    another (`where=`); the message names both conditions. A ValueError too: the caller's mistake."""


class AlignmentConditionError(AlignmentError, ConditionError):
    """ConditionError of the alignment search and its pairs (an AlignmentError as well, as before)."""


class Cancelled(Exception):
    """Raised when the cancel() callable passed to a long function returned true."""


def check_cancel(cancel):
    """Raise Cancelled when `cancel` is given and returns true."""
    if cancel is not None and cancel():
        raise Cancelled("cancelled")


class ProgressThrottle(object):
    """Calls `progress(fraction, message)` at most about 20 times a second (the last call always goes)."""

    def __init__(self, progress, min_interval=0.05):
        import time
        self._time = time.monotonic
        self._progress = progress
        self._min = min_interval
        self._last = -1e9

    def __call__(self, fraction, message="", force=False):
        if self._progress is None:
            return
        now = self._time()
        if force or now - self._last >= self._min:
            self._last = now
            self._progress(float(min(1.0, max(0.0, fraction))), message)
