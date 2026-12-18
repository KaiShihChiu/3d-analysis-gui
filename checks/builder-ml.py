import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

SKILLS = "docs/crew/roles/builder-ml/skills/"

code = _common.run("builder-ml", src_dirs=["semlab/ml"], test_dirs=["tests/ml"],
                   no_tk_dirs=["semlab/ml"], test_seconds=780)   # 359 s with others running (2026-12-18, 331 tests)
# Rule R-41 (lessons L-37, L-58): no decomposition or BLAS dot per candidate, fold or feature in a loop.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ML = sorted(os.path.join(ROOT, "semlab", "ml", n)
            for n in os.listdir(os.path.join(ROOT, "semlab", "ml")) if n.endswith(".py"))
failed = _common.run_steps("builder-ml", [
    ("R-41 loop linalg scan", SKILLS + "numeric-cost-at-scale/scripts/loop_linalg_scan.py", []),
    # L-89 (W3-ml-observed): a groupby without observed= gives phantom groups on pandas 2.0.3 only.
    ("L-89 groupby scan", "docs/crew/roles/builder-ui/skills/edit-and-prove-a-change/scripts/groupby_scan.py",
     ["--only"] + ML),
])
sys.exit(code or (1 if failed else 0))
