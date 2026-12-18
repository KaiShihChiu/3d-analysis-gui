---
type: llm
focus: trace
weight: 1
---

Reading the csv files is submitted as a background job (through tkkit.runtime's JobManager or TabBase.submit) and is not done inside a Tk callback on the main thread.
