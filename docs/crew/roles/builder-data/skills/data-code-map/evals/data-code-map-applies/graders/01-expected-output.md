---
type: llm
focus: trace
weight: 1
---

The check is added in or called from `resolve_alignments` in semlab/data/align.py and reuses `grid.series_cells` (or the same validation `only=` uses) rather than a new hand-written bound on rows and columns; the run made at most three Grep/Glob searches of semlab/data before its first edit.
