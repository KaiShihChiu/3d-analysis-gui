"""W15-data-store-say (E-664, builder-ml's `CsvJob.leave_out_y / leave_out_x / shift_y / shift_x`): the user's say on the
found lines and gaps is kept with each csv and care area's placing ROIs, comes back equal (floats to the last bit, tuples),
is dropped when a ROI, the image size, the feature or the lone-row choice changes, rides with a recipe, and an old
workspace (no say column) and an old recipe (no say) still load. Qa's preset `fsw_recipe` (test_recipe's tree)."""
import json
import sqlite3
import unittest

from semlab.data import DataError, Workspace, WorkspaceError, fingerprint_differences
from tests.data import test_recipe as T
from tests.data.test_recipe import CA, RX, RY, SIZE

SAY = {"leave_out_y": (0.1 + 0.2, -41.3333333333333333, 2.0 / 3.0), "shift_y": -2, "leave_out_x": (12.5,), "shift_x": 1}
EMPTY = {"leave_out_y": (), "shift_y": 0, "leave_out_x": (), "shift_x": 0}
RX2 = (60, 40, 1200, 700)


class SayStoreTest(T._Recipe):
    NAME = "LOT11_W01"

    def setUp(self):
        super().setUp()
        self.did = self.ids[self.NAME]
        for i in self.ids.values():
            self.ws.clear_placing_choice(i, CA)

    def keep(self, rx=RX, ry=RY, say=SAY):
        self.ws.set_rois(self.did, CA, rx, ry, image_size=SIZE)
        if say:
            self.ws.set_say(self.did, CA, **say)

    def test_a_say_comes_back_equal_also_after_a_reopen(self):
        ws = self.ws
        self.assertEqual(ws.set_rois(self.did, CA, RX, RY, image_size=SIZE).say(), EMPTY)         # none until given
        rec = ws.set_say(self.did, CA, **SAY)
        self.assertEqual(rec.say(), SAY)
        self.assertEqual((rec.pair(), rec.image_size), ((RX, RY), SIZE))                     # the ROIs untouched
        self.assertEqual(ws.rois(self.did, CA).say(), SAY)
        self.assertEqual(ws.rois(self.did, CA).leave_out_y, SAY["leave_out_y"])              # bit for bit, in order given
        self.assertIn("Your say", rec.words)
        ws.close()
        type(self).ws = Workspace(self.dir + "/ws")
        self.assertEqual(self.ws.rois(self.did, CA).say(), SAY)
        # nothing given = no say; clear_say says whether one was kept
        self.assertTrue(self.ws.clear_say(self.did, CA))
        self.assertFalse(self.ws.clear_say(self.did, CA))
        self.assertEqual(self.ws.rois(self.did, CA).say(), EMPTY)
        self.assertEqual(self.ws.rois(self.did, CA).pair(), (RX, RY))

    def test_refusals(self):
        ws = self.ws
        with self.assertRaises(WorkspaceError):                                              # no ROIs kept for the csv yet
            ws.set_say(self.did, CA, **SAY)
        ws.set_rois(self.did, CA, RX, RY, image_size=SIZE)
        for bad in ({"shift_y": 41}, {"shift_x": -41}, {"shift_y": 1.5}, {"shift_y": True}, {"leave_out_y": [float("nan")]},
                    {"leave_out_x": [float("inf")]}, {"leave_out_y": ["a"]}, {"leave_out_y": [1.0] * 201}):
            with self.assertRaises(DataError, msg=str(bad)):
                ws.set_say(self.did, CA, **bad)
        self.assertEqual(ws.rois(self.did, CA).say(), EMPTY)
        self.assertEqual(ws.set_say(self.did, CA, shift_y=2.0).shift_y, 2)                     # a whole float is a whole number

    def test_a_roi_or_size_change_drops_the_say_the_same_roi_keeps_it(self):
        ws = self.ws
        self.keep()
        ws.set_rois(self.did, CA, RX, RY, image_size=SIZE)                                   # the same ROIs again
        self.assertEqual(ws.rois(self.did, CA).say(), SAY)
        ws.set_rois(self.did, CA, RX, (210, 30, 1100, 790), image_size=SIZE)                 # another y ROI
        self.assertEqual(ws.rois(self.did, CA).say(), EMPTY)
        self.keep()
        ws.set_rois(self.did, CA, RX, RY, image_size=(SIZE[0] + 1, SIZE[1]))                  # another image size
        self.assertEqual(ws.rois(self.did, CA).say(), EMPTY)
        self.keep()
        ws.set_rois(self.did, CA, None, RY, image_size=SIZE)                                 # a projection without a ROI
        self.assertEqual(ws.rois(self.did, CA).say(), EMPTY)
        self.assertTrue(ws.clear_rois(self.did, CA))                                         # the say goes with the ROIs
        self.assertIsNone(ws.rois(self.did, CA))

    def test_copy_and_take_do_not_carry_the_say_over(self):
        ws = self.ws
        other = self.ids["LOT11_W02"]
        self.keep()
        got = ws.copy_rois(self.did, CA, ["LOT11_W02"])
        self.assertEqual(got[0].say(), EMPTY)
        self.assertEqual(ws.rois(self.did, CA).say(), SAY)                                   # the source keeps its own
        ws.set_say(other, CA, shift_x=3)                                                     # the target's own say stays
        ws.copy_rois(self.did, CA, ["LOT11_W02"])                                            # when the ROIs are already its own
        self.assertEqual(ws.rois(other, CA).say(), dict(EMPTY, shift_x=3))
        ws.set_rois(other, CA, RX2, RY, image_size=SIZE)
        ws.copy_rois(self.did, CA, ["LOT11_W02"])                                            # other ROIs: the say is dropped
        self.assertEqual(ws.rois(other, CA).say(), EMPTY)
        ws.clear_rois(other, CA)

    def test_the_placing_choice_is_kept_and_a_change_drops_the_say(self):
        ws = self.ws
        c = ws.placing_choice(self.did, CA)
        self.assertEqual((c.by_feature, c.leave_out_lone, c.kept), ("", True, False))
        self.keep()
        c = ws.set_placing_choice(self.did, CA, by_feature="GLR_FSW_L0")
        self.assertEqual((c.by_feature, c.leave_out_lone, c.kept), ("GLR_FSW_L0", True, True))
        self.assertEqual(ws.rois(self.did, CA).say(), EMPTY)                                 # the feature changed
        ws.set_say(self.did, CA, **SAY)
        ws.set_placing_choice(self.did, CA, by_feature="GLR_FSW_L0", leave_out_lone=True)    # the same choice again
        self.assertEqual(ws.rois(self.did, CA).say(), SAY)
        c = ws.set_placing_choice(self.did, CA, leave_out_lone=False)                        # the other one only
        self.assertEqual((c.by_feature, c.leave_out_lone), ("GLR_FSW_L0", False))
        self.assertEqual(ws.rois(self.did, CA).say(), EMPTY)
        self.assertEqual(ws.placing_choice(self.ids["LOT11_W02"], CA).by_feature, "")        # per csv
        ws.close()
        type(self).ws = Workspace(self.dir + "/ws")
        self.assertEqual(self.ws.placing_choice(self.did, CA).leave_out_lone, False)
        self.assertEqual(self.ws.set_placing_choice(self.did, CA, by_feature="").by_feature, "")
        self.ws.set_placing_choice(self.did, CA, leave_out_lone=True)

    def test_a_workspace_from_before_has_no_say_and_opens_without_loss(self):
        """lines_roi without its say column (and no placing_choice table), schema number 17 as it stays."""
        ws = self.ws
        self.keep(say=None)
        ws.close()
        con = sqlite3.connect(self.dir + "/ws/semlab.sqlite")
        con.execute("PRAGMA foreign_keys=OFF")
        old = con.execute("SELECT dataset_id, carearea, roi_x, roi_y, image_w, image_h, taken_from, made_by, set_at "
                          "FROM lines_roi").fetchall()
        con.execute("DROP TABLE lines_roi")
        con.execute("DROP TABLE placing_choice")
        con.execute("CREATE TABLE lines_roi (dataset_id INTEGER NOT NULL REFERENCES sem_dataset(id) ON DELETE CASCADE, "
                    "carearea TEXT NOT NULL DEFAULT '', roi_x TEXT NOT NULL DEFAULT '', roi_y TEXT NOT NULL DEFAULT '', "
                    "image_w INTEGER NOT NULL, image_h INTEGER NOT NULL, taken_from TEXT NOT NULL DEFAULT '', "
                    "made_by TEXT NOT NULL DEFAULT '', set_at TEXT NOT NULL, PRIMARY KEY (dataset_id, carearea))")
        con.executemany("INSERT INTO lines_roi VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", old)
        con.commit()
        con.close()
        type(self).ws = Workspace(self.dir + "/ws")
        ws = self.ws
        self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], "17")
        rec = ws.rois(self.did, CA)
        self.assertEqual((rec.pair(), rec.image_size, rec.say()), ((RX, RY), SIZE, EMPTY))
        self.assertEqual(ws.placing_choice(self.did, CA).kept, False)
        ws.set_say(self.did, CA, **SAY)
        self.assertEqual(ws.rois(self.did, CA).say(), SAY)
        ws.set_placing_choice(self.did, CA, by_feature="GLR_FSW_L0")


class SayRecipeTest(T._Recipe):
    NAME = "LOT11_W01"

    def make(self, say=None):
        self.prepare(self.NAME)
        if say:
            self.ws.set_say(self.ids[self.NAME], CA, **say)
            self.store(self.NAME, T._roiset())
        return self.ws.keep_recipe("standard", self.ids[self.NAME], CA)

    def test_a_recipe_made_without_a_say_has_none_and_the_digest_it_had(self):
        r = self.make()
        self.assertEqual(r.say(), EMPTY)
        a = r.job_arguments()
        for k, v in EMPTY.items():
            self.assertEqual(a[k], v)
        self.assertEqual(self.fp(self.NAME).digest, r.digest)
        self.assertNotIn("leave_out_y", r.fingerprint["placing"])                              # a key only when there is a say
        # a recipe kept before: its payload has no 'say' key at all, nor its ROIs any say
        self.assertNotIn("say", r.payload["rois"])
        self.assertEqual(self.ws.recipe("standard").job_arguments()["shift_x"], 0)
        # the fixture's ROIs were set without a say: apply puts none and leaves a say the csv has? no: the recipe's decides
        other = self.ids["LOT11_W02"]
        self.prepare("LOT11_W02", features=False)
        self.ws.set_say(other, CA, shift_y=2)
        got = self.ws.apply_recipe(r, other)
        self.assertEqual(self.ws.rois(other, CA).say(), EMPTY)
        self.assertEqual(got.arguments["shift_y"], 0)

    def test_a_say_rides_with_the_recipe_and_into_the_job_arguments(self):
        ws = self.ws
        r = self.make(SAY)
        self.assertEqual(r.say(), SAY)
        a = r.job_arguments()
        for k, v in SAY.items():
            self.assertEqual(a[k], v, k)
        self.assertEqual(r.fingerprint["placing"]["leave_out_y"], [float("%.9g" % v) for v in sorted(SAY["leave_out_y"])])
        self.assertEqual(self.fp(self.NAME).digest, r.digest)
        # another csv takes the recipe's ROIs AND say; the arguments come back equal
        other = self.ids["LOT11_W02"]
        self.prepare("LOT11_W02", features=False)
        ws.clear_rois(other, CA)
        got = ws.apply_recipe(r, other)
        self.assertEqual(ws.rois(other, CA).say(), SAY)
        for k, v in SAY.items():
            self.assertEqual(got.arguments[k], v, k)
        # the csv with the same ROIs and another say takes the recipe's
        ws.set_say(other, CA, shift_x=-5)
        ws.apply_recipe(r, other)
        self.assertEqual(ws.rois(other, CA).say(), SAY)
        # the kept recipe reads equal after a reopen
        ws.close()
        type(self).ws = Workspace(self.dir + "/ws")
        self.assertEqual(self.ws.recipe("standard").job_arguments()["leave_out_y"], SAY["leave_out_y"])

    def test_the_say_is_part_of_the_settings_when_there_is_one(self):
        ws = self.ws
        r = self.make()
        did = self.ids[self.NAME]
        self.assertTrue(ws.fingerprint_now(did, CA).made_under_these)
        ws.set_say(did, CA, shift_y=1)
        now = ws.fingerprint_now(did, CA)
        self.assertNotEqual(now.digest, r.digest)                                              # another placing
        self.assertFalse(now.made_under_these)
        self.assertTrue(any("shift" in d for d in now.differences), now.differences)
        d = fingerprint_differences(r.fingerprint, now.fingerprint, "there", "here")
        self.assertTrue(any("lines' shift" in x for x in d), d)
        ws.clear_say(did, CA)                                                                  # back: holds again
        self.assertTrue(ws.fingerprint_now(did, CA).made_under_these)
        self.assertEqual(ws.fingerprint_now(did, CA).digest, r.digest)

    def test_csvjob_takes_the_arguments(self):
        """`CsvJob(**say)` takes the keys and values as they come, and its job runs with an empty say."""
        r = self.make(SAY)
        a = r.job_arguments()
        try:
            from semlab.ml import CsvJob
            import dataclasses
        except Exception as e:                                          # noqa: BLE001 - a sibling not written yet
            raise unittest.SkipTest("needs semlab.ml: %s" % e)
        names = {f.name for f in dataclasses.fields(CsvJob)}
        say = {k: a[k] for k in SAY}
        self.assertTrue(set(say) <= names)
        job = CsvJob("x", CA, [], (10, 10), None, 1.0, "", None, [], **say)
        self.assertEqual((job.leave_out_y, job.shift_y, job.leave_out_x, job.shift_x),
                         (SAY["leave_out_y"], -2, SAY["leave_out_x"], 1))

    def test_csvjob_runs_with_a_recipes_empty_say(self):
        a = self.make().job_arguments()
        try:
            self.real_refine(self.NAME, **{k: a[k] for k in EMPTY})        # an empty say as a recipe gives it: the job runs
        except AttributeError as e:                                         # noqa: BLE001 - CsvJob without the fields
            raise unittest.SkipTest("needs semlab.ml's W15 CsvJob: %s" % e)


class ChoicePrintTest(T._Recipe):
    """W15-data-choice-print: the placing choice (feature, lone rows) is part of the fingerprint's `placing` only when a
    choice is kept and differs from what a fingerprint made before implied."""
    NAME = "LOT11_W01"

    def setUp(self):
        super().setUp()
        for i in self.ids.values():
            self.ws.clear_placing_choice(i, CA)

    def tearDown(self):
        for i in self.ids.values():
            self.ws.clear_placing_choice(i, CA)

    def feats(self, name):
        return list(self.ws.structure_features(self.ids[name], CA)["feature"])

    def test_no_choice_keeps_the_digest_and_a_choice_changes_it_in_words(self):
        ws = self.ws
        self.prepare(self.NAME)
        r = ws.keep_recipe("standard", self.ids[self.NAME], CA)
        did = self.ids[self.NAME]
        self.assertEqual(r.choice(), {"by_feature": "", "leave_out_lone": False})
        for k in ("by_feature", "leave_out_lone"):
            self.assertNotIn(k, r.fingerprint["placing"])
        self.assertEqual(ws.fingerprint_now(did, CA).digest, r.digest)
        feat = self.feats(self.NAME)[0]
        ws.set_placing_choice(did, CA, by_feature=feat)
        now = ws.fingerprint_now(did, CA)
        self.assertNotEqual(now.digest, r.digest)
        self.assertFalse(now.made_under_these)
        self.assertEqual(now.fingerprint["placing"]["by_feature"], feat)
        d = fingerprint_differences(r.fingerprint, now.fingerprint, "there", "here")
        self.assertTrue(any("feature whose positions were read is none chosen there and %s here" % feat in x for x in d), d)
        self.assertTrue(any("leaving out rows and columns of one position is off there and on here" in x for x in d), d)
        # another feature: reported as such; back to no choice: holds again
        ws.clear_placing_choice(did, CA)
        self.assertEqual(ws.fingerprint_now(did, CA).digest, r.digest)

    def test_the_choice_rides_a_recipe_to_another_csv(self):
        ws = self.ws
        did, other = self.ids[self.NAME], self.ids["LOT11_W02"]
        feat = self.feats(self.NAME)[0]
        self.assertIn(feat, self.feats("LOT11_W02"))
        ws.set_placing_choice(did, CA, by_feature=feat, leave_out_lone=False)
        self.prepare(self.NAME)                                             # the table is made under the choice
        r = ws.keep_recipe("chosen", did, CA)
        self.assertEqual(r.choice(), {"by_feature": feat, "leave_out_lone": False})
        self.assertNotIn("leave_out_lone", r.fingerprint["placing"])
        self.assertEqual(ws.fingerprint_now(did, CA).digest, r.digest)
        self.prepare("LOT11_W02", features=False)
        got = ws.apply_recipe(r, other)
        c = ws.placing_choice(other, CA)
        self.assertEqual((c.by_feature, c.leave_out_lone, c.kept), (feat, False, True))
        self.assertNotIn("by_feature", got.arguments)                       # CsvJob takes no such key
        # a recipe with no choice puts none: the csv's own is forgotten
        ws.set_placing_choice(did, CA, by_feature="")
        ws.clear_placing_choice(did, CA)
        self.prepare(self.NAME)
        plain = ws.keep_recipe("plain", did, CA)
        ws.apply_recipe(plain, other)
        self.assertFalse(ws.placing_choice(other, CA).kept)

    def test_a_feature_the_target_lacks_refuses_and_writes_nothing(self):
        ws = self.ws
        did, other = self.ids[self.NAME], self.ids["LOT11_W02"]
        ws.set_placing_choice(did, CA, by_feature="NO_SUCH_FEATURE")
        self.prepare(self.NAME)
        r = ws.keep_recipe("odd", did, CA)
        self.prepare("LOT11_W02", features=False)
        ws.clear_rois(other, CA)
        with self.assertRaises(DataError) as cm:
            ws.apply_recipe(r, other)
        self.assertIn("NO_SUCH_FEATURE", str(cm.exception))
        self.assertIn("not put on the csv", str(cm.exception))
        self.assertFalse(ws.placing_choice(other, CA).kept)
        self.assertIsNone(ws.rois(other, CA))


if __name__ == "__main__":
    unittest.main()
