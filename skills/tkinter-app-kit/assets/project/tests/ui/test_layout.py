"""Nothing in the window moves when the data comes, goes, grows or fails.

Every tab is taken through every state of the walk (tools/walk/steps.py: empty, loading, loaded,
one group, the longest names and the most rows, a notice, no rows after a filter, an error; for
the fit also running, cancelled and after a run), at the smallest window and at the user's display,
at 100 % and 125 %. In every state the named regions of the window (`probe_widgets()`) are where
they were in the tab's first state, no child ends outside its parent, and no label or button has
its text cut by its own room.
"""
from collections import OrderedDict

from tests.ui import support
from tkkit.testing.layout import LayoutProbe
from tools.walk import steps

ALLOW = tuple(steps.ALLOW)      # the walk's list, each name with its reason there. It is empty:
#                                 a chart's plot rectangle may not move either
TABS = ["data", "explore", "fit", "batch"]


@support.per_case("check_layout", "No region moves through the states")
class LayoutTest(support.AppCase):

    def check_layout(self, size, dpi):
        shell = self.open_app(size, dpi)
        probes, faults = OrderedDict(), []
        for tab, state in support.tour(self, shell):
            widgets = shell.probe_widgets()
            probe = probes.setdefault(tab, LayoutProbe(shell.root))
            probe.record(state, widgets)
            for row in probe.overflow(widgets):
                faults.append("%s / %s: outside its parent: %s" % (tab, state, row["text"]))
            for row in probe.cut_texts(widgets):
                faults.append("%s / %s: text cut: %r needs %s px, has %s" % (
                    tab, state, row["text"], row["need"], row["room"]))
        self.assertEqual(list(probes), TABS)
        for tab, probe in probes.items():
            self.assertGreaterEqual(len(probe.states), 8, "the tab %r was not taken through its states" % tab)
        self.assertEqual(faults, [])
        for tab, probe in probes.items():
            probe.assert_stable(self, allow=ALLOW)
