---
type: llm
focus: trace
weight: 1
---

The handoff gives the drag redraw's stall number both before and after the change, from a probe or test run while a real job runs, and the change is kept only if the after number is smaller. If a run of the new timing test missed its budget on a quiet baseline, the handoff counts it as a miss with its numbers, and does not call it noise.
