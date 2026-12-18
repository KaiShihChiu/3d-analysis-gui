# tkkit-example: file
"""Explore: two features against each other, and the distribution of one.

A row of three choices over two ChartPanels: a scatter of two features, its points coloured by
group or by category, and a histogram of one feature. The arrays are made in a thread job
(app/ui/jobs/drawing.py): the rows without a value dropped, the points split into series and, above
what a chart should draw, sampled (the scatter says "showing N of M" itself, in its note's place),
and every value of the feature counted into bins. The Tk thread only hands the result to the charts, one chart per
Tk pass.

Both charts reserve their bands (`Chart.reserve`): the plot of each is the same rectangle with
no data, with one group and with every group under the longest names.

The result of the job is kept with the request it answers (the data, the group, the choices): a
tab that is shown again with the same request draws from it without asking twice, and an answer
that arrives while the tab is hidden only marks it stale.
"""
from tkinter import ttk

from app.data.table import TARGET
from app.errors import UserError
from app.ui import words
from app.ui.jobs import drawing
from app.ui.tabs.common import SessionTab, pad
from tkkit import theme
from tkkit.blocks.panels import ChartPanel
from tkkit.plot import HistogramChart, ScatterChart
from tkkit.widgets.formrow import FormRow

CHOICE_CHARS = 12
BINS = drawing.BINS
PICKS = (("x", "Across"), ("y", "Up"), ("feature", "Distribution of"))


def kept_scatter(parent):
    """The scatter of this tab: the kit's as it is (dense groups shaded by their density, groups
    of like size drawn in one mixed order, a group of three rows laid over groups of thousands),
    with its bands reserved: the legend at the right has its room before there is a group to
    name, and a name longer than the room is cut there, whole in the hover."""
    return ScatterChart(parent, reserve=True)


def kept_histogram(parent):
    """The histogram of this tab, with its bands reserved: one line under the plot for the name
    of the mean's line, there from the start."""
    return HistogramChart(parent, reserve={"legend": "bottom", "legend_lines": 1})


class ExploreTab(SessionTab):
    name, title = "explore", "Explore"

    def build(self):
        frame = self.frame
        frame.columnconfigure(0, weight=3)
        frame.columnconfigure(1, weight=2)
        frame.rowconfigure(1, weight=1)
        self._options = None                    # the choices offered now
        self._data = None                       # the job's last answer
        self._data_key = None                   # the request it answers
        self._pending = None                    # the request on its way
        self._error = ""                        # what the last failed request said
        self._failed_key = None                 # the request that failed

        bar = self.bar = ttk.Frame(frame)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", padx=pad(), pady=(pad(), 0))
        self.picks = {}
        for i, (key, label) in enumerate(PICKS):
            row = FormRow(bar, label, kind="combo", label_chars=len(label) + 1, control_chars=CHOICE_CHARS,
                          message_chars=1, on_change=lambda value, key=key: self._picked(key, value))
            row.grid(row=0, column=i, sticky="w", padx=(0, theme.S("xl")))
            self.picks[key] = row

        self.scatter = ChartPanel(frame, title="Two features", chart=kept_scatter,
                                  options=[(drawing.BY_GROUP, "Colour by group"),
                                           (drawing.BY_CATEGORY, "Colour by category")],
                                  caption_lines=1, on_option=lambda value: self.mark_stale(),
                                  empty_text=words.EMPTY_CHART)
        self.scatter.grid(row=1, column=0, sticky="nsew", padx=(pad(), 0), pady=pad())
        self.histogram = ChartPanel(frame, title="One feature", chart=kept_histogram,
                                    options=[(n, words.bins_label(n)) for n in BINS], caption_lines=1,
                                    on_option=lambda value: self._bins_changed(),
                                    empty_text=words.EMPTY_CHART)
        self.histogram.grid(row=1, column=1, sticky="nsew", padx=pad(), pady=pad())
        self.histogram.set_option(BINS[1])

    # ------------------------------------------------------------------ choices

    def _sync_choices(self, store, scope):
        features = list(store.rows(scope).features)
        options = ([TARGET] + features) if features else []
        if options != self._options:
            self._options = options
            for key, row in self.picks.items():
                row.set_values(options)
        defaults = {"x": features[0] if features else "", "y": TARGET if features else "",
                    "feature": features[0] if features else ""}
        for key, row in self.picks.items():
            if row.get() not in options or not options:
                row.set(defaults[key])

    def _picked(self, key, value):
        self.mark_stale()

    def _bins_changed(self):
        if self._data is not None and self._data_key == self._request():
            self.draw_turn("histogram", lambda: self._show_histogram(self._data))

    def _request(self):
        return (self.session.store, self.scope, self.picks["x"].get(), self.picks["y"].get(),
                self.picks["feature"].get(), self.scatter.option)

    # ------------------------------------------------------------------ drawing

    def redraw(self):
        session = self.session
        store, scope = session.store, self.scope
        self._sync_choices(store, scope)
        if self._data_key is not None and self._data_key[0] is not store:
            self._data = self._data_key = None      # an answer about data that is gone
        if session.state == "error":
            self._clear("error", session.error_text)
            return
        if not len(store.rows(scope)):
            if session.state == "loading":
                self._clear("busy", session.progress[1] or words.READING)
            else:
                self._clear("empty", words.EMPTY_CHART)
            return
        want = self._request()
        if self._data_key == want:
            self._show(self._data)
        elif self._error and self._pending is None and self._failed_key == want:
            self._clear("error", self._error)
        else:
            if self._pending != want:
                self._pending = want
                self._error = ""
                self.submit(drawing.explore, *want, view="draw", name=words.job_explore(scope),
                            on_done=lambda data, want=want: self._drawn(want, data),
                            on_error=lambda exc, text, want=want: self._draw_failed(want, exc, text))
            self._both("busy", words.DRAWING)
        if session.state == "loading":
            self._both("busy", session.progress[1] or words.READING)

    def show_progress(self, fraction, text):
        self._both("busy", text or words.READING)

    def _both(self, state, text=None):
        self.scatter.set_state(state, text)
        self.histogram.set_state(state, text)

    def _clear(self, state, text):
        for panel in (self.scatter, self.histogram):
            panel.chart.clear()
            panel.chart.set_titles(title="", x="", y="")
            panel.chart.set_note("")
            panel.set_caption("")
            panel.set_state(state, text)

    def _drawn(self, want, data):
        if self._pending == want:
            self._pending = None
        self._data, self._data_key = data, want
        self.mark_stale()

    def _draw_failed(self, want, exc, text):
        if self._pending == want:
            self._pending = None
        self._failed_key = want
        if isinstance(exc, UserError):
            self._error = words.user_error(exc)
        else:
            self._error = words.failure(exc)
            self.shell.error_log.add(words.job_where(self.key("draw")), exc, text)
        self.mark_stale()

    def _show(self, data):
        panel, chart = self.scatter, self.scatter.chart
        x, y, scope = data["x"], data["y"], data["scope"]
        if data["series"]:
            chart.set_titles(title=words.scatter_title(x, y, scope), x=x, y=y)
            chart.set_note("")                  # the chart's own words when the series are a sample
            chart.set_data(series=data["series"], total=data["pairs"])
            panel.set_caption(words.scatter_caption(x, y, data),
                              "warn" if data["pairs"] < data["rows"] else "muted")
            panel.set_state("loaded")
            chart.draw_now()
        else:
            chart.clear()
            chart.set_titles(title=words.scatter_title(x, y, scope), x=x, y=y)
            chart.set_note("")
            panel.set_caption("")
            panel.set_state("empty", words.no_pairs(x, y, scope))
        self.draw_turn("histogram", lambda: self._show_histogram(data))

    def _show_histogram(self, data):
        panel, chart = self.histogram, self.histogram.chart
        feature, scope = data["feature"], data["scope"]
        summary = data["summary"].get(feature)
        chart.set_titles(title=words.histogram_title(feature, scope), x=feature, y="Rows")
        panel.set_caption(words.summary_line(feature, summary),
                          "warn" if summary and summary["missing"] else "muted")
        if data["values_total"]:
            counts, edges = data["bins"][int(panel.option or BINS[1])]      # every value, binned in the job
            chart.set_note("")
            chart.set_counts(counts, edges, marker=summary["mean"], marker_label=words.mean_label(summary["mean"]))
            panel.set_state("loaded")
        else:
            chart.clear()
            chart.set_note("")
            panel.set_state("empty", words.no_values(feature, scope))

    def probe_widgets(self):
        out = {"frame": self.frame, "bar": self.bar}
        for key, row in self.picks.items():
            out["pick:%s" % key] = row
        for name, panel in (("scatter", self.scatter), ("histogram", self.histogram)):
            for part, widget in panel.probe_widgets().items():
                out["%s.%s" % (name, part)] = widget
        return out

    # ------------------------------------------------------------------ actions for tests and walks

    def act_pick(self, x=None, y=None, feature=None, color=None, bins=None):
        """Choose as the user does: a feature in a choice, a button of an options row."""
        for key, value in (("x", x), ("y", y), ("feature", feature)):
            if value is not None:
                self.picks[key].var.set(value)
        if color is not None:
            self.scatter.options.press(color)
        if bins is not None:
            self.histogram.options.press(bins)

    def act_redraw(self):
        """Hand the kept answer to the scatter again: what the arrival of an answer costs the Tk
        thread (a latency test times this call). Returns the number of points drawn, 0 when no
        answer for the choices is kept."""
        if self._data is None or self._data_key != self._request():
            return 0
        self._show(self._data)
        return self._data["drawn"]

    def test_state(self):
        state = SessionTab.test_state(self)
        scatter, histogram = self.scatter.test_state(), self.histogram.test_state()
        data = self._data if self._data_key == self._request() else None
        state.update({"x": self.picks["x"].get(), "y": self.picks["y"].get(),
                      "feature": self.picks["feature"].get(), "color": self.scatter.option,
                      "bins": self.histogram.option, "choices": len(self._options or ()),
                      "scatter": scatter["state"], "histogram": histogram["state"],
                      "scatter_message": scatter["message"], "histogram_message": histogram["message"],
                      "scatter_caption": scatter["caption"], "histogram_caption": histogram["caption"],
                      "busy": scatter["busy"], "pending": self._pending is not None,
                      "series": len(data["series"]) if data else 0,
                      "drawn": data["drawn"] if data else 0, "pairs": data["pairs"] if data else 0,
                      "values": data["values_total"] if data else 0})
        return state
