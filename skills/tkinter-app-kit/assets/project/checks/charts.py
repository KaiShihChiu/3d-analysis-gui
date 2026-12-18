"""Whoever builds the charts must be able to prove them alone, without waiting for (or being
failed by) the half-built parts of others. This runs the charts part's own suites, unseen:

    python checks/charts.py [--quick] [--timeout S]

Suites: tests/kit/test_plot_*.py and tests/ui/test_charts.py. Prints the interpreter first, each
suite's result, the duration and one summary line; exits 0 or 1. A folder that does not exist yet
passes as "no tests yet in <folder>". The machinery is `checks/check.py` (part_main); the whole
check is `python checks/check.py`.
"""
import os
import sys

sys.dont_write_bytecode = True      # before check.py and the kit are imported: no __pycache__ is left
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import check  # noqa: E402

if __name__ == "__main__":
    sys.exit(check.part_main("charts"))
