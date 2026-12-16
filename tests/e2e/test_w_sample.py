"""Acceptance E27's sample sentence in the application window (W6-qa-sample, decision D-45): the `real` preset,
which `sample_data` is, is one csv per wafer. Driven through the App test hook (contracts.md section 4),
cloaked (D-18).

One App serves the module: the fixture's whole folder registered as a user registers `sample_data` (sem/, tem/,
awkward/, renamed/, images/), and a collection "sample" of the 7 csv of `sem/` made with no choice touched. Then,
in name order: the collection has one wafer per csv, named by the csv; the TEM that says lot and wafer
(grid_row.csv) and the TEM that names its csv (grid_row_by_csv.csv, a Dataset column) are matched to their csv
with no question and no assignment; Align all finds Row 7 forward +2; a LOWO run holds out one csv a fold.
With SEMLAB_E2E_CAPTURES=<dir> each step's pixels are saved at 1280 by 775 and 2048 by 1152.

Where the package halves are: tests/e2e/test_e_by_dataset.py SampleShapeTest.
"""
import gc
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

from tests.e2e import _support as S

CA = "LE500"
MAIN = "GLR_FSW_L0"
SAMPLE = "sample"
SIZES = ((1280, 775), (2048, 1152))
_APP = {}


def setUpModule():
    S.need("semlab.ui.app", "App")
    S.need("semlab.ui.background", "capture", "mode_of", "is_background")
    root, truth = S.fixture("real")
    tmp = tempfile.mkdtemp(prefix="semlab-e2e-sample-")
    old_home = os.environ.get("SEMLAB_HOME")
    os.environ["SEMLAB_HOME"] = os.path.join(tmp, "home")
    from semlab.ui import background as bg
    from semlab.ui.app import App
    app = App(workspace=os.path.join(tmp, "ws"), test_mode=True)
    _APP.update(app=app, root=root, truth=truth, tmp=tmp, old_home=old_home, bg=bg, times={},
                caps=os.environ.get("SEMLAB_E2E_CAPTURES", ""))
    wait(90, "open")
    _APP["mode"], _APP["in_background"] = bg.mode_of(app.root), bg.is_background(app.root)
    reg = app.tab("registry")
    reg.test_action("add_folder", path=root)
    wait(300, "scan sample")
    ids = {}
    for r in app.ws.sem_datasets().itertuples():
        ids.setdefault(str(r.name), []).append(int(r.id))
    _APP["ids"] = ids
    members = [ids[n][0] for n in truth["collection"]["csv"]]
    assert reg.test_action("group_collection", name=SAMPLE, ids=members)
    wait(120, "group sample")


def tearDownModule():
    app = _APP.get("app")
    if app is not None:
        app.close()
        app.jobs.shutdown(wait=True)
    gc.collect()
    old = _APP.get("old_home")
    if old is None:
        os.environ.pop("SEMLAB_HOME", None)
    else:
        os.environ["SEMLAB_HOME"] = old
    if _APP.get("tmp"):
        shutil.rmtree(_APP["tmp"], ignore_errors=True)
    print("\n  [sample window %s, background %s] steps (s): %s" % (
        _APP.get("mode"), _APP.get("in_background"), json.dumps(_APP.get("times", {}))))
    _APP.clear()


def wait(timeout, what):
    t0 = time.perf_counter()
    ok = _APP["app"].wait_idle(timeout)
    _APP["times"][what] = round(time.perf_counter() - t0, 2)
    assert ok, "the application did not become idle after %s (%d s)" % (what, timeout)


def shots(name):
    """The window's pixels at both sizes (the size only, never a position: D-18), back to the first after."""
    if not _APP.get("caps"):
        return
    app = _APP["app"]
    os.makedirs(_APP["caps"], exist_ok=True)
    for w, h in SIZES:
        app.root.geometry("%dx%d" % (w, h))
        wait(120, "resize %dx%d" % (w, h))
        try:
            _APP["bg"].capture(app.root).save(os.path.join(_APP["caps"], "sample_%s_%dx%d.png" % (name, w, h)))
        except Exception as e:  # noqa: BLE001 - a capture is for reading, no line depends on it
            sys.stderr.write("capture %s: %s\n" % (name, e))
    app.root.geometry("%dx%d" % SIZES[0])
    wait(120, "resize back")


def wafer_name(w):
    if isinstance(w, (tuple, list)):
        return str(w[1])
    return str(w).split("/")[-1].strip()


def say(text):
    print("\n  " + text, end="")


class _Base(unittest.TestCase):
    @property
    def app(self):
        return _APP["app"]

    @property
    def truth(self):
        return _APP["truth"]

    def reg(self):
        return self.app.tab("registry")

    def context(self, **kw):
        self.app.set_context(**kw)
        wait(240, "context %s" % sorted(kw))

    def tem(self, file_name, name):
        """A TEM dataset made once through the mapping dialog, nothing touched but the name; the dialog's state."""
        if name in _APP.setdefault("dialogs", {}):
            return _APP["dialogs"][name]
        reg = self.reg()
        d = reg.test_action("open_tem_dialog", name=file_name)
        wait(60, "dialog " + file_name)
        d.name_var.set(name)
        wait(30, "dialog name")
        st = d.state()
        self.assertTrue(st["ok"], st)
        reg.test_action("dialog_create")
        wait(120, "create " + name)
        _APP["dialogs"][name] = st
        return st

    def alignment(self, tem):
        self.context(sem_dataset=SAMPLE, carearea=CA, tem_dataset=tem)
        self.app.select_tab("alignment")
        wait(240, "alignment tab")
        a = self.app.tab("alignment")
        if a.test_state().get("main_feature") != MAIN:
            a.test_action("set_main_feature", feature=MAIN)
            wait(240, "main feature")
        return a

    def status_by_csv(self):
        out = {}
        for r in self.app.tab("alignment").test_state()["status"]:
            out[wafer_name(r["wafer"])] = (int(r["n_tem"] or 0), int(r["n_matched"] or 0))
        return out

    def words(self):
        """What the window says outside the charts: the status bar, its details, the Alignment tab's state."""
        bar = self.app.status_bar
        return " | ".join([str(bar.text)] + [str(x) for x in (getattr(bar, "details", []) or [])]
                          + [json.dumps(self.app.tab("alignment").test_state(), default=str)])


class A_CollectionTest(_Base):

    def test_E27_sample_one_wafer_per_csv_named_by_it(self):
        t = self.truth
        c = next(x for x in self.reg().test_state()["collections"] if x["name"] == SAMPLE)
        self.context(sem_dataset=SAMPLE, carearea=CA)
        wafers = sorted(v[1] for v, _l in self.app.context_bar.options("wafer") if v is not None)
        say("E27 sample: collection wafer_by %s, %s wafers; Wafer list %s" % (c["wafer_by"], c["n_wafers"], wafers))
        self.assertEqual((c["wafer_by"], c["n_wafers"]), ("dataset", len(t["collection"]["csv"])))
        self.assertEqual(wafers, t["collection"]["csv"])
        self.app.select_tab("registry")
        wait(60, "registry")
        shots("registry")


class B_TemTest(_Base):

    def test_E27_sample_tem_by_lot_and_wafer_is_matched_with_no_question(self):
        info = self.truth["tem_files"]["grid_row"]
        st = self.tem("grid_row.csv", "grid_row")
        a = self.alignment("grid_row")
        got = self.status_by_csv()
        want = {n: (k, k) for n, k in info["matched_dies_by_csv"].items()}
        words = self.words()
        say("E27 grid_row (lot and wafer): dialog %r %r; status per csv %s" % (st["count"], st["csv_text"], got))
        self.assertEqual({k: v for k, v in got.items() if v[0]}, want)
        self.assertNotIn("Assign to csv", words)
        self.assertNotIn("assign it to a csv", words)
        self.assertNotIn("is in 2 csv", words)
        shots("alignment_grid_row")
        self.assertIsNotNone(a)

    def test_E27_sample_tem_with_a_dataset_column_is_matched_csv_by_csv(self):
        info = self.truth["tem_files"]["grid_row_by_csv"]
        st = self.tem("grid_row_by_csv.csv", "by_csv")
        say("E27 grid_row_by_csv dialog: Dataset column %r, %r, %r" % (st["dataset"], st["count"], st["csv_text"]))
        self.assertEqual(st["dataset"], info["dataset_column"])
        self.assertIn("names %d csv, %d of them registered" % ((len(info["dataset_of"]),) * 2), st["csv_text"])
        self.assertNotIn("not registered", st["csv_text"])
        self.alignment("by_csv")
        got = self.status_by_csv()
        want = {n: (k, k) for n, k in info["matched_dies_by_csv"].items()}
        say("E27 grid_row_by_csv: status per csv %s" % got)
        self.assertEqual({k: v for k, v in got.items() if v[0]}, want)
        self.assertNotIn("Assign to csv", self.words())


class C_AlignModelTest(_Base):

    def test_E27_sample_alignment_found_and_lowo_holds_out_one_csv(self):
        app = self.app
        info = self.truth["tem_files"]["grid_row_by_csv"]
        self.tem("grid_row_by_csv.csv", "by_csv")
        a = self.alignment("by_csv")
        a.test_action("align_all")
        wait(300, "align all")
        st = a.test_state()
        say("E27 Align all: pooled %s (truth %s R2 %s); per csv %s" % (
            st.get("pooled"), info["check"]["best_spec"], info["check"]["best_r2"],
            [(wafer_name(r["wafer"]), r["n_matched"], r["r2"]) for r in st["status"] if r["n_matched"]]))
        self.assertTrue(str((st.get("pooled") or {}).get("label", "")).startswith("Row 7, forward, offset +2"),
                        st.get("pooled"))
        self.assertTrue(a.test_action("use_pooled"))
        wait(120, "use pooled")
        self.assertEqual(a.test_state()["in_use"]["origin"], "project")
        shots("alignment_by_csv")
        app.select_tab("model")
        wait(240, "model tab")
        m = app.tab("model")
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="none")
        m.test_action("pool_all")
        m.test_action("set_schemes", names=["LOWO"])
        wait(120, "model setup")
        ms = m.test_state()
        say("E27 training: %s" % ms["training_text"])
        self.assertTrue(m.test_action("run"), [x for x in ms["readiness"] if not x["ok"]])
        wait(600, "run")
        ms = m.test_state()
        runs = {}
        for r in ms["runs"]:
            rec = app.store.get(int(r["exp_id"]))
            runs[r["label"]] = (len(app.store.folds(int(r["exp_id"]))), r["r2"], r["n"], rec.data.get("wafer_by"))
        say("E27 runs: %s" % runs)
        lowo = [v for k, v in runs.items() if "LOWO" in k][0]
        self.assertEqual(lowo[0], len(info["matched_dies_by_csv"]))        # one csv out a fold
        self.assertGreater(float(lowo[1]), 0.9)
        self.assertEqual(lowo[2], info["n_values"])
        self.assertEqual(lowo[3], "dataset")
        shots("model_lowo")


if __name__ == "__main__":
    unittest.main()
