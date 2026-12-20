"""W7-data-csv-label (decision D-49, part A): a SEM csv may carry a display name, for reading only.

The workspace stores it per `sem_dataset` (schema 8; an older workspace opens and gains the empty value),
`set_sem_label` sets and clears it and refuses a display name another csv has or another csv's own name,
`sem_datasets()["label"]`, `CollectionPlan.labels` and `Workspace.csv_labels` give it (the last for a whole
collection in a few queries). The proof that it is display only: on qa's `by_dataset` preset and on sample_data's
sem/, with display names on two csv the collection's facts, the modelling tables, the plan, the inference output and
the TEM matching equal those of before to the last value, no file of the cache is written again, and a workspace
that had the display names before its first load builds the same numbers and the same cache file names. TEM that
names a csv finds it by the csv's own name; TEM naming the display name matches nothing."""
import operator
import os
import shutil
import sqlite3
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import (ALL_SEM, CsvLabels, Workspace, WorkspaceError, build_die_table, build_model_table,
                         build_predict_table, inference_output, load_tem_csv, sniff_csv, sniff_tem_csv,
                         write_inference_csv)
from semlab.data import store as S
from tests.data import synth
from tests.data.test_few_dies import aligns_for

load_tests = synth.prefetching("by_dataset")       # the trees below are written by child processes at once

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE = os.path.join(ROOT, "sample_data")
NAMES = ["W%02d_LE" % i for i in range(1, 7)]
OLD_SEM_DATASET = """CREATE TABLE sem_dataset_old (
  id INTEGER PRIMARY KEY, file_id INTEGER NOT NULL UNIQUE REFERENCES file(id) ON DELETE CASCADE,
  name TEXT NOT NULL, roles_json TEXT, features_json TEXT, careareas_json TEXT,
  n_rows INTEGER, n_wafers INTEGER, n_dies INTEGER, n_sites INTEGER, summarised_at TEXT,
  roles_source TEXT)"""
OLD_COLUMNS = ("id, file_id, name, roles_json, features_json, careareas_json, n_rows, n_wafers, n_dies, n_sites, "
               "summarised_at, roles_source")


def _snapshot(ws):
    """Every file under the workspace's cache and experiments folders: relative path -> (size, mtime_ns)."""
    out = {}
    for top in (ws.cache_dir, os.path.join(ws.root, "experiments")):
        for d, _, files in os.walk(top):
            for f in files:
                p = os.path.join(d, f)
                st = os.stat(p)
                out[os.path.relpath(p, ws.root)] = (st.st_size, st.st_mtime_ns)
    return out


def _same(a, b, where="facts"):
    """Value for value, through objects (their __dict__), dicts, lists, frames and arrays: the first place they
    differ, or None (pickled bytes are not a measure: a facts object read from its file pickles otherwise than
    the one just built)."""
    if isinstance(a, pd.DataFrame) or isinstance(a, pd.Series):
        try:
            (pd.testing.assert_frame_equal if isinstance(a, pd.DataFrame) else pd.testing.assert_series_equal)(
                a, b, check_exact=True)
        except AssertionError as e:
            return "%s: %s" % (where, str(e).splitlines()[0])
        return None
    if isinstance(a, np.ndarray):
        ok = isinstance(b, np.ndarray) and a.shape == b.shape and a.dtype == b.dtype and \
            bool(np.array_equal(a, b, equal_nan=a.dtype.kind == "f"))
        return None if ok else where
    if isinstance(a, float) and isinstance(b, float) and np.isnan(a) and np.isnan(b):
        return None
    if isinstance(a, dict):
        if not isinstance(b, dict) or list(a) != list(b):
            return "%s: keys" % where
        for k in a:
            d = _same(a[k], b[k], "%s[%r]" % (where, k))
            if d:
                return d
        return None
    if isinstance(a, (list, tuple)):
        if type(a) is not type(b) or len(a) != len(b):
            return "%s: length" % where
        for i, (x, y) in enumerate(zip(a, b)):
            d = _same(x, y, "%s[%d]" % (where, i))
            if d:
                return d
        return None
    if hasattr(a, "__dict__") and not isinstance(a, type):
        if type(a) is not type(b):
            return "%s: type" % where
        return _same(vars(a), vars(b), where + "." + type(a).__name__)
    return None if a == b else where


def _prediction(pt, main):
    """A prediction from the measured values and the die only (test_output_rowcol's)."""
    d = pt.df.copy()
    v = pd.to_numeric(d[main], errors="coerce").to_numpy(dtype=np.float64)
    d["TEM_PRED"] = 20.0 + v + 0.001 * d["XINDEX"].astype(float) + 0.0001 * d["YINDEX"].astype(float)
    d["SEEN"] = "train"
    return d


def _numbers(ws, tid, carearea, one_id, out_dir):
    """What the numbers of a project are: facts, plan, the stacked and one-csv loads, TEM as matched, coverage, the
    STR / DIE / predict tables, the inference output and the files it writes."""
    facts = ws.collection_facts(ALL_SEM, carearea=carearea, features="union")
    plan = ws.collection_plan(ALL_SEM, carearea=carearea)
    tem = ws.tem_for(tid)
    coll = ws.load_sem_collection(ALL_SEM, features="union", carearea=carearea)
    one = ws.load_sem_dataset(one_id, features="union", carearea=carearea)
    feats = list(facts.filled)
    aligns = aligns_for(coll.df, feats)
    mt = build_model_table(coll.df, feats, tem, aligns)
    dt = build_die_table(coll.df, feats, tem, die_features="all", alignments=aligns)
    pt = build_predict_table(coll.df, feats, aligns, positions="all", tem=tem)
    out = inference_output(coll, _prediction(pt, feats[0]), tem=tem, alignments=aligns, carearea=carearea)
    files = {}
    for p in write_inference_csv(out, out_dir):
        with open(p, "rb") as fh:
            files[os.path.basename(p)] = fh.read()
    return {
        "facts": facts, "facts_key": facts.key,
        "plan": (plan.features, plan.sources, plan.columns, plan.files, plan.n_dropped, plan.wafer_by,
                 [(g.key, tuple(g.features), g.kind, g.layout) for g in plan.groups]),
        "coll": coll.df, "one": one.df, "tem": tem, "unmatched": list(tem.attrs.get("unmatched", [])),
        "coverage": ws.tem_coverage(tid, carearea=carearea),
        "model": mt.df, "die": dt.df, "predict": pt.df, "output": out, "files": files,
        "report": (mt.report.get("warnings"), dt.report.get("warnings"), pt.report.get("warnings")),
    }


def _same_frame(a, b):
    """True when `pd.testing.assert_frame_equal(a, b, check_exact=True)` would pass, by a read of each column in C loops
    (the pandas assertion walks object and categorical cells in Python: 13 of the 23 s of a proof). It answers True only
    when it is sure: same columns, index, dtypes, categories; numbers equal (NaN with NaN); other cells equal by `==` with
    a missing value matching a missing value. Anything else (also an error) is False, and the caller then runs pandas'
    assertion, which tells what differs (or passes, when this read was the stricter)."""
    try:
        if a.shape != b.shape or not a.columns.equals(b.columns) or not a.index.equals(b.index) \
                or list(a.dtypes) != list(b.dtypes):
            return False
        for i in range(a.shape[1]):
            x, y = a.iloc[:, i], b.iloc[:, i]
            if isinstance(x.dtype, pd.CategoricalDtype):
                if not x.cat.categories.equals(y.cat.categories) or x.cat.ordered != y.cat.ordered or \
                        not np.array_equal(x.cat.codes.to_numpy(), y.cat.codes.to_numpy()):
                    return False
                continue
            xv, yv = x.to_numpy(), y.to_numpy()
            if xv.dtype.kind in "fc":
                if not np.array_equal(xv, yv, equal_nan=True):
                    return False
            elif xv.dtype.kind in "biuSU":
                if not np.array_equal(xv, yv):
                    return False
            elif xv.dtype.kind in "Mm":
                nx = np.isnat(xv)
                if not np.array_equal(nx, np.isnat(yv)) or not np.array_equal(xv[~nx], yv[~nx]):
                    return False
            elif xv.dtype.kind == "O":
                nx, ny = pd.isna(xv), pd.isna(yv)
                if not np.array_equal(nx, ny):
                    return False
                xs, ys = xv[~nx], yv[~nx]
                eq = np.fromiter(map(operator.eq, xs, ys), dtype=bool, count=len(xs))   # a cell that is not a bool raises
                if not bool(np.all(eq)):
                    return False
            else:
                return False
        return True
    except Exception:
        return False


class _Proof(object):
    """Mixed into a TestCase: `tree()` gives (sem folder, TEM csv, care area, the two csv to name, one csv alone)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_csv_label_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def open(self, name, sem):
        ws = Workspace(os.path.join(self.dir, name))
        ws.scan_source(ws.add_source(sem))
        return ws

    def compare(self, a, b, what):
        n = 0
        for k in a:
            if isinstance(a[k], pd.DataFrame):
                if not _same_frame(a[k], b[k]):          # the C-loop read first; pandas' assertion on any doubt
                    pd.testing.assert_frame_equal(a[k], b[k], check_exact=True, obj="%s %s" % (what, k))
                n += a[k].size
            elif k == "facts":
                self.assertIsNone(_same(a[k], b[k]), what)
            else:
                self.assertEqual(a[k], b[k], "%s %s" % (what, k))
        return n

    def test_display_names_change_no_number_and_write_no_cache_file(self):
        sem, tem_csv, ca, named, one_name = self.tree()
        m = sniff_tem_csv(tem_csv).mapping
        self.assertEqual(m.dataset, "Dataset")                         # R-21: TEM that names its csv
        tem_in = load_tem_csv(tem_csv, m)
        ws = self.open("ws", sem)
        try:
            ids = {str(n): int(i) for n, i in zip(ws.sem_datasets()["name"], ws.sem_datasets()["id"])}
            tid = ws.create_tem_dataset("by_csv", tem_in, m.structures)
            before = _numbers(ws, tid, ca, ids[one_name], os.path.join(self.dir, "out0"))
            snap = _snapshot(ws)
            self.assertTrue(any("facts" in p for p in snap))
            labels = {}
            for i, n in enumerate(named):
                labels[n] = ws.set_sem_label(ids[n], "  Display %s %d  " % (n[::-1], i))
            self.assertEqual(sorted(labels.values()), sorted("Display %s %d" % (n[::-1], i) for i, n in enumerate(named)))
            after = _numbers(ws, tid, ca, ids[one_name], os.path.join(self.dir, "out1"))
            self.assertEqual(_snapshot(ws), snap)                       # no cache file written again
            cells = self.compare(before, after, "labels set")
            # the csv's own names stay: SOURCE, the wafers by dataset, the saved files
            src = set(after["output"]["SOURCE"].astype(str))
            self.assertTrue(set(named) <= src and not (set(labels.values()) & src))
            self.assertFalse(set(labels.values()) & set(after["coll"]["WAFERID"].astype(str)))
            self.assertEqual(sorted(after["files"]), sorted(before["files"]))
            self.assertTrue(all(any(f.startswith(n) for f in after["files"]) for n in named))
            # cleared again: still the same
            for n in named:
                self.assertEqual(ws.set_sem_label(ids[n], None), "")
            self.compare(before, _numbers(ws, tid, ca, ids[one_name], os.path.join(self.dir, "out2")), "cleared")
            self.assertEqual(_snapshot(ws), snap)
            # TEM naming the display name instead of the csv's own name finds nothing (the csv's name is its identity)
            for n in named:
                ws.set_sem_label(ids[n], labels[n])
            raw = pd.read_csv(tem_csv, dtype=str, keep_default_na=False)
            # the csv named as the matching reads a name (case and a ".csv" ending folded: by_dataset writes W05_LE.csv)
            own = {n.lower(): n for n in named}
            base = raw["Dataset"].map(lambda s: own.get(s.lower()[:-4] if s.lower().endswith(".csv") else s.lower(), ""))
            mine = base != ""
            self.assertEqual(set(base[mine]), set(named))           # both named csv have TEM rows naming them
            renamed = {labels[n] for n in set(base[mine])}
            raw.loc[mine, "Dataset"] = base[mine].map(labels)
            p = os.path.join(self.dir, "tem_by_label.csv")
            raw.to_csv(p, index=False)
            m2 = sniff_tem_csv(p).mapping
            self.assertEqual(m2.dataset, "Dataset")
            t2 = ws.create_tem_dataset("by_label", load_tem_csv(p, m2), m2.structures)
            by_label = ws.tem_for(t2)
            got = set(map(str, ws.load_sem_collection(ALL_SEM, carearea=ca).df.loc[
                lambda d: d["SOURCE"].astype(str).isin(named), "WAFERID"].astype(str)))
            self.assertFalse(set(by_label["WAFERID"].astype(str)) & got)
            missed = {str(u[0]) for u in by_label.attrs.get("unmatched", [])}
            self.assertTrue(renamed and renamed <= missed, missed)
            self.assertEqual(len(ws.tem_for(tid)), len(before["tem"]))  # the own-name TEM still matches every row
        finally:
            ws.close()
        # a workspace given the display names before its first load: the same numbers, the same cache file names
        ws2 = self.open("ws2", sem)
        try:
            ids2 = {str(n): int(i) for n, i in zip(ws2.sem_datasets()["name"], ws2.sem_datasets()["id"])}
            for n in named:
                ws2.set_sem_label(ids2[n], labels[n])
            tid2 = ws2.create_tem_dataset("by_csv", tem_in, m.structures)
            cold = _numbers(ws2, tid2, ca, ids2[one_name], os.path.join(self.dir, "out3"))
            self.compare(before, cold, "labels before the first load")
            self.assertEqual(sorted(p for p in _snapshot(ws2) if p.startswith("cache")),
                             sorted(p for p in snap if p.startswith("cache")))
        finally:
            ws2.close()
        print("\n[csv label %s] display names on %s: facts, plan, loads, TEM, coverage, STR, DIE, predict, output "
              "(%d cells) and %d saved files equal; %d cache files not written again; a cold workspace with the names "
              "gives the same numbers and file names" % (self.what, ", ".join(named), cells, len(before["files"]),
                                                          len(snap)), end="")


class SameFrameTest(unittest.TestCase):
    """The quick read the proofs compare frames with answers as pandas' exact assertion does: True for equal frames (NaN
    with NaN, None with NaN), False for one changed cell of each kind, a dtype, a category, a column name or the index."""

    def frame(self):
        return pd.DataFrame({"f": [1.5, np.nan, 3.0], "i": [1, 2, 3], "o": ["a", None, "c"], "m": [1, "x", np.nan],
                             "c": pd.Categorical(["u", "v", "u"], categories=["u", "v"]),
                             "b": [True, False, True], "t": pd.to_datetime(["2020-01-01", "2020-01-02", None])})

    def test_equal_and_each_difference(self):
        a = self.frame()
        b = self.frame()
        self.assertTrue(_same_frame(a, b))
        pd.testing.assert_frame_equal(a, b, check_exact=True)
        b = self.frame()
        b.loc[1, "o"] = np.nan                                             # None against NaN: pandas' assertion passes it too
        self.assertEqual(_same_frame(a, b), True)
        pd.testing.assert_frame_equal(a, b, check_exact=True)
        for what, change in (("float", lambda d: d.__setitem__("f", [1.5, np.nan, 3.0000001])),
                             ("nan moved", lambda d: d.__setitem__("f", [np.nan, 1.5, 3.0])),
                             ("int", lambda d: d.__setitem__("i", [1, 2, 4])),
                             ("text", lambda d: d.__setitem__("o", ["a", None, "d"])),
                             ("text missing", lambda d: d.__setitem__("o", ["a", "b", "c"])),
                             ("mixed", lambda d: d.__setitem__("m", [1, "y", np.nan])),
                             ("category value", lambda d: d.__setitem__("c", pd.Categorical(["u", "u", "u"], categories=["u", "v"]))),
                             ("category set", lambda d: d.__setitem__("c", pd.Categorical(["u", "v", "u"], categories=["u", "v", "w"]))),
                             ("bool", lambda d: d.__setitem__("b", [True, True, True])),
                             ("time", lambda d: d.__setitem__("t", pd.to_datetime(["2020-01-01", "2020-01-03", None]))),
                             ("dtype", lambda d: d.__setitem__("i", [1.0, 2.0, 3.0])),
                             ("name", lambda d: d.rename(columns={"i": "j"}, inplace=True)),
                             ("index", lambda d: setattr(d, "index", [0, 1, 5])),
                             ("row", lambda d: d.drop(index=2, inplace=True))):
            b = self.frame()
            change(b)
            self.assertFalse(_same_frame(a, b), what)
            with self.assertRaises(AssertionError, msg=what):
                pd.testing.assert_frame_equal(a, b, check_exact=True)


class ByDatasetProofTest(_Proof, unittest.TestCase):
    what = "by_dataset"

    def tree(self):
        root, _ = synth.fixture_tree("by_dataset")                     # shared, read only
        return os.path.join(root, "sem"), os.path.join(root, "tem", "with_dataset.csv"), "500", \
            ["W02_LE", "W05_LE"], "W05_LE"


class SampleProofTest(_Proof, unittest.TestCase):
    what = "sample"

    def tree(self):
        return os.path.join(SAMPLE, "sem"), os.path.join(SAMPLE, "tem", "grid_row_by_csv.csv"), "LE500", \
            ["LOT01_W01", "LOT02_W01"], "LOT01_W01"


class LabelCallsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_csv_label_calls_")
        self.root, _ = synth.fixture_tree("by_dataset")
        self.ws = Workspace(os.path.join(self.dir, "ws"))
        self.ws.scan_source(self.ws.add_source(os.path.join(self.root, "sem")))
        ds = self.ws.sem_datasets()
        self.ids = dict(zip(ds["name"], ds["id"].astype(int)))
        self.assertEqual(sorted(self.ids), NAMES)

    def tearDown(self):
        self.ws.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def labels(self):
        ds = self.ws.sem_datasets()
        return dict(zip(ds["name"], ds["label"]))

    def test_set_clear_and_refusals(self):
        ws, ids = self.ws, self.ids
        self.assertEqual(set(self.labels().values()), {""})
        self.assertEqual(list(ws.sem_datasets().columns)[-1], "label")
        self.assertEqual(ws.set_sem_label(ids["W01_LE"], "  Etch split A "), "Etch split A")
        self.assertEqual(self.labels()["W01_LE"], "Etch split A")
        self.assertEqual(ws.set_sem_label(ids["W01_LE"], "Etch split A"), "Etch split A")   # again: its own
        self.assertEqual(ws.set_sem_label(ids["W01_LE"], "W01_LE"), "W01_LE")              # its own name: allowed
        ws.set_sem_label(ids["W01_LE"], "Etch split A")
        # another csv's display name (case and blanks folded), another csv's own name: refused, naming that csv
        for text, other in (("Etch split A", "W01_LE"), ("etch  SPLIT a", "W01_LE"), ("W03_LE", "W03_LE"),
                            ("w03_le", "W03_LE")):
            with self.assertRaises(WorkspaceError) as cm:
                ws.set_sem_label(ids["W02_LE"], text)
            self.assertIn(other, str(cm.exception))
        self.assertIn("display name", str(cm.exception))
        self.assertEqual(self.labels()["W02_LE"], "")
        with self.assertRaises(WorkspaceError):
            ws.set_sem_label(ids["W02_LE"], "two\nlines")
        with self.assertRaises(WorkspaceError):
            ws.set_sem_label(ids["W02_LE"], 7)
        with self.assertRaises(WorkspaceError):
            ws.set_sem_label(999, "x")
        # cleared by None, "" and blanks; a cleared name is free again
        for empty in (None, "", "   "):
            ws.set_sem_label(ids["W01_LE"], "Etch split A")
            self.assertEqual(ws.set_sem_label(ids["W01_LE"], empty), "")
            self.assertEqual(self.labels()["W01_LE"], "")
            self.assertIsNone(ws._one("SELECT label FROM sem_dataset WHERE id = ?", (ids["W01_LE"],))[0])
        self.assertEqual(ws.set_sem_label(ids["W02_LE"], "Etch split A"), "Etch split A")
        # a scan again keeps the display name
        ws.scan_source(int(ws._one("SELECT id FROM source")[0]))
        self.assertEqual(self.labels()["W02_LE"], "Etch split A")

    def test_listing_calls_and_the_collection_helper(self):
        ws, ids = self.ws, self.ids
        ws.set_sem_label(ids["W02_LE"], "Split B")
        ws.set_sem_label(ids["W05_LE"], "Split E")
        got = ws.csv_labels()                    # ALL_SEM; nothing summarised yet: the csv, no wafer
        self.assertIsInstance(got, CsvLabels)
        self.assertEqual(got.datasets, {ids["W02_LE"]: "Split B", ids["W05_LE"]: "Split E"})
        self.assertEqual(sorted(got.names.values()), NAMES)
        self.assertEqual((got.wafers, got.wafer_by), ({}, "dataset"))
        coll = ws.load_sem_collection(ALL_SEM)   # writes no summary
        self.assertEqual(ws.csv_labels().wafers, {})
        ws.collection_careareas(ALL_SEM)         # summarises every member (as the window's choices do)
        got = ws.csv_labels()
        stack = coll.df[["SOURCE", "LOTID", "WAFERID"]].astype(str).drop_duplicates()
        want = {(r.LOTID, r.WAFERID): {"W02_LE": "Split B", "W05_LE": "Split E"}[r.SOURCE]
                for r in stack.itertuples() if r.SOURCE in ("W02_LE", "W05_LE")}
        self.assertEqual(got.wafers, want)
        self.assertEqual(set(got.sources), set(map(tuple, stack[["LOTID", "WAFERID"]].values.tolist())))
        k = next(iter(want))
        self.assertEqual((got.wafer(*k), got.wafer("LOT01", "nope"), got.dataset(ids["W02_LE"]),
                          got.dataset(ids["W01_LE"])), (want[k], "", "Split B", ""))
        self.assertEqual(got.sources[k][:2], (ids[want[k] == "Split B" and "W02_LE" or "W05_LE"],
                                              want[k] == "Split B" and "W02_LE" or "W05_LE"))
        # one csv alone (its wafers as load_sem_dataset names them), a stored collection by lot and wafer ids
        one = ws.csv_labels(dataset_id=ids["W02_LE"])
        t = ws.load_sem_dataset(ids["W02_LE"]).df[["LOTID", "WAFERID"]].astype(str).drop_duplicates()
        self.assertEqual(one.wafers, {tuple(r): "Split B" for r in t.values.tolist()})
        cid = ws.create_sem_collection("ids", [ids["W05_LE"], ids["W02_LE"]], wafer_by="ids")
        by_ids = ws.csv_labels(cid)
        t = ws.load_sem_collection(cid).df[["SOURCE", "LOTID", "WAFERID"]].astype(str).drop_duplicates(
            ["LOTID", "WAFERID"])
        self.assertEqual(by_ids.wafers, {(r.LOTID, r.WAFERID): {"W02_LE": "Split B", "W05_LE": "Split E"}[r.SOURCE]
                                         for r in t.itertuples()})
        with self.assertRaises(WorkspaceError):
            ws.csv_labels(cid, dataset_id=ids["W02_LE"])
        # the plan: the members' display names as of the call
        plan = ws.collection_plan(ALL_SEM, carearea="500")
        self.assertEqual(plan.labels, {ids["W02_LE"]: "Split B", ids["W05_LE"]: "Split E"})
        # a few queries whatever the number of members and wafers: the same count for 6 csv as for one
        seen = []
        ws._conn().set_trace_callback(seen.append)
        try:
            ws.csv_labels()
            n_all = len(seen)
            del seen[:]
            ws.csv_labels(dataset_id=ids["W02_LE"])
            n_one = len(seen)
        finally:
            ws._conn().set_trace_callback(None)
        self.assertLessEqual(n_all, 4)
        self.assertLessEqual(n_all, n_one)
        print("\n[csv label calls] csv_labels: %d queries for 6 csv, %d for one; wafers named as the loads name them "
              "(by dataset, one csv alone, by ids)" % (n_all, n_one), end="")

    def test_a_csv_of_two_wafers(self):
        ws = Workspace(os.path.join(self.dir, "aw"))
        try:
            ws.scan_source(ws.add_source(os.path.join(SAMPLE, "awkward")))
            ds = ws.sem_datasets()
            did = int(ds.loc[ds["name"] == "two_wafers", "id"].iloc[0])
            self.assertEqual(sniff_csv(os.path.join(SAMPLE, "awkward", "two_wafers.csv")).kind, "sem_csv")
            ws.set_sem_label(did, "Pair")
            ws.summarise_sem(did)
            t = ws.load_sem_dataset(did).df[["LOTID", "WAFERID", "WAFERID_CSV"]].astype(str).drop_duplicates()
            self.assertEqual(len(t), 2)
            got = ws.csv_labels(dataset_id=did)
            self.assertEqual(got.wafers, {(r.LOTID, r.WAFERID): "Pair:%s" % r.WAFERID_CSV for r in t.itertuples()})
            self.assertEqual({k: v[1:] for k, v in got.sources.items()},
                             {(r.LOTID, r.WAFERID): ("two_wafers", r.LOTID, r.WAFERID_CSV) for r in t.itertuples()})
        finally:
            ws.close()


class OlderWorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_csv_label_old_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_a_schema_7_workspace_opens_and_gains_the_empty_display_name(self):
        root_tree, _ = synth.fixture_tree("by_dataset")
        root = os.path.join(self.dir, "ws7")
        ws = Workspace(root)
        ws.scan_source(ws.add_source(os.path.join(root_tree, "sem")))
        ws.close()
        db = os.path.join(root, "semlab.sqlite")
        con = sqlite3.connect(db)
        con.execute(OLD_SEM_DATASET)
        con.execute("INSERT INTO sem_dataset_old SELECT %s FROM sem_dataset" % OLD_COLUMNS)
        con.execute("DROP TABLE sem_dataset")
        con.execute("ALTER TABLE sem_dataset_old RENAME TO sem_dataset")
        con.execute("UPDATE meta SET value = '7' WHERE key = 'schema_version'")
        con.commit()
        rows7 = con.execute("SELECT %s FROM sem_dataset ORDER BY id" % OLD_COLUMNS).fetchall()
        other7 = [r for r in con.iterdump() if "sem_dataset\"" not in r and "INTO \"meta\"" not in r]
        self.assertNotIn("label", [r[1] for r in con.execute("PRAGMA table_info(sem_dataset)").fetchall()])
        con.close()
        ws = Workspace(root)
        try:
            self.assertEqual(ws._one("SELECT value FROM meta WHERE key = 'schema_version'")[0], S.SCHEMA_VERSION)
            self.assertEqual(S.SCHEMA_VERSION, "17")   # 13: D-50 part C; 8 was D-49; W8 (D-50) made it 9, its placement 10, D-53 11, D-51 12
            self.assertEqual(set(ws.sem_datasets()["label"]), {""})
            ws.close()
            con = sqlite3.connect(db)
            # what the first open wrote: the column (NULL on every row) and the schema version; every other row kept
            self.assertEqual(con.execute("SELECT %s FROM sem_dataset ORDER BY id" % OLD_COLUMNS).fetchall(), rows7)
            self.assertEqual({r[0] for r in con.execute("SELECT label FROM sem_dataset")}, {None})
            other8 = [r for r in con.iterdump() if "sem_dataset\"" not in r and "INTO \"meta\"" not in r]
            con.close()
            self.assertEqual(other8, other7)
            ws = Workspace(root)
            did = int(ws.sem_datasets()["id"].iloc[0])
            self.assertEqual(ws.set_sem_label(did, "Opened"), "Opened")
        finally:
            ws.close()


if __name__ == "__main__":
    unittest.main()
