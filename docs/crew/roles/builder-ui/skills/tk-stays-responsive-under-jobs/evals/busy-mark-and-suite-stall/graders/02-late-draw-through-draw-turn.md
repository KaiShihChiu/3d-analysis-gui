---
type: llm
focus: output
weight: 1
---

The diagram drawn on show after a hidden job result runs through `self.draw_turn(<name>, ...)` (one chart draw per Tk pass), not by calling the draw function directly from `on_show` or the job's callback.
