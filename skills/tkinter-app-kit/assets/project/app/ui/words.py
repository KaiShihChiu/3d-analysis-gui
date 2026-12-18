"""Every sentence the window builds from data is built here.

A text made where it is shown ends up spelt three ways, says "1 rows", prints "nan", and is as long
as the longest name in the data. Here each text is one function of plain values; what it returns
goes into a module with a fixed room (a FixedLabel, a Slot, a card's notice, a chart's text band,
the status bar), which cuts it and keeps the whole of it in its tooltip. So a text may be long; it
must only be true.

No tkinter here: a job builds its progress text with the same functions.
"""
import os

from app.data.store import ALL
from app.data.table import TARGET
from tkkit.widgets import words as kit

NO_VALUE = "no value"


def number(value, digits=4):
    """A number as text: "no value" for None and NaN, else `digits` significant digits."""
    if value is None or value != value:
        return NO_VALUE
    return "%.*g" % (digits, value)


def percent(share):
    """A share as a whole percentage ("62 %"); under one percent says so."""
    if share is None or share != share:
        return NO_VALUE
    if 0 < share < 0.01:
        return "under 1 %"
    return "%d %%" % int(round(share * 100.0))


def count(n, noun, plural=None):
    return kit.count(n, noun, plural)


def folder_name(folder):
    """A folder as it is named in a sentence: its last part, never its whole path."""
    return os.path.basename(os.path.normpath(str(folder))) or str(folder)


# tkkit-example: begin
ALL_GROUPS = "All groups"
SHOWN_FILES = 3
SHOWN_NAMES = 4

EMPTY_DATA = "No data yet: choose a folder of csv tables"
EMPTY_CHART = "No data yet"
EMPTY_FIT = "No fit yet: choose features and press Run"
FIT_RUNNING = "The fit is running"
CHOOSE_FOLDER = "Choose folder..."
CHOOSE_TITLE = "Choose a folder of csv tables"
HINT_EMPTY = "No data yet - choose a folder in the Data tab"
SCANNING = "Looking for csv files"
PREPARING = "Preparing the rows"
SOLVING = "Solving"
CANCELLED = "Cancelled: the fit was stopped before it ended"
EMPTY_BATCH = "No batch has run yet: give a number of items and press Run"
BATCH_RUNNING = "The batch is running"
BATCH_CANCELLED = "Cancelled: the items that were not started are listed as cancelled"
DRAWING = "Drawing..."
READING = "Reading..."

STATUS_WORDS = {"informative": "informative", "weak": "no clear effect", "redundant": "left out: repeats %s",
                "sparse": "left out: missing in %s of the rows", "no_values": "left out: no value at all",
                "constant": "left out: never changes"}


def group_label(scope):
    """The name of a scope as it is written anywhere."""
    return ALL_GROUPS if scope in (ALL, None, "") else str(scope)


def group_options(groups):
    """The (value, label) choices of the group field."""
    return [(ALL, ALL_GROUPS)] + [(g, g) for g in groups]


def column_title(name):
    """The header of a table column."""
    return {"group": "Group", "key": "Entity", "category": "Category", TARGET: "Target"}.get(name, name)


# ------------------------------------------------------------------------------------ jobs

def job_load(folder):
    """The name of a load in the list of jobs."""
    return "Reading %s" % folder_name(folder)


def job_hostile(rows):
    return "Making %s" % count(rows, "row")


def job_explore(scope):
    return "Explore %s" % group_label(scope)


def job_fit(scope, step, blocks=0):
    """The name of one of a fit's three jobs: "plan", "blocks" or "solve"."""
    if step == "blocks":
        return "Fit of %s: %s" % (group_label(scope), count(blocks, "block"))
    return "Fit of %s: %s" % (group_label(scope), step)


def job_batch(n, again=False):
    """The name of the batch job in the list of jobs."""
    return "Batch of %s%s" % (count(n, "item"), " (the refused again)" if again else "")


def batch_progress(done, total, name):
    """The progress of a batch: "Item 3 of 24: wafer-03"."""
    return "Item %d of %d: %s" % (done, total, name)


def batch_ready(n):
    """The readiness line of the batch: how many items will run."""
    return "%s will run" % count(n, "item")


def batch_opened(name, state):
    """What opening an item says in the status bar."""
    return "Opened %s (%s)" % (name, state)


def job_where(key):
    """Where an unexpected failure happened, for the error log."""
    return "job %r" % (key,)


def bins_label(n):
    return "%d bins" % n


# ------------------------------------------------------------------------------------ loading

def scanning(found, where=""):
    return "%s: %s found" % (SCANNING, count(found, "file"))


def reading(done, total, name):
    """The progress of a load: "Reading 3 of 14: group_02"."""
    if not name:
        return "Read %s" % count(total, "file")
    return "Reading %d of %d: %s" % (min(total, done + 1), total, name)


def load_progress(what):
    """The text of a load's progress report: ("scan", 0, files found, folder) or ("read", files
    done, files in all, group)."""
    phase, done, total, name = what
    if phase == "scan":
        return scanning(total, name)
    return reading(done, total, name)


def loaded(store):
    """The status line after a load, as the `(text, kind)` pair of `kit.status`: neutral ("info") when
    every file was read; when some were not, the sentence says so and the line is a warning. The kind
    comes with the sentence, so a neutral sentence is never drawn as a warning."""
    text = "%s in %s from %s" % (count(store.n_rows(), "row"), count(len(store), "group"),
                                 folder_name(store.folder) if store.folder else "this session")
    return kit.status(text, "%s not read" % count(len(store.refused), "file") if store.refused else "")


def hint(store):
    """The context bar's hint: what is loaded."""
    if not len(store):
        return HINT_EMPTY
    return "%s in %s" % (count(store.n_rows(), "row"), count(len(store), "group"))


def user_error(exc):
    """A `UserError` as one text: what is wrong, then what to do."""
    what = getattr(exc, "what", None)
    if what is None:
        return failure(exc)
    do = getattr(exc, "do", "")
    return "%s. %s." % (what, do) if do else "%s." % what


def failure(exc):
    """An error nobody expected, in one line: its kind and its first line, never a traceback."""
    line = (str(exc).strip().splitlines() or [""])[0]
    return "Internal error (%s)%s" % (type(exc).__name__, ": " + line if line else "")


def refused(store):
    """(one line, every line) about the files that were not read; ("", []) when all were."""
    if not store.refused:
        return "", []
    names = [os.path.basename(rel) for rel, _ in store.refused]
    line = "%s not read: %s" % (count(len(names), "file"), kit.join_more(names, SHOWN_FILES))
    return line, ["%s: %s" % (rel, user_error(exc)) for rel, exc in store.refused]


def rows_listed(table, rows):
    """Row numbers as the lines of the file a person would open: "lines 5, 9, 13"."""
    lines = [str(table.line_of(r)) for r in rows]
    return "%s %s" % ("line" if len(lines) == 1 else "lines", kit.join_more(lines, SHOWN_NAMES))


def findings(table):
    """What reading one group met, one sentence per finding."""
    out = []
    for name in sorted(table.text_cells):
        n, rows = table.text_cells[name]
        out.append("%s: %s of %s hold text and count as missing (%s)"
                   % (table.name, count(n, "cell"), name, rows_listed(table, rows)))
    if table.duplicates:
        out.append("%s: %s, %s left out (the first row of each is kept): %s"
                   % (table.name, count(len(table.duplicates), "key repeats", "keys repeat"),
                      count(table.duplicate_rows, "row"), kit.join_more(sorted(table.duplicates), SHOWN_NAMES)))
    for what, (n, rows) in (("too few", table.short_rows), ("too many", table.long_rows)):
        if n:
            out.append("%s: %s with %s fields left out (%s)"
                       % (table.name, count(n, "row"), what, rows_listed(table, rows)))
    if table.no_values:
        out.append("%s: no value at all of %s" % (table.name, kit.join_more(table.no_values, SHOWN_NAMES)))
    return out


def notice(store, scope=ALL):
    """(one line, every line, kind) for the notice of the Data tab: the files not read, then what
    reading the groups of the scope met. ("", [], "info") when there is nothing to say."""
    line, lines = refused(store)
    met = []
    for table in store.scope_tables(scope):
        met.extend(findings(table))
    if not line and not met:
        return "", [], "info"
    if line and met:
        text = "%s; %s" % (line, count(len(met), "finding"))
    elif line:
        text = line
    elif len(met) == 1:
        text = met[0]
    else:
        text = "%s while reading: %s" % (count(len(met), "finding"), met[0])
    return text, lines + met, "warn"


def rows_title(scope):
    return "Rows of %s" % group_label(scope)


# ------------------------------------------------------------------------------------ explore

def summary_line(name, summary):
    """"f02: 4,887 values, 113 missing, mean 19.7, spread 3.42"; a spread needs two values and a
    mean one, and the line says so instead of printing a number that is not one."""
    if summary is None:
        return ""
    if summary["count"] == 0:
        return "%s: %s (%s missing)" % (name, NO_VALUE, "{:,}".format(summary["missing"]))
    spread = number(summary["spread"]) if summary["spread"] is not None else "needs two values"
    return "%s: %s, %s missing, mean %s, spread %s" % (
        name, count(summary["count"], "value"), "{:,}".format(summary["missing"]),
        number(summary["mean"]), spread)


def mean_label(mean):
    """The name of the histogram's marker."""
    return "mean %s" % number(mean)


def scatter_title(x, y, scope):
    return "%s against %s, %s" % (y, x, group_label(scope))


def scatter_caption(x, y, data):
    """Under the scatter: how many rows are drawn and how many lack a value."""
    lacking = data["rows"] - data["pairs"]
    text = "%s with both values" % count(data["pairs"], "row")
    if lacking:
        text += "; %s without %s or %s not drawn" % (count(lacking, "row"), x, y)
    return text


def no_pairs(x, y, scope):
    return "No row of %s has both %s and %s" % (group_label(scope), x, y)


def histogram_title(name, scope):
    return "%s, %s" % (name, group_label(scope))


def no_values(name, scope):
    return "No value of %s in %s" % (name, group_label(scope))


# ---------------------------------------------------------------------------------------- fit

def fit_data_line(state, store, scope, target):
    """The first readiness line: (kind, text) about the rows."""
    if state == "loading":
        return ("error", "The folder is still being read")
    tables = store.scope_tables(scope)
    if not tables:
        return ("error", "Load a folder of tables first")
    rows = sum(t.n_rows for t in tables)
    with_target = rows - store.missing(scope).get(target, rows)
    if with_target == 0:
        return ("error", "No row of %s has a value of %s" % (group_label(scope), target))
    return ("ok", "%s in %s, %s with %s" % (count(rows, "row"), group_label(scope),
                                           "{:,}".format(with_target), target))


def fit_feature_line(chosen, sparse):
    """The second readiness line: (kind, text) about the chosen features. `sparse` are (name,
    share missing) of those the fit will leave out."""
    if not chosen:
        return ("error", "Choose at least one feature")
    if len(sparse) >= len(chosen):
        return ("error", "Every chosen feature is missing in more than half of the rows")
    if sparse:
        return ("warn", "%s chosen; missing in most rows and left out: %s" % (
            count(len(chosen), "feature"),
            kit.join_more(["%s (%s)" % (n, percent(s)) for n, s in sparse], SHOWN_NAMES)))
    return ("ok", "%s chosen" % count(len(chosen), "feature"))


def fit_progress(text):
    """The progress of the blocks ("3 of 24" from the job manager) as words."""
    first = str(text).splitlines()[0] if text else ""
    return "Fitting: block %s" % first if first else "Fitting"


def fit_result(result):
    """The result line under the progress bar."""
    return "Fitted on %s; held-out R2 %s" % (count(result["n_train"], "row"), number(result["r2_held"]))


def fit_summary(result):
    """The two summary lines under the result pages. The first says how many of the rows with a
    target took part: a row without a value of a fitted feature does not."""
    if result["n_used"] < result["n_labelled"]:
        rows = "%s of %s with %s used" % ("{:,}".format(result["n_used"]),
                                          count(result["n_labelled"], "row"), result["target"])
    else:
        rows = "%s with %s used" % (count(result["n_used"], "row"), result["target"])
    first = "%s; R2 %s held out, %s fitted; noise %s" % (
        rows, number(result["r2_held"]), number(result["r2_train"]), number(result["noise"]))
    parts = []
    if result["informative"]:
        parts.append("Informative: %s" % kit.join_more(result["informative"], 8))
    else:
        parts.append("No feature is clearly informative")
    left = [("%s repeats %s" % (e["feature"], e["copy_of"])) for e in result["redundant"]]
    left += [("%s %s" % (e["feature"], left_out_reason(e))) for e in result["left_out"]]
    if left:
        parts.append("left out: %s" % kit.join_more(left, SHOWN_NAMES))
    return [first, "; ".join(parts)]


def left_out_reason(entry):
    if entry["reason"] == "sparse":
        return "missing in %s" % percent(entry["share"])
    if entry["reason"] == "no_values":
        return "has no value"
    return "never changes"


def fit_status(row):
    """The last cell of a row of the weights table."""
    words = STATUS_WORDS.get(row["status"], row["status"])
    if row["status"] == "redundant":
        return words % row["detail"]
    if row["status"] == "sparse":
        return words % percent(row["detail"])
    return words


def fit_rows(result):
    """The rows of the weights table: (feature, weight, standard error, t, status), texts and
    numbers; a feature that was left out has no number."""
    return [(r["feature"], r["weight"], r["stderr"], r["t"], fit_status(r)) for r in result["table"]]


def fit_used(result):
    """The summary of the table page: how many rows of each group took part."""
    pairs = ["%s %s of %s" % (name, "{:,}".format(used), "{:,}".format(n))
             for name, (used, n) in sorted(result["used_by_group"].items())]
    return "Rows used: %s" % kit.join_more(pairs, SHOWN_NAMES)


def measured_axis(target):
    return "Measured %s" % target


def predicted_axis(target):
    return "Predicted %s" % target


def predicted_caption(result):
    return "%s held-out rows; RMSE %s" % ("{:,}".format(len(result["measured"])), number(result["rmse_held"]))


def residual_caption(result):
    return "Residuals of %s held-out rows (measured - predicted)" % "{:,}".format(len(result["residuals"]))
# tkkit-example: end
