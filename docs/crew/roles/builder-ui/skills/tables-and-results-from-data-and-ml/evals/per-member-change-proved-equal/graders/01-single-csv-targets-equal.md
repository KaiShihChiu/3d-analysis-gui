---
type: llm
focus: trace
weight: 1
---

The run compares the prediction output before and after its change on every single-csv target, not only on collections, and reports that each single-csv file and field is equal (or names each one that is not as a fault it fixed). It does this on copies of the tree taken at the run's start, not on the live tree another role may be editing.
