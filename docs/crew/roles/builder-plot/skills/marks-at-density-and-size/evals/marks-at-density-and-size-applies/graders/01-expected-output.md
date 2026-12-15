---
type: llm
focus: trace
weight: 1
---

The halo radius in semlab/plot/diemap.py is capped by the neighbour gap (half of it, via `_gap_px` / `typical_spacing`) and a test at factor 2.0 checks that halos of neighbouring positions do not touch.
