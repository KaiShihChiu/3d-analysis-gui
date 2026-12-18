"""Registry, Features and Alignment on the owner's scale (600 positions per die, 50 dies per csv),
driven only through the test hook of contracts.md section 4, as qa will drive them.

One application and one project folder serve the whole module (building them costs about 10 s).
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from tests.ui.fixtures import make_project, workspace_copy
from tests.ui.helpers import check_budget, idle_lateness, settle

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PYTHON = sys.executable
_DATA = {}
MAIN = "GLR_FSW_L0"          # the fixture's TEM follows this feature (tests/data/synth.py)


def setUpModule():
    _DATA["tmp"] = tempfile.mkdtemp(prefix="semlab-tabs-data-")
    _DATA["data"] = make_project(os.path.join(_DATA["tmp"], "data"))


def tearDownModule():
    shutil.rmtree(_DATA.get("tmp", ""), ignore_errors=True)


def _register(app, data):
    """The project every class starts from: the fixture's folder scanned, its TEM file a dataset, the context."""
    reg = app.tab("registry")
    assert reg.test_state()["empty"]
    reg.test_action("add_folder", path=data)
    assert app.wait_idle(120), "the scan did not finish"
    assert reg.test_action("create_tem_dataset", name="tem_project.csv", dataset_name="tem_project")
    assert app.wait_idle(60)
    app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
    assert app.wait_idle(60)
    # D-32: no search starts on a feature nobody chose; the tests name the main feature first
    app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea="LE500")


class ProjectApp(unittest.TestCase):
    app = None
    DPI = None       # a display factor of its own (96: 100 %, 120: 125 %), whatever this machine's is
    REGISTER = False  # True: the class scans the folder itself through Registry (RegistryTest); else a copy of it

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-tabs-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        cls.data = _DATA["data"]
        from semlab.ui.app import App
        ws = os.path.join(cls.tmp, "ws")
        if not cls.REGISTER:
            # E-503: the registered workspace, made once (the steps of `_register`) and copied: 3 s of each class
            workspace_copy(("tabs", cls.data), ws, lambda a: _register(a, cls.data))
        cls._fpixels = None
        if cls.DPI:
            import tkinter as tk
            cls._fpixels = orig = tk.Misc.winfo_fpixels
            dpi = float(cls.DPI)
            tk.Misc.winfo_fpixels = lambda self, n: dpi if str(n) == "1i" else orig(self, n)
        cls.app = App(workspace=ws, test_mode=True)
        app = cls.app
        from semlab.ui import background
        sys.stderr.write("[background] %s root: %s at %d,%d\n" % (cls.__name__, background.mode_of(app.root),
                                                                 app.root.winfo_rootx(), app.root.winfo_rooty()))
        assert app.wait_idle(60), "the project did not open"
        if cls.REGISTER:
            _register(app, cls.data)
        else:
            app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
            assert app.wait_idle(60)

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = None          # W6-ui-after-scope: a closed App held by its class kept its whole graph
        if getattr(cls, "_fpixels", None) is not None:
            import tkinter as tk
            tk.Misc.winfo_fpixels = cls._fpixels
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=60):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def ctx(self, **kw):
        self.app.set_context(**kw)
        self.idle()


class RegistryTest(ProjectApp):
    REGISTER = True
    def test_scan_lists_files_and_fills_the_context(self):
        st = self.app.tab("registry").test_state()
        self.assertFalse(st["empty"])
        self.assertEqual(st["files_by_kind"], {"sem_csv": 3, "tem_csv": 4})
        self.assertEqual(len(st["sources"]), 1)
        labels = [lab for _, lab in self.app.context_bar.options("sem_dataset")]
        # D-25: the built-in collection first, a separator line, then each csv
        self.assertTrue(labels[0].startswith("All SEM csv ("), labels)
        self.assertEqual(labels[2:], ["LOT01_grid", "LOT02_grid", "LOT03_fewer_rows"])
        # D-27: one care area at a time, no "All (pivot)"; D-29: natural order
        cas = [lab for _, lab in self.app.context_bar.options("carearea")]
        self.assertNotIn("All (pivot)", cas)
        self.assertEqual(cas[0], "LE500")
        self.assertEqual(st["tem_datasets"][0]["n_dies"], 5)

    def test_collection_grouped_used_renamed_deleted(self):
        """D-25: Group as collection..., the Collections card, the collection in the context bar and
        the tabs working on it as on one csv, in one care area (D-27)."""
        app = self.app
        reg = app.tab("registry")
        ids = [v for v, lab in app.context_bar.options("sem_dataset") if lab in ("LOT01_grid", "LOT02_grid")]
        self.assertEqual(len(ids), 2)
        self.assertFalse(reg.test_action("group_collection", name="x", ids=[]))
        self.assertTrue(reg.test_action("group_collection", name="lots12", ids=ids))
        self.idle()
        st = reg.test_state()
        self.assertTrue(st["collections"][0]["builtin"])
        self.assertEqual(st["collections"][0]["name"], "All SEM csv")
        mine = [c for c in st["collections"] if c["name"] == "lots12"]
        self.assertEqual(mine[0]["members"], ["LOT01_grid", "LOT02_grid"])
        labels = [lab for _, lab in app.context_bar.options("sem_dataset")]
        self.assertTrue([l for l in labels if l.startswith("lots12 (")], labels)
        try:
            self.ctx(sem_dataset="lots12", carearea="LE500", tem_dataset="tem_project")
            wafers = [w for w, _ in app.context_bar.options("wafer") if w is not None]
            self.assertGreaterEqual(len(wafers), 3)
            self.assertEqual([lab for _, lab in app.context_bar.options("carearea")][0], "LE500")
            app.select_tab("alignment")
            self.idle()
            a = app.tab("alignment").test_state()
            self.assertIn("Care area LE500", a["in_use_text"])
            self.assertEqual(app.tab("alignment").prep.collection is not None, True)
            self.assertEqual(sorted(set(n for _, n in app.tab("alignment").prep.wafer_source.values())),
                             ["LOT01_grid", "LOT02_grid"])
            self.assertTrue(reg.test_action("rename_collection", name="lots12", new="lots 1-2"))
            self.idle()
            self.assertIn("lots 1-2", [c["name"] for c in reg.test_state()["collections"]])
            self.assertTrue(reg.test_action("delete_collection", name="lots 1-2", confirm=True))
            self.idle()
            self.assertNotIn("lots 1-2", [c["name"] for c in reg.test_state()["collections"]])
            self.assertEqual(app.errors, [])
        finally:
            app.select_tab("registry")
            self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")

    def test_tem_dataset_from_several_files(self):
        """D-25: a TEM file added under an existing dataset's name adds its values (append_tem_values)."""
        reg = self.app.tab("registry")
        d = reg.test_action("open_tem_dialog", name="tem_2dies.csv")
        self.idle()
        d.name_var.set("tem_project")
        self.assertEqual(d.create_btn.cget("text"), "Add to dataset")
        self.assertTrue(reg.test_action("dialog_create"))
        self.idle()
        t = [t for t in reg.test_state()["tem_datasets"] if t["name"] == "tem_project"]
        self.assertEqual(len(t), 1)
        self.assertEqual(t[0]["n_dies"], 5)          # the two dies were there already: replaced, not doubled
        self.assertEqual(self.app.errors, [])

    def test_sem_details_roles_and_kind_filter(self):
        reg = self.app.tab("registry")
        reg.test_action("select_file", name="LOT01_grid.csv")
        self.idle()
        st = reg.test_state()
        self.assertEqual(st["details"], "sem_csv")
        roles = dict(st["roles"])
        self.assertEqual(roles["XINDEX"], "Die X")
        self.assertEqual(roles["GLR_FSW_L0"], "Feature")
        self.assertIn("50 dies", st["summary"])
        self.assertIn("G1: 6", st["summary"])
        reg.test_action("set_kind", kind="tem_csv")
        self.assertEqual(reg.test_state()["files"], 4)
        reg.test_action("set_kind", kind="all")
        self.assertEqual(reg.test_state()["files"], 7)

    def test_mapping_dialog_and_editor_hold_600_structures(self):
        reg = self.app.tab("registry")
        d = reg.test_action("open_tem_dialog", name="tem_600.csv")
        self.idle()
        from semlab.ui.background import foreground_is, is_background
        for win in (self.app.root, d.top):          # D-18: mapped off screen, never the foreground
            self.assertTrue(win.winfo_ismapped())
            self.assertTrue(is_background(win))
            self.assertFalse(foreground_is(win))
        s = d.state()
        self.assertTrue(s["ok"], s)
        self.assertEqual(s["count"], "30000 values, 50 dies, 600 structures")
        self.assertLess(s["preview_cells_drawn"][1], 30)      # columns are virtual
        d.structs.check_visible(False)
        d.structs.check_range("T10", "T19")
        self.idle()
        self.assertEqual(d.state()["count"], "500 values, 50 dies, 10 structures")
        d.structs.check_visible(True)
        d.name_var.set("tem600")
        self.idle()
        self.assertTrue(reg.test_action("dialog_create"))
        self.idle()
        names = [t["name"] for t in reg.test_state()["tem_datasets"]]
        self.assertIn("tem600", names)
        ed = reg.test_action("edit_tem", name="tem600")
        self.idle()
        st = ed.state()
        self.assertEqual((st["dies"], st["structures"]), (50, 600))
        self.assertLess(st["cells_drawn"][1], 30)
        t0 = time.perf_counter()
        ed.grid.select(0, 599)
        ed.grid.paint()
        self.assertLess((time.perf_counter() - t0) * 1000.0, 100.0)
        self.assertEqual(reg.test_action("editor_paste", text="1.5\t2.5\n3.5\t4.5", row=0, col=0), (4, 0))
        self.assertTrue(reg.test_state()["editor"]["dirty"])
        self.assertFalse(reg.test_action("editor_close", confirm=False))     # unsaved: asks, and stays
        reg.test_action("editor_save")
        self.idle()
        self.assertFalse(reg.test_state()["editor"]["dirty"])
        self.assertTrue(reg.test_action("editor_close"))
        reg.test_action("delete_tem", name="tem600")
        self.idle()
        self.assertNotIn("tem600", [t["name"] for t in reg.test_state()["tem_datasets"]])

    def test_every_window_of_the_app_is_in_the_background(self):
        """D-18 (W3-ui-cloak): after the whole App is built and both dialogs, the shortcuts and a
        job's details are open, every toplevel of the process is cloaked (or off screen)."""
        import tkinter as tk
        from semlab.ui import background as bg
        from semlab.ui.widgets.jobs import show_details
        app = self.app
        reg = app.tab("registry")
        for name in ("features", "alignment", "registry"):
            app.select_tab(name)
        d = reg.test_action("open_tem_dialog", name="tem_2dies.csv")
        ed = reg.test_action("edit_tem", name="tem_project")
        app.show_shortcuts()

        class Failed(object):
            name, error, message = "a job", "Traceback: nothing", ""
        details = show_details(app.root, Failed())
        self.idle()
        app.root.update()

        def toplevels(w):
            out = [w] if isinstance(w, (tk.Tk, tk.Toplevel)) else []
            for c in w.winfo_children():
                out += toplevels(c)
            return out
        wins = toplevels(app.root)
        self.assertGreaterEqual(len(wins), 5)
        for w in wins:
            self.assertTrue(bg.is_background(w), "%s is not in the background" % w)
            self.assertFalse(bg.foreground_is(w))
        for w in (details,):
            w.destroy()
        ed.close()
        d.top.destroy()
        for w in toplevels(app.root)[1:]:
            w.destroy()
        self.idle()

    def test_tem_by_hand(self):
        reg = self.app.tab("registry")
        reg.test_action("new_tem_by_hand")
        self.assertTrue(reg.test_action("editor_add_die", lot="LOT01", wafer="W01", x=0, y=0))
        self.assertFalse(reg.test_action("editor_add_die", lot="LOT01", wafer="W01", x=0, y=0))
        for s in ("S1", "S2", "S3"):
            self.assertTrue(reg.test_action("editor_add_structure", name=s))
        reg.test_action("editor_paste", text="10\t11\t12")
        reg.editor.name_var.set("by_hand")
        reg.test_action("editor_save")
        self.idle()
        t = [t for t in reg.test_state()["tem_datasets"] if t["name"] == "by_hand"]
        self.assertEqual((t[0]["n_values"], t[0]["n_dies"], t[0]["origin"]), (3, 1, "manual"))
        reg.test_action("editor_close")
        reg.test_action("delete_tem", name="by_hand")
        self.idle()


class FeaturesTest(ProjectApp):
    def test_four_views_at_600_positions(self):
        app = self.app
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", wafer=None)
        app.select_tab("features")
        f = app.tab("features")
        self.idle()
        st = f.test_state()
        self.assertEqual(st["chart"]["kind"], "map")
        self.assertEqual(st["chart"]["n"], 50)
        self.assertEqual(st["diagram"]["n_points"], 600)
        self.assertEqual(st["features"][0][1], "G1")
        f.test_action("set_view", view="across")
        f.test_action("set_option", series="Row 7")
        self.idle()
        st = f.test_state()
        self.assertIn("along row 7 (20 positions", st["chart"]["title"])
        self.assertIn("Row 7 (20)", st["series_choices"])
        f.test_action("set_option", scope="All wafers")
        self.idle()
        self.assertIn("50 dies", f.test_state()["chart"]["title"])
        f.test_action("set_view", view="distribution")
        f.test_action("set_option", by="Die")
        self.idle()
        self.assertEqual(f.test_state()["chart"]["n"], 50)
        f.test_action("check", names=["GLR_FSW_L0", "GLR_BSW_L0"])
        f.test_action("set_view", view="scatter")
        self.idle()
        st = f.test_state()
        self.assertEqual(st["chart"]["n"], 30000)
        text = f.test_action("copy_data")
        self.assertEqual(len(text.splitlines()), 30001)
        path = os.path.join(self.tmp, "scatter.png")
        f.test_action("export_png", path=path)
        self.assertTrue(os.path.getsize(path) > 1000)
        f.test_action("set_view", view="map")
        self.idle()
        die = f.test_state()["die"]
        f.test_action("move_die", dx=1, dy=0)
        self.idle()
        self.assertEqual(f.test_state()["die"], (die[0], die[1], die[2] + 1, die[3]))
        self.assertEqual(f.test_state()["diagram"]["die"], (die[0], die[1], die[2] + 1, die[3]))

    def test_one_wafer_and_one_care_area(self):
        app = self.app
        app.select_tab("features")
        f = app.tab("features")
        self.ctx(wafer="LOT01_grid:W02")          # D-45: a collection names LOT01_grid's W02 by its csv
        self.assertEqual(f.test_state()["chart"]["n"], 25)
        self.ctx(wafer=None)
        # D-27: never a pivoted name; the care area is remembered per project
        feats = [x for x, _ in f.test_state()["features"]]
        self.assertFalse([x for x in feats if "@" in x], feats)
        self.assertEqual(app.settings.get("context.carearea"), "LE500")

    def test_main_feature_tagged_and_shown_with_tem_and_a_collection_map_of_dies_present(self):
        """D-32: "TEM" beside the main feature, Show TEM on it by default (off for another feature, and
        the user's choice wins); the map of "All SEM csv" has only the dies present (E-126)."""
        app = self.app
        app.select_tab("features")
        f = app.tab("features")
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project", wafer=None)

        def feature(name):
            f.test_action("set_feature", name=name)
            self.idle()
        feature(MAIN)
        labels = dict((k, lab) for k, lab, _ in f.flist._items)
        self.assertEqual(labels[MAIN], MAIN + "   TEM")
        self.assertEqual(labels["GLR_BSW_L0"], "GLR_BSW_L0")
        self.assertTrue(f.test_state()["options"]["show_tem"])
        feature("GLR_BSW_L0")
        self.assertFalse(f.test_state()["options"]["show_tem"])
        f.test_action("set_option", show_tem=True)
        feature(MAIN)
        feature("GLR_TCD_L0")
        self.assertTrue(f.test_state()["options"]["show_tem"], "the user's tick stays")
        f.test_action("set_option", show_tem=False)
        f.test_action("set_view", view="map")
        self.ctx(sem_dataset="All SEM csv", wafer=None)
        feature(MAIN)
        st = f.test_state()
        # the 5 wafers of the 3 csv, 25 dies each; the lot x wafer product would add LOT03's missing W02
        self.assertEqual(st["chart"]["n"], 125, st["chart"])
        self.assertIn("5 wafers", st["chart"]["title"])
        self.assertEqual(app.errors, [])


class AlignmentTest(ProjectApp):
    def state(self):
        return self.app.tab("alignment").test_state()

    def test_the_model_trains_a_collection_on_its_dies_with_tem(self):
        """W3-ui-few-dies (E-226): on a collection the Model tab reads the rows of the TEM dataset's dies only
        (load_sem_collection(dies=)); its readiness, Training dies and STR table are the whole load's, the
        DIE table holds the whole load's rows with TEM, also with a wafer unticked."""
        import pandas as pd
        from semlab.ui.project import prepare_table
        from semlab.ui.tabs import model_jobs as mj
        app = self.app

        class Ctx(object):
            def progress(self, *a):
                pass

            def check(self):
                pass

            def cancelled(self):
                return False
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
        app.select_tab("alignment")
        self.idle()
        self.assertTrue(app.tab("alignment").test_action("use_alignment", scope="Project", confirm=True))
        self.idle()
        self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
        app.select_tab("model")
        self.idle(120)
        m = app.tab("model")
        prep, st = m.prep, app.state
        whole = prepare_table(Ctx(), app.ws, app.tables, st.sem_dataset, st.carearea)
        self.assertTrue(prep.few)
        self.assertLess(len(prep.df), len(whole.df) / 10)        # 5 dies of 250
        self.assertEqual([(g.key, g.name, g.kind, g.layout) for g in prep.groups],
                         [(g.key, g.name, g.kind, g.layout) for g in whole.groups])
        facts = mj.readiness(Ctx(), app.ws, app.tem_cache, app.store, whole, st.sem_dataset, st.tem_dataset)
        for k in ("dies_with_tem", "wafers_with_tem", "sites", "max_sites_per_die", "per_wafer", "groups", "features",
                  "labels", "one_per_die", "n_tem_values"):
            self.assertEqual(m.facts[k], facts[k], k)
        self.assertEqual(len(m.facts["per_wafer"]), 5)
        m.test_action("set_level", level="STR")
        m.test_action("set_schemes", names=["LOWO"])
        m.test_action("set_selection", method="none")
        m.test_action("pool_all")
        self.idle()
        self.assertTrue(m.test_action("run"))
        self.idle(180)
        self.assertTrue(m.test_state()["runs"], m.test_state()["message"])
        self.assertTrue(m.tables["few"])
        self.assertEqual(m.tables["sem_rows"], len(prep.df))
        for excluded in ((), [("LOT02", "LOT02_grid:W01")]):      # D-45: the collection names it by its csv
            args = (st.sem_dataset, st.tem_dataset, "STR", "all", ["LOWO"], "wafer", excluded)
            few = mj.build_tables(Ctx(), app.ws, app.tem_cache, prep, *args)
            ref = mj.build_tables(Ctx(), app.ws, app.tem_cache, whole, *args)
            pd.testing.assert_frame_equal(few["str"].df, ref["str"].df, check_exact=True)
            keys = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
            want = ref["die"].df.loc[ref["die"].df["TEM"].notna()].reset_index(drop=True)
            got = few["die"].df.loc[few["die"].df["TEM"].notna()].reset_index(drop=True)
            pd.testing.assert_frame_equal(got, want, check_exact=True)
            self.assertEqual(few["training_wafers"], ref["training_wafers"])
            self.assertEqual((few["n_rows_str"], few["n_rows_die"], few["plan"]),
                             (ref["n_rows_str"], ref["n_rows_die"], ref["plan"]))
            self.assertLess(len(few["die"].df), len(ref["die"].df))
            self.assertFalse(set(map(tuple, got[keys[:2]].values)) & set(excluded))
            if not excluded:            # the run's own table is this one
                pd.testing.assert_frame_equal(m.tables["str"].df, few["str"].df, check_exact=True)
        # a single csv trains on its whole table, the one the other tabs share
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
        self.idle(120)
        self.assertFalse(m.prep.few)
        self.assertIs(m.prep, app.tables.get((app.state.sem_dataset, "LE500")))
        self.assertEqual(app.errors, [])

    def test_alignment_on_a_collection_reads_the_facts(self):
        """W3-ui-align-large (contracts 1.8): on a collection the Alignment tab holds the facts and the rows of the
        dies with TEM, never every row; the grid labels, the search and a die without TEM equal those of every row."""
        import pandas as pd
        from semlab.ui.project import FactsPrepared, prepare_table
        app = self.app

        class Ctx(object):
            def progress(self, *a):
                pass

            def check(self):
                pass

            def cancelled(self):
                return False
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
        app.select_tab("alignment")
        self.idle()
        a = app.tab("alignment")
        self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
        self.idle(120)
        prep, st = a.prep, app.state
        self.assertIsInstance(prep, FactsPrepared)
        best = a.test_state()["best"]
        self.assertTrue(best, a.test_state()["message"])
        whole = prepare_table(Ctx(), app.ws, app.tables, st.sem_dataset, st.carearea)
        self.assertLess(len(prep.df), len(whole.df) / 10)
        self.assertEqual(sorted(prep.dies), sorted(whole.dies))
        self.assertEqual(sorted(prep.features), sorted(whole.features))
        keys = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
        got, _ = prep.grid(MAIN)
        ref, _ = whole.grid(MAIN)
        cols = [c for c in got.columns if c in ref.columns]
        for c in keys + ["ROW", "COL"]:
            self.assertIn(c, cols)
        self.assertGreater(len(cols), 6, cols)
        tem_dies = got[keys].drop_duplicates()
        ref = ref.merge(tem_dies, on=keys)
        order = keys + ["ROW", "COL"]
        pd.testing.assert_frame_equal(got[cols].sort_values(order).reset_index(drop=True),
                                      ref[cols].sort_values(order).reset_index(drop=True), check_dtype=False)
        # a die without TEM: read when shown, labelled as on every row
        held = set(map(tuple, tem_dies.astype(str).values))
        die = next(d for d in whole.dies if tuple(map(str, d)) not in held)
        pts = prep.die_points(app.ws, die, MAIN)
        whole_pts, _ = whole.grid(MAIN)
        want = whole_pts.loc[(whole_pts["LOTID"] == die[0]) & (whole_pts["WAFERID"] == die[1])
                             & (whole_pts["XINDEX"] == die[2]) & (whole_pts["YINDEX"] == die[3])]
        pd.testing.assert_frame_equal(pts[cols].sort_values(order).reset_index(drop=True),
                                      want[cols].sort_values(order).reset_index(drop=True), check_dtype=False)
        # tem_project is row 7 whole (T1..T20) on one die of each wafer: the fixture's truth
        self.assertEqual(best, "Row 7, forward, offset 0")
        self.assertEqual(app.errors, [])

    def test_project_alignment_is_inherited_and_checked(self):
        app = self.app
        a = app.tab("alignment")
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
        app.select_tab("alignment")
        self.idle()
        st = self.state()
        self.assertEqual(st["best"], "Row 7, forward, offset 0")
        self.assertEqual(st["scope"], "All dies with TEM")             # two dies with TEM
        self.assertEqual(len(st["tem_dies"]), 2)
        self.assertEqual(st["candidates"][0]["chance"], "0.34")
        self.assertIn("(chance 0.34)", st["fit"])
        self.assertEqual(st["diagram"]["n_points"], 600)
        self.assertEqual(st["diagram"]["n_labelled"], 20)
        self.assertEqual(st["use_scope"], "Project (default for every csv)")
        self.assertTrue(a.test_action("use_alignment"))
        self.idle()
        st = self.state()
        self.assertEqual(st["in_use"]["origin"], "project")
        # E-149: named by its place in the die, this grid's numbers beside it
        place = st["in_use"]["label"]
        self.assertTrue(place.startswith("Row at y ") and ", forward, first TEM structure at x " in place, place)
        self.assertIn("In use: G1 %s (project, user)   here Row 7, forward, offset 0   match 0.96 over " % place,
                      st["in_use_text"])
        # W3-ui-tabs-f: in words ("match 0.96 over 30 dies (by chance 0.05), 40 pairs"); the tooltip says
        # what the match is (pooled, die means removed)
        self.assertRegex(st["in_use_text"], r"match 0\.96 over \d+ dies \(by chance [0-9.]+\), \d+ pairs")
        self.assertNotIn("R2", st["in_use_text"])
        self.assertEqual(st["use_scope"], "This csv and TEM dataset only")
        self.assertEqual(st["candidates"][0]["mark"], "in use")
        self.assertEqual(st["best_note"], "")
        # a second csv of the project inherits it, and the fresh search agrees: nothing more is said
        self.ctx(sem_dataset="LOT02_grid")
        st = self.state()
        self.assertEqual(st["in_use"]["origin"], "project")
        self.assertIsNone(st["notice"])
        self.assertEqual(st["selected"], "Row 7, forward, offset 0")
        self.assertEqual(st["in_use"]["label"], place)
        # LOT03 keeps rows 2..29: the project's row 7 resolves to its row 5 (E-140): the same structures,
        # marked in use, scored and drawn there; nothing to offer
        self.ctx(sem_dataset="LOT03_fewer_rows")
        st = self.state()
        self.assertIsNone(st["notice"])
        self.assertEqual((st["in_use"]["label"], st["in_use"]["here"]), (place, "Row 5, forward, offset 0"))
        self.assertEqual(st["best"], "Row 5, forward, offset 0")
        self.assertEqual(st["candidates"][0]["mark"], "in use")
        self.assertGreater(st["in_use"]["rows"], 0)
        self.assertIn("here Row 5, forward, offset 0", st["in_use_text"])
        self.assertEqual(st["diagram"]["n_labelled"], 20)
        # this csv's own alignment, and back to the project's
        a.test_action("set_option", series="Row 9")
        self.idle()
        self.assertTrue(a.test_action("use_alignment", scope="This csv"))
        self.idle()
        a.test_action("set_option", series="Auto")
        self.idle()
        st = self.state()
        self.assertEqual((st["in_use"]["origin"], st["in_use"]["here"]), ("this csv", "Row 9, forward, offset 0"))
        self.assertTrue(st["can_go_back"])
        # the best (Row 5) is selected, not the one in use (the re-search trap), and the line says so
        self.assertEqual(st["selected"], "Row 5, forward, offset 0")
        self.assertEqual(st["best_note"], "The best candidate differs from the alignment in use.")
        self.assertEqual(next(c["mark"] for c in st["candidates"] if c["series"] == "Row 9"), "in use")
        a.test_action("back_to_project")
        self.idle()
        self.assertEqual(self.state()["in_use"]["origin"], "project")
        self.assertIsNone(self.state()["notice"])
        # replacing the project's alignment asks once; "no" stores nothing
        self.ctx(sem_dataset="LOT01_grid")
        a.test_action("set_option", series="Row 0")
        self.idle()
        self.assertTrue(all(c["series"] == "Row 0" for c in self.state()["candidates"]))
        self.assertFalse(a.test_action("use_alignment", scope="Project", confirm=False))
        self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
        self.idle()
        a.test_action("set_option", series="Auto")
        # LOT01's row 0 is not in LOT03: builder-data's reason, never an empty chart
        self.ctx(sem_dataset="LOT03_fewer_rows")
        st = self.state()
        self.assertEqual(st["notice"]["kind"], "red")
        self.assertIn("The project's alignment is not in this csv: No row at y", st["notice"]["text"])
        self.assertIn("not in this csv", st["in_use_text"])
        self.assertFalse(st["in_use"]["exists"])
        self.assertEqual(st["in_use"]["rows"], 0)
        # put the project back on row 7 for the other tests
        self.ctx(sem_dataset="LOT01_grid")
        a.test_action("select_candidate", index=0)
        self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
        self.idle()
        self.assertEqual(self.state()["in_use"]["here"], "Row 7, forward, offset 0")

    def test_status_card_main_feature_and_align_all(self):
        """D-25: the Alignment status card, one row per wafer of the TEM dataset and of the SEM data at
        hand; D-32: the main feature, stored per TEM dataset and care area; Align all offers the
        pooled best and stores nothing by itself."""
        app = self.app
        a = app.tab("alignment")
        self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
        app.select_tab("alignment")
        self.idle()
        st = self.state()
        rows = st["status"]
        self.assertEqual(len(rows), 5, rows)                      # the five wafers of the three csv
        self.assertTrue(all(r["n_tem"] == 1 and r["die_level"] == "ready" for r in rows), rows)
        self.assertIn("Care area LE500", st["status_head"])
        self.assertIn("Location group", [a.flist.tree.heading("extra")["text"]])
        self.assertTrue(all(" positions" in v or "average" in v or v == "one value per die"
                            for v in st["feature_groups"].values()), st["feature_groups"])
        self.assertTrue(a.test_action("set_main_feature", feature="GLR_FSW_L0"))
        self.idle()
        st = self.state()
        self.assertEqual(st["main_feature"], "GLR_FSW_L0")
        self.assertEqual(app.ws.main_feature(app.state.tem_dataset, carearea="LE500"), "GLR_FSW_L0")
        self.assertIn("TEM positions", st["feature_groups"]["GLR_FSW_L0"])
        a.test_action("align_all")
        self.idle()
        st = self.state()
        self.assertIsNotNone(st["pooled"])
        self.assertTrue(all(r["own"] for r in st["status"] if r["n_matched"]), st["status"])
        self.assertTrue(a.test_action("pick_status_wafer", index=0))
        self.assertEqual(app.state.wafer, tuple(st["status"][0]["wafer"]))
        self.assertEqual(app.errors, [])
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")

    def test_a_wafer_marked_check_gets_its_own_best_in_one_step(self):
        """W3-ui-models: a wafer whose alignment is under its chance level gets its own best in the Own best
        column as soon as its score is known (no Align all), and "Use own best" stores it for that wafer,
        with Undo in the toast."""
        from semlab.data import AlignmentSpec, anchor_spec
        app = self.app
        a = app.tab("alignment")
        self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea="LE500")
        app.select_tab("alignment")
        self.idle()
        st = self.state()
        group = a.status_data["group"]
        # a wrong alignment for that one wafer: Row 0, anchored on the grid at hand
        _pts, grid = a.prep.grid(a.status_data["anchor"]["feature"])
        wrong = anchor_spec(AlignmentSpec(kind="series", axis="row", index=0, offset=0), grid)
        from semlab.ui.tabs.alignment import csv_of
        # D-45: the collection names LOT02_grid's wafer W01 by its csv; the alignment of that wafer is stored
        # for the csv under the csv's own lot and wafer
        coll = ("LOT02", "LOT02_grid:W01")
        did = csv_of(a.prep, coll)
        self.assertEqual(did, int(app.ws.sem_datasets().set_index("name").loc["LOT02_grid", "id"]))
        app.ws.save_alignment(app.state.tem_dataset, did, group["key"], wrong, source="user", wafer=("LOT02", "W01"),
                              carearea="LE500")
        app.bus.publish("project")
        self.idle()
        st = self.state()
        row = next(r for r in st["status"] if r["wafer"] == coll)
        self.assertTrue(row["check"], row)
        self.assertTrue(row["own"].startswith("Row 7, forward"), row)            # filled without Align all
        self.assertEqual(st["own_button"], "Use own best: LOT02 / LOT02_grid:W01")
        self.assertTrue(a.test_action("use_own_best"))
        self.idle()
        st = self.state()
        row = next(r for r in st["status"] if r["wafer"] == coll)
        self.assertFalse(row["check"], row)
        self.assertEqual(st["own_button"], "")
        # alignments() spells a csv's wafers as load_sem_dataset does (W5-data-single-csv), stored under its cells
        stored = app.ws.alignments(app.state.tem_dataset, did, carearea="LE500")[1][coll][group["key"]]
        rows = app.ws.alignment_rows(app.state.tem_dataset, did, carearea="LE500")
        self.assertIn("LOT02|W01", set(rows["wafer_key"]), "stored under the csv's own lot and wafer")
        self.assertEqual((stored.axis, stored.reverse), ("row", False))
        self.assertIsNotNone(stored.anchor)
        self.assertTrue(any("Undo" in str(w.cget("text")) for f in app.toasts.live for w in f.winfo_children()
                            if w.winfo_class() == "TButton"))
        # Undo puts the wrong one back; then the wafer's row is removed for the other tests
        self.assertTrue(a.test_action("undo_own_best"))
        self.idle()
        back = app.ws.alignments(app.state.tem_dataset, did, carearea="LE500")[1][coll][group["key"]]
        self.assertEqual(back, wrong)
        app.ws.delete_alignment(app.state.tem_dataset, did, group["key"], wafer=("LOT02", "W01"), carearea="LE500")
        app.bus.publish("project")
        self.idle()
        self.assertEqual(app.errors, [])
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")

    def test_one_die_scope_says_why(self):
        app = self.app
        a = app.tab("alignment")
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
        app.select_tab("alignment")
        a.test_action("set_scope", scope="This die")
        self.idle()
        st = self.state()
        self.assertTrue(any("by chance" in m for m in st["messages"]), st["messages"])
        a.test_action("set_scope", scope="All dies with TEM")
        a.test_action("set_option", pool=True)
        self.idle()
        self.assertEqual(self.state()["best"], "Row 7, forward, offset 0")
        a.test_action("set_option", pool=False)
        self.idle()

    def test_search_time_on_screen(self):
        app = self.app
        a = app.tab("alignment")
        self.ctx(sem_dataset="LOT02_grid", carearea="LE500", tem_dataset="tem_project")
        app.select_tab("alignment")
        self.idle()
        t0 = time.perf_counter()
        a.test_action("set_option", min_pairs=4)
        self.idle()
        dt = time.perf_counter() - t0
        a.test_action("set_option", min_pairs=3)
        self.idle()
        sys.stderr.write("\n[alignment] search to screen after a change: %.0f ms (150 ms of it is the debounce)\n"
                         % (dt * 1000))
        self.assertLess(dt, 2.0)


class AlignmentRoomTest(ProjectApp):
    """Its own workspace: the alignment it puts in use for the whole project reaches no other test. At 100 %
    here; AlignmentRoom125Test runs it at the owner's 125 % (E-374)."""
    DPI = 96

    def test_no_chart_says_too_small_at_1280x775_with_or_without_an_alignment_in_use(self):
        """W3-ui-train-facts (R-74): with no alignment in use the bottom card is one line, the Die card was tall
        enough for the titles and the fit read "Too small" under its title at 1280x775. Each chart now gives
        its title line from its own height. E-331: each chart is asked what its last render showed
        (`chart.shown`, semlab.plot.Shown); no canvas text item is read."""
        from semlab.plot import OUT_CAPTION, SHOWN_TOO_SMALL
        app = self.app
        a = app.tab("alignment")
        size = "1280x775" if self.DPI == 96 else "2048x1152"
        old = app.root.winfo_geometry().split("+")[0]
        try:
            app.root.geometry(size)
            self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
            app.select_tab("alignment")
            self.idle(120)
            app.state.set(feature=MAIN)
            self.idle(120)
            for state in ("none in use", "in use"):
                if state == "in use":
                    self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
                    self.idle(120)
                st = a.test_state()
                self.assertEqual(bool(st["in_use"]), state == "in use", st["in_use_text"])
                self.assertTrue(st["best"], st["message"])
                self.assertTrue(settle(app), "the application did not become idle")   # the charts' resizes
                drawn = {}
                for key in ("wmap", "diagram", "fit"):
                    if key == "fit" and a.test_state()["chart_page"] == "positions":
                        # W7-ui-layout-rest: a short tab shows "3 Positions" and "5 Fit" as pages of one place
                        self.assertTrue(a.test_action("show_chart", page="fit"))
                        self.assertTrue(settle(app), "the application did not become idle")
                    s = getattr(a, key).shown
                    drawn[key] = (s.size, s.what, s.title, s.pending, s.outside, s.left_out)
                if a.test_state()["chart_page"] is not None:
                    a.test_action("show_chart", page="positions")
                    self.assertTrue(settle(app), "the application did not become idle")
                    self.assertEqual(a.diagram.shown.what, "data")
                sys.stderr.write("[alignment %s at %d dpi] %s: (size, what, title, pending, outside, left_out) %s\n"
                                 % (size, self.DPI, state, drawn))
                self.assertFalse(any(v[1] == SHOWN_TOO_SMALL for v in drawn.values()), "%s: %s" % (state, drawn))
                self.assertEqual({k: v[1] for k, v in drawn.items()}, {k: "data" for k in drawn}, state)
                self.assertFalse(any(v[3] for v in drawn.values()), "a render still pending: %s" % drawn)
                # the fit's "R2 =" caption (acceptance D5, E-376) is drawn whole at both sizes, never left out
                fit = a.fit.shown
                self.assertIn(OUT_CAPTION, fit.outside, "%s: %s" % (state, drawn["fit"]))
                self.assertNotIn(OUT_CAPTION, fit.left_out, "%s: %s" % (state, drawn["fit"]))
                # whole: no field dropped at the chart's width (fit_annotation keeps whole fields only; the
                # painter measures as the chart's last render did)
                from semlab.plot.core import _CanvasPainter, fit_annotation
                p = _CanvasPainter(a.fit, "content")
                lines = fit_annotation(p, a.fit_text, fit.size[0] - 20 * p.k)
                self.assertEqual("   ".join(lines), a.fit_text, "%s: the caption lost a field" % state)
        finally:
            app.root.geometry(old)
            self.idle()
        self.assertEqual(app.errors, [])

    def test_model_setup_room(self):
        """W4-ui-budgets part 3: at 1280x775 at 100 % the Training dies table starts folded and the feature table
        shows at least 4 rows with the Rows line closed (the open table left it 1 row); at 2048x1152 at 125 % the
        table starts open, as before, and the feature table keeps its 2 rows or more."""
        app = self.app
        m = app.tab("model")
        size = "1280x775" if self.DPI == 96 else "2048x1152"
        old = app.root.winfo_geometry().split("+")[0]
        try:
            app.root.geometry(size)
            self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
            app.select_tab("model")
            self.idle(120)
            self.assertTrue(settle(app), "the application did not become idle")
            m.train_open = None                 # as the window decides (no Show / Hide wafers this session)
            m._fit_train()
            app.root.update()
            st = m.test_state()
            sys.stderr.write("[model %s at %d dpi] setup %d px, training shown %s, feature rows in view %d\n" % (
                size, self.DPI, m.setup_canvas.winfo_height(), st["training_shown"], st["pool_rows_in_view"]))
            self.assertFalse(st["rows_open"])
            self.assertGreaterEqual(len(st["candidates"]), 4)
            self.assert_run_row_in_sight(m, "wafers %s" % ("shown" if st["training_shown"] else "hidden"))
            if self.DPI == 96:
                self.assertFalse(st["training_shown"])
                self.assertGreaterEqual(st["pool_rows_in_view"], 4)
                # opened by hand the table takes room: the column scrolls, the feature table keeps its rows
                # (walk3: it was squeezed to its header with no scrollbar)
                m.act_show_training_wafers(True)
                self.idle()
                app.root.update()
                st = m.test_state()
                self.assertTrue(st["training_shown"])
                self.assertGreaterEqual(st["pool_rows_in_view"], 3)
                self.assert_run_row_in_sight(m, "wafers shown")
                m.act_show_training_wafers(False)
                self.idle()
            else:
                self.assertTrue(st["training_shown"])
                self.assertGreaterEqual(st["pool_rows_in_view"], 2)
        finally:
            app.root.geometry(old)
            self.idle()
        self.assertEqual(app.errors, [])

    def test_features_view_buttons_never_under_the_chart_menu_at_1280x775(self):
        """W6-ui-small item 4 (walk45d): at 1280x775 at 125 % the view buttons ran under the "Chart" drop-down,
        which covered "Scatter". At 96 and at 120 dpi (AlignmentRoom125Test) each button stands whole, beside or
        under the drop-down, never on it, and inside the card."""
        app = self.app
        f = app.tab("features")
        old = app.root.winfo_geometry().split("+")[0]
        try:
            for size in ("1280x775", "2048x1152"):
                app.root.geometry(size)
                self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
                app.select_tab("features")
                self.idle(120)
                self.assertTrue(settle(app), "the application did not become idle")
                card, mb = f.cards["chart"], f.chart_menu

                def box(w):
                    return (w.winfo_rootx(), w.winfo_rooty(), w.winfo_rootx() + w.winfo_width(),
                            w.winfo_rooty() + w.winfo_height())
                m = box(mb)
                c = box(card)
                lines = set()
                for v, b in f.views._buttons.items():
                    x0, y0, x1, y1 = box(b)
                    lines.add(y0)
                    over = x0 < m[2] and m[0] < x1 and y0 < m[3] and m[1] < y1
                    self.assertFalse(over, "%s at %d dpi: %s %s lies under Chart %s" % (size, self.DPI, v, (x0, y0, x1, y1), m))
                    self.assertLessEqual(x1, c[2], "%s: %s ends outside the card" % (size, v))
                    self.assertGreaterEqual(b.winfo_width(), b.winfo_reqwidth() - 1, "%s: %s is cut" % (size, v))
                self.assertLessEqual(m[2], c[2], "%s: Chart ends outside the card" % size)
                sys.stderr.write("[features %s at %d dpi] view buttons on %d line(s), card %d px wide\n"
                                 % (size, self.DPI, len(lines), c[2] - c[0]))
                if size == "2048x1152":
                    self.assertEqual(len(lines), 1, "a wide card keeps the buttons on one line")
        finally:
            app.root.geometry(old)
            self.idle()
        self.assertEqual(app.errors, [])

    def test_layouts_note_in_alignment_registry_and_model(self):
        """W6-ui-small item 1 (E-408): a search refused for the layouts note says it in a red notice with a button
        per layout (Group as collection... with that layout's csv ticked), the table and the fit say why they are
        empty, Use this alignment is off; the fixture's collection of one layout shows nothing new in the Registry.
        The sample's two layouts are walked (walk4); here the result is the tab's own with the note put in."""
        import copy
        from semlab.data.features import LAYOUTS_DIFFER
        from semlab.ui import theme
        from semlab.ui.tabs.alignment import LAYOUTS_EMPTY
        from semlab.ui.tabs.registry import COLL_NOTE_WHOLE_HEIGHT
        app = self.app
        a = app.tab("alignment")
        reg = app.tab("registry")
        self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
        app.select_tab("registry")
        self.idle()
        reg.act_select_collection("All SEM csv")
        self.idle(120)
        det = reg.test_state()["collection_details"]
        self.assertEqual((det["layout_note"], det["layout_note_shown"]), ("", False), "one layout says nothing")
        app.select_tab("alignment")
        app.state.set(feature=MAIN)
        self.idle(120)
        r = a.result
        self.assertTrue(r and r.get("candidates"), a.message)
        self.assertEqual((a.test_state()["layout_note"], a.test_state()["use_enabled"]), ("", True))
        note = ("%s, GLR_BSW_L0: %s: LOT01_grid, LOT02_grid read 30 x 20; LOT03_fewer_rows reads 1 x 600. Together "
                "they read one grid of 31 x 2, which none of them has, so no alignment is searched on it: put the csv "
                "of each layout in a collection of their own." % (MAIN, LAYOUTS_DIFFER))
        refused = copy.copy(r)
        refused.update(candidates=[], best=None, pooled=None, messages=[note])
        try:
            a._searched(refused)
            app.root.update()
            st = a.test_state()
            self.assertEqual(st["layout_note"], note)
            self.assertEqual(st["notice"]["kind"], "red")
            self.assertEqual(st["notice"]["text"], note[:1].upper() + note[1:])         # whole
            self.assertEqual(st["notice"]["choices"], ["Group the 30 x 20 csv...", "Group the 1 x 600 csv..."])
            self.assertIsNone(st["best"])
            self.assertFalse(st["use_enabled"])
            self.assertEqual(a.table._empty_text, LAYOUTS_EMPTY)
            self.assertNotIn(note, a.msg_label.whole_text)             # said once, in the notice
            self.assertTrue(a.notice_frame.winfo_ismapped())
            self.assertTrue(a.act_group_layout(0))
            self.idle()
            gd = reg.group_dialog
            self.assertTrue(gd is not None and gd.alive())
            self.assertEqual(sorted(gd.page_state()["chosen"]), ["LOT01_grid.csv", "LOT02_grid.csv"])
            gd.close()
            self.idle()
        finally:
            app.select_tab("alignment")
            a._searched(r)                       # the tab's own result again
            self.idle()
        self.assertEqual(a.test_state()["layout_note"], "")
        self.assertTrue(a.test_state()["use_enabled"])
        # the Registry's notes line under Collections: whole on a tall tab, one line on 1280x775 at 125 %; the TEM
        # datasets card stays in the tab either way (walk4 at 1280/125 %, walk5 at 2048 wide: it went under)
        app.select_tab("registry")
        self.idle()
        reg.act_select_collection("All SEM csv")
        self.idle(120)
        old = app.root.winfo_geometry().split("+")[0]
        try:
            for size in ("1280x775", "2048x1152"):
                app.root.geometry(size)
                reg.layout_note = note
                reg._show_layout_note()
                self.assertTrue(settle(app), "the application did not become idle")
                reg._show_layout_note()
                app.root.update()
                tc, fr = reg.cards["tem"], reg.frame
                bottom = tc.winfo_rooty() + tc.winfo_height() - fr.winfo_rooty()
                short = fr.winfo_height() < theme.px(COLL_NOTE_WHOLE_HEIGHT)
                sys.stderr.write("[registry %s at %d dpi] tab %d px, wide %s, note %s, TEM card bottom %d\n" % (
                    size, self.DPI, fr.winfo_height(), reg.wide, "one line" if short else "whole", bottom))
                self.assertTrue(reg.coll_note.winfo_ismapped(), size)
                if short:
                    self.assertIn("(30 x 20 in 2 csv, 1 x 600 in 1)", reg.coll_note_text)
                else:
                    self.assertEqual(reg.coll_note_text, note[:1].upper() + note[1:])
                self.assertTrue(tc.winfo_ismapped() and bottom <= fr.winfo_height(), "%s: the TEM card at %d of %d"
                                % (size, bottom, fr.winfo_height()))
        finally:
            reg.layout_note = ""
            reg._show_layout_note()
            app.root.geometry(old)
            self.idle()
        self.assertEqual(app.errors, [])

    def assert_run_row_in_sight(self, m, state):
        """W6-ui-small item 3: Run, Cancel, Combinations... and the bar stand whole inside the tab, under the
        scrolled column (not in it), whatever the column holds."""
        app = self.app
        app.root.update()
        top, bottom = m.frame.winfo_rooty(), m.frame.winfo_rooty() + m.frame.winfo_height()
        cv = m.setup_canvas
        for w in (m.run_btn, m.cancel_btn, m.run_bar):
            y0, y1 = w.winfo_rooty(), w.winfo_rooty() + w.winfo_height()
            self.assertTrue(w.winfo_ismapped(), state)
            self.assertTrue(top <= y0 and y1 <= bottom, "%s: %s at %d..%d, tab %d..%d" % (state, w, y0, y1, top, bottom))
            self.assertGreaterEqual(y0, cv.winfo_rooty() + cv.winfo_height(), "%s: %s is in the scrolled column"
                                    % (state, w))
        self.assertLessEqual(m.run_bar.winfo_rootx() + m.run_bar.winfo_width(),
                             app.root.winfo_rootx() + app.root.winfo_width(), state)
        sys.stderr.write("[model %s] Run at %d..%d px in a tab of %d..%d, the column %d px high\n" % (
            state, m.run_btn.winfo_rooty() - top, m.run_btn.winfo_rooty() + m.run_btn.winfo_height() - top, 0,
            bottom - top, cv.winfo_height()))

    def _wafer_maps_and_heat_map_room(self):
        """W4-ui-budgets item 5 (W5-qa-d45 D15 log): at 1280x775 at 125 % the six maps of "All wafers" sat in
        four columns at 161 x 237 px and the Stability heat map had 528 x 150 px; each read "Too small". The maps
        now take the columns `map_grid` picks (and scroll when even one column is too many); the heat map's row
        keeps STABILITY_HEAT_MIN and the table under it gives way."""
        from semlab.plot import SHOWN_DATA
        from semlab.ui import theme
        from semlab.ui.tabs.features import MAP_CELL_H, MAP_CELL_W
        from semlab.ui.tabs.model import STABILITY_HEAT_MIN
        app = self.app
        old = app.root.winfo_geometry().split("+")[0]
        try:
            app.root.geometry("1280x775")
            self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project", wafer=None)
            f = app.tab("features")
            app.select_tab("features")
            self.idle(120)
            f.act_set_feature(MAIN)
            f.act_set_view("map")
            self.idle(120)
            self.assertTrue(settle(app), "the application did not become idle")
            st = f.test_state()
            maps = f.multi_pool["map"][:f.multi_n["map"]]
            seen = [(m.winfo_width(), m.winfo_height(), m.shown.what) for m in maps]
            sys.stderr.write("[features 1280x775 at %d dpi] %d maps, grid %s, scroll %s: %s\n"
                             % (self.DPI, len(maps), st["multiples_grid"], st["multiples_scroll"], seen))
            self.assertGreaterEqual(len(maps), 2, st["multiples"])
            for w, h, what in seen:
                self.assertGreaterEqual(w, theme.px(MAP_CELL_W) - theme.px(4) - 1, seen)
                self.assertGreaterEqual(h, theme.px(MAP_CELL_H) - theme.px(4) - 1, seen)
                self.assertEqual(what, SHOWN_DATA, seen)
            m = app.tab("model")
            app.select_tab("model")
            self.idle(120)
            m.test_action("set_page", page="stability")
            self.idle()
            app.root.update()
            heat = m.charts["heat"]
            sys.stderr.write("[stability 1280x775 at %d dpi] heat map %dx%d\n"
                             % (self.DPI, heat.winfo_width(), heat.winfo_height()))
            self.assertGreaterEqual(heat.winfo_height(), theme.px(STABILITY_HEAT_MIN))
        finally:
            app.root.geometry(old)
            self.idle()
        self.assertEqual(app.errors, [])


class AlignmentRoom125Test(AlignmentRoomTest):
    """The same at the owner's display factor, 125 % (E-374: the position diagram said "Too small" at 315x184)."""
    DPI = 120

    def test_wafer_maps_and_the_stability_heat_map_have_room_at_1280x775(self):
        # at 125 % only: there the maps and the heat map said "Too small"; at 100 % they had room (walk45)
        self._wafer_maps_and_heat_map_room()

    def test_long_progress_words_keep_the_setup_column(self):
        """W6-ui-small item 3: the pinned row is outside the setup canvas; a long progress line there must neither
        widen the pane nor the column (unwrapped, it widened the pane, the column's wrapping labels followed the
        canvas, the column asked for more, and the full tests/ui hung in a Tk update of test_tabs_e)."""
        app = self.app
        m = app.tab("model")
        old = app.root.winfo_geometry().split("+")[0]
        try:
            app.root.geometry("1280x775")
            self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
            app.select_tab("model")
            self.idle(120)
            app.root.update()
            cv = m.setup_canvas
            w0, pane0 = cv.winfo_width(), cv.master.winfo_width()
            words = " ".join(["STR fold %d of 25: Lasso on the features of the training dies" % i for i in range(12)])
            m._progress(0.5, words)
            self.idle()
            self.assertTrue(settle(app), "the application did not become idle")
            self.assertTrue(m.run_label.winfo_ismapped())
            self.assertEqual(cv.master.winfo_width(), pane0, "the pane widened under a long progress line")
            self.assertLessEqual(abs(cv.winfo_width() - w0), 2, "the setup column changed width")
            # D-55 (W7-ui-layout-stable): one line beside the bar, cut (the whole in its tooltip); the row keeps its
            # height (under the row, wrapping, it made the row 29 px higher during a run)
            self.assertLessEqual(m.run_label.winfo_height(), m.run_btn.winfo_height())
            self.assertTrue(m.run_label.is_cut())
            self.assertEqual(m.run_label.whole_text, words)
            self.assert_run_row_in_sight(m, "a long progress line")
            m._progress(0.0, "")
            self.idle()
            self.assertTrue(m.run_label.winfo_ismapped())        # its room stays
            self.assertEqual(m.run_label.shown_text(), "")
            # the pane's width never depends on whether the scroll bar shows (it did: in the full tests/ui the bar came,
            # the column narrowed and wrapped taller, then wider and shorter, the bar went, for ever: check9's log)
            info = m.cards["run_row"].grid_info()
            self.assertEqual((int(info["column"]), int(info["columnspan"])), (0, 1), info)
            from semlab.ui.widgets.card import card_gap
            self.assertGreaterEqual(int(float(cv.cget("width"))), m.cards["run_row"].winfo_reqwidth() + card_gap())
            sb, outer = m.setup_sb, cv.master
            self.assertEqual(int(float(str(outer.grid_columnconfigure(1, "minsize")))), sb.winfo_reqwidth(),
                             "the scroll bar's column is not kept when the bar is hidden")
        finally:
            app.root.geometry(old)
            self.idle()
        self.assertEqual(app.errors, [])

    def test_run_row_in_sight_at_1280x775_with_the_wafers_shown_and_hidden(self):
        """W6-ui-small item 3, at the tightest setting (1280x775 at 125 %): walk4's capture had the Run button
        under the fold with the wafers shown."""
        app = self.app
        m = app.tab("model")
        old = app.root.winfo_geometry().split("+")[0]
        try:
            app.root.geometry("1280x775")
            self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
            app.select_tab("model")
            self.idle(120)
            for shown in (True, False):
                m.act_show_training_wafers(shown)
                self.idle()
                self.assertTrue(settle(app), "the application did not become idle")
                self.assertEqual(m.test_state()["training_shown"], shown)
                self.assert_run_row_in_sight(m, "1280x775 at 120 dpi, wafers %s" % ("shown" if shown else "hidden"))
            m.train_open = None
        finally:
            app.root.geometry(old)
            self.idle()
        self.assertEqual(app.errors, [])


class MainFeatureTest(ProjectApp):
    """D-32 whole (W3-ui-flow part 1): with no main feature stored no search starts and Align all asks
    for it; Suggest lists the first five; a pick stores it and the search runs on it; the alignment
    stored records the feature it was found with, and the status card says when the main one changed;
    "check" is judged against each wafer's own chance level."""

    def test_no_search_without_a_main_feature_then_suggest_and_pick(self):
        from semlab.ui.tabs.alignment import MAIN_ASK, MAIN_WAIT
        app = self.app
        a = app.tab("alignment")
        reg = app.tab("registry")
        self.assertTrue(reg.test_action("create_tem_dataset", name="tem_project.csv", dataset_name="tem_nomain"))
        self.idle()
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_nomain")
        app.select_tab("alignment")
        self.idle()
        st = a.test_state()
        self.assertIsNone(st["main_feature"])
        self.assertEqual((st["message"], st["candidates"], st["best"]), (MAIN_WAIT, [], None))
        self.assertEqual(st["main_note"], MAIN_ASK)
        self.assertFalse(a.test_action("align_all"))
        self.idle()
        self.assertIsNone(a.test_state()["pooled"])
        # a feature clicked in the list is searched for a look, the main feature stays unset
        a.test_action("set_feature", name="GLR_TCD_L0")
        self.idle()
        st = a.test_state()
        self.assertTrue(st["candidates"])
        self.assertIsNone(st["main_feature"])
        # Suggest: the first five, best margin first; the user picks
        self.assertTrue(a.test_action("suggest"))
        self.idle()
        sug = a.test_state()["suggestions"]
        self.assertTrue(1 <= len(sug) <= 5, sug)
        self.assertIn(sug[0]["feature"], ("GLR_FSW_L0", "GLR_BSW_L0"))      # BSW is a linear copy of FSW
        self.assertTrue(sug[0]["ok"] and sug[0]["margin"] > 0.3, sug[0])
        self.assertEqual([s["margin"] for s in sug], sorted([s["margin"] for s in sug], reverse=True))
        self.assertTrue(a.test_action("set_main_feature", feature=MAIN))
        self.idle()
        st = a.test_state()
        self.assertEqual((st["main_feature"], st["feature"], st["suggestions"] and True), (MAIN, MAIN, True))
        self.assertEqual(st["best"], "Row 7, forward, offset 0")
        self.assertEqual(st["main_note"], "")
        # stored for the project: the row records the feature it was found with
        self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
        self.idle()
        rows = app.ws.project_alignment_rows(carearea="LE500")
        self.assertEqual(list(rows["feature"]), [MAIN])
        # another main feature: the alignment stays, the status card asks to align again
        self.assertTrue(a.test_action("set_main_feature", feature="GLR_BSW_L0"))
        self.idle()
        st = a.test_state()
        self.assertEqual(st["found_note"], "aligned with GLR_FSW_L0; the main feature is now GLR_BSW_L0: align again?")
        self.assertIn(st["found_note"], st["status_head"])
        # "check" against the wafer's own chance level: Row 7 beats it on LOT01's die with TEM
        row = next(r for r in st["status"] if r["n_matched"])
        self.assertTrue(0.0 < row["chance"] < 1.0, row)
        self.assertGreater(row["r2"], row["chance"])
        self.assertFalse(row["check"])
        self.assertTrue(a.test_action("set_main_feature", feature=MAIN))
        self.idle()
        self.assertEqual(a.test_state()["found_note"], "")
        self.assertEqual(app.errors, [])


class NoTemInThisCsvTest(ProjectApp):
    """Acceptance D11 and main's walk (faults 1 and 2): a TEM dataset with dies of LOT01 only, Row 7
    stored for the project, then the context moves to LOT02_grid. No job fails on the way, and no
    pane keeps a number of LOT01."""

    def test_a_pane_never_shows_another_csvs_numbers(self):
        from semlab.ui import background as bg
        app = self.app
        a = app.tab("alignment")
        reg = app.tab("registry")
        self.assertTrue(reg.test_action("create_tem_dataset", name="tem_row7.csv", dataset_name="tem_row7"))
        self.idle()
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_row7")
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea="LE500")
        app.select_tab("features")                  # main's order: Features first, then Alignment
        self.idle()
        app.select_tab("alignment")
        self.idle()
        st = a.test_state()
        self.assertEqual(st["best"], "Row 7, forward, offset +2")
        self.assertTrue(a.test_action("use_alignment", scope="Project", confirm=True))
        self.idle()
        self.assertIn("   match ", a.test_state()["in_use_text"])
        self.ctx(sem_dataset="LOT02_grid")
        st = a.test_state()
        self.assertEqual(app.errors, [])
        self.assertIn("No die of this csv has TEM in tem_row7", st["message"])
        self.assertEqual((st["tem_dies"], st["die"], st["candidates"], st["fit"], st["best"]),
                         ([], None, [], "", None))
        self.assertEqual(st["diagram"]["n_points"], 0)
        self.assertEqual((st["disagree"], st["undetermined"], st["notice"]), ([], 0, None))
        self.assertIn("In use: G1 Row at y ", st["in_use_text"])
        self.assertIn("(project, user)   here Row 7, forward, offset +2", st["in_use_text"])
        self.assertIn("no TEM here to score it", st["in_use_text"])
        self.assertNotIn("   match ", st["in_use_text"])
        shown = [st["die_box"], st["positions"], a.msg_label.whole_text, a.applies.whole_text]
        self.assertFalse(any("LOT01" in s for s in shown), shown)
        self.assertIn("LOT02", st["positions"])                     # this csv's die, the series marked
        self.assertIn("Row 7 marked", st["positions"])
        # back on LOT01 the panes fill again, and the bottom line scores it
        self.ctx(sem_dataset="LOT01_grid")
        st = a.test_state()
        self.assertTrue(st["candidates"])
        self.assertIn("   match ", st["in_use_text"])
        self.assertIn(" pairs", st["in_use_text"])
        self.assertEqual(app.errors, [])
        # the capture is the whole frame: the status bar under the tabs is in it
        if bg.can_capture(app.root):
            img = bg.capture(app.root)
            box = bg.widget_box(app.root, app.status_bar)
            self.assertLessEqual(box[3], img.size[1])
            self.assertGreater(len(img.crop(box).getcolors(1 << 20) or []), 1)


class StallWithRealJobsTest(ProjectApp):
    # its idle baseline is taken first thing: on the copied workspace the new App's process pool was still starting
    # (CPU 30 % before, "budget not shown" three times in three runs); its own scan leaves the pool warm and quiet
    REGISTER = True

    def test_scan_load_search_redraw_while_switching_tabs(self):
        """Item 7: a scan, a csv load, an alignment search and chart redraws while the tabs switch."""
        from semlab.runtime import StallMonitor
        app = self.app
        root = app.root
        self.ctx(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
        before = idle_lateness(root)
        mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        names = ["registry", "features", "alignment"]
        reg, fea, ali = app.tab("registry"), app.tab("features"), app.tab("alignment")
        app.tables.clear()                     # the csv load is real: not from the LRU
        steps = [
            lambda: reg.test_action("rescan"),
            lambda: app.state.set(carearea=app.context_bar.options("carearea")[-1][0]),   # the other care area
            lambda: ali.test_action("set_option", min_pairs=4),       # an alignment search
            lambda: fea.test_action("set_view", view="across"),       # chart redraws
            lambda: fea.test_action("set_view", view="scatter"),
            lambda: app.state.set(carearea="LE500"),
            lambda: ali.test_action("set_option", min_pairs=3),
            lambda: fea.test_action("set_view", view="map"),
        ]
        k = {"i": 0, "switches": 0}

        def tick():
            i = k["i"]
            k["i"] += 1
            if i % 3 == 0 and i // 3 < len(steps):
                steps[i // 3]()
            app.select_tab(names[i % 3])
            k["switches"] += 1
            if i < 60:
                root.after(120, tick)
            else:
                root.after(50, done)

        def done():
            if app.jobs.active_jobs() or app._pending:
                root.after(50, done)
            else:
                root.quit()
        mon.start()
        root.after(10, tick)
        t0 = time.perf_counter()
        root.mainloop()
        mon.stop()
        secs = time.perf_counter() - t0
        rep = mon.report()
        after = idle_lateness(root)
        sys.stderr.write("\n[stall, real jobs: rescan, csv load + other care area, alignment searches, chart redraws, "
                         "%d tab switches, %.1f s] %s\n[idle Tk loop before / after] p95 %.1f / %.1f ms, "
                         "machine CPU %.0f / %.0f %%\n"
                         % (k["switches"], secs, StallMonitor.format_report(rep), before["p95_ms"], after["p95_ms"],
                            before["cpu_pct"], after["cpu_pct"]))
        self.assertEqual(app.errors, [])
        # W6-ui-after-scope: what was measured is in the verdict itself, so a failure in the check's log names it
        check_budget(self, rep["p99_ms"] < 50.0 and rep["max_ms"] < 100.0,
                     "stall budget with real jobs (p99 < 50 ms, max < 100 ms): p99 %.1f ms, max %.1f ms, %d ticks "
                     "over 50 ms, %d over 100 ms, %d switches in %.1f s"
                     % (rep["p99_ms"], rep["max_ms"], rep["over_50ms"], rep["over_100ms"], k["switches"], secs),
                     [before, after], readings=[("ui.stall_real_jobs.p99", rep["p99_ms"], 50.0),
                                                ("ui.stall_real_jobs.max", rep["max_ms"], 100.0)])


class RegistryRolesTest(ProjectApp):
    """W5-ui-registry (D-44): the role of every column picked in place for one csv, then for the members of
    a collection in one job; the Features and Model tabs follow. Its own workspace: it stores roles."""

    def _lines(self, reg):
        return dict((d["column"], d) for d in reg.test_state()["role_list"]["lines"])

    def test_one_csv_several_lines_marked_until_apply_or_revert(self):
        app = self.app
        reg = app.tab("registry")
        app.select_tab("registry")
        reg.test_action("select_file", name="LOT01_grid.csv")
        self.idle()
        st = reg.test_state()
        self.assertEqual(st["details"], "sem_csv")
        lines = self._lines(reg)
        self.assertEqual(lines["XINDEX"]["role"], "Die X")
        self.assertEqual(lines["GLR_TCD_L0"]["role"], "Feature")
        self.assertFalse(st["apply_enabled"])                       # nothing changed yet
        self.assertIn("features", st["role_list"]["counts"])
        reg.test_action("set_roles", columns=["GLR_TCD_L0", "GLR_HGT_L0"], role="Metadata")
        st = reg.test_state()
        self.assertEqual(st["role_list"]["changed"], 2)
        self.assertTrue(st["apply_enabled"])
        self.assertEqual(self._lines(reg)["GLR_TCD_L0"]["note"], "was Feature")
        reg.test_action("revert_roles")
        self.assertEqual(reg.test_state()["role_list"]["changed"], 0)
        # a key role moves; Apply waits while a required role is held by no line
        reg.test_action("set_roles", columns=["SITE"], role="Die X")
        lines = self._lines(reg)
        self.assertEqual((lines["XINDEX"]["role"], lines["XINDEX"]["note"]), ("Metadata", "was Die X; Die X moved to SITE"))
        reg.test_action("set_roles", columns=["SITE"], role="Feature")
        st = reg.test_state()
        self.assertFalse(st["apply_enabled"])
        self.assertIn("Apply needs a column for Die X", st["roles_note"])
        reg.test_action("revert_roles")
        # the drop-down in place, its pick going to both selected lines
        reg.test_action("select_role_lines", columns=["GLR_TCD_L0", "GLR_HGT_L0"])
        self.assertTrue(reg.test_action("open_role_picker", column="GLR_HGT_L0"))
        self.assertEqual(reg.test_state()["role_list"]["picker"], "GLR_HGT_L0")
        reg.role_list.pick_in_picker("Metadata")
        self.assertEqual(reg.test_state()["role_list"]["changed"], 2)
        self.assertTrue(reg.test_action("apply_roles"))
        self.idle()
        lines = self._lines(reg)
        self.assertEqual((lines["GLR_TCD_L0"]["role"], lines["GLR_TCD_L0"]["changed"]), ("Metadata", False))
        self.assertEqual(lines["GLR_HGT_L0"]["role"], "Metadata")
        # back as they were, for the other tests of the class
        reg.test_action("set_roles", columns=["GLR_TCD_L0", "GLR_HGT_L0"], role="Feature")
        self.assertTrue(reg.test_action("apply_roles"))
        self.idle()
        self.assertEqual(self._lines(reg)["GLR_TCD_L0"]["role"], "Feature")
        self.assertEqual(app.errors, [])

    def test_a_collection_pick_goes_to_every_member_and_the_tabs_follow(self):
        """Brief part 3: a feature column made Metadata for every member with one pick and one Apply; the
        Features tab and the Model tab no longer list it; making it a Feature again brings it back."""
        app = self.app
        reg = app.tab("registry")
        app.select_tab("registry")
        self.idle()
        reg.test_action("select_collection", name="All SEM csv")
        self.idle()
        st = reg.test_state()
        self.assertEqual(st["details"], "collection")
        self.assertTrue(st["collection_details"]["read"])
        self.assertEqual(sorted(st["collection_details"]["members"]), ["LOT01_grid", "LOT02_grid", "LOT03_fewer_rows"])
        lines = self._lines(reg)
        self.assertEqual((lines["GLR_TCD_L0"]["members"], lines["GLR_TCD_L0"]["role"]), ("3 of 3", "Feature"))
        sys.stderr.write("[registry] the collection list of 3 csv: %.0f ms (first)\n" % st["collection_details"]["ms"])

        def listed(feature):
            self.ctx(sem_dataset="All SEM csv", carearea="LE500", tem_dataset="tem_project")
            app.select_tab("features")
            self.idle(120)
            f = [n for n, _g in app.tab("features").test_state()["features"]]
            app.select_tab("model")
            self.idle(120)
            m = [n for n, _g in app.tab("model").test_state()["candidates"]]
            app.select_tab("registry")
            self.idle()
            return feature in f, feature in m

        self.assertEqual(listed("GLR_TCD_L0"), (True, True))
        reg.test_action("select_collection", name="All SEM csv")
        self.idle()
        reg.test_action("set_roles", columns=["GLR_TCD_L0"], role="Metadata")
        self.assertTrue(reg.test_state()["apply_enabled"])
        self.assertTrue(reg.test_action("apply_roles"))
        self.idle(180)
        r = reg.test_state()["collection_result"]
        self.assertEqual(sorted(r["changed"]), ["LOT01_grid", "LOT02_grid", "LOT03_fewer_rows"])
        self.assertEqual(r["left"], [])
        self.assertEqual(self._lines(reg)["GLR_TCD_L0"]["role"], "Metadata")
        self.assertEqual(listed("GLR_TCD_L0"), (False, False))
        reg.test_action("select_collection", name="All SEM csv")
        self.idle()
        warm = reg.test_state()["collection_details"]["ms"]
        sys.stderr.write("[registry] the collection list of 3 csv again: %.0f ms\n" % warm)
        reg.test_action("set_roles", columns=["GLR_TCD_L0"], role="Feature")
        self.assertTrue(reg.test_action("apply_roles"))
        self.idle(180)
        self.assertEqual(listed("GLR_TCD_L0"), (True, True))
        self.assertEqual(app.errors, [])


class RegistryMixedRolesTest(ProjectApp):
    """D-44: a role that differs between members reads `mixed`, and a member where the pick cannot hold is
    left as it was and named. Its own workspace: it stores roles."""

    def test_mixed_line_and_a_member_left_as_it_was(self):
        app = self.app
        reg = app.tab("registry")
        reg.test_action("select_file", name="LOT01_grid.csv")
        self.idle()
        reg.test_action("set_roles", columns=["SITE"], role="Die X")        # LOT01 only: XINDEX -> Metadata
        self.assertTrue(reg.test_action("apply_roles"))
        self.idle(120)
        reg.test_action("select_collection", name="All SEM csv")
        self.idle(120)
        lines = dict((d["column"], d) for d in reg.test_state()["role_list"]["lines"])
        self.assertEqual(lines["XINDEX"]["role"], "mixed")
        self.assertIn("Metadata in 1 (LOT01_grid)", lines["XINDEX"]["tip"])
        reg.test_action("set_roles", columns=["XINDEX"], role="Feature")
        self.assertTrue(reg.test_state()["apply_enabled"])
        self.assertTrue(reg.test_action("apply_roles"))
        self.idle(180)
        r = reg.test_state()["collection_result"]
        self.assertEqual(r["changed"], ["LOT01_grid"])
        self.assertEqual(sorted(tuple(x) for x in r["left"]),
                         [("LOT02_grid", "it would have no Die X column"),
                          ("LOT03_fewer_rows", "it would have no Die X column")])
        self.assertIn("left as they were", reg.test_state()["message"])
        self.assertEqual(app.errors, [])


class RegistryPathTest(ProjectApp):
    """D-44: two csv of one name in two folders are told apart by the Path column and in the Group dialog."""

    @classmethod
    def setUpClass(cls):
        super(RegistryPathTest, cls).setUpClass()
        cls.copies = os.path.join(cls.tmp, "copies")
        cls.paths = []
        for sub in ("run_a", "run_b"):
            folder = os.path.join(cls.copies, "lot01", sub)
            os.makedirs(folder)
            shutil.copy(os.path.join(cls.data, "sem", "LOT01_grid.csv"), os.path.join(folder, "LOT01_grid.csv"))
            cls.paths.append(folder)
        reg = cls.app.tab("registry")
        reg.test_action("add_folder", path=cls.copies)
        assert cls.app.wait_idle(120)

    def test_path_column_sorts_filters_and_the_group_dialog_shows_the_path(self):
        from semlab.ui.tabs.registry import PATH_COL      # D-49: the Display name column stands before it
        app = self.app
        reg = app.tab("registry")
        app.select_tab("registry")
        self.idle()
        reg.test_action("set_kind", kind="sem_csv")
        cells = reg.path_cells()
        same = [p for n, p in cells if n == "LOT01_grid.csv"]
        self.assertEqual(len(same), 3)
        self.assertEqual(len(set(same)), 3, cells)                  # three folders, three different cells
        rows = reg.table.rows
        whole = sorted(rows[i][PATH_COL] for i in range(len(rows)) if rows[i][1] == "LOT01_grid.csv")
        self.assertEqual(sorted(os.path.normcase(p) for p in whole[:2] + whole[2:]),
                         sorted(os.path.normcase(p) for p in self.paths + [os.path.join(self.data, "sem")]))
        reg.table.sort_by("Path", False)
        first = [reg.table.rows[reg.table.view_row(k)][PATH_COL] for k in range(reg.table.view_len())]
        self.assertEqual(first, sorted(first, key=lambda s: s.lower(), reverse=True))
        reg.test_action("set_filter", text="run_b")
        self.assertEqual(reg.test_state()["files"], 1)
        reg.test_action("set_filter", text="")
        reg.table.sort_by(None)
        # a narrow Path column cuts in the middle: the drive and the last folder stay
        col = reg.table.columns[PATH_COL]
        old = col.width
        col.width = 160
        k = next(i for i in range(len(rows)) if rows[i][PATH_COL] == self.paths[1] or
                 os.path.normcase(rows[i][PATH_COL]) == os.path.normcase(self.paths[1]))
        cut = reg.table.cell_text(k, "Path")
        col.width = old
        self.assertIn("…", cut)
        self.assertTrue(cut.endswith("run_b"), cut)
        self.assertEqual(cut[:2].lower(), self.paths[1][:2].lower())
        # Group as collection...: the dialog lists both with their paths and groups the two copies
        ids = [d["id"] for d in reg.sem_csv_list() if d["name"] == "LOT01_grid.csv"]
        self.assertTrue(reg.test_action("group_collection"))
        d = reg.group_dialog
        ps = reg.test_state()["group_dialog"]
        pairs = [p for p in ps["lines"] if p[0] == "LOT01_grid.csv"]
        self.assertEqual(len(set(pairs)), 3, ps["lines"])
        d.act_choose(["LOT01_grid.csv|" + self.paths[0], "LOT01_grid.csv|" + self.paths[1]])
        self.assertFalse(reg.test_state()["group_dialog"]["ok_enabled"])    # no name yet
        d.name_var.set("two copies")
        self.assertTrue(d.act_ok())
        self.idle()
        mine = [c for c in reg.test_state()["collections"] if c["name"] == "two copies"]
        self.assertEqual(len(mine[0]["members"]), 2)
        self.assertTrue(reg.test_action("set_collection_members", name="two copies"))
        chosen = reg.test_state()["group_dialog"]["chosen"]
        self.assertEqual(chosen, ["LOT01_grid.csv", "LOT01_grid.csv"])
        reg.group_dialog.close()
        self.assertTrue(set(ids))
        self.assertEqual(app.errors, [])


class CloseEarlyTest(unittest.TestCase):
    def test_close_half_a_second_after_the_map(self):
        """inbox E-24: closing about 0.5 s after the window is mapped never hangs (3 runs here; the
        handoff records 10)."""
        tmp = tempfile.mkdtemp(prefix="semlab-close-")
        try:
            from tests.ui.helpers import background_subprocess_kwargs
            kw = background_subprocess_kwargs(dict(os.environ, SEMLAB_HOME=os.path.join(tmp, "home")))
            for _ in range(3):
                t0 = time.perf_counter()
                p = subprocess.run([PYTHON, os.path.join(ROOT, "tools", "bench", "app_driver.py"),
                                    os.path.join(tmp, "ws"), "0.5"], cwd=ROOT, timeout=30,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)
                out = p.stdout.decode("utf-8", "replace")
                self.assertIn("E2E_EXIT 0", out, out[-2000:])
                self.assertLess(time.perf_counter() - t0, 10.0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
