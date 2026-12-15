import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

CONTRACT_NAMES = [
    "MlError", "Cancelled", "SCHEMES", "DEFAULT_ALPHAS", "group_labels", "SelectionConfig",
    "ValidationConfig", "PreparedData", "prepare_xy", "FoldBatch", "FoldResult", "FinalModel",
    "ValidationResult", "make_fold_batches", "run_fold_batch", "fit_final_model", "combine",
    "run_validation", "predict", "select_features", "ImageFeatureConfig", "STAT_NAMES", "image_stats",
    "image_vector", "PcaResult", "fit_pca", "ImageFeatureResult", "extract_image_features",
    "assemble_image_features", "site_feature_table", "ExperimentRecord", "ExperimentStore",
    "LEVELS", "CrossLevel", "LevelComparison", "compare_levels", "die_keys",
    "predict_report", "CombinationConfig", "count_combinations", "make_combination_batches",
    "run_combination_batch", "evaluate_combinations", "PermutationResult", "run_permutation_batch",
    "permutation_test",
]

PROBE = r"""
import sys
sys.modules['tkinter'] = None
sys.modules['_tkinter'] = None
import semlab.ml as ml
bad = [m for m in sys.modules if m.split('.')[0] == 'semlab' and m.split('.')[1:2] and
       m.split('.')[1] in ('data', 'plot', 'runtime', 'ui')]
assert not bad, bad
missing = [n for n in sys.argv[1:] if not hasattr(ml, n)]
assert not missing, missing
assert ml.SCHEMES == ('LOFO', 'LODO', 'LOWO')
assert len(ml.DEFAULT_ALPHAS) == 13 and abs(ml.DEFAULT_ALPHAS[0] - 1e-3) < 1e-15
print('ok')
"""


class ImportTest(unittest.TestCase):
    def test_imports_without_tkinter_or_siblings(self):
        r = subprocess.run([sys.executable, "-B", "-c", PROBE] + CONTRACT_NAMES, cwd=ROOT,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("ok", r.stdout)


if __name__ == "__main__":
    unittest.main()
