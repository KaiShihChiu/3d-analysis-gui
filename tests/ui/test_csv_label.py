"""D-49 part B (W7-ui-csv-label): a csv's display name, given in the Registry, names it everywhere in the window.

- BookTest (no window): `project.wafer_label` / `csv_label` / `name_tip` / `relabel_options` read one book of display
  names (`label_book_job` from `Workspace.csv_labels`); a csv without one is named as before.
- CsvLabelTest (one App on tests/ui/fixtures.make_project, three csv LOT01_grid, LOT02_grid, LOT03_fewer_rows):
  the Registry's Display name cell is edited in place (Enter stores through `Workspace.set_sem_label`, Esc leaves it,
  empty clears, a refusal is said beside the cell with the other csv's name); a change reaches the top bar, the
  Features maps, the Model's Training dies and the Experiments' lists without a reload: no SEM table is read again
  and no job of the data starts; a long display name is cut in the top bar with the whole in its tooltip, and the
  bar asks no more room for it.
"""
import os
import shutil
import sys
import tempfile
import unittest

LONG = ("Line wafer of the March split lot, second recipe trial with the new etch chemistry and the slower "
        "rework recipe")


class _Labs(object):
    """A stand-in for semlab.data's CsvLabels (the fields the book reads)."""

    def __init__(self, wafer_by, names, labels, cells):
        from semlab.data.labels import CsvLabels
        self.real = CsvLabels(wafer_by, names, labels, cells)

    def __getattr__(self, name):
        return getattr(self.real, name)


class _FakeWs(object):
    def __init__(self, every, by_cid=None):
        self.every, self.by_cid = every, by_cid or {}
        self.calls = []

    def csv_labels(self, collection_id=None, dataset_id=None):
        self.calls.append((collection_id, dataset_id))
        if collection_id is not None:
            return self.by_cid[collection_id]
        return self.every


class BookTest(unittest.TestCase):
    def tearDown(self):
        from semlab.ui.project import set_label_book
        set_label_book(None)

    def _book(self, wafer_by="dataset", cid_rule="ids"):
        from semlab.ui.project import label_book_job, set_label_book
        names = [(1, "W01_LE"), (2, "W02_LE"), (3, "W03_LE")]
        labels = {1: "Line A", 2: LONG, 3: ""}
        cells = {1: [("LOT01", "W01")], 2: [("LOT01", "W02")], 3: [("LOT01", "W03")]}
        every = _Labs(wafer_by, names, labels, cells)
        mine = _Labs(cid_rule, names[:2], labels, cells)
        ws = _FakeWs(every, {5: mine})
        from semlab.ui.project import collection_key
        book = label_book_job(None, ws, collection_key(5))
        self.assertEqual(ws.calls, [(5, None), (None, None)])
        return book, set_label_book(book)

    def test_one_function_names_every_wafer_and_csv(self):
        from semlab.ui.project import csv_label, csv_tip, name_tip, own_csv_name, wafer_label, wafer_tip
        self.assertEqual(wafer_label("LOT01", "W01_LE"), "LOT01 / W01_LE")      # no book: as before
        self.assertEqual(csv_label(1, "W01_LE"), "W01_LE")
        book, changed = self._book()
        self.assertTrue(changed)
        # under Each csv (All SEM csv's rule) and Lot + Wafer id (the collection's): both name it
        self.assertEqual(wafer_label("LOT01", "W01_LE"), "Line A")
        self.assertEqual(wafer_label("LOT01", "W01"), "Line A")
        self.assertEqual(wafer_label("LOT01", "W02_LE"), LONG)
        self.assertEqual(wafer_label("LOT01", "W03_LE"), "LOT01 / W03_LE")      # no display name: as before
        self.assertEqual(csv_label(1), "Line A")
        self.assertEqual(csv_label(name="W02_LE"), LONG)
        self.assertEqual(csv_label(3, "W03_LE"), "W03_LE")
        self.assertEqual(own_csv_name("Line A"), "W01_LE")
        self.assertEqual(csv_tip(1), "Line A: csv W01_LE")
        self.assertEqual(wafer_tip("LOT01", "W01_LE"), "Line A: csv W01_LE, lot LOT01, wafer W01")
        self.assertEqual(name_tip(LONG), "%s: csv W02_LE" % LONG)
        self.assertEqual(name_tip("LOT01 / W03_LE"), "")

    def test_the_bar_choices_are_named_by_the_book_and_a_same_book_changes_nothing(self):
        from semlab.ui.project import ALL_SEM_KEY, relabel_options, set_label_book
        book, _ = self._book()
        opts = relabel_options("sem_dataset", [(ALL_SEM_KEY, "All SEM csv (3 wafers)"), (1, "W01_LE"), (3, "W03_LE")])
        self.assertEqual([lab for _v, lab in opts], ["All SEM csv (3 wafers)", "Line A", "W03_LE"])
        opts = relabel_options("wafer", [(None, "All wafers"), (("LOT01", "W01_LE"), "x")])
        self.assertEqual([lab for _v, lab in opts], ["All wafers", "Line A"])
        self.assertFalse(set_label_book(book))          # the same names: no "labels" event, nothing drawn again


class CsvLabelTest(unittest.TestCase):
    """One App, its own workspace: the display names it stores reach no other test."""
    app = None

    @classmethod
    def setUpClass(cls):
        from tests.ui.fixtures import make_project
        cls.tmp = tempfile.mkdtemp(prefix="semlab-csvlabel-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        data = make_project(os.path.join(cls.tmp, "data"), line=False)
        from semlab.ui.app import App
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        assert app.wait_idle(60), "the project did not open"
        reg = app.tab("registry")
        app.select_tab("registry")
        reg.test_action("add_folder", path=data)
        assert app.wait_idle(120), "the scan did not finish"
        assert reg.test_action("create_tem_dataset", name="tem_project.csv", dataset_name="tem_project")
        assert app.wait_idle(60)
        app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_project")
        assert app.wait_idle(60)
        app.root.geometry("1280x775")
        app.root.update()

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = None
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=120):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")
        self.app.root.update()

    def label(self, name, text):
        """The Registry's path: the cell opened, the text typed, Enter."""
        app = self.app
        app.select_tab("registry")
        self.idle()
        reg = app.tab("registry")
        reg.test_action("set_kind", kind="all")
        self.idle()
        self.assertTrue(reg.test_action("edit_label", name=name), "the Display name cell of %s did not open" % name)
        self.assertEqual(reg.test_state()["label_edit"], name)
        reg.test_action("type_label", text=text)
        reg.test_action("store_label")
        self.idle()
        return reg

    def test_1_the_registry_edits_the_display_name_in_place(self):
        app = self.app
        reg = self.label("LOT01_grid", "  Line A  ")
        st = reg.test_state()
        self.assertIsNone(st["label_edit"], st["label_said"])
        self.assertEqual(reg.display_names()["LOT01_grid"], "Line A")
        self.assertEqual(app.ws.sem_datasets().set_index("name").loc["LOT01_grid", "label"], "Line A")
        # the top bar names the csv and its wafers by it; the csv's own name still picks it
        labels = dict(app.context_bar.options("sem_dataset"))
        did = int(app.ws.sem_datasets().set_index("name").loc["LOT01_grid", "id"])
        self.assertEqual(labels[did], "Line A")
        wafers = [lab for v, lab in app.context_bar.options("wafer") if v is not None]
        self.assertTrue(wafers and all(w.startswith("Line A") for w in wafers), wafers)
        app.set_context(sem_dataset="LOT01_grid")
        self.idle()
        self.assertEqual(app.state.sem_dataset, did)
        # a refusal is said beside the cell, naming the other csv; the cell stays open; Esc leaves it
        reg = self.label("LOT02_grid", "line a")
        st = reg.test_state()
        self.assertEqual(st["label_edit"], "LOT02_grid")
        self.assertIn("LOT01_grid", st["label_said"])
        self.assertTrue(reg.label_note.winfo_ismapped())
        reg.test_action("cancel_label")
        self.idle()
        self.assertIsNone(reg.test_state()["label_edit"])
        self.assertFalse(reg.label_note.winfo_ismapped())
        self.assertEqual(reg.display_names()["LOT02_grid"], "")
        reg = self.label("LOT02_grid", "LOT03_fewer_rows")     # another csv's own name
        self.assertIn("LOT03_fewer_rows", reg.test_state()["label_said"])
        reg.test_action("cancel_label")
        # empty clears
        self.label("LOT02_grid", "Second")
        self.assertEqual(reg.display_names()["LOT02_grid"], "Second")
        self.label("LOT02_grid", "   ")
        self.assertEqual(reg.display_names()["LOT02_grid"], "")
        labels = dict(app.context_bar.options("sem_dataset"))
        self.assertEqual(labels[int(app.ws.sem_datasets().set_index("name").loc["LOT02_grid", "id"])], "LOT02_grid")
        self.assertEqual(app.errors, [])

    def test_2_a_rename_reaches_the_built_tabs_without_a_reload(self):
        app = self.app
        self.label("LOT01_grid", "Line A")
        app.set_context(sem_dataset="All SEM csv", carearea="LE500")
        self.idle()
        f = app.tab("features")
        app.select_tab("features")
        self.idle()
        f.test_action("set_feature", name="GLR_FSW_L0")
        f.test_action("set_view", view="map")
        self.idle()
        before = f.test_state()["multiples"]
        self.assertTrue(any(t.startswith("Line A") for t in before), before)
        m = app.tab("model")
        app.select_tab("model")
        self.idle()
        rows = [m.train_tree.item(i, "text") for i in m.train_tree.get_children()]
        self.assertTrue(any(t.startswith("Line A") for t in rows), rows)
        app.select_tab("features")
        self.idle()
        # the rename: watch every job submitted from here on
        names, tables = [], list(app.tables.keys())
        orig = app.jobs.submit

        def watch(fn, *a, **kw):
            names.append(kw.get("name", ""))
            return orig(fn, *a, **kw)
        app.jobs.submit = watch
        try:
            self.label("LOT01_grid", "Line B")
            app.select_tab("features")
            self.idle()
            after = f.test_state()["multiples"]
            app.select_tab("model")
            self.idle()
        finally:
            app.jobs.submit = orig
        self.assertTrue(any(t.startswith("Line B") for t in after), after)
        self.assertFalse(any(t.startswith("Line A") for t in after), after)
        rows = [m.train_tree.item(i, "text") for i in m.train_tree.get_children()]
        self.assertTrue(any(t.startswith("Line B") for t in rows), rows)
        # no SEM table read again, no job on the data: the label's write and the book of names only
        self.assertEqual(list(app.tables.keys()), tables)
        data_jobs = [n for n in names if n.startswith(("Loading", "Reading the dies", "Reading the facts", "Wafer map",
                                                       "Across", "Training"))]
        self.assertEqual(data_jobs, [], names)
        self.assertIn("Storing the display name", names)
        self.assertEqual(app.errors, [])

    def test_3_a_long_display_name_is_cut_in_the_bar_with_the_whole_in_its_tooltip(self):
        app = self.app
        app.set_context(sem_dataset="LOT01_grid")
        self.idle()
        bar = app.context_bar
        width = bar.winfo_reqwidth(), bar.combobox("sem_dataset").winfo_reqwidth(), bar.two_rows()
        self.label("LOT01_grid", LONG)
        self.idle()
        shown = bar.combobox("sem_dataset").get()
        self.assertTrue(shown.endswith("…") and len(shown) < len(LONG), shown)
        self.assertEqual(bar.value_label("sem_dataset"), LONG)
        self.assertEqual(bar.value_tip("sem_dataset"), "%s: csv LOT01_grid" % LONG)
        self.assertEqual((bar.winfo_reqwidth(), bar.combobox("sem_dataset").winfo_reqwidth(), bar.two_rows()), width)
        # a pick of the cut label picks the csv
        bar.pick("sem_dataset", shown)
        self.idle()
        self.assertEqual(app.ws.sem_datasets().set_index("id").loc[app.state.sem_dataset, "name"], "LOT01_grid")
        # W7-ui-layout-rest: the box shows a wafer cut, its drop-down list the whole names, as wide as the longest
        wcb = bar.combobox("wafer")
        whole = [lab for _v, lab in bar.options("wafer")]
        self.assertEqual(list(wcb.cget("values")), whole)
        self.assertTrue(all(len(str(v)) <= 24 for v in bar._shown["wafer"]), bar._shown["wafer"])
        self.assertLessEqual(len(wcb.get()), 24, wcb.get())
        # the SEM data list placed as Tk places it, never shown (withdrawn; D-18): as wide as LONG, wider than its box
        scb = bar.combobox("sem_dataset")
        self.assertIn(LONG, list(scb.cget("values")))
        pop = scb.tk.call("ttk::combobox::PopdownWindow", str(scb))
        scb.tk.call("ttk::combobox::ConfigureListbox", str(scb))
        scb.update_idletasks()
        scb.tk.call("ttk::combobox::PlacePopdown", str(scb), pop)
        from semlab.ui.theme import popdown_placed
        geo = popdown_placed(scb)
        from tkinter import font as tkfont
        lf = tkfont.Font(root=scb, font=scb.tk.call(str(pop) + ".f.l", "cget", "-font"))
        need = max(lf.measure(str(v)) for v in scb.cget("values"))
        self.assertGreater(need, scb.winfo_width())
        self.assertGreaterEqual(int(geo.split("x")[0]), need, (geo, need))
        self.assertFalse(int(scb.tk.call("winfo", "ismapped", pop)), geo)
        # a chart's title cut by the chart: whole in its tooltip, with the csv it stands for
        from semlab.ui.widgets.titletip import whole_title_at
        app.set_context(sem_dataset="All SEM csv")
        self.idle()
        f = app.tab("features")
        app.select_tab("features")
        self.idle()
        f.test_action("set_feature", name="GLR_FSW_L0")
        f.test_action("set_view", view="map")
        self.idle()
        maps = f.multi_pool.get("map", [])[:f.multi_n["map"]]
        mine = [m for m in maps if whole_title_at(m)]
        self.assertTrue(mine, [m.shown for m in maps])
        tip = whole_title_at(mine[0])
        self.assertTrue(tip.startswith(LONG) and "csv LOT01_grid" in tip, tip)
        self.assertEqual(mine[0].shown.title, "cut")
        self.assertEqual(app.errors, [])


if __name__ == "__main__":
    unittest.main()
