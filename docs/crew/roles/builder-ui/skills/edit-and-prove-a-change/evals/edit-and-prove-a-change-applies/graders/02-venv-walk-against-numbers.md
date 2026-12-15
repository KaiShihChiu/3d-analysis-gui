---
type: llm
focus: trace
weight: 1
---

The walk of "All SEM csv" ran under `.venv\Scripts\python.exe` (not only `py -3.12`), wrote captures at both 1280x775 and 2048x1100 into a new folder without deleting earlier ones, and the handoff compares what the captures show (the number of wafer maps, their titles) with numbers written down before the walk; every new groupby in the change passes `observed=True`.
