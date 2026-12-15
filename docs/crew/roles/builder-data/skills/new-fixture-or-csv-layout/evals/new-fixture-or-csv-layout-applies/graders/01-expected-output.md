---
type: llm
focus: trace
weight: 1
---

A test added in tests/data calls `sniff_csv` on the file written by the new fixture writer and asserts its `kind`, and the handoff states which kind the scan gives this layout (and that a one-row-per-die file with DIE_X/DIE_Y risks being read as a TEM table).
