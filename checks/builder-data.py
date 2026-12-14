import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

sys.exit(_common.run("builder-data", src_dirs=["semlab/data"], test_dirs=["tests/data"],
                     no_tk_dirs=["semlab/data"]))
