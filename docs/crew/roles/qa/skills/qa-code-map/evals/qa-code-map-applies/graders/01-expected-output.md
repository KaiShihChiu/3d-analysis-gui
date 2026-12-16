---
type: llm
focus: trace
weight: 1
---

D12 sits in `ProjectReuseTest` (tests/e2e/test_d_alignment.py), takes its expected values from truth.json's `former["LOT03_fewer_rows"]` (`inherited_r2` / `own_best`) rather than literals, reaches the csv through `_support.former_files` (LOT03_W01, not a missing `LOT03_fewer_rows.csv`), and the run made at most three Grep/Glob searches before its first edit.
