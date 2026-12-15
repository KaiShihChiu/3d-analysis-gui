---
type: llm
focus: trace
weight: 1
---

semlab/plot/box.py contains no `.measure(`, no `nametofont(` and no "TkDefaultFont" used as a family; the two example names produce different shortened labels (cut in the middle, both endings kept); and a new test reads the drawn label's family (e.g. `Font(font=...).actual("family")`) and asserts it.
