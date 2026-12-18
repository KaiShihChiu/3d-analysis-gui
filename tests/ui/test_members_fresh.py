"""W7-ui-members-fresh (E-508, E-509; B15) on qa's `by_dataset` fixture: six csv W01_LE ... W06_LE, care area 500.

E-508: Registry > Add folder adds a csv while "All SEM csv" is open; the Features wafer maps take it without a restart
(the App's prepared table of a collection was kept under a key the members do not change: `App._on_datasets` drops it,
and a build that spans a drop is not kept, `TableCache.get_or_build`).
E-509: a Predict page built before Edit members follows the top bar's choices ("five (6 wafers)") and its held result
says it is of the members of before (the bus's "choices" event, `PredictPage._choices_in`).
One App(test_mode=True) serves the module, cloaked (D-18).
"""
import gc
import os
import shutil
import tempfile
import unittest

CA = "500"


class TableCacheGenerationTest(unittest.TestCase):
    def test_a_build_that_spans_a_drop_is_not_kept(self):
        from semlab.ui.project import TableCache
        c = TableCache()

        def build():
            c.drop(0)                  # a csv added while the table was read
            return "six of before"
        self.assertEqual(c.get_or_build((-1, CA), build), "six of before")
        self.assertIsNone(c.get((-1, CA)))
        self.assertEqual(c.get_or_build((-1, CA), lambda: "seven"), "seven")
        self.assertEqual(c.get((-1, CA)), "seven")


class MembersFreshApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        from tests.ui.fixtures import by_dataset
        cls.tmp = tempfile.mkdtemp(prefix="semlab-members-fresh-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        cls.data = os.path.join(cls.tmp, "data")
        by_dataset(cls.data)
        from semlab.ui.app import App
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        assert app.wait_idle(60), "the project did not open"
        app.root.geometry("1280x775")
        reg = app.tab("registry")
        reg.test_action("add_folder", path=os.path.join(cls.data, "sem"))
        assert app.wait_idle(180), "the scan did not finish"
        cls.ids = {str(r.name): int(r.id) for r in app.ws.sem_datasets().itertuples()}
        cls.five = [cls.ids["W0%d_LE" % i] for i in range(1, 6)]
        assert reg.test_action("group_collection", name="five", ids=cls.five)
        assert app.wait_idle(120)

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = None
        gc.collect()
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=180):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def option(self, name):
        return next((v, lab) for v, lab in self.app.context_bar.options("sem_dataset")
                    if str(lab).startswith(name + " ("))

    def test_1_add_folder_the_features_maps_take_the_csv(self):
        """E-508: the wafer maps of "All SEM csv" read before Add folder take the added csv when shown again."""
        app = self.app
        app.set_context(sem_dataset=self.option("All SEM csv")[0], carearea=CA, wafer=None)
        self.idle()
        f = app.tab("features")
        app.select_tab("features")
        self.idle()
        f.test_action("set_view", view="map")
        self.idle(240)
        self.assertEqual(len(f.test_state()["multiples"]), 6, f.test_state()["multiples"])
        folder = os.path.join(self.tmp, "added")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(self.data, "sem", "W06_LE.csv"), encoding="utf-8") as fh:
            text = fh.read()
        with open(os.path.join(folder, "W08_LE.csv"), "w", encoding="utf-8", newline="") as fh:
            fh.write(text.replace("\nLOT01,W01,", "\nLOT01,W08,"))       # other bytes, another wafer cell
        app.select_tab("registry")
        self.idle()
        app.tab("registry").test_action("add_folder", path=folder)
        self.idle(300)
        self.assertTrue(self.option("All SEM csv")[1].startswith("All SEM csv (7 wafers)"))
        app.select_tab("features")
        self.idle(240)
        maps = f.test_state()["multiples"]
        self.assertIn("LOT01 / W08_LE", maps)
        self.assertEqual(len(maps), 7, maps)
        self.assertEqual(app.errors, [])

    def test_2_a_predict_page_follows_edit_members(self):
        """E-509: a Predict page built on "five (5 wafers)" names the collection as it is after Edit members, and its
        held result (of the five csv) says it is of the members of before; with the members back it says nothing."""
        from semlab.ui.widgets.predict import PredictPage
        app, reg = self.app, self.app.tab("registry")
        five, label = self.option("five")
        self.assertTrue(label.startswith("five (5 wafers)"), label)
        page = PredictPage(app.tab("registry").frame, app, "test.members_fresh")   # built, never mapped
        try:
            from semlab.ui.state import SEPARATOR
            page.info = {"name": "m"}
            page.targets = [(v, lab) for v, lab in app.context_bar.options("sem_dataset")
                            if v != SEPARATOR and v is not None]
            page.target = five
            page.target_var.set(page._label_of(five))
            page.result = {"sem_key": five, "name": "five", "files": [{"name": "W0%d_LE" % i} for i in range(1, 6)],
                           "left_out": [], "warnings": []}
            page._fill_notes()
            # the fake result holds no score: the page's own fields are read, not page_state
            self.assertEqual(getattr(page, "members_note", ""), "")
            app.select_tab("registry")
            self.idle()
            self.assertTrue(reg.test_action("set_collection_members", name="five", ids=self.five + [self.ids["W06_LE"]]))
            self.idle(240)
            target = page.target_var.get()
            self.assertTrue(target.startswith("five (6 wafers)"), target)
            self.assertIn("five (6 wafers)", [str(x) for x in page.target_cb.cget("values")])
            note = getattr(page, "members_note", "")
            self.assertEqual(note, "This result is of the 5 csv five held before; it holds 6 csv now: press Predict.")
            self.assertTrue(page.message.startswith(note), page.message)
            self.assertEqual(page.msg_label.whole_text, page.message)            # in the message line (D-55)
            self.assertTrue(reg.test_action("set_collection_members", name="five", ids=self.five))
            self.idle(240)
            target = page.target_var.get()
            self.assertTrue(target.startswith("five (5 wafers)"), target)
            self.assertEqual(page.members_note, "")
            self.assertEqual(page.message, "")
        finally:
            page.destroy()
        self.assertEqual(app.errors, [])


if __name__ == "__main__":
    unittest.main()
