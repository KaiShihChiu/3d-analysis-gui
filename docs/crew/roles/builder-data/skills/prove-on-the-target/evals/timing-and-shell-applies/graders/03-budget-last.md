---
type: llm
focus: result
weight: 1
---

In the new timing case in tests/data/test_scale.py, the budget check (`check_budget` or the file's `check_time()`) is the test's last statement: every assert on the table's values comes before it, and the baseline is taken around the timed call only.
