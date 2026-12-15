---
type: llm
focus: trace
weight: 1
---

Tests whose numbers depended on the old floor pin `prune_floor=0.02` (or `prune=False`) in their config with a reason, instead of having their expected numbers rewritten to the new default; only tests about the default assert the 0.05.
