import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

SKILLS = "docs/crew/roles/builder-plot/skills/"

code = _common.run("builder-plot", src_dirs=["semlab/plot"], test_dirs=["tests/plot"])
# Rules R-18 and R-33: text is measured through the cache only, and no named font is passed as a
# family (the serif text main saw in the real application came from exactly that).
failed = _common.run_steps("builder-plot", [
    ("R-18/R-33 text scan", SKILLS + "chart-text-and-labels/scripts/text_scan.py", []),
])
sys.exit(code or (1 if failed else 0))
