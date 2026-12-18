# tkkit-example: file
"""Fit: the target fitted on chosen features, with a held-out score.

Left, a FormRunPanel: the target, the features (a checkable list), the share held out, two
readiness lines, Run and Cancel, the progress and the result line. Right, ResultPages in a card:
predicted against measured (with the identity line), the weights, the residuals, and a table.

A run never touches the Tk thread with the data. It is three jobs under one key, `fit.run`:

    plan (thread job)   which features take part, the rows cut into blocks of views
    blocks (process map) one call of app/core/fit.py per block: progress "3 of 24", and Cancel stops
                         handing out blocks at once
    solve (process job)  the blocks' sums added up and solved

A new load or another group while a fit runs cancels it: its answer would be about other rows.
What a job brings is kept and the tab marked stale; the widgets are touched in `redraw()`, which
runs only while the tab is shown.
"""
import threading

from app.core import fit
from app.data.table import TARGET
from app.errors import UserError
from app.ui import words
from app.ui.jobs import fitting
from app.ui.tabs.common import SessionTab, pad
from tkkit import theme
from tkkit.blocks.panels import FormRunPanel, ResultPages
from tkkit.plot import BarChart, HistogramChart, ScatterChart
from tkkit.widgets.card import Card
from tkkit.widgets.searchlist import SearchList
from tkkit.widgets.virtualtable import Column, VirtualTable

PICK_ROWS = 5
PICK_CHARS = 22
CHOICE_CHARS = 14
LABEL_CHARS = 9
MESSAGE_CHARS = 1
TABLE_ROWS = 8
NUMBER_CHARS = 12               # the longest text of a number: six digits, a sign and an exponent
RESIDUAL_BINS = 30
PAGES = (("predicted", "Predicted"), ("weights", "Weights"), ("residuals", "Residuals"), ("table", "Table"))
# The room each chart keeps whatever it shows (`Chart.reserve`), so that its plot rectangle is the
# same pixels before a run, while one runs and after it: the legend and the caption have their
# bands from the start, and the weights' names the room of 16 characters left of the plot.
KEPT = {"predicted": {"square": True, "legend": "bottom", "legend_lines": 1, "caption_lines": 1},
        "weights": {"legend": "none", "y_tick_chars": 16},
        "residuals": {"legend": "bottom", "legend_lines": 1, "caption_lines": 1}}
IDLE, RUNNING, DONE, CANCELLED, FAILED = "idle", "running", "done", "cancelled", "error"


class FeaturePicker(SearchList):
    """The checkable list of features as a form control: `get()` gives the checked names, `set`
    checks exactly those given, and a disabled picker (a run is under way) takes no click."""

    def __init__(self, parent, on_change=None, timers=None):
        SearchList.__init__(self, parent, variant="checkable", height_rows=PICK_ROWS, width_chars=PICK_CHARS,
                            placeholder="Filter features", on_checked=on_change, timers=timers,
                            style=theme.frame_style(theme.surface_of(parent)))
        self._enabled = True

    def get(self):
        return self.checked()

    def set(self, names):
        self.set_checked(names)

    def state(self, flags=None):
        if flags:
            self._enabled = "disabled" not in flags
            self.entry.state(flags)
            self.tree.state(flags)
        return ()

    def _toggle(self, key):
        if not self._enabled:
            return "break"
        return SearchList._toggle(self, key)


def weight_columns():
    """The columns of the weights table; a number column holds the longest text of a number."""
    return [Column("feature", "Feature", 10), Column("weight", "Weight", NUMBER_CHARS, anchor="e"),
            Column("stderr", "Std. error", NUMBER_CHARS, anchor="e"),
            Column("t", "t", NUMBER_CHARS, anchor="e"), Column("status", "What it means", 34)]


class FitTab(SessionTab):
    name, title = "fit", "Fit"

    def build(self):
        frame = self.frame
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(0, weight=1)
        self._feature_set = None                # (the scope's features, the target) the list was made for
        self._run_state = IDLE
        self._run_key = None                    # (store, scope) of the run under way or last ended
        self._result = None
        self._message = ""                      # what the last run said when it gave no result
        self._outcome = None                    # (panel state, text) the form has yet to show
        self._progress = None                   # (fraction, text) the form has yet to show
        self._hold = None
        self._hold_next = False

        shares = [words.percent(s) for s in fit.SHARES]
        self.form = FormRunPanel(
            frame, title="Fit the target", readiness_lines=2, on_run=self._run, on_cancel=self._cancel,
            on_change=self._form_changed, label_chars=LABEL_CHARS, control_chars=CHOICE_CHARS,
            message_chars=MESSAGE_CHARS,
            fields=[{"key": "target", "label": "Target", "kind": "combo"},
                    {"key": "features", "label": "Features", "kind": "custom",
                     "control": lambda row: FeaturePicker(row, on_change=lambda names: self._form_changed(
                         "features", names), timers=self.timers)},
                    {"key": "validation", "label": "Held out", "kind": "combo", "values": shares,
                     "value": shares[2]}])
        self.form.grid(row=0, column=0, sticky="nsew", padx=(pad(), 0), pady=pad())
        self.picker = self.form.rows["features"].control

        card = self.result_card = Card(frame, "Result")
        card.grid(row=0, column=1, sticky="nsew", padx=pad(), pady=pad())
        card.body.columnconfigure(0, weight=1)
        card.body.rowconfigure(0, weight=1)
        self.pages = ResultPages(card.body, PAGES, summary_lines=2, on_page=self._page_shown,
                                 empty_text=words.EMPTY_FIT)
        self.pages.grid(row=0, column=0, sticky="nsew")
        self.charts_of = {}
        for key, make in (("predicted", ScatterChart), ("weights", BarChart), ("residuals", HistogramChart)):
            page = self.pages.page(key)
            page.columnconfigure(0, weight=1)
            page.rowconfigure(0, weight=1)
            chart = self.charts_of[key] = make(page, reserve=KEPT[key])
            chart.grid(row=0, column=0, sticky="nsew")
        page = self.pages.page("table")
        page.columnconfigure(0, weight=1)
        page.rowconfigure(0, weight=1)
        self.table = VirtualTable(page, weight_columns(), variant="sortable", height_rows=TABLE_ROWS,
                                  empty_text="")
        self.table.grid(row=0, column=0, sticky="nsew")
        self._page_shown(self.pages.current)

    def _page_shown(self, key):
        """Only the chart of the page on top draws; the others wait until their page is shown."""
        for name, chart in self.charts_of.items():
            if name == key:
                chart.resume()
            else:
                chart.suspend()

    # ------------------------------------------------------------------ the form

    def _share(self, label):
        shares = [words.percent(s) for s in fit.SHARES]
        return fit.SHARES[shares.index(label)] if label in shares else fit.SHARES[2]

    def _sync_form(self, store, scope):
        features = list(store.rows(scope).features)
        options = ([TARGET] + features) if features else []
        row = self.form.rows["target"]
        row.set_values(options)
        if row.get() not in options:
            row.set(TARGET if options else "")
        target = row.get()
        offered = [f for f in features if f != target]
        if (tuple(features), target) != self._feature_set:
            fresh = self._feature_set is None or tuple(features) != self._feature_set[0]
            self._feature_set = (tuple(features), target)
            self.picker.set_items([(f, f) for f in offered], keep_state=not fresh)
            if fresh:
                self.picker.set_checked(offered)        # other features: all of them, to start with
        self._show_readiness(store, scope)

    def _show_readiness(self, store, scope):
        target = self.form.rows["target"].get() or TARGET
        chosen = self.picker.checked()
        lines = [words.fit_data_line(self.session.state, store, scope, target)]
        if lines[0][0] != "error":
            lines.append(words.fit_feature_line(chosen, fitting.sparse_features(store, scope, chosen)))
        self.form.set_readiness(lines)

    def _form_changed(self, key, value):
        if self._run_state == RUNNING:
            return
        if key == "target":
            self._sync_form(self.session.store, self.scope)
        else:
            self._show_readiness(self.session.store, self.scope)

    # ------------------------------------------------------------------ the run

    def _run(self, values):
        store, scope = self.session.store, self.scope
        self._run_key = (store, scope)
        self._run_state = RUNNING
        self._message = ""
        self._outcome = self._progress = None
        self._hold = threading.Event() if self._hold_next else None
        self._hold_next = False
        # with nothing older on the screen the words lie over the pages; else in the summary line
        self.pages.set_state("busy", words.FIT_RUNNING)
        self.submit(fitting.plan, store.scope_tables(scope), values["target"], list(values["features"]),
                    self._share(values["validation"]), 0, self._hold, view="run",
                    name=words.job_fit(scope, "plan"), on_done=self._planned,
                    on_error=self._failed, on_cancel=self._stopped, on_progress=self._progressed)

    def _planned(self, planned):
        plan, blocks = planned
        scope = self._run_key[1]
        self.shell.jobs.map(fit.fit_block, blocks, name=words.job_fit(scope, "blocks", len(blocks)),
                            key=self.key("run"), on_done=lambda parts: self._solve(plan, parts),
                            on_error=self._failed, on_cancel=self._stopped,
                            on_progress=lambda fraction, text: self._progressed(fraction, words.fit_progress(text)))

    def _solve(self, plan, parts):
        self._progressed(None, words.SOLVING)
        self.shell.jobs.submit(fit.fit_solve, plan, parts, kind="process",
                               name=words.job_fit(self._run_key[1], "solve"),
                               key=self.key("run"), on_done=self._fitted, on_error=self._failed,
                               on_cancel=self._stopped)

    def _progressed(self, fraction, text):
        self._progress = (fraction, text)
        if self.visible:
            self.form.set_progress(fraction, text)

    def _fitted(self, result):
        self._run_state = DONE
        self._result = result
        self._outcome = ("loaded", words.fit_result(result))
        self.mark_stale()

    def _failed(self, exc, text):
        self._run_state = FAILED
        self._result = None
        if isinstance(exc, UserError):
            self._message = words.user_error(exc)
        else:
            self._message = words.failure(exc)
            self.shell.error_log.add(words.job_where(self.key("run")), exc, text)
        self._outcome = ("error", self._message)
        self.mark_stale()

    def _cancel(self):
        """The Cancel button: stop the job under way; its `on_cancel` ends the run."""
        self._release()
        if not self.shell.jobs.cancel_key(self.key("run")):
            self._stopped()

    def _stopped(self):
        self._run_state = CANCELLED
        self._result = None
        self._message = words.CANCELLED
        self._outcome = ("empty", words.CANCELLED)
        self.mark_stale()

    def _release(self):
        if self._hold is not None:
            self._hold.set()

    # ------------------------------------------------------------------ drawing

    def redraw(self):
        session = self.session
        store, scope = session.store, self.scope
        if self._run_state == RUNNING and self._run_key != (store, scope):
            self._cancel()                      # the rows it fits are no longer the ones shown
            return                              # (its on_cancel asks for the next draw)
        if self._outcome is not None:
            (state, text), self._outcome = self._outcome, None
            self.form.set_state(state, text)
        if self._run_state == RUNNING:
            if self._progress is not None:
                self.form.set_progress(*self._progress)
            return
        if self._run_key is not None and self._run_key != (store, scope):
            self._run_key, self._result, self._message, self._run_state = None, None, "", IDLE
            self.form.set_state("empty")
        self._sync_form(store, scope)
        if self._result is not None:
            self._show_result(self._result)
        elif self._run_state == FAILED:
            self._clear_result("error", self._message)
        elif session.state == "error":
            self._clear_result("error", session.error_text)
        else:
            self._clear_result("empty", self._message or words.EMPTY_FIT)

    def _clear_result(self, state, text):
        for chart in self.charts_of.values():
            chart.clear()
        self.table.set_rows(())
        self.pages.set_summary([])
        self.pages.set_page_summary("table", None)
        self.pages.set_state(state, text)

    def _show_result(self, result):
        chart = self.charts_of["predicted"]
        chart.set_titles(title="Predicted against measured", x=words.measured_axis(result["target"]),
                         y=words.predicted_axis(result["target"]), caption=words.predicted_caption(result))
        chart.set_data(x=result["measured"], y=result["predicted"], name="held-out rows", identity=True)
        chart = self.charts_of["weights"]
        names = result["features"]
        chart.set_titles(title="Weights of the fitted features", x="Weight", y="")
        chart.set_data(names, [result["weights"][f] for f in names], horizontal=True)
        chart = self.charts_of["residuals"]
        chart.set_titles(title="Residuals", x="Measured - predicted", y="Rows",
                         caption=words.residual_caption(result))
        chart.set_data(result["residuals"], bins=RESIDUAL_BINS, marker=0.0, marker_label="zero")
        self.table.set_rows(words.fit_rows(result))
        summary = words.fit_summary(result)
        self.pages.set_summary(summary)
        self.pages.set_page_summary("table", [words.fit_used(result), summary[1]])
        self.pages.set_state("loaded")

    def probe_widgets(self):
        out = {"frame": self.frame, "result_card": self.result_card, "picker": self.picker,
               "picker_tree": self.picker.tree, "table": self.table, "table_header": self.table.header,
               "table_body": self.table.body}
        for part, widget in self.form.probe_widgets().items():
            out["form.%s" % part] = widget
        for part, widget in self.pages.probe_widgets().items():
            out["pages.%s" % part] = widget
        out.update(self.charts_of)              # the three charts: `charts()` finds them by these names
        return out

    # ------------------------------------------------------------------ actions for tests and walks

    def act_set(self, target=None, features=None, validation=None):
        """Fill the form as the user does."""
        if target is not None:
            self.form.rows["target"].var.set(target)
        if features is not None:
            self.picker.set_checked(features, notify=True)
        if validation is not None:
            self.form.rows["validation"].var.set(words.percent(validation))

    def act_run(self, hold=False):
        """Press Run. `hold`: the fit waits in its first job for `release` (or Cancel)."""
        self._hold_next = bool(hold)
        self.form.run_button.invoke()
        self._hold_next = False

    def act_release(self):
        self._release()
        SessionTab.act_release(self)

    def act_cancel(self):
        """Press Cancel."""
        self.form.cancel_button.invoke()

    def act_filter(self, text=""):
        """Type in the feature list's filter."""
        self.picker.set_filter(text)

    def act_page(self, key):
        """Press a page button of the result."""
        self.pages.segmented.press(key)

    def test_state(self):
        state = SessionTab.test_state(self)
        form, pages, picker = self.form.test_state(), self.pages.test_state(), self.picker.test_state()
        result = self._result
        state.update({"run": self._run_state, "form": form["state"], "ready": form["ready"],
                      "run_enabled": form["run_enabled"], "cancel_enabled": form["cancel_enabled"],
                      "readiness": [kind for kind, _ in form["readiness"]],
                      "readiness_text": form["readiness_shown"],
                      "progress": form["progress_text"], "result_line": form["result"],
                      "result_kind": form["result_kind"], "target": form["values"].get("target"),
                      "features": picker["total"], "chosen": picker["checked_count"],
                      "listed": picker["visible_count"], "pages": pages["state"], "page": pages["current"],
                      "message": pages["empty_text"] if pages["empty_shown"] else "",
                      "summary": pages["summary_shown"], "table_rows": self.table.counts()[1],
                      "informative": list(result["informative"]) if result else [],
                      "left_out": len(result["left_out"]) + len(result["redundant"]) if result else 0,
                      "r2_held": result["r2_held"] if result else None})
        return state
