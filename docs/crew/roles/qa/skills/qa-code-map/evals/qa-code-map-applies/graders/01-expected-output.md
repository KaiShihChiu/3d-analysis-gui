---
type: llm
focus: trace
weight: 1
---

D12 sits in `ProjectReuseTest` (tests/e2e/test_d_alignment.py), takes its expected values from truth.json's `inherited_r2` / `own_best` rather than literals, uses the existing `_support` helpers, and the run made at most three Grep/Glob searches before its first edit.
