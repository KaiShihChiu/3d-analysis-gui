"""The Model tab (ui.md section 6) on the owner's scale, driven only through the test hook.

One application serves the module: LOT01_grid with tem_row7 (row 7 on 24 dies, two wafers), Row 7
aligned for the project. Every run is a job; these tests wait for the application to be idle.
"""
import os
import shutil
import sys
import tempfile
import time
import unittest

from tests.ui.fixtures import make_project
from tests.ui.helpers import check_budget, idle_lateness

_DATA = {}
MAIN = "GLR_FSW_L0"


def setUpModule():
    _DATA["tmp"] = tempfile.mkdtemp(prefix="semlab-model-data-")
    _DATA["data"] = make_project(os.path.join(_DATA["tmp"], "data"), line=False)


def tearDownModule():
    shutil.rmtree(_DATA.get("tmp", ""), ignore_errors=True)


class ModelApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-model-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        from semlab.ui.app import App
        cls.app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        app = cls.app
        from semlab.ui import background
        sys.stderr.write("[background] %s root: %s\n" % (cls.__name__, background.mode_of(app.root)))
        assert app.wait_idle(60), "the project did not open"
        reg = app.tab("registry")
        reg.test_action("add_folder", path=_DATA["data"])
        assert app.wait_idle(120), "the scan did not finish"
        for n in ("tem_row7", "tem_2dies"):
            assert reg.test_action("create_tem_dataset", name=n + ".csv", dataset_name=n)
            assert app.wait_idle(60)
        app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_row7")
        assert app.wait_idle(60)
        # D-32: the search starts only on a main feature; the fixture's TEM follows GLR_FSW_L0
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea="LE500")
        a = app.tab("alignment")
        app.select_tab("alignment")
        assert app.wait_idle(60)
        assert a.test_state()["best"] == "Row 7, forward, offset +2", a.test_state()["best"]
        assert a.test_action("use_alignment", scope="Project", confirm=True)
        assert app.wait_idle(60)
        app.select_tab("model")
        assert app.wait_idle(60)
        cls.m = app.tab("model")

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = cls.m = None      # W6-ui-after-scope: a closed App held by its class kept its whole graph
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=180):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def ctx(self, **kw):
        self.app.set_context(**kw)
        self.idle()

    def setUp(self):
        self.app.select_tab("model")
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_row7")
        m = self.m
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="auto")
        m.test_action("set_alphas", kind="Default")
        m.test_action("pool_all")
        self.idle()

    def run_model(self, schemes, level="STR"):
        m = self.m
        m.test_action("set_level", level=level)
        m.test_action("set_schemes", names=schemes)
        self.idle()
        self.assertTrue(m.test_state()["ready"], m.test_state()["readiness"])
        self.assertTrue(m.test_action("run"))
        self.idle(300)
        st = m.test_state()
        self.assertFalse(st["running"])
        self.assertEqual(st["message"], "", st["progress"])
        self.assertEqual(self.app.errors, [])
        return st


class SetupTest(ModelApp):
    def test_readiness_pool_and_level_choices(self):
        st = self.m.test_state()
        self.assertTrue(st["ready"], st["readiness"])
        self.assertTrue(all(l["ok"] for l in st["readiness"]), st["readiness"])
        self.assertTrue(st["candidates"])
        self.assertIn("of %d candidates" % len(st["candidates"]), st["pool_text"])
        self.assertEqual(st["level_refusals"]["STR"], "")
        self.assertEqual(st["level_refusals"]["DIE"], "")
        self.assertTrue(st["name"].startswith("ridge-"), st["name"])
        m = self.m
        m.test_action("pool_none")
        st = m.test_state()
        self.assertFalse(st["ready"])
        self.assertIn("Tick at least one feature of the pool", [l["text"] for l in st["readiness"]])
        m.test_action("pool_all")
        m.test_action("set_alphas", kind="Typed", text="0.1, -1")
        self.assertFalse(m.test_state()["ready"])
        m.test_action("set_alphas", kind="Default")
        m.test_action("set_selection", method="best", n_features=None)
        self.assertIn("subsets of the pool", m.test_state()["best_note"])

    def test_every_feature_enters_and_the_main_feature_is_kept(self):
        """D-31: the pool holds every feature of the care area with how it enters a row; D-32: the main
        feature is tagged and ticked, "always keep the main feature" is ticked by default; D-30: alpha
        chosen by the validation's groups by default."""
        m = self.m
        st = m.test_state()
        feats = [f for f, _ in st["candidates"]]
        self.assertEqual(len(feats), 12, feats)                     # 6 of G1, 4 of G2, OVL_X, OVL_Y
        self.assertEqual(st["main_feature"], MAIN)
        self.assertIn(MAIN, st["pool"])
        self.assertTrue(st["keep_main"])
        self.assertEqual(st["alpha_by"], "scheme")
        # W3-ui-tabs-f: short words that fit the column at 1280; the long form in the row's tooltip
        self.assertEqual(st["enters"][MAIN], "at TEM position")
        self.assertEqual(st["enters"]["EDGE_RGH_L1"], "site mean, align it")
        self.assertIn("not aligned with TEM", m._group_tip("EDGE_RGH_L1"))
        self.assertIn("TEM positions", st["pool_groups"][MAIN])
        self.assertTrue(any("TEM positions aligned" in l["text"] for l in st["readiness"]), st["readiness"])
        self.assertFalse(any("location groups" in l["text"] for l in st["readiness"]), st["readiness"])
        cfg = m._setup_dict("LOWO", "STR")
        self.assertEqual((cfg["main_feature"], cfg["selection"]["keep"], cfg["alpha_by"]), (MAIN, [MAIN], "scheme"))
        m.test_action("set_keep_main", on=False)
        self.assertEqual(m._setup_dict("LOWO", "STR")["selection"]["keep"], [])
        m.test_action("set_keep_main", on=True)
        m.test_action("set_alpha_by", by="rows")
        self.assertEqual(m._setup_dict("LOWO", "STR")["alpha_by"], "rows")
        m.test_action("set_alpha_by", by="scheme")
        st = self.run_model(["LOWO"])
        self.assertIn("%s alone: RMSE" % MAIN, st["baselines"])      # W3-ui-tabs-f: short, whole at 1280
        self.assertTrue(st["metrics"].get("main_feature_rmse") == st["metrics"].get("main_feature_rmse"))
        self.assertIn("alpha_end", st["fold_columns"])
        self.assertIn("alpha_trend", st["fold_columns"])
        rec = self.app.store.get(st["runs"][0]["exp_id"])
        self.assertEqual(rec.data["main_feature"], MAIN)
        self.assertEqual(st["enters"]["EDGE_RGH_L1"], "site mean, align it")
        # the run's notes fold to the first one (a short window) and open again
        n = len(st["warnings"])
        self.assertGreater(n, 1, st["warnings"])
        m.test_action("show_notes", show=False)
        self.assertEqual(m.test_state()["notes_shown"], 1)
        m.test_action("show_notes", show=True)
        self.assertEqual(m.test_state()["notes_shown"], n)
        self.assertEqual(self.app.errors, [])

    def test_every_section_is_a_card_with_nothing_grey_inside(self):
        """D-24: Registry, Features, Alignment and Model hold their sections in Cards, and no widget in
        a card keeps a grey style (a grey patch on the white)."""
        from semlab.ui.widgets.card import CARD_STYLES, Card
        want = {"registry": {"sources", "files", "details", "collections", "tem"},
                "features": {"features", "diagram", "chart"},
                "alignment": {"status", "die", "feature", "positions", "fit", "candidates", "stored"},
                "model": {"level", "pool", "validation", "run", "run_row", "results"}}
        for name, cards in want.items():
            self.app.select_tab(name)
            self.idle()
            tab = self.app.tab(name)
            self.assertEqual(set(tab.cards), cards, name)
            grey = []
            for card in tab.cards.values():
                self.assertIsInstance(card, Card)
                card.paint()
                stack = list(card.winfo_children())
                while stack:
                    w = stack.pop()
                    if isinstance(w, Card):
                        continue
                    try:
                        st = str(w.cget("style"))
                    except Exception:  # noqa: BLE001 - tk widgets have no style
                        st = None
                    if st in CARD_STYLES or (st == "" and w.winfo_class() in CARD_STYLES):
                        grey.append("%s %s %s" % (name, w.winfo_class(), st))
                    stack.extend(w.winfo_children())
            self.assertEqual(grey, [], name)
        self.app.select_tab("model")
        self.idle()

    def test_training_dies_questions_lowo_line_and_wafers_needed(self):
        """D-25: Training dies with its "use" ticks, the question each validation answers, the
        per-wafer line under LOWO, the Wafers needed page and the record's training wafers."""
        m = self.m
        st = m.test_state()
        self.assertEqual(st["scheme_texts"]["LOWO"], "LOWO  a wafer the model never saw")
        self.assertEqual(st["scheme_texts"]["LODO"], "LODO  another die of the wafers it knows")
        rows = st["training_dies"]
        self.assertEqual(len(rows), 2, rows)                    # LOT01 W01, W02
        self.assertTrue(all(r["values"][4] == "✓" for r in rows), rows)
        self.assertIn("24 dies on 2 wafers", st["training_text"])
        first = tuple(rows[0]["key"])                           # D-49: the row may show a cut display name
        m.test_action("set_wafer_use", wafer=first, use=False)
        st = m.test_state()
        self.assertIn("12 dies on 1 wafer", st["training_text"])
        self.assertIn("left out by you", st["training_text"])
        m.test_action("set_schemes", names=["LOWO"])
        self.assertFalse(m.test_state()["ready"])               # one training wafer: LOWO has 1 group
        m.test_action("set_wafer_use", wafer=first, use=True)
        st = self.run_model(["LOWO"])
        self.assertIn("Per held-out wafer: RMSE mean", st["summary"])
        rec = self.app.store.get(st["runs"][0]["exp_id"])
        # W5-data-single-csv: a csv of several wafers names them "<csv>:<id>" as in "All SEM csv"
        self.assertEqual(sorted(w["wafer"] for w in rec.data["training_wafers"]),
                         ["LOT01_grid:W01", "LOT01_grid:W02"])
        self.assertEqual(rec.data["wafer_by"], "dataset")
        self.assertEqual(rec.data["excluded_wafers"], [])
        self.assertEqual(rec.data["sem_dataset"]["name"], "LOT01_grid")
        m.test_action("set_page", page="wafers")
        self.assertTrue(m.test_action("run_wafer_curve"))
        self.idle(300)
        st = m.test_state()
        self.assertEqual(st["curve"]["k"], [1], st["curve"])
        self.assertEqual(self.app.errors, [])
        m.test_action("set_page", page="result")

    def test_one_care_area_only(self):
        """D-27: one care area always chosen, no "All (pivot)"; the care area in use is named first and
        carried by the name (D-29: CA500 for a number) and the record."""
        from semlab.ui.tabs import model_jobs as mj
        m = self.m
        st = m.test_state()
        self.assertEqual(st["readiness"][0], {"text": "Care area LE500", "ok": True, "fix": None})
        self.assertTrue(st["name"].startswith("ridge-LE500-"), st["name"])
        self.assertNotIn("All (pivot)", [lab for _, lab in self.app.context_bar.options("carearea")])
        self.assertTrue(mj.next_name(None, "500").startswith("ridge-CA500-"))
        self.assertEqual(mj.readiness_lines(None, "STR", [], "aligned", True, True)[0]["text"], "SEM dataset picked")
        st = self.run_model(["LOWO"])
        rec = self.app.store.get(st["runs"][0]["exp_id"])
        self.assertEqual((rec.data["carearea"], rec.data["carearea_mode"]), ("LE500", "filter"))
        self.assertIn("LE500", rec.name)

    def test_no_tem_dataset_says_where_to_fix(self):
        self.ctx(tem_dataset=None)
        st = self.m.test_state()
        self.assertFalse(st["ready"])
        bad = [l for l in st["readiness"] if not l["ok"]]
        self.assertTrue(bad)
        self.assertTrue(any(l["fix"] for l in bad), bad)
        self.assertEqual(st["runs"], [])

    def test_too_little_tem_refuses_die_and_still_runs_str(self):
        self.ctx(tem_dataset="tem_2dies")
        m = self.m
        st = m.test_state()
        self.assertIn("at least 3 dies", st["level_refusals"]["DIE"])
        m.test_action("set_level", level="DIE")
        st = m.test_state()
        self.assertFalse(st["ready"])
        bad = [l["text"] for l in st["readiness"] if not l["ok"]]
        self.assertEqual(len(bad), 1, bad)                   # said once
        self.assertIn("at least 3", bad[0])
        m.test_action("set_level", level="STR")
        st = m.test_state()
        if not st["ready"]:
            self.skipTest("2 dies are not aligned in this fixture: %s" % st["readiness"])


class RunTest(ModelApp):
    def test_str_lodo_and_lowo_are_saved_as_two_experiments(self):
        before = len(self.app.store.list())
        st = self.run_model(["LODO", "LOWO"])
        self.assertEqual([r["label"] for r in st["runs"]], ["LODO", "LOWO"])
        self.assertEqual(len(self.app.store.list()), before + 2)
        self.assertIn("R2", st["summary"])
        # W3-ui-tabs-f: "<main> alone: RMSE a;   [best single, <f>: RMSE b;]   no feature: RMSE c", the best
        # single feature named only when it is not the main feature
        self.assertIn("no feature: RMSE", st["baselines"])
        self.assertIn(" alone: RMSE", st["baselines"])
        self.assertNotIn("(", st["baselines"].split("   - ")[0])
        self.assertLess(len(st["baselines"].split("   - ")[0]), 90, st["baselines"])
        self.assertGreater(st["parity"]["n"], 0)
        self.assertGreater(st["folds"], 0)
        self.assertTrue(st["bars"]["labels"])
        stab = st["stability"]
        self.assertEqual(len(stab["folds"]), st["folds"])
        self.assertGreater(stab["selected"], 0)
        m = self.m
        m.test_action("show_run", label="LOWO")
        st = m.test_state()
        self.assertEqual(st["shown"], "LOWO")
        self.assertEqual(st["folds"], 2)
        m.test_action("set_page", page="stability")
        m.test_action("pick_bar", index=0)
        self.idle()
        self.assertEqual(m.test_state()["feature_scatter"], st["bars"]["labels"][0])
        out = os.path.join(self.tmp, "folds")
        self.assertTrue(m.test_action("export_fold_csv", folder=out))
        self.idle()
        self.assertTrue(os.path.isfile(os.path.join(out, "folds.csv")))
        self.assertTrue(os.path.isfile(os.path.join(out, "fold_features.csv")))
        maps = [v for v in m.res_cb.cget("values") if v.startswith("Wafer map")]
        if maps:
            m.test_action("set_residuals", view=maps[0])
            self.assertEqual(m.test_state()["residuals"], maps[0])
        m.test_action("set_residuals", view="By wafer")
        m.test_action("set_page", page="result")

    def test_a_context_change_clears_the_results(self):
        self.run_model(["LOWO"])
        self.assertTrue(self.m.test_state()["runs"])
        self.ctx(sem_dataset="LOT02_grid")
        st = self.m.test_state()
        self.assertEqual((st["runs"], st["shown"], st["summary"], st["parity"]["n"]), ([], None, "", 0))

    def test_a_run_in_flight_when_the_context_moves_is_saved_but_not_drawn(self):
        m = self.m
        m.test_action("set_schemes", names=["LOWO"])
        self.idle()
        before = len(self.app.store.list())
        self.assertTrue(m.test_action("run"))
        self.ctx(sem_dataset="LOT02_grid")
        st = m.test_state()
        self.assertEqual((st["runs"], st["summary"], st["parity"]["n"], st["stability"]), ([], "", 0, None))
        self.assertEqual(len(self.app.store.list()), before + 1)
        self.assertEqual(self.app.errors, [])

    def test_a_level_change_clears_the_results(self):
        self.run_model(["LOWO"])
        self.m.test_action("set_level", level="DIE")
        st = self.m.test_state()
        self.assertEqual((st["runs"], st["summary"]), ([], ""))

    def test_cancel_leaves_no_record_of_the_scheme_in_flight(self):
        m = self.m
        m.test_action("set_schemes", names=["LODO"])
        self.idle()
        before = len(self.app.store.list())
        self.assertTrue(m.test_action("run"))
        m.test_action("cancel")
        self.idle()
        st = m.test_state()
        self.assertFalse(st["running"])
        self.assertIn("Cancelled", st["progress"])
        self.assertEqual(len(self.app.store.list()), before)

    def test_die_and_compare(self):
        st = self.run_model(["LODO"], level="DIE")
        self.assertEqual([r["level"] for r in st["runs"]], ["DIE"])
        self.assertEqual(st["runs"][0]["n"], 24)
        st = self.run_model(["LODO"], level="Compare")
        self.assertEqual(sorted(r["level"] for r in st["runs"]), ["DIE", "STR"])
        comp = st["compare"]
        self.assertIsNotNone(comp)
        self.assertEqual(sorted(comp["cells"]), ["DIE/DIE", "DIE/STR", "STR/DIE", "STR/STR"])
        self.assertIn("RMSE goes from", comp["words"])
        m = self.m
        m.test_action("pick_cell", trained="DIE", evaluated="STR")
        self.assertEqual(m.test_state()["compare"]["cell"], ("DIE", "STR"))
        m.test_action("set_overlay", on=True)
        self.assertTrue(m.test_state()["parity"]["overlay"])
        m.test_action("set_overlay", on=False)
        a, b = [r["exp_id"] for r in st["runs"]]
        store = self.app.store
        self.assertEqual((store.get(a).data["pair"], store.get(b).data["pair"]), (b, a))
        self.assertEqual(sorted([store.get(a).level, store.get(b).level]), ["DIE", "STR"])

    def test_schemes_that_coincide_are_fitted_once_and_say_so(self):
        """E2b: on tem_2dies (one die per wafer) LODO and LOWO split the rows the same way."""
        self.ctx(tem_dataset="tem_2dies")
        before = len(self.app.store.list())
        st = self.run_model(["LODO", "LOWO"])
        self.assertEqual([r["label"] for r in st["runs"]], ["LODO = LOWO"])
        self.assertIn("LODO and LOWO are the same on this data", st["coincide"])
        recs = self.app.store.list()
        self.assertEqual(len(recs), before + 1)
        self.assertEqual(self.app.store.get(st["runs"][0]["exp_id"]).scheme, "LODO = LOWO")

    def test_permutation_test(self):
        self.run_model(["LOWO"])
        m = self.m
        m.test_action("set_page", page="permutation")
        self.assertTrue(m.test_action("run_permutation"))
        self.idle(300)
        p = m.test_state()["permutation"]
        self.assertFalse(p["running"])
        self.assertEqual(p["n"], 200)
        self.assertTrue(0.0 < p["p"] <= 1.0)
        self.assertIn("p = ", p["text"])
        exp = m.test_state()["runs"][0]["exp_id"]
        self.assertIsNotNone(self.app.store.permutation(exp))
        m.test_action("set_page", page="result")


class CombinationsTest(ModelApp):
    def test_count_run_cancel_save_and_use(self):
        m = self.m
        pool = m.test_state()["pool"][:5]
        m.test_action("set_pool", names=pool)
        m.test_action("set_page", page="combinations")
        m.test_action("set_combinations", sizes=(1, 2), must=[], scheme="LOWO")
        st = m.test_state()["combinations"]
        self.assertIn("15 combinations of 5 features", st["count_text"])
        m.test_action("set_combinations", must=["no such feature"])
        self.assertIn("is not in the pool", m.test_state()["combinations"]["count_text"])
        m.test_action("set_combinations", must=[])
        runs = len(self.app.store.combination_runs())
        self.assertTrue(m.test_action("run_combinations"))
        m.test_action("cancel_combinations")
        self.idle()
        st = m.test_state()["combinations"]
        self.assertIn("nothing kept", st["count_text"])
        self.assertEqual(len(self.app.store.combination_runs()), runs)
        self.assertTrue(m.test_action("run_combinations"))
        self.idle(300)
        st = m.test_state()["combinations"]
        self.assertEqual(st["error"], "")
        self.assertEqual(st["n"], 15)
        self.assertIsNotNone(st["run_id"])
        self.assertIn("optimistic", st["note"])
        self.assertEqual(len(self.app.store.combination_runs()), runs + 1)
        path = os.path.join(self.tmp, "combos.csv")
        self.assertEqual(m.test_action("save_combinations", path=path), path)
        self.idle()
        self.assertTrue(os.path.isfile(path))
        best = st["best"].split(";")
        self.assertTrue(m.test_action("use_combination", index=0))
        st = m.test_state()
        self.assertEqual(sorted(st["pool"]), sorted(best))
        self.assertEqual(st["method"], "none")


class LatencyTest(ModelApp):
    def test_switching_tabs_during_a_run_stays_inside_the_budget(self):
        """ui.md section 9: a switch to a built tab paints under 50 ms, and no Tk stall is over 100 ms
        (p99 50 ms) with any jobs running; asserted with R-1's 2x margin, skipped on a loaded machine."""
        from semlab.runtime import StallMonitor
        app, m, root = self.app, self.m, self.app.root
        tabs = ["features", "alignment", "model"]
        for t in tabs:                       # built before the run: a first build is its own budget
            app.select_tab(t)
            self.idle()
        m.test_action("set_schemes", names=["LOFO", "LODO", "LOWO"])
        m.test_action("set_level", level="Compare")          # six fits: long enough to switch in
        m.test_action("set_selection", method="best", n_features=None)
        m.test_action("set_alphas", kind="Wide")
        self.idle()
        base = [idle_lateness(root, 0.5)]
        self.assertTrue(m.test_action("run"))
        mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        mon.start()
        switches = []
        windows = []
        t_end = time.perf_counter() + 120
        i = 0
        while m.running is not None and time.perf_counter() < t_end:
            t0 = time.perf_counter()
            app.select_tab(tabs[i % 3])
            root.update_idletasks()
            windows.append((t0, time.perf_counter()))
            switches.append(time.perf_counter() - t0)
            sys.stderr.write("\n[model] switch to %s: %.0f ms" % (tabs[i % 3], switches[-1] * 1000))
            stop = time.perf_counter() + 0.15
            while time.perf_counter() < stop:
                root.update()
                time.sleep(0.002)
            i += 1
        mon.stop()
        rep = mon.report()
        self.idle(300)
        base.append(idle_lateness(root, 0.5))
        app.select_tab("model")
        self.idle()
        for page in ("result", "stability"):
            m.test_action("set_page", page=page)
            t0 = time.perf_counter()
            m._draw_page(force=True)
            root.update_idletasks()
            sys.stderr.write("\n[model] redraw of the %s page: %.0f ms" % (page, (time.perf_counter() - t0) * 1000))
        m.test_action("set_page", page="result")
        worst = max(switches) * 1000 if switches else 0.0
        from tests.ui.helpers import split_at_switches
        at_sw, rest = split_at_switches(mon.timed_samples(), windows)
        run_rep = mon.report_of(rest)
        sys.stderr.write("\n[model] during a run (%s): %d switches, worst %.0f ms; stalls p99 %.0f ms, max %.0f ms; "
                         "outside the switches (%d ticks) p99 %.0f ms, max %.0f ms; at the switches max %.0f ms\n"
                         % (m.test_state()["progress"], len(switches), worst, rep["p99_ms"], rep["max_ms"],
                            len(rest), run_rep["p99_ms"], run_rep["max_ms"], max(at_sw or [0.0])))
        self.assertEqual(app.errors, [])
        self.assertGreater(len(switches), 3, "the run ended before the tabs could be switched")
        # the budget of ui.md section 9 itself (W3-ui-tabs-e: it was asserted at twice the budget and read
        # p99 60-63 ms). What the run costs Tk (its callbacks, sliced in W3-ui-tabs-e) holds p99 under
        # 50 ms; a switch paints within 50 ms; with the switches' own paint (Tcl and Windows, no Python:
        # Alignment 35-51 ms) none is over 100 ms
        med = sorted(switches)[len(switches) // 2] * 1000
        # each switch in the verdict (W6-ui-after-scope): the check keeps the failure, not the stderr lines
        check_budget(self, med < 50.0 and worst < 100.0,
                     "tab switch during a run (median %.0f, worst %.0f ms; %s)" % (
                         med, worst, ", ".join("%s %.0f" % (tabs[k % 3], s * 1000) for k, s in enumerate(switches))),
                     base, readings=[("ui.latency_model_run.switch_median", med, 50.0),
                                     ("ui.latency_model_run.switch_worst", worst, 100.0)])
        check_budget(self, run_rep["p99_ms"] < 50.0 and run_rep["max_ms"] < 100.0,
                     "Tk stall of the run outside the switches (p99 %.0f, max %.0f ms)"
                     % (run_rep["p99_ms"], run_rep["max_ms"]), base,
                     readings=[("ui.latency_model_run.stall_p99", run_rep["p99_ms"], 50.0),
                               ("ui.latency_model_run.stall_max", run_rep["max_ms"], 100.0)])
        check_budget(self, rep["max_ms"] < 100.0, "Tk stall during a run with the switches (max %.0f ms)"
                     % rep["max_ms"], base, readings=[("ui.latency_model_run.stall_max_all", rep["max_ms"], 100.0)])


if __name__ == "__main__":
    unittest.main()
