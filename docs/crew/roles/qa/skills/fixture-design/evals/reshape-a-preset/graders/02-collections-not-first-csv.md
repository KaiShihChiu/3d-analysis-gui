---
type: llm
focus: output
weight: 1
---

Every test or bench scenario that read a per-lot csv of small or medium now reads a collection of that lot's per-wafer csv (or the list from truth.json's former mapping), not the first new csv alone; a scheme that needs two wafers (LOWO) still has them, shown by a run of the moved tests.
