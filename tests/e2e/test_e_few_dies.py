"""Acceptance E26, a few dies of many large csv (the owner, 2026-12-15; contracts 1.8; builder-data's request
E-227), at the level of the packages: `Workspace.load_sem_collection(..., dies=)` and the two table builders,
driven as a user's run drives them (the sem folder registered, the TEM dataset made in the workspace, the
collection "All SEM csv" of one care area, the alignments of truth.json).

The Model tab does not pass `dies=` yet (builder-ui, W3-ui-few-dies), so no window is driven here.

- In the check: on `per_wafer` (care areas 500 and 1000) and `real` (LE500, five wafers of TEM over three
  csv), the STR table from the `dies=` load equals the one from all rows value for value, and the frame and
  the DIE table hold exactly the dies with TEM that truth.json names.
- With SEMLAB_SLOW=1 only: 20 csv of 237,780 rows (about 31 MB each, `tools.synth.many_large`), TEM on 3 to
  5 dies of each, care area LE500: from warm caches the `dies=` load and the two tables in under 10 s with a
  process peak under 0.5 GB, the tables holding only the rows of the dies with TEM. The set (about 620 MB,
  plus the workspace's cache) is written into a temporary folder and removed, also when the test fails.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import pandas as pd

from tests.e2e import _support as S
from tests.e2e import test_e_per_wafer as PW

KEYS = ["LOTID", "WAFERID", "XINDEX", "YINDEX"]
SLOW = os.environ.get("SEMLAB_SLOW", "") == "1"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUDGET_S = 10.0
PEAK_MB = 500.0


def die_set(df):
    d = df[KEYS].drop_duplicates()
    return {(str(a), str(b), int(x), int(y)) for a, b, x, y in d.itertuples(index=False)}


def per_wafer_tem_dies(truth):
    """The dies with TEM, as truth.json of per_wafer lists them."""
    out = set()
    for key, e in truth["wafers"].items():
        if e["tem_file"]:
            lot, wafer = key.split("|")
            out |= {(lot, wafer, int(x), int(y)) for x, y in e["tem_dies"]}
    return out


class FewDiesTest(unittest.TestCase):
    """E26 on the small fixtures: the filter never changes a table."""

    def same(self, data, whole, few, feats, tem, al, wal, want_dies, what):
        """Asserts the E26 equalities for one care area; returns a report line."""
        df_w, _ = data.add_local_coords(whole.df)
        df_f, _ = data.add_local_coords(few.df)
        self.assertEqual(list(few.features), list(whole.features), what)
        feats_f = data.features_in_carearea(df_f, list(few.features))
        self.assertEqual(feats_f, list(feats), what)
        self.assertEqual([g.key for g in data.location_groups(df_f, feats_f)],
                         [g.key for g in data.location_groups(df_w, feats)], what)
        with self.subTest(what=what, part="the frame holds the dies with TEM only"):
            self.assertEqual(die_set(df_f), want_dies, "%s; warnings %s" % (what, few.warnings))
        mw = data.build_model_table(df_w, feats, tem, al, wal)
        mf = data.build_model_table(df_f, feats, tem, al, wal)
        with self.subTest(what=what, part="STR table equal value for value"):
            pd.testing.assert_frame_equal(mf.df, mw.df, check_exact=True)
            self.assertEqual(mf.report["enters"], mw.report["enters"])
        dw = data.build_die_table(df_w, feats, tem, alignments=al, wafer_alignments=wal)
        dd = data.build_die_table(df_f, feats, tem, alignments=al, wafer_alignments=wal)
        with self.subTest(what=what, part="DIE table: the dies with TEM, equal to all rows' rows"):
            self.assertEqual(die_set(dd.df), want_dies)
            ref = dw.df.merge(dd.df[KEYS], on=KEYS).reset_index(drop=True)
            got = dd.df.reset_index(drop=True)
            pd.testing.assert_frame_equal(got, ref[list(got.columns)], check_exact=True)
        n_fsw = int(mf.df["GLR_FSW_L0"].notna().sum()) if "GLR_FSW_L0" in mf.df else 0
        self.assertGreater(n_fsw, 0, "%s: the STR table holds no structure value" % what)
        return "%s: %d of %d rows kept, %d dies; STR %d rows equal (%d with FSW); DIE %d of %d rows" % (
            what, len(few.df), len(whole.df), len(want_dies), len(mf.df), n_fsw, len(dd.df), len(dw.df))

    def test_E26_tables_from_the_tem_dies_equal_the_tables_from_all_rows(self):
        """per_wafer, care areas 500 and 1000, and real, LE500 (TEM of grid_row_full, grid_row_lot02 and
        grid_row_lot03 in one dataset; one csv per wafer, every csv a wafer of its own under the default)."""
        lines = []
        p = PW.project()
        data = p.data
        # D-45: the dies as the collection names them (LOT01|LOT01_W01), TEM through tem_for (p.tem)
        want = {p.cwafer("%s|%s" % (lot, waf)) + (x, y) for lot, waf, x, y in per_wafer_tem_dies(p.truth)}
        self.assertEqual(len(want), p.truth["n_tem_dies"])
        for ca in (PW.CA, PW.CA2):
            df, feats = p.frames[ca]
            al, wal = p.alignments(ca=ca)
            few = p.ws.load_sem_collection(data.ALL_SEM, carearea=ca, dies=p.tem)
            lines.append(self.same(data, p.tables[ca], few, feats, p.tem, al, wal, want, "per_wafer %s" % ca))
        lines.append(self.real(data))
        print("\n  " + "\n  ".join(lines), end="")

    def real(self, data):
        from tools.synth.generate import central_dies, tem_die_indices
        root, truth = S.fixture("real")
        ws = data.Workspace(os.path.join(S.tmpdir(), "ws_few_real"))
        ws.scan_source(ws.add_source(os.path.join(root, "sem")))
        # `real` is one csv per wafer (W6): under the default (D-45) a wafer is its csv, LOT01_W01 named by
        # the csv; truth.json's LOT|W keys become (lot, csv) through truth["csv"]
        csv_of = {(c["lot"], c["wafer"]): n for n, c in truth["csv"].items()}

        def ckey(lot, wafer):
            return lot, csv_of[(lot, wafer)]
        names = ("grid_row_full", "grid_row_lot02", "grid_row_lot03")
        tid = None
        for name in names:
            v = S.tem_values(data, root, truth, name)
            if tid is None:
                tid = ws.create_tem_dataset("real TEM", v, truth["tem_files"][name]["structures"], origin="file")
            else:
                ws.append_tem_values(tid, v)
        # the grid csv (the former LOT01_grid, LOT02_grid, LOT03_fewer_rows; the line csv LOT04 have no TEM
        # here, and without their rows the dies with TEM would read another grid, so the product reads all)
        sem = ws.sem_datasets()
        by_name = {n: int(i) for n, i in zip(sem["name"], sem["id"])}
        grid = [by_name[os.path.basename(r)[:-4]] for o in ("LOT01_grid", "LOT02_grid", "LOT03_fewer_rows")
                for r in S.former_files(truth, o)]
        cid = ws.create_sem_collection("grid", grid)
        tem = ws.tem_for(tid, collection_id=cid)                 # the TEM as the collection names its wafers
        # the dies with TEM: per wafer the count truth.json gives, at the generator's TEM dies
        dies = central_dies(25)
        picks = [dies[i] for i in tem_die_indices(dies)]
        want = set()
        for name in names:
            for key, (n, _) in truth["tem_files"][name]["check"]["per_die_agree_by_wafer"].items():
                lot, wafer = ckey(*key.split("|"))
                self.assertEqual(n, len(picks))
                want |= {(lot, wafer, x, y) for x, y in picks}
        ca = "LE500"
        whole = ws.load_sem_collection(cid, carearea=ca)
        few = ws.load_sem_collection(cid, carearea=ca, dies=tem)
        self.assertEqual(few.warnings, whole.warnings)
        df, _ = data.add_local_coords(whole.df)
        feats = data.features_in_carearea(df, list(whole.features))
        spec = {n: S.spec_of(data, truth["tem_files"][n]["expected"]) for n in names}
        al = S.group_alignments(data, df, feats, spec["grid_row_full"])
        ka = S.group_a(data, df, feats).key
        wal = {}
        for n in names[1:]:
            for key in truth["tem_files"][n]["check"]["per_die_agree_by_wafer"]:
                own = dict(al)
                own[ka] = spec[n]
                wal[ckey(*key.split("|"))] = own
        return self.same(data, whole, few, feats, tem, al, wal, want, "real %s" % ca)


@unittest.skipUnless(SLOW, "E26 large case (20 csv of 237,780 rows, about 620 MB written to a temporary folder): "
                           "set SEMLAB_SLOW=1")
class LargeFewDiesTest(unittest.TestCase):
    """E26's large case. Every step runs in its own child process (`tests/e2e/_few_dies_child.py`, no
    window, no console), so the peak it reports is the step's: `warm` scans, makes the TEM dataset and loads
    once (the cold read fills the caches); `measure` is a fresh process that times the warm `dies=` load,
    the local coordinates and the two tables, and reports its peak working set."""

    def child(self, mode, root, wsdir):
        kw = S.background_kwargs()
        r = subprocess.run([sys.executable, "-B", "-m", "tests.e2e._few_dies_child", mode, root, wsdir], cwd=REPO,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=900,
                           **kw)
        line = [x for x in r.stdout.splitlines() if x.startswith("E26_RESULT ")]
        self.assertEqual(r.returncode, 0, "%s child failed:\n%s" % (mode, r.stderr[-3000:]))
        self.assertTrue(line, "%s child printed no result:\n%s\n%s" % (mode, r.stdout[-2000:], r.stderr[-2000:]))
        return json.loads(line[-1][len("E26_RESULT "):])

    def test_E26_twenty_large_csv_a_few_dies_each_under_10_s_and_half_a_GB(self):
        from tools.synth import many_large
        top = tempfile.mkdtemp(prefix="semlab-e26-")
        self.addCleanup(shutil.rmtree, top, True)
        root, wsdir = os.path.join(top, "set"), os.path.join(top, "ws")
        truth = many_large.make(root)
        self.assertEqual(truth["n_csv"], 20)
        warm = self.child("warm", root, wsdir)
        res, _, base = S.timed(self.child, "measure", root, wsdir)
        want = {(lot, wafer, int(x), int(y)) for key, ds in truth["tem"]["dies"].items()
                for lot, wafer in [key.split("|")] for x, y in ds}
        got = {(a, b, int(x), int(y)) for a, b, x, y in res["frame_dies"]}
        print("\n  set: %d csv, %d rows each, %.0f MB; %d TEM dies (3 to 5 per csv); cold scan+load %.1f s "
              "(peak %.0f MB)\n  warm: dies= load %.2f s, local coords %.2f s, STR + DIE tables %.2f s "
              "(groups %.2f s, not counted); %d rows kept; STR %d rows (%d with FSW, %d with TEM); DIE %d rows;"
              " process peak %.0f MB; warnings %s" % (
                  truth["n_csv"], truth["sem_files"]["sem/LOT01.csv"]["n_rows"], truth["bytes"] / 1e6,
                  truth["tem"]["n_dies"], warm["cold_s"], warm["peak_mb"], res["load_s"], res["coords_s"],
                  res["tables_s"], res["groups_s"], res["rows"], res["str_rows"], res["str_with_fsw"],
                  res["str_with_tem"], res["die_rows"], res["peak_mb"], res["warnings"] or "none"), end="")
        with self.subTest(part="the frame holds the dies with TEM only"):
            self.assertEqual(got, want)
            self.assertEqual(res["rows"], truth["n_rows_tem_dies_carearea"])
        with self.subTest(part="the tables hold the dies with TEM only"):
            self.assertEqual({(a, b, int(x), int(y)) for a, b, x, y in res["die_dies"]}, want)
            self.assertEqual(res["str_dies"], len(want))
            self.assertGreater(res["str_with_fsw"], 0)
            self.assertEqual(res["enters"].get("GLR_FSW_L0"), "structure")
        with self.subTest(part="process peak under 0.5 GB"):
            self.assertLess(res["peak_mb"], PEAK_MB)
        S.check_budget(self, res["total_s"], BUDGET_S, "E26 warm dies= load and the two tables", base)
