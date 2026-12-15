"""Categorical key columns (W3-ml-observed). The collection frame of semlab.data holds LOTID, WAFERID,
SOURCE and CAREAREA as pandas categoricals, and on pandas 2.0.3 a groupby on categorical keys without
observed=True returns every product of the categories (a wafer that has no row). Every result here is
computed twice, on plain text keys and on the same keys as categoricals carrying unused categories in an
order unlike the rows', and must be the same: folds, metrics to 1e-12, per-wafer tables, the wafer
curve, the permutation null, the cross-level score, the image site table. No fold, group, wafer or
curve row may name an unused category."""
import unittest

import numpy as np
import pandas as pd

from semlab.ml import (SelectionConfig, ValidationConfig, permutation_test, predict_report, prepare_xy,
                       run_validation, wafer_curve)
from semlab.ml.imgfeat import site_feature_table
from tests.ml.frames import die_frame_of, wafers_features, wafers_frame

TOL = 1e-12
GHOST_LOT, GHOST_WAFER, GHOST_SITE = "L999", "W99", 99


def _cat(s, extra, reverse=True):
    """s as a categorical whose categories are its values plus `extra`, in reverse order."""
    cats = list(pd.unique(s)) + list(extra)
    cats = sorted(cats, key=str, reverse=reverse)
    return pd.Series(pd.Categorical(s, categories=cats), index=s.index, name=s.name)


def _categorical(df, site=False, xy_float=False):
    out = df.copy()
    out["LOTID"] = _cat(df["LOTID"], [GHOST_LOT])
    out["WAFERID"] = _cat(df["WAFERID"], [GHOST_WAFER])
    out["SOURCE"] = pd.Categorical(["a.csv"] * len(df), categories=["z.csv", "a.csv"])
    out["CAREAREA"] = pd.Categorical(["CA1"] * len(df), categories=["CA9", "CA1"])
    if "STRUCTURE" in df.columns:
        out["STRUCTURE"] = _cat(df["STRUCTURE"], ["T999"])
    if site:
        out["SITE"] = _cat(df["SITE"], [GHOST_SITE])
    if xy_float:
        for c in ("XINDEX", "YINDEX"):
            out[c] = pd.Series(pd.Categorical(df[c].astype(float)), index=df.index)
    return out


def _plain(df):
    out = df.copy()
    out["SOURCE"] = "a.csv"
    out["CAREAREA"] = "CA1"
    return out


def _no_ghost(test, values, what):
    for v in values:
        s = str(v)
        test.assertNotIn(GHOST_WAFER, s, "%s names the unused wafer: %r" % (what, s))
        test.assertNotIn(GHOST_LOT, s, "%s names the unused lot: %r" % (what, s))


def _frames_equal(test, a, b, what):
    try:
        pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True), check_exact=False,
                                      rtol=TOL, atol=TOL, check_dtype=False, check_categorical=False)
    except AssertionError as e:
        test.fail("%s differs between text and categorical keys: %s" % (what, e))


def _same_result(test, a, b, what):
    test.assertEqual(a.n_groups, b.n_groups, what + " n_groups")
    test.assertEqual(a.n_rows, b.n_rows, what + " n_rows")
    test.assertEqual(a.worst_group, b.worst_group, what + " worst_group")
    test.assertEqual(list(a.folds["group"]), list(b.folds["group"]), what + " fold groups")
    _no_ghost(test, b.folds["group"], what + " folds")
    _no_ghost(test, b.predictions["group"], what + " predictions")
    _frames_equal(test, a.folds, b.folds, what + " folds")
    _frames_equal(test, a.predictions, b.predictions, what + " predictions")
    _frames_equal(test, a.selection, b.selection, what + " selection")
    _frames_equal(test, a.fold_features, b.fold_features, what + " fold_features")
    _frames_equal(test, a.baselines, b.baselines, what + " baselines")
    test.assertEqual(sorted(a.metrics), sorted(b.metrics), what + " metric keys")
    for k in a.metrics:
        va, vb = float(a.metrics[k]), float(b.metrics[k])
        if np.isnan(va):
            test.assertTrue(np.isnan(vb), "%s metric %s" % (what, k))
        else:
            test.assertLessEqual(abs(va - vb), TOL * max(1.0, abs(va)), "%s metric %s" % (what, k))
    for k in a.ci:
        va, vb = float(a.ci[k]), float(b.ci[k])
        test.assertTrue((np.isnan(va) and np.isnan(vb)) or abs(va - vb) <= TOL * max(1.0, abs(va)),
                        "%s ci %s" % (what, k))
    test.assertEqual(a.warnings, b.warnings, what + " warnings")
    test.assertEqual(a.final_model.train_wafers, b.final_model.train_wafers, what + " train_wafers")
    test.assertEqual(a.final_model.train_dies, b.final_model.train_dies, what + " train_dies")
    np.testing.assert_allclose(b.final_model.coef, a.final_model.coef, rtol=TOL, atol=TOL)
    test.assertEqual(a.cross is None, b.cross is None, what + " cross")
    if a.cross is not None:
        for name in ("frame", "table", "per_group"):
            fa, fb = getattr(a.cross, name, None), getattr(b.cross, name, None)
            if isinstance(fa, pd.DataFrame):
                _frames_equal(test, fa, fb, what + " cross." + name)
                if "group" in fb.columns:
                    _no_ghost(test, fb["group"], what + " cross." + name)


class CategoricalKeysTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        df = wafers_frame((8, 1, 3, 2, 1, 4), structures=10, seed=11, lot_per_wafer=True,
                          n_wafer_noise=1, n_die_noise=1)
        cls.plain = _plain(df)
        cls.cat = _categorical(df)
        cls.feats = wafers_features(df)

    def test_frame_is_categorical_with_unused(self):
        for c in ("LOTID", "WAFERID", "SOURCE", "CAREAREA"):
            self.assertIsInstance(self.cat[c].dtype, pd.CategoricalDtype, c)
        self.assertIn(GHOST_WAFER, list(self.cat["WAFERID"].cat.categories))
        self.assertNotIn(GHOST_WAFER, set(self.cat["WAFERID"].astype(str)))

    def test_validation_every_scheme(self):
        cases = [("LOWO", "auto"), ("LODO", "auto"), ("LOFO", "none"), ("LOWO", "forward")]
        for scheme, method in cases:
            cfg = ValidationConfig(scheme=scheme, selection=SelectionConfig(method))
            a = run_validation(self.plain, self.feats, cfg)
            b = run_validation(self.cat, self.feats, cfg)
            _same_result(self, a, b, "%s/%s" % (scheme, method))
            if scheme == "LOWO":
                self.assertEqual(b.n_groups, 6)
        print("[categorical] validate LOWO/LODO/LOFO auto, none, forward: same folds and metrics")

    def test_categorical_site_and_float_xy(self):
        cat = _categorical(self.plain.drop(columns=["SOURCE", "CAREAREA"]), site=True, xy_float=True)
        for scheme in ("LOFO", "LODO"):
            cfg = ValidationConfig(scheme=scheme, selection=SelectionConfig("none"))
            a = run_validation(self.plain, self.feats, cfg)
            b = run_validation(cat, self.feats, cfg)
            _same_result(self, a, b, "site/xy %s" % scheme)
        pa = prepare_xy(self.plain, self.feats, ValidationConfig(scheme="LODO"))
        pb = prepare_xy(cat, self.feats, ValidationConfig(scheme="LODO"))
        self.assertEqual(pa.info.get("max_sites_per_die"), pb.info.get("max_sites_per_die"))
        self.assertEqual(pa.info.get("n_wafers"), pb.info.get("n_wafers"))

    def test_per_wafer_report(self):
        model = run_validation(self.plain, self.feats, ValidationConfig(scheme="LOWO")).final_model
        cat = _categorical(self.plain.drop(columns=["SOURCE", "CAREAREA"]), xy_float=True)
        ra = predict_report(model, self.plain)
        rb = predict_report(model, cat)
        _frames_equal(self, ra["where"], rb["where"], "predict_report where")
        _no_ghost(self, rb["where"]["WAFERID"], "where")
        self.assertEqual(list(ra["seen"]), list(rb["seen"]))
        self.assertEqual(set(rb["seen"]), {"train"})

    def test_wafer_curve(self):
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig("auto"))
        ta = wafer_curve(prepare_xy(self.plain, self.feats, cfg), cfg, n_draws=4, seed=2)
        tb = wafer_curve(prepare_xy(self.cat, self.feats, cfg), cfg, n_draws=4, seed=2)
        _frames_equal(self, ta, tb, "wafer curve")
        _frames_equal(self, ta.attrs["draws"], tb.attrs["draws"], "wafer curve draws")
        _no_ghost(self, tb.attrs["draws"]["held_out"], "curve held_out")
        _no_ghost(self, tb.attrs["draws"]["train_wafers"], "curve train_wafers")
        self.assertEqual(list(tb["k"]), list(range(1, 6)))

    def test_permutation(self):
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig("auto"))
        pa = permutation_test(prepare_xy(self.plain, self.feats, cfg), cfg, n=5, seed=1)
        pb = permutation_test(prepare_xy(self.cat, self.feats, cfg), cfg, n=5, seed=1)
        self.assertLessEqual(abs(pa.observed_r2 - pb.observed_r2), TOL)
        np.testing.assert_allclose(pb.null_r2, pa.null_r2, rtol=TOL, atol=TOL)
        self.assertEqual(pa.p_value, pb.p_value)

    def test_cross_level(self):
        feats = ["GLR_FSW_L0", "GLR_BSW_L0", "GLR_HGT_L0"]
        die = die_frame_of(self.plain, feats)
        die_cat = _categorical(die)
        # trained STR, scored DIE: the per-die mean of the out-of-fold predictions
        cfg = ValidationConfig(scheme="LOWO", selection=SelectionConfig("none"))
        a = run_validation(self.plain, feats, cfg, other=die)
        b = run_validation(self.cat, feats, cfg, other=die_cat)
        self.assertIsNotNone(a.cross)
        _same_result(self, a, b, "cross STR->DIE")
        # trained DIE under LOFO: the one-site-per-die check on the STR frame
        cfg = ValidationConfig(scheme="LOFO", level="DIE", selection=SelectionConfig("none"))
        a = run_validation(die, feats, cfg, other=self.plain)
        b = run_validation(die_cat, feats, cfg, other=_categorical(self.plain, site=True))
        _same_result(self, a, b, "cross DIE->STR")

    def test_image_site_table(self):
        rows = []
        for i, (lot, waf, site, ch) in enumerate([("L1", "W1", 1, "SE"), ("L1", "W1", 1, "BSE"),
                                                  ("L1", "W2", 2, "SE"), ("L1", "W1", 1, "SE")]):
            rows.append({"path": "p%d.tif" % i, "LOTID": lot, "WAFERID": waf, "SITE": site, "channel": ch})
        index = pd.DataFrame(rows)
        feats = pd.DataFrame({"path": index["path"], "mean": [1.0, 2.0, 3.0, 5.0], "std": [0.5, 0.25, 1.0, 1.5]})
        idx_cat = index.copy()
        idx_cat["LOTID"] = _cat(index["LOTID"], [GHOST_LOT])
        idx_cat["WAFERID"] = _cat(index["WAFERID"], [GHOST_WAFER])
        idx_cat["channel"] = _cat(index["channel"], ["IR"])
        ta = site_feature_table(feats, index)
        tb = site_feature_table(feats, idx_cat)
        _frames_equal(self, ta, tb, "site_feature_table")
        self.assertEqual(len(tb), 2)
        self.assertFalse(any(c.startswith("IMG_IR_") for c in tb.columns))
        _no_ghost(self, tb["WAFERID"], "site table")


if __name__ == "__main__":
    unittest.main()
