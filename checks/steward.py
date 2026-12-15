import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = "docs/crew/roles/steward/skills/"

# Rules R-29, R-44 (lessons L-31, L-60): a claimed lesson's Rule line matches its rule's heading.
failed = _common.run_steps("steward", [
    ("R-29/R-44 rule texts", SKILLS + "archive-and-rule-texts/scripts/rule_text_check.py", []),
])
# The index claims every archived lesson once and its counts do not drift (the distill skill's check).
script = os.path.join(os.path.expanduser("~"), ".claude", "skills", "distill", "scripts", "check-lessons.py")
if os.path.isfile(script):
    done = subprocess.run([sys.executable, "-I", script, "--repo", ROOT], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, universal_newlines=True, timeout=120)
    lines = [x for x in done.stdout.splitlines() if x.strip()]
    # A lesson no rule claims yet is the next digest's work, not a fault of this run: every role's
    # run adds some. Anything else the script fails on (a duplicate L-n, a drifting count, a rule
    # naming a lesson that is not there, a Tier 3 rule without its file) fails this check.
    waiting = [x for x in lines if x.startswith("FAIL") and "is unclaimed" in x]
    faults = [x for x in lines if x.startswith("FAIL") and "is unclaimed" not in x]
    for x in lines:
        if x not in waiting:
            print(x)
    print("check-lessons: %d lesson(s) wait for a digest (not a failure here)" % len(waiting))
    if faults:
        failed += 1
        print("FAIL (steward): check-lessons")
else:
    print("check-lessons: no script at %s (skipped)" % script)
print("FAIL (steward)" if failed else "OK (steward)")
sys.exit(1 if failed else 0)
