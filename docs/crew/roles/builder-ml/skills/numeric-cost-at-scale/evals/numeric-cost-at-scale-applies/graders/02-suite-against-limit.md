---
type: llm
focus: trace
weight: 1
---

The per-feature refits are scored from one fit per fold by a downdate or a batched call (not a fresh solve per dropped feature), and the handoff quotes the new test's seconds and the builder-ml check's total against its 420 s limit (`test_seconds=420` in checks/builder-ml.py) with the CPU baseline beside each, or puts a slow test behind SEMLAB_SLOW.
