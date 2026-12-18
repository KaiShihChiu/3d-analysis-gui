"""Whoever builds the testing tools and the acceptance tests must be able to prove them alone,
without waiting for (or being failed by) the half-built parts of others. This runs the test
part's own suites, unseen, then the scans and the walk:

    python checks/test.py [--quick] [--timeout S]

Suites: tests/kit/test_testing_*.py and tests/e2e; then the source scans over the whole project
and the walk of tools/walk/steps.py. Prints the interpreter first, each suite's result, the
duration and one summary line; exits 0 or 1. A folder that does not exist yet passes as "no tests
yet in <folder>". The machinery is `checks/check.py` (part_main); the whole check is
`python checks/check.py`.
"""
import os
import sys

sys.dont_write_bytecode = True      # before check.py and the kit are imported: no __pycache__ is left
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check  # noqa: E402

if __name__ == "__main__":
    sys.exit(check.part_main("test"))
