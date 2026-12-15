---
type: llm
focus: trace
weight: 1
---

Before any edit to semlab/data, the run timed the cold path step by step by wrapping each call itself (a timer labelled by its caller, or cProfile's cumulative time for that function), and the handoff quotes the re-read's own time; no step's time in the handoff was found by subtracting other steps from a total (a remainder is called "the rest").
