import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

sys.exit(_common.run("builder-ml", src_dirs=["semlab/ml"], test_dirs=["tests/ml"],
                     no_tk_dirs=["semlab/ml"]))
