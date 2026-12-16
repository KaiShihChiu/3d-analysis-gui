"""W7-ui-fit-and-radius: the fitted line on the charts of predicted against TEM, the Radius chart (the Predict page
and a run's results), and the tabs stacked over the notebook (a switch raises a frame, maps nothing).

The words and numbers are tested without a window; the charts on the application of tests/ui/test_predict.py (the
fixture project, a LOWO STR run on the 24 TEM dies of LOT01, "All SEM csv" predicted: five wafers of three csv).
"""
import time
import unittest

from tests.ui import test_predict as tp

setUpModule = tp.setUpModule
tearDownModule = tp.tearDownModule


class FitWordsTest(unittest.TestCase):
    def test_slope_and_intercept_of_the_points_with_both_lines_named(self):
        import numpy as np
        from semlab.ui.fitwords import fit_words, line_fit
        x = np.linspace(40.0, 60.0, 25)
        y = 0.97 * x + 0.61
        self.assertEqual(fit_words(x, y), "fit: slope 0.97, intercept +0.61 (solid)   y = x (dashed)")
        # a NaN on either side is left out, as the chart leaves it out of the line it draws
        x2 = np.append(x, [np.nan, 3.0])
        y2 = np.append(y, [5.0, np.nan])
        b, a, n = line_fit(x2, y2)
        self.assertEqual(n, 25)
        self.assertAlmostEqual(b, 0.97, places=9)
        self.assertAlmostEqual(a, 0.61, places=9)
        self.assertEqual(fit_words([1.0], [2.0]), "y = x (dashed)")           # one point: no line
        self.assertEqual(fit_words([2.0, 2.0], [1.0, 3.0]), "y = x (dashed)")   # no spread in TEM
        self.assertIn("intercept -1.50", fit_words([0.0, 1.0, 2.0], [-1.5, -0.5, 0.5]))

    def test_the_numbers_are_those_of_the_line_the_chart_draws(self):
        import numpy as np
        from semlab.plot.scatter import least_squares
        from semlab.ui.fitwords import line_fit
        rng = np.random.RandomState(3)
        x = rng.normal(50, 5, 400)
        y = 0.8 * x + 9 + rng.normal(0, 1, 400)
        b, a, _ = least_squares(x, y)
        got = line_fit(x, y)
        self.assertAlmostEqual(got[0], b, places=12)
        self.assertAlmostEqual(got[1], a, places=12)

    def test_the_fit_of_a_large_run_stays_inside_a_frame(self):
        """ui.md 9: computed on the Tk thread from the points the chart holds; 200,000 points (more than any run
        here: sample_data's largest STR run holds about 12,000) take a few ms."""
        import numpy as np
        from semlab.ui.fitwords import fit_words
        rng = np.random.RandomState(1)
        x = rng.normal(50, 5, 200000)
        y = x + rng.normal(0, 1, 200000)
        fit_words(x, y)
        t0 = time.perf_counter()
        for _ in range(5):
            fit_words(x, y)
        ms = (time.perf_counter() - t0) * 1000 / 5
        print("\n[fit] 200,000 points: %.1f ms" % ms)
        self.assertLess(ms, 25.0)


class RadiusWordsTest(unittest.TestCase):
    def test_points_per_die_named_by_wafer_label(self):
        import numpy as np
        from semlab.ui.project import wafer_label
        from semlab.ui.widgets.radius import radius_points
        dies = {("L1", "W1"): {"x": np.array([0.0, 1.0, 2.0]), "y": np.array([0.0, 0.0, 1.0]),
                               "pred": np.array([50.0, 51.0, np.nan]), "tem": np.array([49.0, np.nan, 48.0]),
                               "seen": ["train", "new", "train"], "radius": np.array([10.0, 20.0, 30.0])},
                ("L1", "W2"): {"x": np.array([0.0, 1.0]), "y": np.array([0.0, 0.0]), "pred": np.array([52.0, 53.0]),
                               "tem": np.array([np.nan, np.nan]), "seen": ["new", "new"],
                               "radius": np.array([np.nan, 15.0])}}
        p = radius_points(dies, [("L1", "W1"), ("L1", "W2")])
        self.assertEqual(p["x"], [10.0, 20.0, 15.0])                 # the NaN prediction and the NaN radius left out
        self.assertEqual(p["y"], [50.0, 51.0, 53.0])
        self.assertEqual(p["groups"], [wafer_label("L1", "W1")] * 2 + [wafer_label("L1", "W2")])
        self.assertEqual(p["marked"], [True, False, False])
        self.assertEqual(p["no_radius"], 1)
        self.assertEqual(p["n_dies"], 5)
        self.assertEqual(p["keys"][2], ("L1", "W2", 1, 0))
        self.assertIn("TEM: 49, residual -1", p["labels"][0])
        self.assertNotIn("TEM", p["labels"][1])
        one = radius_points(dies, [("L1", "W2")])
        self.assertEqual(len(one["x"]), 1)

    def test_a_runs_dies_from_its_predictions(self):
        import numpy as np
        import pandas as pd
        from semlab.ui.tabs.model_jobs import run_dies
        pred = pd.DataFrame({"LOTID": ["L1"] * 4, "WAFERID": ["W1", "W1", "W1", "W2"], "XINDEX": [0, 0, 1, 0],
                             "YINDEX": [0, 0, 0, 0], "y": [10.0, 12.0, 20.0, 30.0], "y_pred": [11.0, 13.0, 19.0, 33.0],
                             "WAFERRADIUS": [5.0, 7.0, 40.0, 3.0]})
        rd = run_dies(pred)
        self.assertTrue(rd["has_radius"])
        self.assertEqual(rd["wafers"], [("L1", "W1"), ("L1", "W2")])
        d = rd["dies"][("L1", "W1")]
        self.assertEqual(list(d["pred"]), [12.0, 19.0])           # the die's rows averaged
        self.assertEqual(list(d["tem"]), [11.0, 20.0])
        self.assertEqual(list(d["radius"]), [6.0, 40.0])
        old = run_dies(pred.drop(columns=["WAFERRADIUS"]))      # a run saved before W7
        self.assertFalse(old["has_radius"])
        self.assertTrue(np.isnan(old["dies"][("L1", "W2")]["radius"]).all())

    def test_die_radius_reads_the_care_area_rows(self):
        import numpy as np
        import pandas as pd
        from semlab.ui.predict_jobs import die_radius_of
        frame = pd.DataFrame({"LOTID": ["L1"] * 5, "WAFERID": ["W1"] * 5, "XINDEX": [0, 0, 0, 1, 1],
                              "YINDEX": [0, 0, 0, 0, 0], "CAREAREA": ["LE500", "LE500", "LE700", "LE500", "LE700"],
                              "WAFERRADIUS": [10.0, 12.0, 90.0, 50.0, 99.0]})
        dies = pd.DataFrame({"LOTID": ["L1", "L1", "L1"], "WAFERID": ["W1", "W1", "W1"], "XINDEX": [0, 1, 5],
                             "YINDEX": [0, 0, 0]})
        r = die_radius_of(frame, "LE500", dies)
        self.assertEqual(list(r[:2]), [11.0, 50.0])
        self.assertTrue(np.isnan(r[2]))
        self.assertTrue(np.isnan(die_radius_of(frame.drop(columns=["WAFERRADIUS"]), "LE500", dies)).all())


class FitRadiusAppTest(tp.PredictApp):
    """On the application of test_predict (its own instance: the class makes its workspace)."""

    def test_1_model_parity_draws_the_fit_and_says_it_outside_the_plot(self):
        import numpy as np
        m, app = self.m, self.app
        app.select_tab("model")
        self.idle()
        m.test_action("set_page", page="result")
        self.idle()
        st = m.test_state()
        cap = st["parity"]["caption"]
        v = m._current()["view"]["parity"]
        b, a = np.polyfit(np.asarray(v["y"], float), np.asarray(v["y_pred"], float), 1)
        self.assertEqual(cap, "fit: slope %.2f, intercept %+.2f (solid)   y = x (dashed)" % (b, a), cap)
        ch = m.charts["parity"]
        self.assertEqual(ch.shown.what, "data")
        self.assertIn("caption", ch.shown.outside)            # under the plot, not over it (D-47)
        print("\n[fit] Model parity: n %d, %s" % (v["n"], cap))

    def test_2_model_radius_page_holds_every_die_of_the_run(self):
        m, app = self.m, self.app
        app.select_tab("model")
        self.idle()
        m.test_action("set_page", page="radius")
        self.idle()
        st = m.test_state()["radius"]
        self.assertEqual(st["message"], "", st)
        self.assertEqual(st["n"], 24, st)                     # the run's 24 TEM dies of LOT01
        self.assertEqual(st["shown"]["tem"], 24)
        self.assertEqual(st["what"], "data")
        self.assertIn("against the wafer radius (STR, LOWO)", st["title"])
        m.test_action("set_page", page="result")
        self.idle()
        self.assertEqual(app.errors, [])

    def test_3_experiments_parity_and_radius(self):
        import numpy as np
        e, app = self.e, self.app
        app.select_tab("experiments")
        self.idle()
        exp = e.test_state()["experiments"][0][0]
        e.test_action("select", exp_id=exp)
        self.idle()
        e.test_action("set_page", page="parity")
        self.idle()
        st = e.test_state()
        cap = st["captions"]["parity"]
        p = st["detail_data"]["parity"]
        b, a = np.polyfit(np.asarray(p["y"], float), np.asarray(p["y_pred"], float), 1)
        self.assertTrue(cap.startswith("R2 = "), cap)
        self.assertIn("\nfit: slope %.2f, intercept %+.2f (solid)   y = x (dashed)" % (b, a), cap)
        e.test_action("set_page", page="radius")
        self.idle()
        st = e.test_state()
        self.assertEqual(st["radius"]["n"], 24, st["radius"])
        self.assertEqual(st["drawn"].get("radius"), 1)
        e.test_action("set_page", page="summary")
        self.idle()
        self.assertEqual(app.errors, [])

    def test_4_predict_radius_all_wafers_one_wafer_and_the_linked_die(self):
        p = self.on_all()
        page = self.e.page
        page.act_set_view("radius_all")
        self.idle()
        p = self.e.test_state()["predict"]
        r = p["radius"]
        self.assertEqual(p["view"], "radius_all")
        self.assertEqual(r["what"], "data", r)
        self.assertEqual(r["groups"], 5, r)                   # five wafers of three csv
        self.assertEqual(r["n"], p["counts"]["dies"], r)      # one point per die predicted
        self.assertEqual(r["tem"], 24)                        # the TEM dies of LOT01
        self.assertEqual(r["marked"], 24)                     # 12 training dies on each LOT01 wafer
        self.assertEqual(r["no_radius"], 0)
        self.assertIn("Every wafer (5)", p["radius_title"])
        # one wafer: the one picked in the Wafers list
        self.e.test_action("select_wafer", wafer=("LOT01", "LOT01_grid:W01"))
        page.act_set_view("radius")
        self.idle()
        p = self.e.test_state()["predict"]
        self.assertEqual((p["radius"]["groups"], p["radius"]["tem"], p["radius"]["marked"]), (1, 12, 12), p["radius"])
        self.assertTrue(p["radius_title"].startswith("LOT01"), p["radius_title"])
        # a die picked on the Radius chart is the die selected on the map, and the reverse
        key = page.radius_pts["keys"][3]
        self.assertTrue(page.act_pick_die(key))
        p = self.e.test_state()["predict"]
        self.assertEqual(p["picked_die"], key)
        self.assertEqual(p["map_selected"], (key[2], key[3]))
        self.assertEqual(p["radius"]["selected"], 3)
        page.act_set_view("map")
        other = page.radius_pts["keys"][5]
        page._map_die_clicked((other[2], other[3]))
        page.act_set_view("radius")
        self.idle()
        self.assertEqual(self.e.test_state()["predict"]["radius"]["selected"], 5)
        # all wafers: a die of another wafer picks that wafer in the list
        page.act_set_view("radius_all")
        self.idle()
        far = next(k for k in page.radius_pts["keys"] if k[0] != "LOT01")
        self.assertTrue(page.act_pick_die(far))
        p = self.e.test_state()["predict"]
        self.assertEqual(p["picked_wafer"], (far[0], far[1]))
        self.assertEqual(p["map_selected"], (far[2], far[3]))
        page.act_set_view("map")
        self.idle()
        self.assertEqual(self.app.errors, [])

    def test_5_a_shown_tab_raises_and_hidden_ones_stay_mapped_until_a_plot_size_change(self):
        app = self.app
        for t in ("model", "experiments"):
            app.select_tab(t)
            self.idle()
        model_frame = app.tab("model").frame
        self.assertTrue(model_frame.winfo_ismapped())          # stacked under Experiments, not unmapped
        self.assertFalse(app.shows(app.tab("model").charts["parity"]))
        self.assertTrue(app.shows(app.tab("experiments").frame))
        before = app.plot_scale()
        app.set_plot_scale(1.25, say=False)
        self.assertFalse(model_frame.winfo_ismapped())         # parked: its charts redraw when shown
        app.set_plot_scale(before, say=False)
        app.select_tab("model")
        self.idle()
        self.assertTrue(model_frame.winfo_ismapped())
        # keyboard traversal never stops in a hidden tab: the focus goes to the tab strip
        from unittest import mock
        hidden = app.tab("experiments").frame
        with mock.patch.object(app.notebook, "focus_set") as fs:
            app._focus_guard(type("E", (), {"widget": hidden})())
            app._focus_guard(type("E", (), {"widget": model_frame})())       # the shown tab: left alone
        self.assertEqual(fs.call_count, 1)
        self.assertEqual(app.errors, [])


if __name__ == "__main__":
    unittest.main()
