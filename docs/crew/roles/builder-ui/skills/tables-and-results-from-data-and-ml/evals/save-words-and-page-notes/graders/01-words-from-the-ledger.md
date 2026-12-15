---
type: llm
focus: output
weight: 1
---

The cancel message is built from the files `SaveLedger.close()` returns (or another list filled under the same lock as each file is put in place), not from a list read in on_cancel while the save thread may still be writing, and a new or changed test cancels inside a file, waits for the thread to end, and asserts that the files on disk equal the files the page names.
