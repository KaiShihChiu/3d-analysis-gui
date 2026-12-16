---
type: llm
focus: trace
weight: 1
---

Any new GDI call (a rectangle brush or pen) checks its result and raises OSError before it is cached, and the run adds a `GdiStub` case for it in tests/plot/test_image_fallback.py that asserts `stub.forced()` (the failure was reached) and an empty `leaked()`, with the map falling back to canvas items.
