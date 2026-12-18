import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

SKILLS = "docs/crew/roles/builder-ui/skills/"

code = _common.run("builder-ui", src_dirs=["semlab/ui", "semlab/runtime"], test_dirs=["tests/ui"],
                   no_tk_dirs=["semlab/runtime"], test_seconds=1500)   # 840 to 1010 s with the recipe, comparison and lazy-image tests (2026-12-18); E-503 asks for 450
# Rules R-24, R-16, R-23 (windows outside the helpers, focus calls, screen grabs, the owner's
# clipboard, kills by pattern) and R-13 (a widget attribute named after a tkinter internal).
failed = _common.run_steps("builder-ui", [
    ("R-24 desktop scan", SKILLS + "tests-stay-off-the-owners-desktop/scripts/desktop_scan.py", []),
    ("R-13 shadow scan", SKILLS + "widget-subclass-and-close/scripts/shadow_scan.py", []),
    # L-89: a groupby without observed= gives phantom groups on the target's pandas 2.0.3 only.
    ("L-89 groupby scan", SKILLS + "edit-and-prove-a-change/scripts/groupby_scan.py", []),
])
sys.exit(code or (1 if failed else 0))
