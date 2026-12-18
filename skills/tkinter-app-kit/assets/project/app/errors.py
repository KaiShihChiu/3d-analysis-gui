"""The one error the user is meant to read.

A `UserError` says what is wrong and what to do about it, in the user's words: a file that is not
a table, too few rows for a fit, a missing library. Everything else that is raised is a defect and
is shown as one (with its traceback in the log, not in the window).
"""


class UserError(Exception):
    """`what` is wrong and what to `do` about it. Both are whole sentences without a final stop.

    The two texts are the exception's arguments, so the error crosses a process boundary (a job in
    the pool) unchanged.
    """

    def __init__(self, what, do=""):
        super(UserError, self).__init__(what, do)
        self.what = str(what)
        self.do = str(do or "")

    def __str__(self):
        if self.do:
            return "%s. %s." % (self.what, self.do)
        return "%s." % self.what


def need_numpy():
    """numpy, or a `UserError` that says a computation needs it. The package itself imports
    without numpy: only a computation asks for it, and asks here."""
    try:
        import numpy
    except ImportError:
        raise UserError("This step computes with numpy, which is not installed",
                        "Install numpy for this interpreter and run the step again")
    return numpy
