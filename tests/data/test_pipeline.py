"""The public names of contracts.md section 1, and the Align flow of architecture.md section 5 end to end
from csv files on disk."""
import os
import shutil
import tempfile
import unittest

import numpy as np
import pandas as pd

import semlab.data as data
from tests.data import synth

CONTRACT_NAMES = [
    "DataError", "SemCsvError", "TemCsvError", "WorkspaceError", "AlignmentError", "Cancelled",
    "ColumnRoles", "detect_roles", "CsvSniff", "sniff_csv", "SemTable", "load_sem_csv",
    "expand_careareas", "LocationGroup", "location_groups", "DiePitch", "add_local_coords", "PositionGrid",
    "position_grid", "feature_points", "die_aggregate", "series_table",
    "TemMapping", "TemSniff", "parse_die_label", "sniff_tem_csv", "load_tem_csv", "tem_long_to_grid",
    "tem_grid_to_long", "format_die_label",
    "AlignmentSpec", "Candidate", "AlignmentResult", "search_alignment", "alignment_pairs",
    "ResolvedAlignment", "resolve_alignments",
    "ModelTable", "build_model_table", "join_site_features", "LEVELS", "build_die_table", "build_predict_table",
    "ImageName", "parse_image_name", "guess_wafer_from_path", "load_image_array", "to_display_image",
    "make_thumbnail", "ScanSummary", "Workspace", "ALL_SEM", "normalize_carearea",
]


class ExportsTest(unittest.TestCase):
    def test_contract_names(self):
        missing = [n for n in CONTRACT_NAMES if not hasattr(data, n)]
        self.assertEqual(missing, [])
        for n in CONTRACT_NAMES:
            self.assertIn(n, data.__all__)
        self.assertTrue(issubclass(data.SemCsvError, data.DataError))
        self.assertTrue(issubclass(data.AlignmentError, data.DataError))
        self.assertFalse(issubclass(data.Cancelled, data.DataError))

    def test_import_loads_no_tkinter(self):
        import subprocess
        import sys
        code = "import sys, semlab.data; print('tkinter' in sys.modules)"
        out = subprocess.run([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE,
                             universal_newlines=True, cwd=os.path.dirname(os.path.dirname(os.path.dirname(
                                 os.path.abspath(__file__)))))
        self.assertEqual(out.stdout.strip(), "False")


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="semlab_flow_")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_csv_to_alignment_to_table(self):
        sem, tem = synth.make_data(wafers=(("LOT01", "W01"), ("LOT01", "W02")), careareas=("LE500", "LE1000"))
        sem_path = synth.write_csv(sem, os.path.join(self.dir, "sem", "LOT01.csv"))
        wide = tem.pivot_table(index=["LOTID", "WAFERID", "XINDEX", "YINDEX"], columns="STRUCTURE",
                               values="TEM").reset_index()
        wide["die"] = wide["XINDEX"].astype(str) + "," + wide["YINDEX"].astype(str)
        wide = wide[["LOTID", "WAFERID", "die", "T1", "T2", "T3", "T4", "T5", "T6"]]
        wide.loc[[0, 5], "T3"] = np.nan  # two dies lack T3
        extra = wide.iloc[[0]].copy()
        extra["die"] = "9,9"  # a die the SEM csv does not have
        wide = pd.concat([wide, extra], ignore_index=True)
        tem_path = synth.write_csv(wide, os.path.join(self.dir, "tem", "tem_forward.csv"))

        self.assertEqual(data.sniff_csv(sem_path).kind, "sem_csv")
        self.assertEqual(data.sniff_csv(tem_path).kind, "tem_csv")
        table = data.load_sem_csv(sem_path)
        mapping = data.sniff_tem_csv(tem_path).mapping
        self.assertEqual((mapping.die, mapping.lot, mapping.wafer), ("die", "LOTID", "WAFERID"))
        long = data.load_tem_csv(tem_path, mapping)
        self.assertEqual(len(long), len(tem) - 2 + 5)  # the extra die copies row 0, which lacks T3

        df, feats = data.expand_careareas(table.df, table.features, "filter", "LE500")
        df, pitch = data.add_local_coords(df)
        groups = data.location_groups(df, feats)
        pts, grid = data.position_grid(data.feature_points(df, "GLR_FSW_L0"))
        res = data.search_alignment(pts, long, grid, "GLR_FSW_L0")
        self.assertEqual(res.best.spec, data.AlignmentSpec("series", "row", 0, False, 0))
        self.assertEqual(res.n_dies_with_tem, len(tem) // 6)
        pairs = data.alignment_pairs(pts, long, grid, res.best.spec)
        self.assertEqual(len(pairs), res.best.n_pairs)
        mt = data.build_model_table(df, feats, long, {groups[0].key: res.best.spec})
        self.assertEqual(len(mt.df), len(long))
        self.assertEqual(int(mt.df["GLR_FSW_L0"].isna().sum()), 5)  # only the die without SEM rows
        sem_pairs = mt.df.dropna(subset=["GLR_FSW_L0"])
        self.assertTrue(np.allclose(np.sort(sem_pairs["GLR_FSW_L0"].to_numpy()), np.sort(pairs["SEM"].to_numpy())))


if __name__ == "__main__":
    unittest.main()
