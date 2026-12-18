"""A walk that lives only in somebody's head is walked differently each time, and the state that
breaks is the one left out. This file is the walk, written down: every tab, in every state, as a
plain list that `tools/walk/walk.py` drives at every window size and dpi.

The application walked is the real one (`build_app` of app/ui/app.py), on a dataset generated for
the walk into a folder under the system's temporary folder (`tools/synth/`, the small preset;
removed when the process ends). A state that has to stay on the screen to be seen (a folder being read, a fit
under way) is held: the job waits until the next step releases it.

A step's keys, in the order they are done: tab, set, call (+ args, kwargs), wait, expect, state
(+ allow, may_repeat). Only a step with "state" is recorded. See walk.py for each key.

Every recorded step has an "expect": the values that make the state what its name says, read from
`app.test_state()` before the capture. A picture named "loaded" of a window that never loaded
proves the opposite of what it is filed as; with "expect" the step fails and takes no picture.

The same list is what `tests/ui/test_layout.py` and `tests/ui/test_charts.py` go through, so the
states a person looks at in the report are the states the tests prove.
"""
import atexit
import os
import shutil
import tempfile

from app.ui import words
from app.ui.app import build_app
from tools.synth import generate

TITLE = "Walk-through report"
SIZES = [(1280, 775), (2048, 1152)]     # the smallest window supported, and the display of the user
DPIS = [96, 120]                        # 100 % and 125 %
# Probe widgets that may change between states, each with its reason. There is none: every chart
# is told what room to keep (`Chart.reserve`: the two of Explore by their ChartPanel, the three of
# the Fit result with `make(page, reserve={...})` in app/ui/tabs/fit.py), so no chart's plot
# rectangle may move either, whatever the chart shows.
ALLOW = []

SEED = 1
ONE_GROUP = "group_02"                  # a group of the generated folder
NO_VALUES = ("all_missing_feature", "f03")      # a group and the feature that has no value in it
TOO_FEW = "deep"                        # a group with fewer rows than a fit of its features needs
HOSTILE_ROWS = 120000
_folder = []


def sample_folder():
    """The walk's dataset: generated on first use, removed when the process ends."""
    if not _folder:
        out = tempfile.mkdtemp(prefix="example-walk-")
        atexit.register(shutil.rmtree, out, True)
        generate.make_dataset(out, preset="small", seed=SEED)
        _folder.append(out)
    return _folder[0]


def missing_folder():
    """A folder that is not there: what a failed load is made of."""
    return os.path.join(sample_folder(), "no such folder")


def make_app(root):
    """Build the application on the root the walk made (never visible); return what the walk
    drives: the AppShell, with nothing loaded yet."""
    sample_folder()
    return build_app(root)


def act(tab, action, **kwargs):
    """A step's call: the named action of a tab, `app.tab(tab).test_action(action, **kwargs)`. A
    value that is a function is called when the step runs (the folder exists only then)."""
    def call(app):
        given = dict((k, v() if callable(v) else v) for k, v in kwargs.items())
        return app.tab(tab).test_action(action, **given)
    call.__name__ = "%s.%s" % (tab, action)
    return call


def shows(tab, key, value=True):
    """A step's wait: until the tab's state has `key` equal to `value` (True: anything said)."""
    def reached(app):
        got = app.test_state().get(tab, {}).get(key)
        return bool(got) if value is True else got == value
    return reached


def some(value):
    return bool(value) and value > 0


def said(value):
    return bool(value)


def starts(text):
    def starts_with(value):
        return str(value).startswith(text)
    starts_with.__name__ = "starts with %r" % text
    return starts_with


LOADED = {"data.data": "loaded", "status.kind": "warn"}

STEPS = [
    # ---- Data ---------------------------------------------------------------------------------------
    {"tab": "data", "state": "empty",
     "expect": {"data.panel": "empty", "data.rows": 0, "data.message": words.EMPTY_DATA, "data.data": "empty"}},
    {"call": act("data", "load", folder=sample_folder, hold=True), "wait": shows("data", "busy"),
     "state": "loading", "expect": {"data.data": "loading", "data.busy": said, "data.rows": 0}},
    {"call": act("data", "release"), "state": "loaded, with a notice",
     "expect": {"data.panel": "loaded", "data.rows": some, "data.notice": starts("3 files not read"),
                "data.scope": "*", "data.data": "loaded"}},
    {"set": {"group": ONE_GROUP}, "state": "one group",
     "expect": {"data.panel": "loaded", "data.rows": some, "data.scope": ONE_GROUP,
                "data.title": "Rows of %s" % ONE_GROUP}},
    {"call": act("data", "filter", text="no row holds this"), "state": "no rows after a filter",
     "expect": {"data.shown": 0, "data.rows": some, "data.filter": "no row holds this"}},
    {"call": act("data", "filter", text="")},
    {"call": act("data", "hostile", rows=HOSTILE_ROWS, hold=True), "wait": shows("data", "busy"),
     "state": "loading over the old rows", "expect": {"data.busy": said, "data.rows": some}},
    {"call": act("data", "release"), "timeout": 120, "state": "longest names, most rows",
     "expect": {"data.panel": "loaded", "data.rows": HOSTILE_ROWS, "data.scope": "*", "data.columns": 34}},
    {"call": act("data", "choose", folder=missing_folder), "state": "error",
     "expect": {"data.panel": "error", "data.data": "error", "data.rows": 0, "status.kind": "error"}},

    # ---- Explore ------------------------------------------------------------------------------------
    {"tab": "explore", "state": "error",
     "expect": {"explore.scatter": "error", "explore.histogram": "error", "explore.data": "error"}},
    {"call": act("explore", "clear"), "state": "empty",
     "expect": {"explore.scatter": "empty", "explore.histogram": "empty", "explore.choices": 0,
                "explore.scatter_message": words.EMPTY_CHART}},
    {"call": act("explore", "load", folder=sample_folder, hold=True), "wait": shows("explore", "busy"),
     "state": "loading", "expect": {"explore.data": "loading", "explore.busy": said}},
    {"call": act("explore", "release"), "state": "loaded",
     "expect": {"explore.scatter": "loaded", "explore.histogram": "loaded", "explore.series": some,
                "explore.pairs": some, "explore.color": "group"}},
    {"set": {"group": ONE_GROUP}, "state": "one group",
     "expect": {"explore.scatter": "loaded", "explore.series": 1, "explore.scope": ONE_GROUP}},
    {"call": act("explore", "pick", x="f02", y="f08", feature="f05", color="category", bins=80),
     "state": "other choices",
     "expect": {"explore.x": "f02", "explore.y": "f08", "explore.feature": "f05",
                "explore.color": "category", "explore.bins": 80, "explore.scatter": "loaded",
                "explore.series": some}},
    {"set": {"group": NO_VALUES[0]}, "call": act("explore", "pick", x=NO_VALUES[1], y="target",
                                                 feature=NO_VALUES[1]),
     "state": "a feature without values",
     "expect": {"explore.scatter": "empty", "explore.histogram": "empty", "explore.pairs": 0,
                "explore.values": 0, "explore.histogram_message": said, "explore.scatter_message": said}},
    {"call": act("explore", "hostile", rows=HOSTILE_ROWS), "timeout": 120,
     "state": "longest names, most rows",
     "expect": {"explore.scatter": "loaded", "explore.histogram": "loaded", "explore.series": 3,
                "explore.scope": "*", "explore.choices": 31}},

    # ---- Fit ----------------------------------------------------------------------------------------
    {"tab": "fit", "state": "longest names, ready",
     "expect": {"fit.run": "idle", "fit.ready": True, "fit.features": 30, "fit.pages": "empty",
                "fit.message": words.EMPTY_FIT}},
    {"call": act("fit", "run", hold=True), "wait": shows("fit", "run", "running"), "state": "running",
     "expect": {"fit.run": "running", "fit.run_enabled": False, "fit.cancel_enabled": True,
                "fit.message": words.FIT_RUNNING}},
    {"call": act("fit", "cancel"), "state": "cancelled",
     "expect": {"fit.run": "cancelled", "fit.result_line": words.CANCELLED, "fit.run_enabled": True,
                "fit.cancel_enabled": False, "fit.pages": "empty"}},
    {"call": act("fit", "run"), "timeout": 180, "state": "after a run",
     "expect": {"fit.run": "done", "fit.pages": "loaded", "fit.page": "predicted",
                "fit.informative": ["f01", "f02", "f03"], "fit.result_kind": "ok"}},
    {"call": act("fit", "page", key="weights"), "state": "weights", "expect": {"fit.page": "weights"}},
    {"call": act("fit", "page", key="residuals"), "state": "residuals", "expect": {"fit.page": "residuals"}},
    {"call": act("fit", "page", key="table"), "state": "table",
     "expect": {"fit.page": "table", "fit.table_rows": some}},
    {"call": act("fit", "filter", text="no such feature"), "state": "no feature after a filter",
     "expect": {"fit.listed": 0, "fit.features": 30, "fit.chosen": some}},
    {"call": act("fit", "filter", text="")},
    {"call": act("fit", "clear"), "state": "empty",
     "expect": {"fit.run": "idle", "fit.ready": False, "fit.run_enabled": False, "fit.features": 0,
                "fit.pages": "empty", "fit.data": "empty"}},
    {"call": act("fit", "load", folder=sample_folder, hold=True), "wait": shows("fit", "data", "loading"),
     "state": "loading", "expect": {"fit.ready": False, "fit.readiness": ["error"]}},
    {"call": act("fit", "release"), "state": "loaded",
     "expect": {"fit.ready": True, "fit.features": some, "fit.data": "loaded"}},
    {"set": {"group": TOO_FEW}, "call": act("fit", "run"), "timeout": 120, "state": "a fit that cannot be made",
     "expect": {"fit.run": "error", "fit.pages": "error", "fit.result_kind": "error", "fit.message": said}},
    {"set": {"group": ONE_GROUP}, "call": act("fit", "set", features=[]), "state": "no feature chosen",
     "expect": {"fit.ready": False, "fit.chosen": 0, "fit.readiness": ["ok", "error"], "fit.run": "idle"}},
    {"call": act("fit", "load", folder=missing_folder), "state": "error",
     "expect": {"fit.data": "error", "fit.pages": "error", "fit.ready": False}},
]
