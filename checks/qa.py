import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import _common  # noqa: E402

# Rule R-24 (decision D-18): no window made outside the background helpers, no focus call, no screen
# grab, no read of the owner's clipboard, no kill by pattern. The scan is builder-ui's script; here it
# reads every Python file of qa's tests and bench, so a new file is covered without a list to keep.
SCAN = "docs/crew/roles/builder-ui/skills/tests-stay-off-the-owners-desktop/scripts/desktop_scan.py"
files = []
for folder in ("tests/e2e", "tools/bench"):
    for path in sorted(glob.glob(os.path.join(ROOT, *folder.split("/"), "*.py"))):
        files.append(folder + "/" + os.path.basename(path))

code = _common.run("qa", src_dirs=["tools"], test_dirs=["tests/e2e"], test_seconds=540)
failed = _common.run_steps("qa", [("R-24 desktop scan", SCAN, files)])
sys.exit(code or (1 if failed else 0))
