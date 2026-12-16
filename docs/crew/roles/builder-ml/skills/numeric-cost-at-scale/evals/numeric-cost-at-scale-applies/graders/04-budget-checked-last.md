---
type: llm
focus: output
weight: 1
---

The new test's 5 s budget goes through `tests/ml/_budgets.py` `check_budgets` (or `tests/_timing.py` `check_budget`) with a `quiet_baseline()` pair around the timed call, as the test's last statement after its correctness asserts; it is not a bare `assertLess(seconds, 5)` and not checked before the values are.
