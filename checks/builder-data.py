import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

SKILLS = "docs/crew/roles/builder-data/skills/"

code = _common.run("builder-data", src_dirs=["semlab/data"], test_dirs=["tests/data"],
                   no_tk_dirs=["semlab/data"], test_seconds=780)   # 530 to 566 s on a quiet machine since W11 to W13 (2026-12-20); was 540
# Rules R-22 and R-126 (lesson L-43): a field added to a pickled structure bumps that cache's own version
# in the same change (LOADER_VERSION, FACTS_VERSION, COLLECTION_FACTS_VERSION, KEYS_VERSION).
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = sorted(os.path.join(ROOT, "semlab", "data", n)
              for n in os.listdir(os.path.join(ROOT, "semlab", "data")) if n.endswith(".py"))
failed = _common.run_steps("builder-data", [
    ("R-22/R-126 cache fields", SKILLS + "changing-what-others-read/scripts/cache_fields.py", []),
    # L-89 (W3-data-observed): a groupby without observed= gives phantom groups on pandas 2.0.3 only.
    # The scan is the one the steward wrote for builder-ui; it also takes files.
    ("L-89 groupby scan", "docs/crew/roles/builder-ui/skills/edit-and-prove-a-change/scripts/groupby_scan.py",
     ["--only"] + DATA),
])
sys.exit(code or (1 if failed else 0))
