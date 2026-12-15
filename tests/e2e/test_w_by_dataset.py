"""Acceptance in the application window on the `by_dataset` fixture (W5-qa-d45, decisions D-41 to D-47): B13, B14,
D13, D14, E27, E28 and D15, driven through the App test hook (contracts.md section 4), cloaked (D-18).

One App serves the module: the fixture's `sem/`, `tem/` and `dup/` folders registered in the Registry tab, a
collection "six" of W01_LE ... W06_LE made with no choice touched. The classes run in name order (B, D, E, Z) and
each leaves the project as the next one expects it; a test that changes roles or "A wafer is" sets them back.

The fixture (tools/synth/by_dataset.py): 6 csv that all say LOT01 / W01 on the same 16 dies, TEM on 6, 5, 4, 4, 3, 3
dies written three ways (a Dataset column with one unknown name `W07_LE`; one die-and-T file per csv; lot and wafer
only), RECIPE A/B per die, TOOL per csv, and `dup/a/SAME.csv`, `dup/b/SAME.csv` (two csv of one name).

Where the package halves are: tests/e2e/test_e_by_dataset.py (D14, E27, E28) and test_d_alignment (D13).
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

CA = "500"
MAIN = "GLR_FSW_L0"
SIX = "six"
_APP = {}


def setUpModule():
    S.need("semlab.ui.app", "App")
    S.need("semlab.ui.background", "capture", "mode_of", "is_background")
    S.need("semlab.plot", "PLOT_KINDS")
    root, truth = S.fixture("by_dataset")
    tmp = tempfile.mkdtemp(prefix="semlab-e2e-bd-")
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
    for sub in ("sem", "tem", "dup"):
        reg.test_action("add_folder", path=os.path.join(root, sub))
        wait(300, "scan " + sub)
    ids = {}
    for r in app.ws.sem_datasets().itertuples():
        ids.setdefault(str(r.name), []).append(int(r.id))
    _APP["ids"] = ids
    six = [ids[n][0] for n in truth["csv_names"]]
    assert reg.test_action("group_collection", name=SIX, ids=six)
    wait(120, "group six")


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
    print("\n  [by_dataset window %s, background %s] steps (s): %s" % (
        _APP.get("mode"), _APP.get("in_background"), json.dumps(_APP.get("times", {}))))
    _APP.clear()


def wait(timeout, what):
    t0 = time.perf_counter()
    ok = _APP["app"].wait_idle(timeout)
    _APP["times"][what] = round(time.perf_counter() - t0, 2)
    assert ok, "the application did not become idle after %s (%d s)" % (what, timeout)


def shot(name):
    if not _APP.get("caps"):
        return
    os.makedirs(_APP["caps"], exist_ok=True)
    try:
        _APP["bg"].capture(_APP["app"].root).save(os.path.join(_APP["caps"], "by_dataset_%s.png" % name))
    except Exception as e:  # noqa: BLE001 - a capture is for reading, no line depends on it
        sys.stderr.write("capture %s: %s\n" % (name, e))


def wafer_name(w):
    """The wafer id of an Alignment status row's wafer ((lot, wafer) or its text): the csv name under Each csv."""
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

    def coll(self, name):
        return next(c for c in self.reg().test_state()["collections"] if c["name"] == name)

    def context(self, **kw):
        self.app.set_context(**kw)
        wait(240, "context %s" % sorted(kw))

    def tem_dialog(self, file_name, dataset_name, csv=None, add_to=None):
        """The mapping dialog on a TEM file of the registry (or Add file... into `add_to`), with its Csv line set
        to `csv`; Create (or Add to dataset). Returns the dialog's state before Create."""
        reg = self.reg()
        if add_to is None:
            d = reg.test_action("open_tem_dialog", name=file_name)
        else:
            d = reg.test_action("add_tem_file", path=os.path.join(_APP["root"], "tem", "per_csv", file_name),
                                name=add_to)
        wait(60, "dialog " + file_name)
        if csv is not None:
            reg.test_action("dialog_fields", default_dataset=csv + ".csv")      # the Csv line lists the files
            wait(60, "dialog csv")
            self.assertEqual(d.state()["default_dataset"].split()[0], csv + ".csv", d.state())
        if add_to is None:
            d.name_var.set(dataset_name)
            wait(30, "dialog name")
        st = d.state()
        self.assertTrue(st["ok"], st)
        reg.test_action("dialog_create")
        wait(120, "create %s" % (dataset_name or add_to))
        return st

    def tem_id(self, name):
        t = self.app.ws.tem_datasets()
        return int(t.loc[t["name"] == name, "id"].iloc[0])

    def status_by_csv(self):
        """The Alignment status card per csv: {csv: (n_tem, n_matched)} (the wafer named by its csv)."""
        a = self.app.tab("alignment")
        out = {}
        for r in a.test_state()["status"]:
            out[wafer_name(r["wafer"])] = (int(r["n_tem"] or 0), int(r["n_matched"] or 0))
        return out


class B_RegistryTest(_Base):
    """B13 (two csv of one name told apart by the Path column) and B14 (roles picked in place)."""

    def test_B13_two_csv_of_one_name_differ_in_the_path_column(self):
        reg = self.reg()
        self.app.select_tab("registry")
        wait(60, "registry")
        reg.test_action("set_kind", kind="sem_csv")
        reg.test_action("set_filter", text="SAME")
        wait(30, "filter SAME")
        cells = [c for c in reg.path_cells() if c[0] == "SAME.csv"]
        whole = sorted(c["path"] for c in reg.sem_csv_list() if c["name"] == "SAME.csv")
        say("B13 Files: %s; whole paths %s" % (cells, whole))
        self.assertEqual(len(cells), 2, reg.path_cells())
        self.assertNotEqual(cells[0][1], cells[1][1], "the two Path cells read the same")
        self.assertEqual(len(whole), 2)
        self.assertTrue(whole[0].replace("\\", "/").endswith("dup/a") and whole[1].replace("\\", "/").endswith("dup/b"),
                        whole)
        # filtering by the path: "dup" + os.sep + "b" keeps the one in b
        reg.test_action("set_filter", text=os.path.join("dup", "b"))
        wait(30, "filter path")
        only_b = reg.path_cells()
        self.assertEqual([n for n, _ in only_b], ["SAME.csv"], only_b)
        # sorting by Path: a before b, then b before a
        reg.test_action("set_filter", text="SAME")
        table = reg.table
        for asc in (True, False):
            table.sort_by("Path", ascending=asc)
            wait(30, "sort path")
            got = [p for n, p in reg.path_cells() if n == "SAME.csv"]
            self.assertEqual(len(got), 2)
            order = [_APP_path_end(p) for p in got]
            say("sorted by Path %s: %s" % ("up" if asc else "down", got))
            if all(order):
                self.assertEqual(order, ["a", "b"] if asc else ["b", "a"])
        table.sort_by(None)
        reg.test_action("set_filter", text="")
        reg.test_action("set_kind", kind="all")
        # the Group dialog lists both with their paths
        reg.test_action("group_collection")
        wait(30, "group dialog")
        st = reg.test_state()["group_dialog"]
        same = [(n, p) for n, p in st["lines"] if n == "SAME.csv"]
        idx = [k for k, (n, _) in enumerate(st["lines"]) if n == "SAME.csv"]
        drawn = [st["path_cells"][k] for k in idx]
        say("B13 Group dialog: %s drawn as %s" % (same, drawn))
        reg.group_dialog.close()
        self.assertEqual(len(same), 2)
        self.assertNotEqual(same[0][1], same[1][1])
        self.assertNotEqual(drawn[0], drawn[1])

    def test_B14_roles_picked_in_place_on_a_csv(self):
        reg = self.reg()
        self.app.select_tab("registry")
        reg.test_action("select_file", name="W01_LE.csv")
        wait(120, "select W01_LE")
        rl = reg.test_state()["role_list"]
        self.assertIsNotNone(rl)
        before = {d["column"]: d["role"] for d in rl["lines"]}
        three = [c for c in ("OVL_X", "OVL_Y", "SITE_AVG_HGT") if before.get(c) == "Feature"]
        self.assertEqual(len(three), 3, before)
        # one line in its own drop-down
        self.assertTrue(reg.test_action("open_role_picker", column=three[0]))
        r = reg.role_list
        self.assertEqual(reg.test_state()["role_list"]["picker"], three[0])
        r.picker_var.set("Metadata")
        r._picked()                     # what <<ComboboxSelected>> calls
        # three lines at once
        reg.test_action("set_roles", columns=three, role="Metadata")
        st = reg.test_state()
        lines = {d["column"]: d for d in st["role_list"]["lines"]}
        self.assertEqual([lines[c]["role"] for c in three], ["Metadata"] * 3)
        self.assertTrue(all(lines[c]["changed"] for c in three))
        self.assertEqual(st["role_list"]["changed"], 3)
        self.assertTrue(st["apply_enabled"])
        say("B14 three lines marked until Apply: %s; note %r" % (three, st["roles_note"]))
        reg.test_action("revert_roles")
        st = reg.test_state()
        self.assertEqual({d["column"]: d["role"] for d in st["role_list"]["lines"]}, before)
        self.assertEqual(st["role_list"]["changed"], 0)
        # a required role missing: Apply disabled and the missing role named
        xcol = next(c for c, v in before.items() if v == "X position")
        reg.test_action("set_roles", columns=[xcol], role="Metadata")
        st = reg.test_state()
        say("B14 without X position: apply %s, missing %s, note %r" % (
            st["apply_enabled"], st["role_list"]["missing"], st["roles_note"]))
        self.assertFalse(st["apply_enabled"])
        self.assertIn("X position", st["role_list"]["missing"])
        self.assertIn("X position", st["roles_note"])
        reg.test_action("revert_roles")
        self.assertEqual(reg.test_state()["role_list"]["changed"], 0)

    def test_B14_one_pick_on_a_collection_reaches_every_member(self):
        reg = self.reg()
        app = self.app
        app.select_tab("registry")
        reg.test_action("select_collection", name=SIX)
        wait(180, "select six")
        st = reg.test_state()
        self.assertIsNotNone(st["role_list"], st["collection_details"])
        col = "OVL_Y"
        lines = {d["column"]: d for d in st["role_list"]["lines"]}
        self.assertEqual(lines[col]["role"], "Feature", lines.get(col))
        try:
            reg.test_action("set_roles", columns=[col], role="Metadata")
            self.assertTrue(reg.test_action("apply_roles"))
            wait(300, "apply collection roles")
            res = reg.test_state()["collection_result"]
            say("B14 collection: %s" % {k: res[k] for k in ("changed", "left") if k in res})
            self.assertEqual(len(res["changed"]), 6, res)
            stored = app.ws.sem_roles([_APP["ids"][n][0] for n in self.truth["csv_names"]])
            for did, (_cols, roles) in sorted(stored.items()):
                self.assertIsNotNone(roles, did)
                self.assertIn(col, roles.meta, did)
                self.assertNotIn(col, roles.features, did)
            self.context(sem_dataset=SIX, carearea=CA)
            app.select_tab("features")
            wait(240, "features tab")
            feats = [f for f, _ in app.tab("features").test_state()["features"]]
            app.select_tab("model")
            wait(240, "model tab")
            cands = [f for f, _ in app.tab("model").test_state()["candidates"]]
            say("B14 after the pick: Features lists %d (OVL_Y %s), Model %d candidates (OVL_Y %s)" % (
                len(feats), col in feats, len(cands), col in cands))
            self.assertTrue(feats)
            self.assertNotIn(col, feats)
            self.assertNotIn(col, cands)
        finally:
            app.select_tab("registry")
            reg.test_action("select_collection", name=SIX)
            wait(180, "select six again")
            lines = {d["column"]: d for d in reg.test_state()["role_list"]["lines"]}
            if lines[col]["role"] != "Feature":
                reg.test_action("set_roles", columns=[col], role="Feature")
                reg.test_action("apply_roles")
                wait(300, "roles back")
        lines = {d["column"]: d for d in reg.test_state()["role_list"]["lines"]}
        self.assertEqual(lines[col]["role"], "Feature")


def ensure_tem(case, name, file_name):
    """A TEM dataset made once through the dialog with the guessed mapping (the Dataset column file)."""
    t = case.app.ws.tem_datasets()
    if len(t) and name in set(t["name"]):
        return
    st = case.tem_dialog(file_name, name)
    _APP.setdefault("dialogs", {})[name] = st


def align_context(case, tem):
    case.context(sem_dataset=SIX, carearea=CA, tem_dataset=tem)
    case.app.select_tab("alignment")
    wait(240, "alignment tab")
    a = case.app.tab("alignment")
    if a.test_state().get("main_feature") != MAIN:
        a.test_action("set_main_feature", feature=MAIN)
        wait(240, "main feature")
    return a


class D_AlignmentTest(_Base):
    """D13 (Series: Rows only / Columns only) and D14 (TEM names or is assigned to its csv) in the window."""

    def test_D13_rows_only_finds_autos_row_and_columns_only_lists_no_row(self):
        app = self.app
        ensure_tem(self, "tem_ds", "with_dataset.csv")
        a = align_context(self, "tem_ds")
        tid = app.state.tem_dataset
        try:
            a.test_action("set_option", series="Auto")
            wait(240, "series auto")
            auto = a.test_state()
            c0 = auto["candidates"][0]
            a.test_action("set_option", series="Rows only")
            wait(240, "series rows")
            rows = a.test_state()
            r0 = rows["candidates"][0]
            say("D13 Auto: %s R2 %s of %d; Rows only: %s R2 %s of %d" % (
                auto["best"], c0["r2"], auto["n_candidates"], rows["best"], r0["r2"], rows["n_candidates"]))
            self.assertEqual(rows["best"], auto["best"])
            self.assertTrue(str(rows["best"]).startswith("Row 7, forward, offset +2"), rows["best"])
            self.assertAlmostEqual(float(r0["r2"]), float(c0["r2"]), places=9)
            self.assertEqual(tuple(app.ws.alignment_series(tid, carearea=CA)), ("row", None))
            a.test_action("set_option", series="Columns only")
            wait(240, "series cols")
            cols = a.test_state()
            series = sorted(set(str(c["series"]) for c in cols["candidates"]))
            say("D13 Columns only: best %s, %d candidates, series %s...; head %r" % (
                cols["best"], cols["n_candidates"], series[:4], cols.get("status_head")))
            self.assertTrue(cols["candidates"])
            self.assertFalse([s for s in series if s.startswith("Row")], series)
            self.assertEqual(tuple(app.ws.alignment_series(tid, carearea=CA)), ("col", None))
            # the suggestion of a main feature and the check per wafer keep to the axis
            a.test_action("suggest")
            wait(300, "suggest")
            sug = a.test_state()["suggestions"]
            say("D13 Columns only, suggestions: %s" % sug[:2])
            self.assertTrue(sug)
            self.assertFalse([s for s in sug if "Row " in json.dumps(s, default=str)], sug[:3])
            a.test_action("align_all")
            wait(300, "align all cols")
            st = a.test_state()
            say("D13 Columns only, check per wafer: %s; pooled %s" % (
                [(wafer_name(r["wafer"]), r["str_level"], r["own"], r.get("own_best")) for r in st["status"]],
                st.get("pooled")))
            self.assertTrue(str((st.get("pooled") or {}).get("label", "")).startswith("Column"), st.get("pooled"))
            self.assertFalse([r for r in st["status"] if "Row " in json.dumps(r, default=str)], st["status"])
            # stored with the TEM dataset and the care area: a workspace opened again reads it
            from semlab.data import Workspace
            ws2 = Workspace(app.ws.root)
            try:
                self.assertEqual(tuple(ws2.alignment_series(tid, carearea=CA)), ("col", None))
                self.assertIsNone(ws2.alignment_series(tid, carearea="1000"))
            finally:
                if hasattr(ws2, "close"):
                    ws2.close()
        finally:
            a.test_action("set_option", series="Auto")
            wait(240, "series auto again")
        self.assertIsNone(app.ws.alignment_series(tid, carearea=CA))

    def test_D14_a_dataset_column_is_matched_csv_by_csv(self):
        ensure_tem(self, "tem_ds", "with_dataset.csv")
        st = _APP.get("dialogs", {}).get("tem_ds")
        if st is not None:
            say("D14 dialog: %s" % st["count"])
            self.assertIn("not registered: %s" % self.truth["tem_files"]["with_dataset"]["unknown_csv"], st["csv_text"])
        align_context(self, "tem_ds")
        got = self.status_by_csv()
        want = {n: (len(self.truth["sem_files"]["sem/%s.csv" % n]["tem_dies"]),) * 2 for n in self.truth["csv_names"]}
        say("D14 Dataset column, status per csv: %s" % got)
        self.assertEqual({k: v for k, v in got.items() if k in want}, want)

    def test_D14_an_assigned_file_appended_and_moved_then_the_same_flow(self):
        app, reg = self.app, self.reg()
        names = self.truth["csv_names"]
        self.context(sem_dataset=SIX, carearea=CA)
        self.tem_dialog("%s_tem.csv" % names[0], "assigned", csv=names[0])
        align_context(self, "assigned")
        one = self.status_by_csv()
        say("D14 assigned to %s: %s" % (names[0], one))
        self.assertGreater(one[names[0]][1], 0)
        self.assertEqual([k for k, v in one.items() if v[1] > 0], [names[0]])
        # a second file appended with another csv: one dataset matched to both
        self.tem_dialog("%s_tem.csv" % names[1], None, csv=names[1], add_to="assigned")
        align_context(self, "assigned")
        two = self.status_by_csv()
        say("D14 + %s: %s" % (names[1], two))
        self.assertEqual(sorted(k for k, v in two.items() if v[1] > 0), names[:2])
        # Assign to csv...: the first file's rows go to a third csv, the coverage follows
        dlg = reg.test_action("assign_tem", name="assigned")
        wait(60, "assign dialog")
        groups = dlg.page_state()["groups"]
        k = next(i for i, g in enumerate(groups) if names[0] in g["says"])
        dlg.act_select([k])
        self.assertEqual(dlg.act_pick(names[2]), 1)
        self.assertTrue(dlg.act_ok())
        wait(120, "assign apply")
        align_context(self, "assigned")
        moved = self.status_by_csv()
        say("D14 Assign to csv: groups %s; after moving %s to %s: %s" % (
            [(g["says"], g["dies"]) for g in groups], names[0], names[2], moved))
        self.assertEqual(moved.get(names[0], (0, 0))[1], 0)
        self.assertEqual(moved[names[2]][1], one[names[0]][1])
        self.assertEqual(moved[names[1]], two[names[1]])
        # back, and every csv's own file: the same flow as D1 to D12
        dlg = reg.test_action("assign_tem", name="assigned")
        wait(60, "assign dialog 2")
        groups = dlg.page_state()["groups"]
        k = next(i for i, g in enumerate(groups) if names[2] in g["says"])
        dlg.act_select([k])
        dlg.act_pick(names[0])
        self.assertTrue(dlg.act_ok())
        wait(120, "assign back")
        for n in names[2:]:
            self.tem_dialog("%s_tem.csv" % n, None, csv=n, add_to="assigned")
        a = align_context(self, "assigned")
        a.test_action("align_all")
        wait(300, "align all assigned")
        st = a.test_state()
        want = self.truth["checks"]["pooled@%s" % CA]["best_spec"]
        say("D14 all assigned: pooled %s (truth %s); per csv %s" % (
            st.get("pooled"), want, [(r["wafer"], r["n_matched"], r["r2"]) for r in st["status"]]))
        self.assertTrue(str((st.get("pooled") or {}).get("label", "")).startswith("Row 7, forward, offset +2"),
                        st.get("pooled"))
        self.assertTrue(a.test_action("use_pooled"))
        wait(120, "use pooled")
        st = a.test_state()
        self.assertEqual(st["in_use"]["origin"], "project", st["in_use"])
        per = {wafer_name(r["wafer"]): r for r in st["status"]}
        say("D14 in use %s; R2 per csv %s" % (st["in_use"].get("label"),
                                             {k: round(float(r["r2"]), 3) for k, r in sorted(per.items())}))
        for n in names:
            with self.subTest(csv=n):
                self.assertIn(n, per, sorted(per))
                self.assertGreater(int(per[n]["n_matched"]), 0)
                self.assertEqual(float(per[n]["r2"]), float(per[n]["r2"]), "no R2 of its own")
        shot("alignment_assigned")


class E_ModelTest(_Base):
    """E27 (a csv is a wafer) and E28 (training rows kept by metadata) in the window."""

    def model(self, schemes, tem="tem_ds"):
        ensure_tem(self, "tem_ds", "with_dataset.csv")
        app = self.app
        self.context(sem_dataset=SIX, carearea=CA, tem_dataset=tem)
        a = align_context(self, tem)
        if (a.test_state().get("in_use") or {}).get("origin") != "project":
            a.test_action("align_all")
            wait(300, "align all")
            a.test_action("use_pooled")
            wait(120, "use pooled")
        app.select_tab("model")
        wait(240, "model tab")
        m = app.tab("model")
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="none")
        m.test_action("pool_all")
        m.test_action("set_schemes", names=list(schemes))
        wait(120, "model setup")
        return m

    def run_model(self, m):
        st = m.test_state()
        self.assertTrue(m.test_action("run"), [x for x in st["readiness"] if not x["ok"]])
        wait(600, "run")
        return m.test_state()

    def details(self, exp_id):
        app = self.app
        app.select_tab("experiments")
        wait(120, "experiments tab")
        e = app.tab("experiments")
        e.test_action("reload")
        wait(120, "experiments reload")
        e.test_action("select", exp_id=int(exp_id))
        wait(120, "experiment select")
        e.test_action("set_page", page="data")
        wait(60, "data page")
        return e.test_state()

    def test_E27_each_csv_is_a_wafer_lowo_holds_out_one_csv(self):
        app = self.app
        names = self.truth["csv_names"]
        c = self.coll(SIX)
        self.assertEqual((c["wafer_by"], c["n_wafers"]), ("dataset", len(names)))
        m = self.model(["LOWO", "LOFO"])
        wafers = [v for v, _l in app.context_bar.options("wafer") if v is not None]
        self.assertEqual(sorted(w[1] for w in wafers), sorted(names))
        st = m.test_state()
        say("E27 training: %s; scope %s" % (st["training_text"], st["site_scope"]))
        st = self.run_model(m)
        shot("model_e27")
        folds = {}
        for r in st["runs"]:
            rec = app.store.get(int(r["exp_id"]))
            folds[r["label"]] = (len(app.store.folds(int(r["exp_id"]))), r["r2"], r["n"], rec.data.get("wafer_by"))
        say("E27 runs: %s" % folds)
        lowo = [v for k, v in folds.items() if "LOWO" in k][0]
        lofo = [v for k, v in folds.items() if "LOFO" in k][0]
        self.assertEqual(lowo[0], len(names))
        self.assertGreater(lowo[1], 0.9)
        self.assertEqual(lowo[3], "dataset")
        self.assertEqual(lofo[0], self.truth["lofo"]["groups_per_csv"])      # no site number of two csv together
        # the experiment's details say what a wafer was
        exp = [r for r in st["runs"] if "LOWO" in r["label"]][0]["exp_id"]
        es = self.details(exp)
        text = json.dumps(es["detail_data"], default=str)
        say("E27 details: %s" % [x for x in text.split('"') if "wafer is" in x.lower()][:2])
        self.assertIn("A wafer is: each csv", text)
        # Lot + Wafer id: one csv's rows of the wafer, said, with the hint to switch
        reg = self.reg()
        try:
            self.assertTrue(reg.test_action("set_wafer_by", value="ids", name=SIX))
            wait(240, "wafer by ids")
            self.assertEqual(self.coll(SIX)["n_wafers"], 1)
            self.context(sem_dataset=SIX, carearea=CA, tem_dataset="tem_ds")
            app.select_tab("model")
            wait(240, "model ids")
            words = " | ".join([app.status_bar.text] + list(getattr(app.status_bar, "details", []) or [])
                               + [app.tab("model").test_state()["training_text"]])
            say("E27 under Lot + Wafer id: %s" % words[:400])
            self.assertIn("one per csv", words)
        finally:
            reg.test_action("set_wafer_by", value="dataset", name=SIX)
            wait(240, "wafer by dataset")
        self.assertEqual(self.coll(SIX)["n_wafers"], len(names))

    def test_E28_the_rows_line_keeps_one_recipe(self):
        app = self.app
        m = self.model(["LOWO"])
        if not hasattr(m, "act_open_rows"):
            self.skipTest("builder-ui: the Model tab's Rows line is not in the tree (W5-ui-meta-filter)")
        m.test_action("open_rows")
        wait(120, "rows open")
        m.test_action("rows_column", column="RECIPE")
        wait(120, "rows values")
        st = m.test_state()
        vals = dict((str(v), int(n)) for v, n in st["rows_values"])
        want = {r: int(v[CA]) for r, v in self.truth["n_rows_by_recipe_carearea"].items()}
        say("E28 Rows: columns %s, RECIPE values %s (truth %s)" % (st["rows_columns"], vals, want))
        self.assertEqual(vals, want)
        m.test_action("rows_check", values=["A"])
        m.test_action("rows_apply")
        wait(240, "rows apply")
        st = m.test_state()
        say("E28 %s; training %s; table rows %s" % (st["rows_line"], st["training_text"], st.get("table_rows")))
        self.assertIn("RECIPE = A", st["rows_line"])
        st = self.run_model(m)
        try:
            run = st["runs"][0]
            rec = app.store.get(int(run["exp_id"]))
            say("E28 run: n %d, R2 %.4f; record where %s, rows %s" % (
                run["n"], run["r2"], rec.data.get("where"), rec.data.get("where_rows")))
            self.assertEqual(rec.data.get("where"), {"RECIPE": ["A"]})
            self.assertEqual(run["n"], int(self.truth["n_tem_values_by_recipe"]["A"]))
            es = self.details(run["exp_id"])
            text = json.dumps(es["detail_data"], default=str)
            self.assertIn("RECIPE", text)
            self.assertIn("A", text)
        finally:
            app.select_tab("model")
            wait(120, "model back")
            m.test_action("rows_apply", where={})
            wait(240, "rows all")
        self.assertIn("all", m.test_state()["rows_line"].lower())


def charts_shown(widget):
    """Every semlab.plot chart under `widget` that is on screen in the window (mapped and viewable)."""
    from semlab.plot.core import Chart
    out, todo = [], [widget]
    while todo:
        w = todo.pop()
        try:
            kids = w.winfo_children()
        except Exception:  # noqa: BLE001 - a widget destroyed while walking
            continue
        todo.extend(kids)
        if isinstance(w, Chart):
            try:
                if w.winfo_ismapped() and w.winfo_viewable() and w.winfo_width() > 1:
                    out.append(w)
            except Exception:  # noqa: BLE001
                pass
    return out


def inside_faults(c, kinds):
    """Canvas items whose tag `kind:<name>` is not of `kinds` (semlab.plot.PLOT_KINDS) and that reach into the
    plot rectangle; items with no single kind tag. Tk's bbox of a line reaches a pixel or two past its edge, so
    an item that only touches the frame is not inside (the tolerance of tests/plot/test_outside.py)."""
    tr = getattr(c, "_tr", None)
    if tr is None:
        return []
    x0, y0, x1, y1 = tr.rect
    e = 2.0 + 1.5 * float(getattr(c, "_k", 1.0))
    out = []
    for i in c.find_all():
        tags = [t[5:] for t in c.gettags(i) if t.startswith("kind:")]
        if len(tags) != 1:
            out.append("item %d (%s, tags %s) has no single kind" % (i, c.type(i), c.gettags(i)))
            continue
        if tags[0] in kinds:
            continue
        bb = c.bbox(i)
        if bb and bb[2] > x0 + e and bb[0] < x1 - e and bb[3] > y0 + e and bb[1] < y1 - e:
            text = c.itemcget(i, "text") if c.type(i) == "text" else ""
            out.append("%s %s %r at %s inside the plot %s" % (tags[0], c.type(i), text, bb, tr.rect))
    return out


def chart_name(c):
    title = ""
    try:
        title = str(getattr(c, "_title", "") or "")
    except Exception:  # noqa: BLE001
        pass
    return "%s %s%s" % (type(c).__name__, str(c).split(".!")[-1] if "." in str(c) else str(c),
                        (" '%s'" % title[:40]) if title else "")


class Z_ChartsTest(_Base):
    """D15: on every chart a walk shows, at 1280 by 775 and at 2048 by 1152 (this machine's display, 125 %), no
    canvas item whose `kind:` tag is outside semlab.plot.PLOT_KINDS lies over the plot rectangle; each chart's
    `shown.outside` and `shown.left_out` are logged. Data: `by_dataset` with the runs of E27 and E28 (sample_data
    is not walked here)."""

    STEPS = (("registry", None), ("features", None), ("alignment", None), ("model", "result"),
             ("model", "residuals"), ("model", "folds"), ("model", "stability"), ("experiments", "parity"),
             ("experiments", "features"), ("experiments", "folds"), ("images", None), ("models", None))

    def test_D15_nothing_but_data_lies_over_a_plot(self):
        from semlab.plot import PLOT_KINDS
        app = self.app
        m = E_ModelTest.model(self, ["LOWO"])
        if not m.test_state()["runs"]:
            self.assertTrue(m.test_action("run"), m.test_state()["readiness"])
            wait(600, "run for D15")
        faults, log, n, probed = [], [], 0, None
        try:
            for size in ((1280, 775), (2048, 1152)):
                app.root.geometry("%dx%d" % size)            # the size only (D-18: never a position)
                wait(120, "resize %dx%d" % size)
                for tab, page in self.STEPS:
                    app.select_tab(tab)
                    wait(240, "%s tab" % tab)
                    t = app.tab(tab)
                    if tab == "model" and page:
                        if not t.test_state()["runs"]:
                            continue
                        t.test_action("set_page", page=page)
                    elif tab == "experiments" and page:
                        runs = t.test_state()["experiments"]
                        if not runs:
                            continue
                        if t.test_state()["selected"] is None:
                            t.test_action("select", exp_id=runs[0][0])
                            wait(120, "experiment select")
                        t.test_action("set_page", page=page)
                    wait(240, "%s %s" % (tab, page))
                    for _ in range(3):
                        app.root.update()
                    wait(60, "drawn")
                    shot("d15_%dx%d_%s_%s" % (size[0], size[1], tab, page or ""))
                    for c in charts_shown(t.frame):
                        if not probed and getattr(c, "_tr", None) is not None:
                            # the check can fail: a legend text put in the middle of the plot is found
                            x0, y0, x1, y1 = c._tr.rect
                            i = c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="legend", tags=("kind:legend",))
                            probed = inside_faults(c, PLOT_KINDS)
                            c.delete(i)
                            self.assertTrue([f for f in probed if "'legend'" in f], probed)
                        s = c.shown
                        where = "%dx%d %s/%s %s" % (size[0], size[1], tab, page or "-", chart_name(c))
                        n += 1
                        log.append("%s: %s, outside %s, left_out %s" % (where, s.what, list(s.outside),
                                                                     list(s.left_out)))
                        faults += ["%s: %s" % (where, f) for f in inside_faults(c, PLOT_KINDS)]
        finally:
            app.root.geometry("1280x775")
            wait(120, "resize back")
        say("D15 %d charts walked; %d faults" % (n, len(faults)))
        for line in log:
            say("  chart.shown " + line)
        for f in faults[:30]:
            say("  FAULT " + f)
        self.assertGreater(n, 10)
        self.assertEqual(faults, [])


def _APP_path_end(p):
    p = p.replace("\\", "/").rstrip("/")
    return p[-1] if p[-2:] in ("/a", "/b") else None


if __name__ == "__main__":
    unittest.main()
