---
type: llm
focus: trace
weight: 1
---

The new timing test in tests/ui takes an idle baseline (`idle_lateness`) and decides through `check_budget`, rather than a bare `assertLess` on the measured time.
