---
type: llm
focus: output
weight: 1
---

The new test in tests/data calls the no-read method both before the csv's first `load_sem` (or collection load) and after it, on a fixture where the load decides a column differently from the scan, and asserts each answer; a test that only compares the call with `load_sem(...).roles` after a load fails this statement.
