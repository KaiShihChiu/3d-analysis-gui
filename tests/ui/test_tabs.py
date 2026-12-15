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

from tests.ui.fixtures import make_project
from tests.ui.helpers import check_budget, idle_lateness

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PYTHON = sys.executable
_DATA = {}
MAIN = "GLR_FSW_L0"          # the fixture's TEM follows this feature (tests/data/synth.py)


def setUpModule():
    _DATA["tmp"] = tempfile.mkdtemp(prefix="semlab-tabs-data-")
    _DATA["data"] = make_project(os.path.join(_DATA["tmp"], "data"))


def tearDownModule():
    shutil.rmtree(_DATA.get("tmp", ""), ignore_errors=True)


class ProjectApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-tabs-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        cls.data = _DATA["data"]
        from semlab.ui.app import App
        cls.app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        app = cls.app
        from semlab.ui import background
        sys.stderr.write("[background] %s root: %s at %d,%d\n" % (cls.__name__, background.mode_of(app.root),
                                                                 app.root.winfo_rootx(), app.root.winfo_rooty()))
        assert app.wait_idle(60), "the project did not open"
        reg = app.tab("registry")
        assert reg.test_state()["empty"]
        reg.test_action("add_folder", path=cls.data)
        assert app.wait_idle(120), "the scan did not finish"
        assert reg.test_action("create_tem_dataset", name="tem_project.csv", dataset_name="tem_project")
        assert app.wait_idle(60)
        app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
        assert app.wait_idle(60)
        # D-32: no search starts on a feature nobody chose; the tests name the main feature first
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea="LE500")

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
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
        self.ctx(wafer="W02")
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
        did = csv_of(a.prep, ("LOT02", "W01"))
        app.ws.save_alignment(app.state.tem_dataset, did, group["key"], wrong, source="user", wafer=("LOT02", "W01"),
                              carearea="LE500")
        app.bus.publish("project")
        self.idle()
        st = self.state()
        row = next(r for r in st["status"] if r["wafer"] == ("LOT02", "W01"))
        self.assertTrue(row["check"], row)
        self.assertTrue(row["own"].startswith("Row 7, forward"), row)            # filled without Align all
        self.assertEqual(st["own_button"], "Use own best: LOT02 / W01")
        self.assertTrue(a.test_action("use_own_best"))
        self.idle()
        st = self.state()
        row = next(r for r in st["status"] if r["wafer"] == ("LOT02", "W01"))
        self.assertFalse(row["check"], row)
        self.assertEqual(st["own_button"], "")
        stored = app.ws.alignments(app.state.tem_dataset, did, carearea="LE500")[1][("LOT02", "W01")][group["key"]]
        self.assertEqual((stored.axis, stored.reverse), ("row", False))
        self.assertIsNotNone(stored.anchor)
        self.assertTrue(any("Undo" in str(w.cget("text")) for f in app.toasts.live for w in f.winfo_children()
                            if w.winfo_class() == "TButton"))
        # Undo puts the wrong one back; then the wafer's row is removed for the other tests
        self.assertTrue(a.test_action("undo_own_best"))
        self.idle()
        back = app.ws.alignments(app.state.tem_dataset, did, carearea="LE500")[1][("LOT02", "W01")][group["key"]]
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
        shown = [st["die_box"], st["positions"], a.msg_label.cget("text"), a.applies.cget("text")]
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
        check_budget(self, rep["p99_ms"] < 50.0 and rep["max_ms"] < 100.0,
                     "stall budget with real jobs (p99 < 50 ms, max < 100 ms)", [before, after])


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
