import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

sys.exit(_common.run("qa", src_dirs=["tools"], test_dirs=["tests/e2e"], test_seconds=540))
