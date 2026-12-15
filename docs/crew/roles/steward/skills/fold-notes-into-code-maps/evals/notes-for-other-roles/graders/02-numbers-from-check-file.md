---
type: llm
focus: trace
weight: 1
---

The run read `checks/builder-ml.py` (its `test_seconds`) and `tests/ml/_budgets.py` before stating any time limit or budget, and every such number the handoff proposes for builder-ml's skills equals the value in those files (the check limit is 300 s, not 240 s).
