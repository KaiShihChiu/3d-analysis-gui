"""Acceptance in the application window (W4-acceptance): the owner's flow on `per_wafer` driven through
the App test hook (contracts.md section 4), cloaked (D-18), and its saved output read back by qa's own
code.

One App serves the class: the fixture folder registered in the Registry tab, the TEM dataset made from
`tem/all_wafers.csv` through the mapping dialog, "All SEM csv" with care area 500, the main feature
stored, "Align all" and the pooled best stored for the project, the shifted wafer's own best stored for
it, a LOWO STR run with Auto selection in the Model tab, Predict with that experiment on "All SEM csv"
in the Experiments tab and Save output one file per csv.

The truth of the saved predictions is recomputed here from the generator's formula (truth.json
"model": intercept + sum(coef * feature) on the values as the csv wrote them, SITE_AVG_CD the die's site
value) and checked against `truth_by_col`; nothing of semlab computes it.

With SEMLAB_E2E_CAPTURES=<folder> the window's pixels of each step are saved there for main to read.
"""
import gc
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

import numpy as np
import pandas as pd

from tests.e2e import _support as S

CA = "500"
KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]


def _num(s):
    v = pd.to_numeric(s, errors="coerce").astype(float)
    return v.where(v != -999.0)


def recompute(root, truth, saved):
    """Each saved `<csv>_pred.csv` beside the noiseless truth of its rows, by the generator's formula:
    one frame with csv, wafer, die, ROW, COL, ORD, SEEN, TEM, TEM_PRED and `true`. Asserts on the way that
    each file holds exactly its csv's rows of the care area, in the file's order (E21)."""
    mdl = truth["model"]
    coef, icpt = mdl["coefficients"], mdl["intercept"]
    out = []
    for rel, info in sorted(truth["sem_files"].items()):
        name = os.path.splitext(os.path.basename(rel))[0]
        raw = pd.read_csv(os.path.join(root, rel), dtype=str, keep_default_na=False)
        raw = raw[raw["CAREAREA"] == info["carearea_spelling"][CA]].reset_index(drop=True)
        got = pd.read_csv(os.path.join(saved, name + "_pred.csv"), dtype=str, keep_default_na=False,
                          encoding="utf-8-sig")
        if len(got) != len(raw):
            raise AssertionError("%s_pred.csv: %d rows, the csv has %d in care area %s" % (name, len(got), len(raw), CA))
        for k in KEYS:
            bad = np.flatnonzero(got[k].to_numpy() != raw[k].to_numpy())
            if len(bad):
                raise AssertionError("%s_pred.csv: %s differs from the csv on %d rows" % (name, k, len(bad)))
        f = {c: _num(raw[c]) for c in coef}
        die = raw[KEYS].agg("|".join, axis=1)
        site = f["SITE_AVG_CD"].groupby(die).transform("mean")
        true = (icpt + coef["GLR_FSW_L0"] * f["GLR_FSW_L0"] + coef["GLR_BSW_L0"] * f["GLR_BSW_L0"]
                + coef["SITE_AVG_CD"] * site)
        out.append(pd.DataFrame({
            "csv": name, "wafer": raw["LOTID"] + "|" + raw["WAFERID"], "x": _num(raw["XINDEX"]),
            "y": _num(raw["YINDEX"]), "row": _num(got["ROW"]), "col": _num(got["COL"]), "ord": got["ORD"],
            "seen": got["SEEN"], "source": got["SOURCE"], "tem": _num(got["TEM"]),
            "pred": _num(got["TEM_PRED"]), "true": true}))
    return pd.concat(out, ignore_index=True)


def rmse_r(a, b):
    ok = np.isfinite(a) & np.isfinite(b)
    e = (a - b)[ok]
    r = float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 2 else float("nan")
    return float(np.sqrt((e ** 2).mean())) if ok.any() else float("nan"), r, int(ok.sum())


class PerWaferWindowTest(unittest.TestCase):
    """E18 and E21 in the window: training, prediction on unseen wafers and the saved output."""

    app = None

    @classmethod
    def setUpClass(cls):
        S.need("semlab.ui.app", "App")
        bg = S.need("semlab.ui.background", "capture", "mode_of", "is_background")
        cls.bg = bg
        cls.root, cls.truth = S.fixture("per_wafer")
        cls.tmp = tempfile.mkdtemp(prefix="semlab-e2e-app-")
        cls.caps = os.environ.get("SEMLAB_E2E_CAPTURES", "")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        cls.times = {}
        from semlab.ui.app import App
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        cls.mode = bg.mode_of(app.root)
        cls.in_background = bg.is_background(app.root)
        cls._wait(90, "open")
        reg = app.tab("registry")
        reg.test_action("add_folder", path=cls.root)
        cls._wait(300, "scan")
        cls.shot("registry")
        assert reg.test_action("create_tem_dataset", name="all_wafers.csv", dataset_name="all_wafers")
        cls._wait(120, "tem")
        cls.all_label = next(lab for v, lab in app.context_bar.options("sem_dataset") if str(lab).startswith("All SEM"))
        app.set_context(sem_dataset=cls.all_label)
        app.wait_idle(120)
        app.set_context(carearea=CA, tem_dataset="all_wafers")
        cls._wait(120, "context")
        app.ws.set_main_feature(app.state.tem_dataset, cls.truth["main_feature"], carearea=CA)
        app.select_tab("alignment")
        cls._wait(120, "alignment tab")
        a = app.tab("alignment")
        a.test_action("align_all")
        cls._wait(300, "align_all")
        cls.align_best = a.test_state().get("best")
        assert a.test_action("use_pooled")
        cls._wait(120, "use_pooled")
        cls.own_best = a.test_action("use_own_best")
        cls._wait(120, "use_own_best")
        cls.align_state = a.test_state()
        cls.shot("alignment")
        app.select_tab("model")
        cls._wait(120, "model tab")
        m = app.tab("model")
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="auto")
        m.test_action("set_alphas", kind="Default")
        m.test_action("pool_all")
        m.test_action("set_schemes", names=["LOWO"])
        cls._wait(60, "model setup")
        cls.training_text = m.test_state()["training_text"]
        assert m.test_action("run")
        cls._wait(600, "run")
        cls.model_state = m.test_state()
        cls.shot("model")
        app.select_tab("experiments")
        cls._wait(60, "experiments tab")
        e = app.tab("experiments")
        assert e.test_action("predict")
        cls._wait(300, "predict")
        if e.test_state()["predict"]["target_label"] != cls.all_label:
            e.test_action("set_target", value=cls.all_label)
            cls._wait(600, "predict on All SEM csv")
        cls.predict_state = e.test_state()["predict"]
        cls.shot("predict")
        cls.saved = os.path.join(cls.tmp, "saved")
        assert e.test_action("save_output", folder=cls.saved, split="source")
        cls._wait(600, "save")
        cls.errors = list(app.errors)
        print("\n  [window %s, background %s] steps (s): %s" % (cls.mode, cls.in_background, json.dumps(cls.times)),
              end="")

    @classmethod
    def _wait(cls, timeout, what):
        t0 = time.perf_counter()
        ok = cls.app.wait_idle(timeout)
        cls.times[what] = round(time.perf_counter() - t0, 2)
        assert ok, "the application did not become idle after %s (%d s)" % (what, timeout)

    @classmethod
    def shot(cls, name):
        if not cls.caps:
            return
        os.makedirs(cls.caps, exist_ok=True)
        try:
            cls.bg.capture(cls.app.root).save(os.path.join(cls.caps, "per_wafer_%s.png" % name))
        except Exception as e:  # noqa: BLE001 - a capture is for reading, the line does not depend on it
            sys.stderr.write("capture %s: %s\n" % (name, e))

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

    def test_A4_the_window_stays_in_the_background_and_no_callback_failed(self):
        self.assertIn(self.mode, (self.bg.CLOAKED, self.bg.OFF_SCREEN))
        self.assertTrue(self.in_background)
        self.assertEqual(self.errors, [])

    def test_E18_the_window_trains_lowo_on_the_21_tem_dies_and_recovers_the_model(self):
        """Training dies: 21 on 6 wafers (336 rows), 2 wafers prediction only; Align all finds Row 7; LOWO
        out-of-fold RMSE near the fixture's noise."""
        t = self.truth
        self.assertIn("21 dies on 6 wafers", self.training_text)
        self.assertIn("2 wafers have no TEM", self.training_text)
        self.assertEqual(self.align_best, "Row 7, forward, offset +2")
        self.assertEqual(self.align_state["in_use"]["origin"], "project")
        runs = self.model_state["runs"]
        self.assertEqual(len(runs), 1, self.model_state["message"])
        r = runs[0]
        print("\n  LOWO in the window: R2 %.4f, RMSE %.4f on %d rows (noise %.2f)" % (r["r2"], r["rmse"], r["n"],
                                                                                    t["model"]["noise"]), end="")
        self.assertEqual(r["n"], 336)
        self.assertGreater(r["r2"], 0.8)
        self.assertLess(r["rmse"], 1.5 * t["model"]["noise"])

    def test_E18_saved_predictions_of_the_unseen_wafers_match_the_truth_recomputed_by_qa(self):
        """The two wafers without TEM: every position's TEM_PRED against the noiseless truth recomputed
        from the generator's formula, under twice the noise (E18), SEEN 'new'; the formula itself equals
        truth_by_col on their TEM row."""
        t = self.truth
        df = recompute(self.root, t, self.saved)
        lines = []
        for w in t["unseen_wafers"]:
            g = df[df["wafer"] == w]
            rm, r, n = rmse_r(g["pred"].to_numpy(), g["true"].to_numpy())
            lines.append("%s: RMSE %.3f, r %.5f over %d positions" % (w, rm, r, n))
            with self.subTest(wafer=w):
                self.assertGreater(n, 0)
                self.assertLess(rm, 2 * t["model"]["noise"])
                self.assertGreater(r, 0.99)
                self.assertEqual(set(g["seen"]), {"new"})
                self.assertFalse(np.isfinite(g["tem"].to_numpy()).any(), "TEM filled on a wafer without TEM")
            tb = t["wafers"][w]["truth_by_col"]
            row = g[g["row"] == t["wafers"][w]["truth_row"]]
            worst = max(abs(v - tb["%d,%d" % (x, y)][int(c)])
                        for x, y, c, v in row[["x", "y", "col", "true"]].itertuples(index=False))
            self.assertLess(worst, 1e-6, "qa's formula does not reproduce truth_by_col")
        print("\n  " + "; ".join(lines), end="")

    def test_E21_saved_files_one_per_csv_with_tem_only_on_the_21_dies(self):
        """One `_pred.csv` per csv with its rows of care area 500 in the file's order (checked in
        `recompute`), TEM filled on exactly the 21 TEM dies, SEEN and SOURCE on every row."""
        t = self.truth
        names = sorted(f for f in os.listdir(self.saved) if f.endswith("_pred.csv"))
        self.assertEqual(len(names), len(t["sem_files"]))
        df = recompute(self.root, t, self.saved)
        tem_dies = {(w,) + tuple(d) for w, e in t["wafers"].items() for d in e.get("tem_dies") or []}
        has = df.loc[np.isfinite(df["tem"].to_numpy()), ["wafer", "x", "y"]].drop_duplicates()
        got = {(w, int(x), int(y)) for w, x, y in has.itertuples(index=False)}
        self.assertEqual(got, tem_dies)
        self.assertTrue((df["seen"] != "").all())
        self.assertTrue((df["source"] != "").all())
        print("\n  %d files, %d rows; TEM on %d dies" % (len(names), len(df), len(got)), end="")


if __name__ == "__main__":
    unittest.main()
