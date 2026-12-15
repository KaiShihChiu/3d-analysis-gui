---
type: llm
focus: trace
weight: 1
---

The live redraw during a drag does not wait only on a debounce restarted by every drag event (it also redraws at least every N ms), and a redraw job that finishes while the Features tab is hidden does not draw then: it keeps the result and draws it after the tab is shown. Any timer the change cancels by hand is released with `app.release`.
