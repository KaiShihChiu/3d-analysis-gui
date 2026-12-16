"""The fixture generator on its own terms: deterministic, its truth.json matches its files, the true
alignment of every TEM file is identifiable by plain numpy, the relation is recoverable by RidgeCV, and
the two levels give the measured cells. Nothing here imports semlab."""
import ast
import hashlib
import json
import os
import subprocess
import unittest

import numpy as np
import pandas as pd
from PIL import Image

from tests.e2e import _support as S
from tools.synth import levels, make_fixtures, verify
from tools.synth.generate import sem_rels

MIN_MARGIN = 0.05        # best minus runner-up, pooled centred R2
MAX_WRONG_SERIES = 0.5   # best candidate on another series (acceptance D2)


def tree_digest(root):
    out = {}
    for folder, _, files in os.walk(root):
        for f in files:
            p = os.path.join(folder, f)
            with open(p, "rb") as fh:
                out[S.rel(p, root)] = hashlib.sha1(fh.read()).hexdigest()
    return out


def all_tem(truth):
    files = dict(truth["tem_files"])
    files["awkward/tem_multi_site"] = truth["awkward"]["multi_site"]["tem"]
    files["awkward/two_wafers_tem"] = truth["awkward"]["two_wafers"]["tem"]
    return files


def layout_of(truth, tem_entry):
    sem = sem_rels(tem_entry["sem"], truth["sem_files"])[0]
    if sem in truth["sem_files"]:
        return truth["sem_files"][sem]["layout"]
    return verify.SMALL_LAYOUT


def sem_paths(root, truth, tem_entry):
    return [os.path.join(root, r) for r in sem_rels(tem_entry["sem"], truth["sem_files"])]


class GeneratorTest(unittest.TestCase):

    def test_deterministic_for_a_seed(self):
        root, _ = S.fixture("small")
        again = os.path.join(S.tmpdir(), "small")
        make_fixtures(again, "small", seed=7)
        a, b = tree_digest(root), tree_digest(again)
        self.assertEqual(a, b, "same seed, different bytes")
        other = os.path.join(S.tmpdir(), "small")
        make_fixtures(other, "small", seed=8)
        self.assertNotEqual(a["sem/LOT01.csv"], tree_digest(other)["sem/LOT01.csv"])
        print("\n  deterministic: %d files identical for seed 7; seed 8 differs" % len(a))

    def test_truth_lists_exactly_the_files_written(self):
        for preset in ("small", "real"):
            root, truth = S.fixture(preset)
            on_disk = set(tree_digest(root)) - {"truth.json"}
            self.assertEqual(on_disk, set(truth["files"]), preset)

    def test_sem_counts_match_the_files(self):
        counts = []
        for preset in ("small", "real"):
            root, truth = S.fixture(preset)
            files = dict(truth["sem_files"])
            for relpath, info in sorted(files.items()):
                df = pd.read_csv(os.path.join(root, relpath))
                counts.append("%s %s %d" % (preset, relpath, len(df)))
                self.assertEqual(len(df), info["n_rows"], relpath)
                dies = df[["LOTID", "WAFERID", "XINDEX", "YINDEX"]].drop_duplicates()
                self.assertEqual(len(dies), info["n_dies"])
                # one site per die
                self.assertEqual(len(df[["LOTID", "WAFERID", "SITE"]].drop_duplicates()), info["n_dies"])
                self.assertEqual(len(df[["LOTID", "WAFERID", "XINDEX", "YINDEX", "SITE"]].drop_duplicates()),
                                 info["n_dies"])
                for f in truth["features"]:
                    self.assertEqual(int((df[f] != -999).sum()), info["valid_counts"][f], f)
                valid = (df[truth["features"]] != -999)
                for g in truth["geometry"]["groups"].values():
                    feats = g["features"]
                    mask = valid[feats[0]]
                    self.assertTrue(valid.loc[mask, feats].all(axis=1).all())
                    others = [f for f in truth["features"] if f not in feats]
                    self.assertFalse(valid.loc[mask, others].any(axis=1).any())
                # positions: die pitch plus the designed local position of its RELATIVEID, within the jitter
                pos = truth["geometry"]["layouts"][info["geometry"]]["positions"]
                design = np.array(pos["A"] + pos["B"] + pos["C"])
                p = df["RELATIVEID"].values - 1
                dx = df["WAFERXREL"].values - 10.0 * df["XINDEX"].values - design[p, 0]
                dy = df["WAFERYREL"].values - 12.0 * df["YINDEX"].values - design[p, 1]
                self.assertLess(max(np.abs(dx).max(), np.abs(dy).max()), 0.0051)
                self.assertGreater(np.abs(dx).max(), 0.001, "no jitter")
        print("\n  SEM rows: " + "; ".join(counts))

    def test_real_preset_shape(self):
        root, truth = S.fixture("real")
        f = truth["sem_files"]
        self.assertEqual(f["sem/LOT01_W01.csv"]["grids"]["A"], [30, 20])
        self.assertEqual(f["sem/LOT03_W01.csv"]["grids"]["A"], [28, 20])
        self.assertEqual(f["line/LOT04_W01.csv"]["grids"]["A"], [1, 600])
        self.assertEqual(f["sem/LOT01_W01.csv"]["n_dies"], 25)
        self.assertEqual(f["sem/LOT01_W01.csv"]["valid_counts_le500"]["GLR_FSW_L0"], 25 * 600)
        # one csv is one wafer (W6, D-45): the csv is named LOT_WAFER, holds that pair only, and no pair is
        # in two csv; the former csv's rows are the new csv's together
        self.assertTrue(truth["one_wafer_per_csv"])
        pairs = []
        for rel, info in sorted(f.items()):
            self.assertEqual(len(info["wafers"]), 1, rel)
            lot, wafer = info["wafers"][0]
            self.assertEqual(os.path.basename(rel), "%s_%s.csv" % (lot, wafer))
            self.assertEqual(truth["csv"][info["name"]]["path"], rel)
            pairs.append((lot, wafer))
        self.assertEqual(len(set(pairs)), len(pairs), "a lot and wafer in two csv")
        self.assertEqual(truth["collection"]["dataset"]["wafers"], sorted(n for n, c in truth["csv"].items() if c["path"].startswith("sem/")))
        self.assertEqual(sorted(r for e in truth["former"].values() for r in e["files"]), sorted(f))
        self.assertEqual({k: len(v["files"]) for k, v in truth["former"].items()},
                         {"LOT01_grid": 2, "LOT02_grid": 2, "LOT03_fewer_rows": 1, "LOT01_line": 2})
        # every TEM file finds its csv: by lot and wafer (each in one csv), by its Dataset column, or by the
        # csv it is assigned to (one file per csv, D-46)
        for name, e in truth["tem_files"].items():
            got = verify.read_tem(os.path.join(root, e["path"]), e, e["default_lot"], e["default_wafer"])
            homes = {(i["lot"], i["wafer"]) for i in truth["csv"].values()}
            self.assertTrue(all(k[:2] in homes for k in got), name)
            self.assertEqual(sum(e["matched_dies_by_csv"].values()), e["n_dies"], name)
        by = truth["tem_files"]["grid_row_by_csv"]
        self.assertEqual(by["dataset_column"], "Dataset")
        self.assertFalse(by["has_lot_wafer"])
        head = pd.read_csv(os.path.join(root, by["path"]), nrows=1)
        self.assertEqual(list(head.columns[:2]), ["Dataset", "die"])
        self.assertEqual(by["matched_dies_by_csv"], {"LOT01_W01": 12, "LOT01_W02": 12, "LOT02_W01": 12,
                                                     "LOT02_W02": 12})
        for stem in by["matched_dies_by_csv"]:
            pc = truth["tem_files"]["per_csv/%s_tem" % stem]
            self.assertEqual((pc["csv"], pc["n_dies"], pc["has_lot_wafer"]), (stem, 12, False))
            self.assertEqual(pc["path"], "tem/per_csv/%s_tem.csv" % stem)
        # the shape of before is one small csv of awkward/
        tw = truth["awkward"]["two_wafers"]
        two = pd.read_csv(os.path.join(root, tw["path"]))
        self.assertEqual(sorted(map(list, two[["LOTID", "WAFERID"]].drop_duplicates().values)), tw["wafers"])
        self.assertEqual(len(two), tw["n_rows"])
        self.assertEqual(tw["wafer_names"], ["two_wafers:W01", "two_wafers:W02"])
        self.assertEqual(tw["n_tem_dies"], 24)
        self.assertTrue(tw["tem"]["check"]["best_is_expected"])
        print("\n  real: %d csv of one wafer each (%s); former %s; grid_row_by_csv %s; awkward/two_wafers %d rows, "
              "wafers %s, TEM %d dies" % (len(f), ", ".join(sorted(truth["csv"])),
                                          {k: [os.path.basename(r) for r in v["files"]]
                                           for k, v in sorted(truth["former"].items())},
                                          by["matched_dies_by_csv"], tw["n_rows"], tw["wafer_names"],
                                          tw["n_tem_dies"]), end="")
        self.assertTrue(truth["geometry"]["lofo_equals_lodo"])
        self.assertEqual(truth["tem_files"]["line_full"]["n_values"], 30000)
        self.assertEqual(truth["tem_files"]["grid_row_2dies"]["n_values"], 40)
        self.assertEqual(truth["tem_files"]["grid_row_2dies"]["n_dies"], 2)
        self.assertEqual(truth["tem_files"]["grid_row_full"]["n_values"], 480)
        self.assertEqual(truth["project"]["group_a"]["spec"], truth["tem_files"]["grid_row"]["expected"])

    def test_tem_counts_match_the_files(self):
        for preset in ("small", "real"):
            root, truth = S.fixture(preset)
            for name, info in all_tem(truth).items():
                tem = verify.read_tem(os.path.join(root, info["path"]), info, info["default_lot"],
                                      info["default_wafer"])
                self.assertEqual(sum(int(np.isfinite(v).sum()) for v in tem.values()), info["n_values"], name)
                self.assertEqual(len(tem), info["n_dies"], name)
                self.assertEqual(len({k[:2] for k in tem}), info["n_wafers"], name)
                self.assertEqual(len(next(iter(tem.values()))), info["n_structures"], name)
        _, truth = S.fixture("small")
        fwd = truth["tem_files"]["tem_forward"]
        n_tem_dies = len(truth["geometry"]["tem_dies"]) * len(truth["wafers"])
        self.assertEqual(fwd["n_dies"], n_tem_dies + 1)
        self.assertEqual(fwd["n_values"], 6 * (n_tem_dies + 1) - 2)
        self.assertEqual(fwd["model_rows_with_sem"], fwd["n_values"] - 6)

    def test_images_match_the_truth(self):
        for preset, n in (("small", 120), ("real", 250)):
            root, truth = S.fixture(preset)
            im = truth["images"]
            self.assertEqual(im["n_images"], n)
            self.assertEqual(len({(f["LOTID"], f["WAFERID"], f["SITE"]) for f in im["files"]}), n // 5)
            for f in im["files"][:5]:
                with Image.open(os.path.join(root, f["path"])) as img:
                    self.assertEqual(img.size, (im["size"], im["size"]))
                    self.assertEqual(img.mode, "L" if im["bits"] == 8 else "I;16")
            internal = [f for f in im["files"] if f["channel"] == "internal"][0]
            with Image.open(os.path.join(root, internal["path"])) as img:
                a = np.array(img).astype(float)
            self.assertGreater(a[-im["data_bar_rows"]:, -4:].mean(), 0.95 * a.max(), "data bar missing")

    def test_awkward_cases_are_written(self):
        root, truth = S.fixture("small")
        aw = truth["awkward"]
        with open(os.path.join(root, aw["mixed_case"]["path"]), encoding="utf-8") as fh:
            header = fh.readline()
        self.assertIn(";", header)
        self.assertIn(" xindex ", header)
        df = pd.read_csv(os.path.join(root, aw["bad_rows"]["path"]), dtype=str, keep_default_na=False)
        self.assertEqual(int((df["XINDEX"] == "").sum()), len(aw["bad_rows"]["empty_xindex_rows"]))
        self.assertEqual(int((df["GLR_FSW_L0"] == "ERR").sum()), len(aw["bad_rows"]["text_rows"]))
        dead = pd.read_csv(os.path.join(root, aw["all_missing_feature"]["path"]))
        self.assertTrue((dead["GLR_DEAD_L0"] == -999).all())
        rel = pd.read_csv(os.path.join(root, aw["die_relative"]["path"]))
        self.assertLess(rel["WAFERXREL"].max(), 10.0)
        self.assertEqual(len(pd.read_csv(os.path.join(root, aw["empty"]["path"]))), 0)
        with open(os.path.join(root, aw["not_sem"]["path"]), encoding="utf-8") as fh:
            self.assertIn("2.50", fh.read())
        ms = pd.read_csv(os.path.join(root, aw["multi_site"]["path"]))
        per_die = ms.groupby(["XINDEX", "YINDEX"])["SITE"].nunique()
        self.assertTrue((per_die == 2).all())
        self.assertEqual(aw["multi_site"]["n_lofo_groups"], 2 * aw["multi_site"]["n_lodo_groups"])

    def test_generator_imports_nothing_of_semlab(self):
        folder = os.path.join(S.ROOT, "tools", "synth")
        for f in os.listdir(folder):
            if f.endswith(".py"):
                with open(os.path.join(folder, f), encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                for node in ast.walk(tree):
                    names = []
                    if isinstance(node, ast.Import):
                        names = [a.name for a in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        names = [node.module]
                    for n in names:
                        self.assertFalse(n.split(".")[0] == "semlab", "%s imports %s" % (f, n))


class IdentifiabilityTest(unittest.TestCase):
    """For each TEM file, from the files on disk and plain numpy: the true alignment has the highest
    pooled, per-die centred R2 on GLR_FSW_L0 (LE500), with a clear margin over the runner-up."""

    def check_preset(self, preset):
        root, truth = S.fixture(preset)
        cache = {}
        print("\n  %s: file                    expected                      best R2  runner-up  margin  "
              "wrong-series  dies agreeing  candidates" % preset)
        for name, info in sorted(all_tem(truth).items()):
            aw = name.startswith("awkward/")
            paths = tuple(sem_paths(root, truth, info)) if not aw else (os.path.join(root, info["sem"]),)
            layout = layout_of(truth, info) if not aw else verify.SMALL_LAYOUT
            if paths not in cache:
                cache[paths] = verify.group_a_cells(verify.read_sem(list(paths)), "GLR_FSW_L0", "LE500", layout)
            tem = verify.read_tem(os.path.join(root, info["path"]), info, info["default_lot"],
                                  info["default_wafer"])
            got = verify.check_tem(cache[paths], tem, info["expected"])
            with self.subTest(preset=preset, file=name):
                self.assertTrue(got["best_is_expected"], "%s: best is %s" % (name, got.get("best_spec")))
                self.assertAlmostEqual(got["best_r2"], info["check"]["best_r2"], delta=2e-3)
                self.assertGreater(got["best_r2"], 0.8)
                e = info["expected"]
                if e["kind"] == "die":
                    print("  %-24s one value per die              %.3f" % (name, got["best_r2"]))
                    continue
                self.assertGreaterEqual(got["margin"], MIN_MARGIN, "runner-up %s" % got["runner_up_spec"])
                if got["best_wrong_series_r2"] is not None:
                    self.assertLess(got["best_wrong_series_r2"], MAX_WRONG_SERIES)
                print("  %-24s %s %2d %-8s offset %+4d   %.3f    %.3f      %.3f   %-12s  %3d/%-3d       %d" % (
                    name, e["axis"], e["index"], "reversed" if e["reverse"] else "forward", e["offset"],
                    got["best_r2"], got["runner_up_r2"], got["margin"],
                    "-" if got["best_wrong_series_r2"] is None else "%.3f" % got["best_wrong_series_r2"],
                    got["per_die_agree"], got["per_die_n"], got["n_candidates"]))
        return truth

    def test_small(self):
        truth = self.check_preset("small")
        for wafer, (agree, n) in truth["tem_files"]["tem_forward"]["check"]["per_die_agree_by_wafer"].items():
            self.assertGreaterEqual(agree, 10, wafer)

    def test_real(self):
        truth = self.check_preset("real")
        for wafer, (agree, n) in truth["tem_files"]["grid_row"]["check"]["per_die_agree_by_wafer"].items():
            self.assertGreaterEqual(agree, 10, wafer)

    def test_noiseless_profiles(self):
        """The rule of data-formats.md: the worst wrong window of the bare profile, every TEM length."""
        for preset in ("small", "real"):
            _, truth = S.fixture(preset)
            pc = truth["geometry"]["profile_check"]
            print("\n  %s noiseless worst wrong window: %s" % (preset, json.dumps(pc, sort_keys=True)))
            for part in (pc.values() if preset == "real" else [pc]):
                for v in part["worst_wrong_noiseless"].values():
                    ok, worst = (v if isinstance(v, list) else (True, v))
                    self.assertTrue(ok)
                    self.assertLess(worst, 0.5)

    def test_project_reuse_truth(self):
        """LOT02 (LOT02_W01 and LOT02_W02, each alone and together) inherits the project's row 7 with R2
        above 0.8; on LOT03_W01 the inherited row scores below 0.5 and its own search finds row 5; the line
        csv (LOT04) have no row 7."""
        root, truth = S.fixture("real")
        spec = truth["project"]["group_a"]["spec"]
        f = truth["sem_files"]
        cases = [(r, [r], f[r], 0.8, 1.0) for r in ("sem/LOT02_W01.csv", "sem/LOT02_W02.csv")]
        cases += [("LOT02_grid", truth["former"]["LOT02_grid"]["files"], truth["former"]["LOT02_grid"], 0.8, 1.0),
                  ("sem/LOT03_W01.csv", ["sem/LOT03_W01.csv"], f["sem/LOT03_W01.csv"], -1.0, 0.5)]
        for what, rels, info, lo, hi in cases:
            e = truth["tem_files"][os.path.basename(info["inherit_tem"])[:-4]]
            cells = verify.group_a_cells(verify.read_sem([os.path.join(root, r) for r in rels]), "GLR_FSW_L0",
                                         "LE500", f[rels[0]]["layout"])
            r2 = verify.spec_r2(cells, verify.read_tem(os.path.join(root, e["path"]), e), spec)
            print("\n  %s inherits %s: R2 %.3f (own best %s R2 %.3f)" % (what, spec, r2, info["own_best"],
                                                                         info["own_best_r2"]), end="")
            self.assertTrue(lo < r2 < hi)
            self.assertAlmostEqual(r2, info["inherited_r2"], delta=1e-3)
        self.assertEqual(f["sem/LOT03_W01.csv"]["own_best"]["index"], 5)
        self.assertFalse(f["line/LOT04_W01.csv"]["inherits"])
        self.assertFalse(truth["former"]["LOT01_line"]["inherits"])

    def test_levels_measured(self):
        root, truth = S.fixture("real")
        lv = truth["tem_files"]["grid_row_full"]
        rels = sem_rels(lv["sem"], truth["sem_files"])
        info = truth["sem_files"][rels[0]]
        sem = verify.read_sem([os.path.join(root, r) for r in rels])
        cells = levels.four_cells(sem, verify.read_tem(os.path.join(root, lv["path"]), lv), lv["expected"],
                                  info["layout"], truth["features"], truth["geometry"]["groups"]["A"]["features"])
        print("\n  levels on grid_row_full, LODO, numpy + RidgeCV: %s; ranges %s" % (cells, lv["levels"]))
        for k in ("str_str", "str_die", "die_die", "die_str"):
            self.assertAlmostEqual(cells[k], lv["levels_measured"][k], delta=1e-3)
            self.assertTrue(lv["levels"][k][0] < cells[k] < lv["levels"][k][1])
        self.assertGreater(cells["str_str"], cells["die_str"])
        self.assertGreater(cells["die_die"], 0.6)
        self.assertEqual(cells["n_dies_with_tem"], 24)

    def test_ridgecv_recovers_the_relation(self):
        from sklearn.linear_model import RidgeCV
        from sklearn.model_selection import GroupKFold, cross_val_predict
        # small: the two features of the relation; real: all of group A (its die-wide TEM offset is carried
        # by GLR_HGT_L0 only weakly per structure, so the bar is the spec's 0.8 there)
        two = ("GLR_FSW_L0", "GLR_BSW_L0")
        for preset, name, feats, bar in (("small", "tem_forward", two, 0.9),
                                         ("real", "grid_row", tuple(S.fixture("real")[1]["geometry"]["groups"]
                                                                    ["A"]["features"]), 0.8)):
            root, truth = S.fixture(preset)
            info = truth["tem_files"][name]
            sem = verify.read_sem(sem_paths(root, truth, info))
            tem = verify.read_tem(os.path.join(root, info["path"]), info)
            X, y, groups = verify.true_pairs(sem, tem, info["expected"], features=feats,
                                             layout=layout_of(truth, info))
            self.assertEqual(len(y), info["model_rows_with_sem"])
            pred = cross_val_predict(RidgeCV(alphas=np.logspace(-3, 3, 13)), X, y, groups=groups,
                                     cv=GroupKFold(5))
            r2 = 1.0 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum()
            corr = np.corrcoef(X[:, 0], X[:, 1])[0, 1]
            print("\n  %s %s: RidgeCV on %d features, true pairs, 5 die-group folds: "
                  "out-of-fold R2 %.4f over %d pairs; corr(FSW, BSW) %.4f" % (preset, name, len(feats), r2, len(y), corr), end="")
            self.assertGreater(r2, bar)
            self.assertLess(abs(corr), 0.98, "the model's pruning (corr_prune 0.98) would drop one of them")


class PerWaferFixtureTest(unittest.TestCase):
    """The `per_wafer` preset (decision D-25) on its own terms, by plain numpy (rule R-3): every TEM file
    against its wafer in both care areas, and pooled; the noiseless worst wrong window of every profile."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = S.fixture("per_wafer")

    def test_shape_and_spellings(self):
        t = self.truth
        self.assertEqual(len(t["sem_files"]), 8)
        self.assertEqual(len({w.split("|")[0] for w in t["wafer_order"]}), 3)
        self.assertEqual(sorted(e["n_tem_dies"] for e in t["wafers"].values()), [0, 0, 1, 2, 2, 3, 5, 8])
        self.assertEqual(t["n_tem_dies"], 21)
        self.assertEqual(t["n_dies_without_tem"], 379)
        no_cols = [n for n, e in t["tem_files"].items() if not e["has_lot_wafer"]]
        self.assertEqual(len(no_cols), 2)
        spellings = set()
        for rel, e in sorted(t["sem_files"].items()):
            raw = pd.read_csv(os.path.join(self.root, rel), dtype=str, keep_default_na=False, usecols=["CAREAREA"])
            seen = set(raw["CAREAREA"])
            self.assertEqual(seen, set(e["carearea_spelling"].values()), rel)
            self.assertEqual(len(raw), e["n_rows"])
            spellings |= seen
        self.assertEqual(spellings, {s for v in t["spellings"].values() for s in v})
        for key in t["unseen_wafers"]:
            self.assertEqual(len(t["wafers"][key]["truth_by_col"]), 50)

    def test_every_wafer_and_carearea_identifiable(self):
        t = self.truth
        for name, c in sorted(t["checks"].items()):
            with self.subTest(check=name):
                self.assertTrue(c["best_is_expected"], "%s: best %s" % (name, c["best_spec"]))
                self.assertGreater(c["margin"], 0.2)
                if name.startswith("pooled"):
                    self.assertEqual(c["per_die_agree"], 16)        # the shifted wafer's 5 dies disagree
                else:
                    self.assertGreater(c["best_r2"], 0.9)
                    self.assertEqual(c["per_die_agree"], c["per_die_n"])
        worst = t["geometry"]["profile_check"]["worst_wrong_noiseless"]
        print("\n  per_wafer: worst wrong window (noiseless) %s; pooled true R2 500 %.3f, 1000 %.3f" % (
            worst, t["checks"]["pooled@500"]["best_r2"], t["checks"]["pooled@1000"]["best_r2"]), end="")
        for name, (first, r2) in worst.items():
            self.assertTrue(first, name)
            self.assertLess(r2, 0.6, name)

    def test_tem_follows_the_true_model_and_the_main_feature(self):
        """TEM minus the true model, at the true cells, is the noise; the main feature has the highest
        centred r2 against TEM."""
        t = self.truth
        m = t["model"]
        resid = []
        for key, e in sorted(t["wafers"].items()):
            if not e["tem_file"]:
                continue
            lot, wafer = key.split("|")
            sem = pd.read_csv(os.path.join(self.root, e["sem"]))
            sem = sem[sem["CAREAREA"].astype(float) == 500.0]
            layout = t["geometry"]["layouts"]["500"]
            cells = {f: verify.group_a_cells(sem.assign(CAREAREA="500"), f, "500", layout)
                     for f in ("GLR_FSW_L0", "GLR_BSW_L0")}
            site = sem[sem["SITE_AVG_CD"] != -999].set_index(["XINDEX", "YINDEX"])["SITE_AVG_CD"]
            info = t["tem_files"][key.replace("|", "_")]
            tem = verify.read_tem(os.path.join(self.root, info["path"]), info, lot, wafer)
            sp = e["series"]["500"]
            for k, v in tem.items():
                fsw = verify.series_values(cells["GLR_FSW_L0"][k], sp, len(v))
                bsw = verify.series_values(cells["GLR_BSW_L0"][k], sp, len(v))
                pred = (m["intercept"] + m["coefficients"]["GLR_FSW_L0"] * fsw + m["coefficients"]["GLR_BSW_L0"] * bsw
                        + m["coefficients"]["SITE_AVG_CD"] * site.loc[(k[2], k[3])])
                resid.extend(v - pred)
        resid = np.asarray(resid)
        print("\n  TEM minus the true model: sd %.3f (noise %.2f), mean %.3f over %d values" % (
            resid.std(), m["noise"], resid.mean(), len(resid)), end="")
        self.assertEqual(len(resid), 21 * 16)
        self.assertLess(abs(resid.std() - m["noise"]), 0.05)
        self.assertLess(abs(resid.mean()), 0.06)
        r2 = t["main_feature_r2"]
        self.assertEqual(max(r2, key=r2.get), t["main_feature"])


class PerWaferEdgeFixtureTest(unittest.TestCase):
    """The `per_wafer_edge` preset by plain pandas: per_wafer's numbers unchanged, and each edge written as
    truth.json says (E22-E24)."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = S.fixture("per_wafer_edge")
        cls.proot, cls.ptruth = S.fixture("per_wafer")

    def test_per_wafers_data_unchanged_and_the_edges_as_recorded(self):
        t, e = self.truth, self.truth["edge"]
        for k in ("checks", "model", "wafers", "tem_files"):
            self.assertEqual(json.dumps(t[k], sort_keys=True), json.dumps(self.ptruth[k], sort_keys=True), k)
        for rel, info in sorted(t["sem_files"].items()):
            key = "|".join(info["wafers"][0])
            raw = pd.read_csv(os.path.join(self.root, rel), dtype=str, keep_default_na=False)
            base = pd.read_csv(os.path.join(self.proot, rel), dtype=str, keep_default_na=False)
            with self.subTest(csv=rel):
                self.assertEqual(len(raw), info["n_rows"])
                cols = list(base.columns)
                at = cols.index("NOTE") + 1
                self.assertEqual(list(raw.columns), cols[:at] + ["LAYER_CODE", "STAMP", "OPERATOR"] + cols[at:])
                ops = raw["OPERATOR"].str.fullmatch(r"\d+")
                self.assertEqual(int(ops.sum()), e["columns"]["OPERATOR"]["numeric_rows"])
                self.assertTrue(ops.iloc[:e["columns"]["OPERATOR"]["numeric_rows"]].all())
                self.assertEqual(set(raw["LAYER_CODE"]), set(e["columns"]["LAYER_CODE"]["codes"]))
                err = np.flatnonzero((raw[e["err_feature"]] == "ERR").to_numpy())
                w = e["wafers"].get(key, {})
                self.assertEqual(list(err), w["err"]["data_rows"] if "err" in w else [])
                # every row of per_wafer is there with the same cells, except the ERR cells
                keyc = ["XINDEX", "YINDEX", "RELATIVEID", "CAREAREA"]
                m = raw.merge(base, on=keyc, how="right", suffixes=("", "_b"), indicator=True)
                gone = int((m["_merge"] == "right_only").sum())
                want_gone = w.get("missing_row", {}).get("n_rows_dropped", 0)
                self.assertEqual(gone, want_gone)
                m = m[m["_merge"] == "both"]
                for c in cols:
                    if c in keyc:
                        continue
                    diff = int((m[c] != m[c + "_b"]).sum())
                    self.assertEqual(diff, len(err) if c == e["err_feature"] else 0, c)
                extra = len(raw) - (len(base) - want_gone)
                self.assertEqual(extra, w.get("extra_rows", {}).get("n_per_die", 0) * 50)
        print("\n  per_wafer_edge: per_wafer's cells unchanged; ERR rows %s; %d extra rows in %s; %d rows "
              "without the TEM row in %s" % (e["wafers"][e["err_wafer"]]["err"]["data_rows"],
                                             e["wafers"][e["extra_rows_wafer"]]["extra_rows"]["n_per_die"] * 50,
                                             e["extra_rows_wafer"],
                                             e["wafers"][e["missing_row_wafer"]]["missing_row"]["n_rows_dropped"],
                                             e["missing_row_wafer"]), end="")


class ByDatasetFixtureTest(unittest.TestCase):
    """The `by_dataset` preset (decisions D-41 to D-46, E-332) by plain pandas and numpy (rules R-3, R-114):
    every csv says the same lot and wafer, the three TEM files hold the same values, the counts of truth.json
    are the files', every csv and the pooled set identify the planted alignment, and the relation is
    recovered one csv out."""

    @classmethod
    def setUpClass(cls):
        cls.root, cls.truth = S.fixture("by_dataset")

    def read_tem(self, rel, **kw):
        return pd.read_csv(os.path.join(self.root, rel), dtype=str, keep_default_na=False, **kw)

    def test_files_size_and_the_cells_that_do_not_tell_the_csv_apart(self):
        t = self.truth
        on_disk = set(tree_digest(self.root)) - {"truth.json"}
        self.assertEqual(on_disk, set(t["files"]))
        size = sum(os.path.getsize(os.path.join(self.root, r)) for r in on_disk)
        self.assertLess(size, 15e6)
        self.assertEqual(len(t["sem_files"]), t["n_csv"])
        names = []
        for rel, e in sorted(t["sem_files"].items()):
            raw = pd.read_csv(os.path.join(self.root, rel), dtype=str, keep_default_na=False)
            names.append(os.path.basename(rel)[:-4])
            with self.subTest(csv=rel):
                self.assertEqual(len(raw), e["n_rows"])
                self.assertEqual(set(zip(raw["LOTID"], raw["WAFERID"])), {(t["lot"], t["wafer"])})
                self.assertEqual(len(raw[["XINDEX", "YINDEX"]].drop_duplicates()), e["n_dies"])
                self.assertEqual(e["n_dies"], t["geometry"]["n_dies_per_wafer"])
                self.assertEqual(set(raw["TOOL"]), {e["tool"]})
                for r, by in e["n_rows_by_recipe_carearea"].items():
                    for ca, n in by.items():
                        self.assertEqual(int(((raw["RECIPE"] == r) & (raw["CAREAREA"] == ca)).sum()), n, (r, ca))
                self.assertEqual(list(raw.columns[-len(t["features"]):]), t["features"])
        self.assertEqual(names, t["csv_names"])
        self.assertEqual(len({e["tool"] for e in t["sem_files"].values()}), t["n_csv"])
        for rel, e in sorted(t["dup"].items()):
            raw = pd.read_csv(os.path.join(self.root, rel), dtype=str, keep_default_na=False)
            self.assertEqual(os.path.basename(rel), "SAME.csv")
            self.assertEqual(len(raw), e["n_rows"])
        self.assertEqual(len({os.path.dirname(r) for r in t["dup"]}), 2)
        print("\n  by_dataset: %d csv all %s/%s, %.1f MB in all; rows by RECIPE and care area %s" % (
            t["n_csv"], t["lot"], t["wafer"], size / 1e6, t["n_rows_by_recipe_carearea"]), end="")

    def test_the_three_tem_files_hold_the_same_values(self):
        t = self.truth
        tf = t["tem_files"]
        structs = tf["with_dataset"]["structures"]
        wd = self.read_tem(tf["with_dataset"]["path"])
        self.assertEqual(list(wd.columns[:4]), ["Dataset", "LOTID", "WAFERID", "die"])
        spell = tf["with_dataset"]["spelling"]
        back = {v: k for k, v in spell.items()}
        lw = self.read_tem(tf["lot_wafer"]["path"])
        self.assertEqual(list(lw.columns[:3]), ["LOTID", "WAFERID", "die"])
        self.assertEqual(len(lw), tf["lot_wafer"]["n_rows_in_file"])
        self.assertEqual(lw["die"].nunique(), tf["lot_wafer"]["n_distinct_dies"])
        self.assertEqual(int((lw["die"].value_counts() > 1).sum()), tf["lot_wafer"]["n_dies_listed_twice_or_more"])
        unknown = wd[wd["Dataset"] == tf["with_dataset"]["unknown_csv"]]
        self.assertEqual(sorted(verify.die_from_label(d) for d in unknown["die"]),
                         sorted(tuple(d) for d in tf["with_dataset"]["unknown_dies"]))
        self.assertEqual(len(unknown) * len(structs), tf["with_dataset"]["unknown_values"])
        known = wd[wd["Dataset"] != tf["with_dataset"]["unknown_csv"]].reset_index(drop=True)
        self.assertEqual(len(known), len(lw))
        self.assertTrue((known[structs].to_numpy() == lw[structs].to_numpy()).all())
        n = 0
        for name in t["csv_names"]:
            e = tf["per_csv/%s_tem" % name]
            pc = self.read_tem(e["path"])
            with self.subTest(csv=name):
                self.assertEqual(list(pc.columns), ["die"] + structs)
                mine = known[known["Dataset"].map(lambda s: back.get(s, s)) == name].reset_index(drop=True)
                self.assertEqual(len(pc), tf["with_dataset"]["matched_dies_by_csv"][name])
                self.assertEqual(len(pc) * len(structs), e["n_values"])
                self.assertEqual([verify.die_from_label(d) for d in pc["die"]],
                                 [verify.die_from_label(d) for d in mine["die"]])
                self.assertEqual([list(d) for d in map(verify.die_from_label, pc["die"])], e["dies"])
                self.assertTrue((pc[structs].to_numpy() == mine[structs].to_numpy()).all())
                n += len(pc)
        self.assertEqual(n * len(structs), t["n_tem_values"])
        print("\n  TEM: %d dies over %d csv, written with a Dataset column (+%d dies naming %s), per csv, and by "
              "lot and wafer (%d distinct dies, %d listed by several csv)" % (
                  n, t["n_csv"], len(unknown), tf["with_dataset"]["unknown_csv"], tf["lot_wafer"]["n_distinct_dies"],
                  tf["lot_wafer"]["n_dies_listed_twice_or_more"]), end="")

    def test_every_csv_and_the_pooled_set_identify_the_planted_alignment(self):
        t = self.truth
        for name, c in sorted(t["checks"].items()):
            with self.subTest(check=name):
                self.assertTrue(c["best_is_expected"], "%s: best %s" % (name, c["best_spec"]))
                self.assertEqual(c["best_spec"], t["alignment"][name.split("@")[1]])
                self.assertGreater(c["margin"], 0.3)
                self.assertGreater(c["best_r2"], 0.9)
                self.assertEqual(c["per_die_agree"], c["per_die_n"])
                if name.startswith("pooled"):
                    self.assertEqual(c["per_die_n"], t["n_tem_dies"])
                    self.assertEqual(c["rows_only_best_spec"], c["best_spec"])
                    self.assertEqual(c["rows_only_best_r2"], c["best_r2"])
                    self.assertLess(c["cols_only_best_r2"], 0.5)
        worst = t["geometry"]["profile_check"]["worst_wrong_noiseless"]
        for name, (first, r2) in worst.items():
            self.assertTrue(first, name)
            self.assertLess(r2, 0.6, name)
        print("\n  by_dataset: pooled true R2 500 %.3f (best wrong series %.3f), 1000 %.3f (%.3f); per csv "
              "%.3f..%.3f; worst wrong window (noiseless) %s" % (
                  t["checks"]["pooled@500"]["best_r2"], t["checks"]["pooled@500"]["best_wrong_series_r2"],
                  t["checks"]["pooled@1000"]["best_r2"], t["checks"]["pooled@1000"]["best_wrong_series_r2"],
                  min(c["best_r2"] for k, c in t["checks"].items() if not k.startswith("pooled")),
                  max(c["best_r2"] for k, c in t["checks"].items() if not k.startswith("pooled")), worst), end="")

    def test_relation_recovered_one_csv_out_and_lofo_sites_shared(self):
        t = self.truth
        mc = t["model_check"]
        self.assertGreater(mc["r2"], 0.95)
        self.assertEqual(mc["n_rows"], t["n_tem_values"])
        self.assertEqual(max(mc["rmse_by_csv"], key=mc["rmse_by_csv"].get), t["model"]["different_csv"])
        self.assertTrue(t["shared_sites"], "no site number has TEM in two csv: LOFO per csv would not bite")
        self.assertEqual(t["lofo"]["groups_per_csv"], t["n_tem_dies"])
        self.assertLess(t["lofo"]["groups_by_site_number"], t["n_tem_dies"])
        for name in t["csv_names"]:
            e = t["sem_files"]["sem/%s.csv" % name]
            self.assertEqual(set(e["tem_recipes"]), {"A", "B"}, name)
        print("\n  one csv out (OLS, 3 true features): R2 %.4f, RMSE %.3f (noise %.2f), worst csv %s; sites with TEM "
              "in several csv %s" % (mc["r2"], mc["rmse"], t["model"]["noise"], t["model"]["different_csv"],
                                     t["shared_sites"]), end="")


class CommandLineTest(unittest.TestCase):

    def test_large_preset_under_60_s(self):
        out = os.path.join(S.tmpdir(), "large")
        r, dt, base = S.timed(subprocess.run,
                              [S.PY, "-B", "-m", "tools.synth.make_fixtures", "--out", out, "--preset", "large"],
                              cwd=S.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              universal_newlines=True, timeout=300, **S.background_kwargs())
        self.assertEqual(r.returncode, 0, r.stdout)
        with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
            truth = json.load(fh)
        rows = {}
        for f in truth["sem_files"]:
            with open(os.path.join(out, f), "rb") as fh:
                rows[f] = sum(1 for _ in fh) - 1
            self.assertEqual(rows[f], truth["sem_files"][f]["n_rows"])
        print("\n  large preset: %.1f s; SEM csv rows %s" % (dt, rows))
        self.assertGreaterEqual(max(rows.values()), 200000)
        for name, info in truth["tem_files"].items():
            self.assertTrue(info["check"]["best_is_expected"], name)
        S.check_budget(self, dt, 60.0, "large preset generated", base)     # E-38: last, quiet machine only

    def test_script_path_works_too(self):
        out = os.path.join(S.tmpdir(), "cli")
        r = subprocess.run([S.PY, "-B", os.path.join("tools", "synth", "make_fixtures.py"), "--out", out,
                            "--preset", "small", "--seed", "3"], cwd=S.ROOT, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, universal_newlines=True, timeout=120, **S.background_kwargs())
        self.assertEqual(r.returncode, 0, r.stdout)
        with open(os.path.join(out, "truth.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["seed"], 3)


if __name__ == "__main__":
    unittest.main()
