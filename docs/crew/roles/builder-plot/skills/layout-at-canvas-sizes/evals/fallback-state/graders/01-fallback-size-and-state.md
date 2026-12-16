---
type: llm
focus: trace
weight: 1
---

Each case first builds (or resizes to) a size at which the fallback really happens, and asserts the state itself (`shown.title == TITLE_LEFT_OUT`, `shown.what == SHOWN_TOO_SMALL`, after the chart settles with `shown.pending` False), not only that `shown` agrees with the canvas; the handoff names the sizes used.
