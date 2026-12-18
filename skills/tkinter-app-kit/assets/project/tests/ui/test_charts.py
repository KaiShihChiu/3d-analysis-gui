"""Every chart obeys the chart rules in every state.

The five charts of the window (the scatter and the histogram of Explore; predicted against
measured, the weights and the residuals of Fit) are checked with `tkkit.plot.assert_clean` in
every state of the walk in which they are on the window: empty, drawn from a few rows, drawn from
the most rows under the longest names, emptied by an error. Both window sizes, both scales.
"""
from tests.ui import support
from tkkit.plot import assert_clean

# the names `TabBase.charts()` gives them: a panel's chart under its probe name, each chart once.
OWN_CHARTS = []                 # the names of your own tabs' charts
# tkkit-example: begin
EXAMPLE_CHARTS = ["explore.histogram.chart", "explore.scatter.chart", "fit.predicted", "fit.residuals", "fit.weights"]
# tkkit-example: instead
#| EXAMPLE_CHARTS = []
# tkkit-example: end
CHARTS = sorted(OWN_CHARTS + EXAMPLE_CHARTS)


@support.per_case("check_charts", "Every chart is clean in every state")
class ChartsTest(support.AppCase):

    def check_charts(self, size, dpi):
        shell = self.open_app(size, dpi)
        checked, drawn = {}, set()
        for tab, state in support.tour(self, shell):
            for name, chart in sorted(shell.charts().items()):
                if not chart.winfo_viewable():
                    continue                    # a page of the result that is not on top
                assert_clean(self, chart, "%s in %s / %s at %d x %d, %d dpi" % (
                    name, tab, state, size[0], size[1], dpi))
                checked[name] = checked.get(name, 0) + 1
                if chart.test_state()["mark_draws"]:
                    drawn.add(name)
        self.assertEqual(sorted(checked), CHARTS)
        self.assertEqual(sorted(drawn), CHARTS, "a chart was never checked with data in it")
