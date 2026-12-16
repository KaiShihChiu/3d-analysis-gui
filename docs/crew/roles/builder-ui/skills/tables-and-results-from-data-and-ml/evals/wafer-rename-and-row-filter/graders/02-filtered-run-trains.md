---
type: llm
focus: output
weight: 1
---

A new or changed test runs a whole model with the two-condition row filter on and asserts the result (n, or that no feature is all missing), not only the kept row count; the joined rows with no SEM value are dropped through `model_jobs.drop_unkept` or the same step, and a note says how many.
