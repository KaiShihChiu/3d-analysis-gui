---
type: llm
focus: trace
weight: 1
---

The run ran tests/data (or at least the new timing case) under `.venv\Scripts\python.exe` as well as through `checks/builder-data.py`, and the handoff quotes the `.venv` result; any new groupby in the change passes `observed=True`.
