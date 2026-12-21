"""W15-data-grid-rows (the owner's point 3, brief W15 part A): the positions a placement, a refinement, a proof and the
position features stand on are one structure group's, never a site average's.

The owner's csv: a 30 x 20 structure group and a site-average feature ("FOV average") on a row of its own at the site's
centre, between two rows. `site_positions` gives every row of the site (601 here), the average's too, as its own group
(layout 'site') with the ROW and COL 0 of its own one-point grid. What that costs, shown first (`TodayTest`, the default
`group=None` that stays as it was):

- the data layer's own labels read 30 rows x 20 columns (no row is added); but the average's ROW 0 / COL 0 land on the
  structure's row 0 and column 0 (the readers that group by ROW and COL take their mean coordinate: row 0 is read 0.24
  off, 0.7 of a pitch), and a reader of the coordinates alone counts 31 rows (the average lies between two rows);
- the average is a position of the site: it is placed, refined and proved with the others (601 points, one of them
  15 rows off its own tooth), and the centre of the site's extent is that of every row.

The fix (`group=`): `Workspace.site_positions(..., group=STRUCTURE)` gives the rows of one structure group (the one with
most points, or the key given), `structure_groups` lists the groups with the one chosen; `placed_site`,
`propose_scales`, `refined_points`, `refined_site` and `refined_lines_site` take the same word. Stored refined points
are keyed by SRCROW: a set stored over 601 rows reads over the 600, and the other way round.

Fixtures (synth.Real, no image): csv S (wafer W01): 4 dies, one site each, group A 30 x 20 and the average on its own
row; csv M (W02): groups A (600), B (60, 6 x 10) and C (one point: a site average); csv O (W03): the one-point group
only."""
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

from semlab.data import STRUCTURE_GROUP as STRUCTURE
from semlab.data import DataError, Placement, Workspace, site_centre
from tests.data import synth

CA = "LE500"
DIES = [(0, 0), (1, 0), (0, 1), (1, 1)]
AVG_X, AVG_Y = 0.5 + 0.45 * 9.5, 0.5 + 0.35 * 14.5      # between columns 9 and 10, rows 14 and 15 of group A
CHANNEL = "internal"


def _with_average(sem):
    """`sem` (group A only) and one more row per die at the site's centre carrying only SITE_AVG_CD."""
    sem = sem.loc[sem["RELATIVEID"] <= 600].drop(columns=synth.B_FEATURES + synth.C_FEATURES).reset_index(drop=True)
    sem["SITE_AVG_CD"] = -999.0
    rows = []
    for (xi, yi), g in sem.groupby(["XINDEX", "YINDEX"]):
        row = g.iloc[0].copy()
        row["WAFERXREL"] = synth.PITCH_X * xi + AVG_X
        row["WAFERYREL"] = synth.PITCH_Y * yi + AVG_Y
        row["WAFERRADIUS"] = float(np.hypot(row["WAFERXREL"], row["WAFERYREL"]))
        row["RELATIVEID"] = 700
        for f in synth.A_FEATURES:
            row[f] = -999.0
        row["SITE_AVG_CD"] = 25.0 + xi
        rows.append(row)
    return pd.concat([sem, pd.DataFrame(rows)], ignore_index=True)


def _result(site, keys, seed=1):
    """A refine result (builder-ml's shape as a mapping) of one site: the points of `keys` moved by a little."""
    n = len(keys)
    rng = np.random.RandomState(seed)
    px = rng.uniform(100, 900, (n, 2))
    move = rng.uniform(-2, 2, (n, 2))
    return {"channel": CHANNEL, "best_point": (11.5, 12.0), "summary": "1 site", "rounds": 2, "settle_px": [0.4, 0.1],
            "origin": (12.0, 12.0), "centre": (11.5, 12.0), "n_used": n,
            "sites": [{"site": int(site), "keys": np.asarray(keys, dtype=np.int64), "refined_px": px, "move_px": move,
                       "move_units": move * 0.001, "match": rng.uniform(0.6, 0.99, n), "found": np.ones(n, dtype=bool)}]}


class _Tree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="semlab_sitegroup_")
        data = os.path.join(cls.dir, "data", "sem")
        os.makedirs(data)
        s = synth.Real(careareas=(CA,), wafers=(("LOT01", "W01"),), dies=DIES, seed=3)
        cls.s_sem = _with_average(s.sem)
        synth.write_csv(cls.s_sem, os.path.join(data, "S.csv"))
        m = synth.Real(careareas=(CA,), wafers=(("LOT01", "W02"),), dies=DIES[:3], seed=4)
        synth.write_csv(m.sem, os.path.join(data, "M.csv"))
        o = synth.Real(careareas=(CA,), wafers=(("LOT01", "W03"),), dies=DIES[:3], seed=5)
        only_c = o.sem.loc[o.sem["RELATIVEID"] > 660].drop(columns=synth.A_FEATURES + synth.B_FEATURES)
        synth.write_csv(only_c.reset_index(drop=True), os.path.join(data, "O.csv"))
        # R (W15-data-by-feature): the average's column written on EVERY row of the site, the centre row's other
        # features -999 (the owner's fact): the column joins the structure's group and its grid gets a 31st row
        rr = synth.Real(careareas=(CA,), wafers=(("LOT01", "W04"),), dies=DIES, seed=6)
        rep = _with_average(rr.sem)
        rep["SITE_AVG_CD"] = 25.0
        synth.write_csv(rep, os.path.join(data, "R.csv"))
        cls.ws = Workspace(os.path.join(cls.dir, "ws"))
        cls.ws.scan_source(cls.ws.add_source(os.path.join(cls.dir, "data")))
        ds = cls.ws.sem_datasets()
        cls.ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        for did in cls.ids.values():
            cls.ws.summarise_sem(did)

    @classmethod
    def tearDownClass(cls):
        cls.ws.close()
        shutil.rmtree(cls.dir, ignore_errors=True)

    def site(self, name, group=None, site=1, **kw):
        return self.ws.site_positions(self.ids[name], site, carearea=CA, group=group, **kw)


def _mean_at(pos, axis, label):
    """The mean coordinate of the positions the data layer labels `label` on `axis` ('ROW': y, 'COL': x), as a reader
    that takes the layer's rows and columns gets it."""
    m = pos[axis].to_numpy() == label
    return float(pos["WAFERYREL" if axis == "ROW" else "WAFERXREL"].to_numpy()[m].mean())


def _rows_by_coordinates(pos, tol=0.05):
    """How many rows a reader of the y coordinates alone counts (neighbours nearer than `tol` are one row)."""
    y = np.sort(pos["WAFERYREL"].to_numpy())
    return 1 + int((np.diff(y) > tol).sum())


class TodayTest(_Tree):
    """What the default (every row of the site) counts; unchanged by the fix."""

    def test_the_average_is_a_position_of_the_site(self):
        pos = self.site("S")
        self.assertEqual(len(pos), 601)
        self.assertEqual([g[2] for g in pos.attrs["groups"]], ["grid", "site"])
        avg = pos.loc[pos["group"] == pos.attrs["groups"][1][0]]
        self.assertEqual(len(avg), 1)
        self.assertEqual((int(avg["ROW"].iloc[0]), int(avg["COL"].iloc[0])), (0, 0))      # its own grid's cell
        print("\n[W15 today] site of S: %d rows (600 structure + %d site average), groups %s" % (
            len(pos), len(avg), [g[2] for g in pos.attrs["groups"]]))

    def test_rows_and_columns_by_the_layers_labels_stay_30_by_20(self):
        """The hypothesis 'one more row is counted' is refuted for the layer's own labels: 30 x 20 either way."""
        pos = self.site("S")
        self.assertEqual((len(np.unique(pos["ROW"][pos["ROW"] >= 0])), len(np.unique(pos["COL"][pos["COL"] >= 0]))),
                         (30, 20))

    def test_the_average_pulls_row_0_and_column_0(self):
        """Its ROW 0 / COL 0 join the structure's row 0 and column 0: the mean coordinate of those moves."""
        pos = self.site("S")
        core = pos.loc[pos["group"] == pos.attrs["groups"][0][0]]
        row0, row0_core = _mean_at(pos, "ROW", 0), _mean_at(core, "ROW", 0)
        col0, col0_core = _mean_at(pos, "COL", 0), _mean_at(core, "COL", 0)
        self.assertAlmostEqual(row0_core, 0.5, delta=0.01)
        self.assertGreater(row0 - row0_core, 0.2)                    # 0.7 of the 0.35 pitch
        self.assertGreater(col0 - col0_core, 0.1)
        print("[W15 today] row 0 read at y %.3f, the structure's %.3f; column 0 at x %.3f, the structure's %.3f" % (
            row0, row0_core, col0, col0_core))

    def test_a_reader_of_the_coordinates_counts_31_rows(self):
        pos = self.site("S")
        core = pos.loc[pos["group"] == pos.attrs["groups"][0][0]]
        self.assertEqual((_rows_by_coordinates(pos), _rows_by_coordinates(core)), (31, 30))
        print("[W15 today] rows by the y coordinates alone: %d with the average, %d without" % (
            _rows_by_coordinates(pos), _rows_by_coordinates(core)))

    def test_the_default_is_unchanged(self):
        """group=None is every row, as before (the callers that do not name a group read what they read)."""
        a, b = self.site("S"), self.site("S", group=None)
        self.assertTrue(a.equals(b))
        self.assertEqual(len(self.site("M")), 600 + 60 + 1)


class StructureTest(_Tree):
    def test_the_structure_group_is_the_30_by_20_without_the_average(self):
        every = self.site("S")
        pos = self.site("S", group=STRUCTURE)
        self.assertEqual(len(pos), 600)
        self.assertEqual(set(pos["group"]), {every.attrs["groups"][0][0]})
        self.assertEqual(pos.attrs["group"], every.attrs["groups"][0][0])
        self.assertEqual(pos.attrs["dropped"], 1)
        self.assertEqual((len(np.unique(pos["ROW"])), len(np.unique(pos["COL"]))), (30, 20))
        self.assertEqual((_rows_by_coordinates(pos), len(pos)), (30, 600))
        self.assertAlmostEqual(_mean_at(pos, "ROW", 0), 0.5, delta=0.01)
        self.assertEqual(list(pos.columns), list(every.columns))
        self.assertTrue(set(pos["SRCROW"]) < set(every["SRCROW"]))
        # the rows are the every-row frame's, in its order, nothing recomputed
        same = every.loc[every["group"] == pos.attrs["group"]].reset_index(drop=True)
        self.assertTrue(pos.drop(columns=[]).equals(same))
        self.assertEqual(pos.attrs["groups"], every.attrs["groups"])
        self.assertEqual(pos.attrs["carearea"], CA)
        self.assertEqual(pos.attrs["extent"], (float(np.ptp(same["WAFERXREL"])), float(np.ptp(same["WAFERYREL"]))))

    def test_the_default_group_is_the_one_with_most_points_and_the_key_selects(self):
        every = self.site("M")
        groups = every.attrs["groups"]
        self.assertEqual([g[2] for g in groups], ["grid", "grid", "site"])
        a = self.site("M", group=STRUCTURE)
        self.assertEqual((len(a), a.attrs["group"], a.attrs["dropped"]), (600, groups[0][0], 61))
        b = self.site("M", group=groups[1][0])
        self.assertEqual((len(b), b.attrs["group"]), (60, groups[1][0]))
        self.assertEqual((len(np.unique(b["ROW"])), len(np.unique(b["COL"]))), (6, 10))
        tab = self.ws.structure_groups(self.ids["M"], CA)
        self.assertEqual(list(tab.columns), ["key", "name", "layout", "n_points", "positions_per_die", "chosen"])
        self.assertEqual(tab["key"].tolist(), [g[0] for g in groups])
        self.assertEqual(tab["layout"].tolist(), ["grid", "grid", "site"])
        self.assertEqual(tab["chosen"].tolist(), [True, False, False])
        self.assertEqual(tab["n_points"].tolist(), [600 * 3, 60 * 3, 3])
        self.assertEqual(tab.attrs["chosen"], groups[0][0])

    def test_a_site_average_is_never_a_group_to_choose(self):
        every = self.site("M")
        with self.assertRaises(DataError) as cm:
            self.site("M", group=every.attrs["groups"][2][0])
        self.assertIn("site average", str(cm.exception))
        with self.assertRaises(DataError) as cm:
            self.site("M", group="Gnothere")
        self.assertIn("no group", str(cm.exception))

    def test_a_csv_of_site_averages_only_has_no_structure(self):
        pos = self.site("O", group=STRUCTURE)
        self.assertEqual(len(pos), 0)
        self.assertEqual(pos.attrs["group"], "")
        self.assertIn("no structure group", pos.attrs["note"])
        self.assertEqual(len(self.site("O")), 1)                  # every row: the one point, as before
        tab = self.ws.structure_groups(self.ids["O"], CA)
        self.assertEqual(tab["chosen"].tolist(), [False])
        self.assertEqual(tab.attrs["chosen"], "")

    def test_a_site_the_csv_lacks(self):
        pos = self.site("S", group=STRUCTURE, site=999)
        self.assertEqual(len(pos), 0)
        self.assertIn("no row of site 999", pos.attrs["note"])

    def test_the_features_ride_along(self):
        pos = self.site("S", group=STRUCTURE, features=["GLR_FSW_L0"])
        self.assertEqual(len(pos), 600)
        self.assertTrue(pos["GLR_FSW_L0"].notna().all())
        avg = self.site("S", features=["SITE_AVG_CD"])
        self.assertEqual(int(avg["SITE_AVG_CD"].notna().sum()), 1)
        # the average feature is on no structure row: asking for it at the structure group gives NaN throughout
        none = self.site("S", group=STRUCTURE, features=["SITE_AVG_CD"])
        self.assertEqual(int(none["SITE_AVG_CD"].notna().sum()), 0)

    def test_the_tables_still_hold_the_average(self):
        """The csv's rows and tables are the same: the average feature is read from the csv as before."""
        t = self.ws.load_sem_dataset(self.ids["S"], carearea=CA)
        self.assertEqual(int(t.df["SITE_AVG_CD"].notna().sum()), 4)


class ByFeatureTest(_Tree):
    """W15-data-by-feature: the cause of the owner's ROW 0 to ROW 30 and the read of one feature's positions."""
    F = "GLR_FSW_L0"

    def test_a_column_on_every_row_gives_31_rows_to_every_group_read(self):
        """Cause: SITE_AVG_CD is filled on all 601 rows, so it joins the structure's group (90 % rule) and the group's
        grid has 31 rows x 21 columns; the group with most points IS that one: group=STRUCTURE_GROUP does not help."""
        every, grp = self.site("R"), self.site("R", group=STRUCTURE)
        for pos in (every, grp):
            self.assertEqual(len(pos), 601)
            self.assertEqual((int(pos["ROW"].max()), int(pos["COL"].max())), (30, 20))
            self.assertEqual(len(pos.attrs["groups"]), 1)
        tab = self.ws.structure_groups(self.ids["R"], CA)
        self.assertEqual((tab["n_points"].tolist(), tab["layout"].tolist()), ([2404], ["grid"]))

    def test_one_feature_reads_30_by_20_as_the_features_tab_does(self):
        pos = self.site("R", by_feature=self.F)
        self.assertEqual(len(pos), 600)
        self.assertEqual((int(pos["ROW"].max()), int(pos["COL"].max())), (29, 19))
        self.assertEqual((len(np.unique(pos["ROW"])), len(np.unique(pos["COL"]))), (30, 20))
        self.assertEqual((pos.attrs["feature"], pos.attrs["group"], pos.attrs["dropped"]), (self.F, None, 1))
        self.assertAlmostEqual(_mean_at(pos, "ROW", 0), 0.5, delta=0.01)
        every = self.site("R")
        self.assertTrue(set(pos["SRCROW"]) < set(every["SRCROW"]))
        # the average's own column keeps its 601 points and its 31 rows
        avg = self.site("R", by_feature="SITE_AVG_CD")
        self.assertEqual((len(avg), int(avg["ROW"].max())), (601, 30))
        # the feature's own values are all there on the rows given
        v = self.site("R", by_feature=self.F, features=[self.F])
        self.assertTrue(v[self.F].notna().all())

    def test_the_default_feature_is_the_commonest_count(self):
        t = self.ws.structure_features(self.ids["R"], CA)
        self.assertEqual(list(t.columns), ["feature", "group", "layout", "n_points", "n_rows", "n_cols", "chosen"])
        self.assertEqual(t.attrs["chosen"], self.F)
        self.assertEqual(t["chosen"].tolist(), [True] + [False] * 6)
        self.assertEqual(t.set_index("feature").loc["SITE_AVG_CD", ["n_points", "n_rows", "n_cols"]].tolist(), [2404, 31, 21])
        self.assertEqual(t.set_index("feature").loc[self.F, ["n_points", "n_rows", "n_cols"]].tolist(), [2400, 30, 20])
        # a csv of one group of equal counts: the first feature; a csv with no structure feature: none
        self.assertEqual(self.ws.structure_features(self.ids["S"], CA).attrs["chosen"], self.F)
        self.assertEqual(self.ws.structure_features(self.ids["O"], CA).attrs["chosen"], "")

    def test_refusals(self):
        with self.assertRaises(DataError):
            self.site("R", by_feature=self.F, group=STRUCTURE)
        with self.assertRaises(Exception) as cm:
            self.site("R", by_feature="NOPE")
        self.assertIn("no feature NOPE", str(cm.exception))

    def test_the_paired_reads_follow_the_feature(self):
        did = self.ids["R"]
        pl = Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0)
        got = self.ws.placed_site(did, 1, carearea=CA, image_size=(2000, 2000), placement=pl, by_feature=self.F)
        self.assertEqual((len(got), got.attrs["feature"]), (600, self.F))
        self.ws.clear_refined(did, CA)
        self.ws.set_placement(did, CA, pl, unit_nm="um")
        every = self.site("R")
        self.ws.set_refined(did, CA, _result(1, every["SRCROW"].to_numpy()), made_by="old 601")     # stored over 601
        rp = self.ws.refined_points(did, CA, by_feature=self.F)
        pos = self.site("R", by_feature=self.F)
        self.assertEqual(rp.sites[1].srcrow.tolist(), pos["SRCROW"].tolist())
        self.assertTrue(rp.sites[1].stored.all())
        self.assertEqual(rp.stale, "")
        fr = self.ws.refined_site(did, 1, CA, by_feature=self.F)
        self.assertEqual((len(fr), fr.attrs["stale"]), (600, ""))
        print("\n[W15 by feature] R: every row ROW 0..%d, by_feature %s ROW 0..%d (%d rows), structure_features chose %s" % (
            int(every["ROW"].max()), self.F, int(pos["ROW"].max()), len(pos),
            self.ws.structure_features(did, CA).attrs["chosen"]))


class PlacedTest(_Tree):
    def test_the_centre_is_the_structure_groups_and_the_rows_are_its_own(self):
        pl = Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0)
        every = self.ws.placed_site(self.ids["S"], 1, carearea=CA, image_size=(2000, 2000), placement=pl)
        got = self.ws.placed_site(self.ids["S"], 1, carearea=CA, image_size=(2000, 2000), placement=pl, group=STRUCTURE)
        self.assertEqual((len(every), len(got)), (601, 600))
        self.assertEqual(got.attrs["group"], every.attrs["groups"][0][0])
        want = site_centre(self.site("S", group=STRUCTURE))
        self.assertEqual(got.attrs["centre"], want)
        # the average lies inside the structure's extent: the centre is the same one, so a placement stored before holds
        self.assertTrue(np.allclose(got.attrs["centre"], every.attrs["centre"]))
        k = every["SRCROW"].isin(got["SRCROW"]).to_numpy()
        self.assertTrue(np.array_equal(every.loc[k, "image_x"].to_numpy(), got["image_x"].to_numpy()))

    def test_the_centre_moves_where_another_group_lies_outside(self):
        """M: groups B and C lie outside A's extent: the centre of every row and that of A differ (a placement stored
        over every row of such a csv is read about another reference point at group=STRUCTURE: said in the hand-back)."""
        pl = Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0)
        every = self.ws.placed_site(self.ids["M"], 1, carearea=CA, image_size=(2000, 2000), placement=pl)
        got = self.ws.placed_site(self.ids["M"], 1, carearea=CA, image_size=(2000, 2000), placement=pl, group=STRUCTURE)
        self.assertFalse(np.allclose(got.attrs["centre"], every.attrs["centre"]))
        print("[W15 centre] M: centre of every row %s, of the structure group %s" % (
            tuple(round(v, 3) for v in every.attrs["centre"]), tuple(round(v, 3) for v in got.attrs["centre"])))

    def test_propose_scales_reads_the_group(self):
        self.ws.summarise_sem(self.ids["S"])
        # no image in the tree: the call refuses before the image, but a group that is not there is refused first
        with self.assertRaises(DataError):
            self.ws.propose_scales(self.ids["M"], 1, carearea=CA, group=self.site("M").attrs["groups"][2][0])


class StoredTest(_Tree):
    """Stored refined points are keyed by SRCROW: a set over every row reads over the structure rows and back."""

    def setUp(self):
        did = self.ids["S"]
        self.ws.clear_refined(did, CA)
        self.ws.set_placement(did, CA, Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0), unit_nm="um")

    def test_a_set_over_601_rows_reads_over_the_600(self):
        did = self.ids["S"]
        every = self.site("S")
        got = self.ws.set_refined(did, CA, _result(1, every["SRCROW"].to_numpy()), made_by="old 601")
        self.assertEqual(got.stale, "")
        rp = self.ws.refined_points(did, CA, group=STRUCTURE)
        r = rp.sites[1]
        core = self.site("S", group=STRUCTURE)
        self.assertEqual(r.srcrow.tolist(), core["SRCROW"].tolist())
        self.assertTrue(r.stored.all())
        self.assertEqual((rp.stale, r.stale), ("", ""))
        old = self.ws.refined_points(did, CA).sites[1]                        # every row, as before
        self.assertEqual(len(old.srcrow), 601)
        fr = self.ws.refined_site(did, 1, CA, group=STRUCTURE)
        self.assertEqual((len(fr), fr["SRCROW"].tolist() == core["SRCROW"].tolist(), bool(fr["stored"].all())), (600, True, True))
        self.assertEqual(fr.attrs["stale"], "")

    def test_a_set_over_the_600_reads_over_every_row(self):
        did = self.ids["S"]
        core = self.site("S", group=STRUCTURE)
        self.ws.set_refined(did, CA, _result(1, core["SRCROW"].to_numpy()), made_by="new 600")
        al = self.ws.refined_points(did, CA).sites[1]                         # every row: the average has no point
        self.assertEqual((len(al.srcrow), int(al.stored.sum()), bool(np.isnan(al.refined_px[~al.stored]).all())), (601, 600, True))
        self.assertEqual(self.ws.refined_points(did, CA).stale, "")
        al2 = self.ws.refined_points(did, CA, group=STRUCTURE).sites[1]
        self.assertTrue(al2.stored.all() and len(al2.srcrow) == 600)
        # placed_site(refined=True, group=...) lines its columns up with the same rows
        pl = self.ws.placed_site(did, 1, carearea=CA, image_size=(2000, 2000), group=STRUCTURE, refined=True)
        self.assertEqual((len(pl), int(pl["refined_found"].sum())), (600, 600))
        self.assertIsNone(pl.attrs["refined"]["stale"] or None)

    def test_a_key_outside_the_site_is_still_refused(self):
        with self.assertRaises(DataError):
            self.ws.set_refined(self.ids["S"], CA, _result(1, [10 ** 9, 10 ** 9 + 1]))


class LoneRowsTest(_Tree):
    """W15-data-lone-rows (brief part G): a row or column of one point in a grid whose other rows are full is left out
    on request, ROW / COL numbered on what stays, the paired reads on the same rows."""
    AVG = "SITE_AVG_CD"      # on every row of R: 601 values, a 31st row and a 21st column of one point each

    def test_the_chosen_features_601st_value_is_left_out(self):
        keep = self.site("R", by_feature=self.AVG)
        self.assertEqual((len(keep), int(keep["ROW"].max()), int(keep["COL"].max())), (601, 30, 20))
        self.assertEqual((keep.attrs["lone_note"], keep.attrs["lone_points"]), ("", []))     # the default keeps, says nothing
        got = self.site("R", by_feature=self.AVG, leave_out_lone=True)
        self.assertEqual(len(got), 600)
        self.assertEqual((int(got["ROW"].max()), int(got["COL"].max())), (29, 19))
        self.assertEqual((len(np.unique(got["ROW"])), len(np.unique(got["COL"]))), (30, 20))
        self.assertEqual(got.attrs["dropped"], 1)
        self.assertEqual(got.attrs["lone_note"], "1 position on a row of its own, between rows 14 and 15 and a column of "
                         "its own, between columns 9 and 10: left out.")
        (src, x, y), = got.attrs["lone_points"]
        self.assertAlmostEqual(x, AVG_X, delta=0.01)
        self.assertAlmostEqual(y, AVG_Y, delta=0.01)
        self.assertNotIn(src, got["SRCROW"].tolist())
        # the same rows and the same numbering as the feature whose own grid is 30 x 20
        ref = self.site("R", by_feature="GLR_FSW_L0")
        self.assertEqual(got["SRCROW"].tolist(), ref["SRCROW"].tolist())
        self.assertEqual(got["ROW"].tolist(), ref["ROW"].tolist())
        self.assertEqual(got["COL"].tolist(), ref["COL"].tolist())
        # a group read of the same csv (one group of 31 x 21) gives the same
        grp = self.site("R", group=STRUCTURE, leave_out_lone=True)
        self.assertEqual((len(grp), grp["ROW"].tolist() == ref["ROW"].tolist()), (600, True))
        # nothing else moved: the unflagged read is as it was
        self.assertEqual(self.site("R", by_feature=self.AVG)["ROW"].tolist(), keep["ROW"].tolist())

    def test_a_grid_without_a_lone_row_loses_nothing_and_says_so(self):
        """S: the average is a group of its own (never a row of the structure group): nothing left out."""
        plain = self.site("S", group=STRUCTURE)
        got = self.site("S", group=STRUCTURE, leave_out_lone=True)
        self.assertEqual(got["SRCROW"].tolist(), plain["SRCROW"].tolist())
        self.assertEqual(got["ROW"].tolist(), plain["ROW"].tolist())
        self.assertEqual(got.attrs["lone_note"], "Nothing left out: no row or column of the grid holds a single position.")
        self.assertEqual(got.attrs["lone_points"], [])

    def test_it_needs_one_feature_or_one_group(self):
        with self.assertRaises(DataError):
            self.site("R", leave_out_lone=True)

    def test_the_paired_reads_line_up(self):
        did = self.ids["R"]
        pl = Placement(1000.0, 1000.0, 0.0, "none", 0.0, 0.0)
        self.ws.clear_refined(did, CA)
        self.ws.set_placement(did, CA, pl, unit_nm="um")
        got = self.ws.placed_site(did, 1, carearea=CA, image_size=(2000, 2000), placement=pl, by_feature=self.AVG,
                                  leave_out_lone=True)
        self.assertEqual((len(got), got.attrs["lone_note"][:2]), (600, "1 "))
        pos = self.site("R", by_feature=self.AVG, leave_out_lone=True)
        self.assertEqual(got["SRCROW"].tolist(), pos["SRCROW"].tolist())
        every = self.site("R")
        self.ws.set_refined(did, CA, _result(1, every["SRCROW"].to_numpy()), made_by="old 601")     # stored over 601
        rp = self.ws.refined_points(did, CA, by_feature=self.AVG, leave_out_lone=True)
        self.assertEqual(rp.sites[1].srcrow.tolist(), pos["SRCROW"].tolist())
        self.assertTrue(rp.sites[1].stored.all())
        self.assertEqual(rp.stale, "")
        self.assertEqual(len(self.ws.refined_points(did, CA, by_feature=self.AVG).sites[1].srcrow), 601)     # keep: 601
        fr = self.ws.refined_site(did, 1, CA, by_feature=self.AVG, leave_out_lone=True)
        self.assertEqual((len(fr), fr.attrs["stale"]), (600, ""))
        fl = self.ws.refined_lines_site(did, 1, CA, by_feature=self.AVG, leave_out_lone=True)      # a grid set: empty, no error
        self.assertEqual(len(fl), 0)
        with self.assertRaises(DataError):
            self.ws.propose_scales(did, 1, carearea=CA, leave_out_lone=True)
        print("\n[W15 lone] R: by_feature %s keeps ROW 0..%d (%d rows); left out: ROW 0..%d (%d rows); %s" % (
            self.AVG, int(every["ROW"].max()), len(every), int(pos["ROW"].max()), len(pos), pos.attrs["lone_note"]))


class LoneRuleTest(unittest.TestCase):
    """The rule itself on small grids (no workspace): exactly one point in the typical site, others full."""

    @staticmethod
    def run_rule(points, n_sites=3):
        import types
        from semlab.data import store
        rows = []
        for s in range(n_sites):
            for (r, c) in points:
                rows.append((s, r, c))
        a = np.array(rows, dtype=np.int64)
        book = types.SimpleNamespace(df=pd.DataFrame({"SITE": a[:, 0]}), _lone={})
        keep = np.ones(len(a), dtype=bool)
        return store._lone_cut(book, "t", keep, a[:, 1], a[:, 2]), a

    def test_a_lone_row_and_column(self):
        pts = [(r, c) for r in range(6) for c in range(5) if r != 3 and c != 2]       # rows 0-5 but 3, columns but 2
        pts += [(3, 2)]                                                            # one point on row 3 AND column 2
        # the lone point must have its own row (3) and own column (2): the 5x4 grid's rows hold 4, columns 5
        lone, a = self.run_rule(pts)
        self.assertEqual([x[0] for x in lone.rows], [3])
        self.assertEqual([x[0] for x in lone.cols], [2])
        self.assertEqual(int(lone.drop.sum()), 3)                                  # one a site
        self.assertEqual(int(lone.row[lone.keep].max()), 4)                        # 0..4 on what stays
        self.assertEqual(int(lone.col[lone.keep].max()), 3)

    def test_two_points_on_a_row_are_not_lone(self):
        pts = [(r, c) for r in range(5) for c in range(6)] + [(7, 0), (7, 1)]
        lone, a = self.run_rule(pts)
        self.assertEqual((lone.rows, int(lone.drop.sum())), ([], 0))

    def test_a_sparse_grid_leaves_nothing_out_and_says_so(self):
        lone, a = self.run_rule([(i, i) for i in range(6)])                          # one point on every row and column
        self.assertEqual(int(lone.drop.sum()), 0)
        self.assertTrue(lone.words_none.startswith("Nothing left out: the grid has no full row or column"))
        self.assertTrue(bool(lone.keep.all()))

    def test_the_sentence_places_the_row_in_the_new_numbering(self):
        from semlab.data import store
        pts = [(r, c) for r in range(6) for c in range(5)] + [(6, 9)]                 # lone: below the last row, own column
        lone, a = self.run_rule(pts)
        self.assertEqual(store._lone_words(lone, 1),
                         "1 position on a row of its own, after row 5 and a column of its own, after column 4: left out.")
        self.assertEqual(store._lone_words(lone, 0), "No position of this site is on a row or column of its own.")


if __name__ == "__main__":
    unittest.main()
