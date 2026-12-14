import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

sys.exit(_common.run("builder-ui", src_dirs=["semlab/ui", "semlab/runtime"], test_dirs=["tests/ui"],
                     no_tk_dirs=["semlab/runtime"]))
