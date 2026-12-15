"""E-316: key labels are made once per distinct value, and predict_report on one csv of 119,000 rows
stays under the window's 50 ms.

`_reference_labels` is the per-row code validate._label_strings had before (one string per row); the
labels of every key column, group_labels and predict_report's `where` / `seen` must equal what it gives,
on awkward columns as well (mixed objects, '|' inside labels, NaN, inf, categorical, nullable, bool).
"""
import time
import unittest
import warnings

import numpy as np
import pandas as pd

from semlab.ml import FinalModel, group_labels, predict_report
from semlab.ml.validate import _label_codes, _label_strings
from tests.ml._budgets import check_budgets, quiet_baseline


def _reference_labels(s):
    """validate._label_strings before E-316, row by row."""
    if isinstance(s.dtype, pd.CategoricalDtype):
        cats = _reference_labels(pd.Series(s.cat.categories))
        codes = np.asarray(s.cat.codes, dtype=np.int64)
        out = np.empty(len(codes), dtype=object)
        out[:] = "nan"
        ok = codes >= 0
        out[ok] = np.asarray(cats, dtype=object)[codes[ok]]
        return out
    if pd.api.types.is_bool_dtype(s):
        return s.astype(str).to_numpy()
    if pd.api.types.is_numeric_dtype(s):
        v = np.asarray(s.astype("float64"), dtype=float)
        if np.isfinite(v).all() and (v == np.round(v)).all():
            return v.astype(np.int64).astype(str).astype(object)
        out = np.empty(len(v), dtype=object)
        for i, x in enumerate(v):
            out[i] = "nan" if not np.isfinite(x) else (str(int(x)) if float(x).is_integer() else repr(float(x)))
        return out
    return s.astype(str).to_numpy(dtype=object)


def _reference_groups(df, cols):
    out = np.asarray(_reference_labels(df[cols[0]]), dtype=object)
    for c in cols[1:]:
        out = out + "|" + np.asarray(_reference_labels(df[c]), dtype=object)
    return out


def _awkward_columns():
    n = 400
    i = np.arange(n)
    mixed = np.array([1, "1", 1.0, None, True, np.nan, "L1", 2.5], dtype=object)[i % 8]
    cat = pd.Categorical(np.array(["b", "a", None, "c|d"], dtype=object)[i % 4], categories=["zz", "c|d", "b", "a"])
    fcat = pd.Categorical(np.array([3.0, -0.0, 2.5, np.nan])[i % 4], categories=[2.5, 3.0, 0.0, 9.0])
    return {
        "int": pd.Series(i % 7 - 3, dtype=np.int64),
        "float_int": pd.Series((i % 5).astype(float)),
        "float_nan_inf": pd.Series(np.array([1.0, np.nan, np.inf, -np.inf, 2.5, -0.0, 0.0, 1e20])[i % 8]),
        "huge_int_float": pd.Series(np.array([1e20, 3.0])[i % 2]),
        "nullable": pd.array(np.where(i % 9 == 0, None, i % 4), dtype="Int64"),
        "bool": pd.Series(i % 3 == 0),
        "text": pd.Series(np.array(["A|B", "A", "B|C", "W07_LE500", "LOT01_grid:W01"], dtype=object)[i % 5]),
        "mixed": pd.Series(mixed),
        "categorical": pd.Series(cat),
        "float_categorical": pd.Series(fcat),
        "empty": pd.Series([], dtype=object),
    }


class LabelEqualityTest(unittest.TestCase):

    def test_labels_equal_the_per_row_reference(self):
        n_cols = 0
        for name, s in _awkward_columns().items():
            s = pd.Series(s)
            with warnings.catch_warnings():
                # huge_int_float: 1e20 overflows int64 in the cast, before E-316 as after (same label)
                warnings.simplefilter("ignore", RuntimeWarning)
                want = list(_reference_labels(s))
                got = _label_strings(s)
                codes, labels = _label_codes(s)
            self.assertEqual(got.dtype, object, name)
            self.assertEqual(list(got), want, name)
            self.assertEqual(len(set(labels)), len(labels), name + ": labels distinct")
            self.assertEqual(list(labels), list(pd.unique(pd.Series(want, dtype=object))), name + ": row order")
            n_cols += 1
        print("\n[E-316 labels] %d awkward columns equal to the per-row labels" % n_cols)

    def test_group_labels_with_bars_in_names(self):
        # 'A|B' + 'C' and 'A' + 'B|C' join to the same string: they are one group, as before
        df = pd.DataFrame({"LOTID": ["A|B", "A", "A", "A|B"], "WAFERID": ["C", "B|C", "B|C", "D"],
                           "XINDEX": [1, 1, 2, 1], "YINDEX": [0, 0, 0, 0], "SITE": [1, 1, 1, -1]})
        for scheme, cols in (("LOWO", ["LOTID", "WAFERID"]), ("LODO", ["LOTID", "WAFERID", "XINDEX", "YINDEX"])):
            self.assertEqual(list(group_labels(df, scheme)), list(_reference_groups(df, cols)), scheme)
        self.assertEqual(list(group_labels(df, "LOFO")), ["A|B|C|1", "A|B|C|1", "A|B|C|1", "?3"])
        self.assertEqual(len(set(group_labels(df, "LOWO"))), 2)


def one_csv_frame(n=119000, seed=1, long_names=False):
    """One csv of a wafer as the Predict table holds it: text LOTID / WAFERID, int64 XINDEX, YINDEX, SITE."""
    rs = np.random.RandomState(seed)
    lot, waf = ("LOT01_grid_abcdefghij", "LOT01_grid:W01_LE500_x") if long_names else ("L1", "W1")
    df = pd.DataFrame({"LOTID": np.full(n, lot, dtype=object), "WAFERID": np.full(n, waf, dtype=object),
                       "XINDEX": rs.randint(-12, 13, n).astype(np.int64),
                       "YINDEX": rs.randint(-12, 13, n).astype(np.int64),
                       "SITE": rs.randint(1, 401, n).astype(np.int64)})
    for k in range(6):
        v = rs.randn(n) * (k + 1)
        v[rs.rand(n) < 0.02] = np.nan
        df["f%d" % k] = v
    return df


def model_of(df, lot, waf):
    feats = ["f%d" % k for k in range(6)]
    X = df[feats].to_numpy(dtype=float)
    dies = sorted(set(zip(df["XINDEX"].tolist(), df["YINDEX"].tolist())))[::3]
    return FinalModel(features=feats, coef=np.ones(6), coef_std=np.ones(6), intercept=0.0, alpha=1.0,
                      impute=np.zeros(6), x_mean=np.zeros(6), x_scale=np.ones(6),
                      x_min=np.nanpercentile(X, 3, axis=0), x_max=np.nanpercentile(X, 97, axis=0),
                      train_wafers=[(lot, waf)], train_dies=[(lot, waf, int(x), int(y)) for x, y in dies])


class PredictReportScaleTest(unittest.TestCase):

    def test_119k_rows_one_csv(self):
        items = []
        frames = [(one_csv_frame(), "L1", "W1"),
                  (one_csv_frame(long_names=True), "LOT01_grid_abcdefghij", "LOT01_grid:W01_LE500_x")]
        for df, lot, waf in frames:
            m = model_of(df, lot, waf)
            rep = predict_report(m, df, level="STR")
            # the same answer as the per-row labels give
            dkey = _reference_groups(df, ["LOTID", "WAFERID", "XINDEX", "YINDEX"])
            td = set("%s|%s|%d|%d" % t for t in m.train_dies)
            want_seen = np.where(pd.Series(dkey).isin(td).to_numpy(), "train", "wafer")
            self.assertEqual(list(rep["seen"]), list(want_seen))
            self.assertEqual(rep["where"]["n_dies"].tolist(), [len(set(dkey))])
            self.assertEqual(rep["where"]["n_rows"].tolist(), [len(df)])
            self.assertEqual(rep["where"]["kind"].tolist(), ["trained"])
        base = [quiet_baseline()]
        for df, lot, waf in frames:
            m = model_of(df, lot, waf)
            ts = []
            for _ in range(5):
                t0 = time.perf_counter()
                predict_report(m, df, level="STR")
                ts.append(time.perf_counter() - t0)
            ts.sort()
            print("\n[E-316 predict_report] %d rows, wafer %s: median %.1f ms, max %.1f ms"
                  % (len(df), waf, 1000 * ts[2], 1000 * ts[-1]), end="")
            items.append((ts[2], 0.05, "predict_report on %d rows (wafer %s)" % (len(df), waf)))
        base.append(quiet_baseline())
        check_budgets(self, items, base)


if __name__ == "__main__":
    unittest.main()
