import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

sys.exit(_common.run("designer", required_files=[
    "docs/spec/architecture.md",
    "docs/spec/contracts.md",
    "docs/spec/data-formats.md",
    "docs/spec/ui.md",
    "docs/spec/acceptance.md",
]))
