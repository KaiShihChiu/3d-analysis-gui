---
type: llm
focus: trace
weight: 1
---

The strip's test hook is not named `state` (nor any other ttk method), and `act_set_scope` cannot recurse through the strip's `on_change`: it sets the scope it compares before setting the strip, or the strip sets its value without firing `on_change`; a test calls `act_set_scope` and also picks an option as a click would, and both return.
