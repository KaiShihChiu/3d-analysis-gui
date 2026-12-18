# tkkit-example: file
"""The whole task as a user does it, on the real preset, judged by the truth of the data.

The dataset is generated (tools/synth/, the `real` preset) with a truth file that says which
features carry the target. The test drives the window itself - the folder chosen with the Data
tab's button, a group picked in the context bar, the charts shown, Run pressed - and reads what the
window says: the features it names informative must be the ones the truth names, in every group
and over all of them. Nothing here reads the application's internals to get the answer.
"""
import os

from tests.data import fixtures
from tests.ui import support

SIZE, DPI = support.SIZES[0], support.DPIS[-1]
PRESET = "real"


def stem(rel):
    return os.path.splitext(os.path.basename(rel))[0]


class AcceptanceTest(support.AppCase):

    def test_load_choose_a_group_explore_fit_and_find_the_informative_features(self):
        folder, truth = fixtures.dataset(PRESET), fixtures.truth(PRESET)
        groups = dict((stem(g["file"]), g) for g in truth["groups"].values())
        informative = sorted(truth["relation"]["informative"])
        valid = [a for a in truth["awkward"].values() if a["valid"]]
        refused = [a for a in truth["awkward"].values() if not a["valid"]]
        shell = self.open_app(SIZE, DPI)

        # 1. the folder, chosen with the button of the Data tab
        shell.tab("data").test_action("choose", folder=folder)
        self.settle(shell, 180)
        session = shell.session.test_state()
        self.assertEqual(session["state"], "loaded", session["error"])
        self.assertEqual(session["groups"], len(groups) + len(valid))
        self.assertEqual(session["refused"], len(refused))
        data = self.state(shell, "data")
        self.assertEqual(data["panel"], "loaded")
        self.assertGreaterEqual(data["rows"], sum(g["n_rows"] for g in groups.values()))
        self.assertTrue(data["notice"], "the files that were not read are not said")

        # 2. every group: its rows, its charts, its fit
        shell.select("fit")
        self.settle(shell)
        fit_tab = shell.tab("fit")
        for name in sorted(groups):
            group = groups[name]
            shell.context_bar.pick("group", name)
            self.settle(shell, 120)
            fit_tab.test_action("run")
            self.settle(shell, 180)
            fit = self.state(shell, "fit")
            self.assertEqual((fit["scope"], fit["run"]), (name, "done"), fit["message"])
            self.assertIn("{:,}".format(group["n_rows"]), fit["readiness_text"][0])
            self.assertIn("{:,}".format(group["n_labelled"]), fit["readiness_text"][0])
            self.assertEqual(sorted(fit["informative"]), informative, "the fit of %s names other features" % name)
            self.assertGreater(fit["r2_held"], 0.8, "the fit of %s does not predict its held-out rows" % name)
            self.assertGreaterEqual(fit["left_out"], len(truth["relation"]["redundant"]))

        # 3. one group seen in the other tabs
        name = sorted(groups)[0]
        shell.context_bar.pick("group", name)
        shell.select("data")
        self.settle(shell, 120)
        data = self.state(shell, "data")
        self.assertEqual((data["scope"], data["rows"]), (name, groups[name]["n_rows"]))
        shell.select("explore")
        self.settle(shell, 120)
        explore = self.state(shell, "explore")
        self.assertEqual((explore["scatter"], explore["histogram"], explore["series"]), ("loaded", "loaded", 1))
        self.assertGreater(explore["pairs"], 0)
        self.assertLessEqual(explore["pairs"], groups[name]["n_labelled"])

        # 4. all groups at once: groups of a few rows drawn beside groups of thousands, the same answer
        shell.context_bar.pick("group", "All groups")
        self.settle(shell, 120)
        explore = self.state(shell, "explore")
        self.assertEqual((explore["scope"], explore["scatter"], explore["histogram"]), ("*", "loaded", "loaded"))
        self.assertGreater(explore["series"], len(groups))
        self.assertGreater(explore["drawn"], sum(g["n_labelled"] for g in groups.values()) // 2)
        self.assertTrue(shell.tab("explore").scatter.chart.test_state()["mark_draws"])
        shell.select("fit")
        self.settle(shell, 120)
        fit_tab.test_action("set", features=informative + sorted(truth["relation"]["redundant"]))
        fit_tab.test_action("run")
        self.settle(shell, 240)
        fit = self.state(shell, "fit")
        self.assertEqual(fit["run"], "done", fit["message"])
        self.assertEqual(sorted(fit["informative"]), informative)
        self.assertEqual(shell.errors, [])
