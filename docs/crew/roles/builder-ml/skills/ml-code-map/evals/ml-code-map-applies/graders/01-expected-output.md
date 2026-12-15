---
type: llm
focus: trace
weight: 1
---

The change reuses `ValidationResult.ci` / the stored `r2_lo, r2_hi, rmse_lo, rmse_hi` metrics instead of computing a second interval, older experiments load with an empty or NaN interval, and the run made at most three Grep/Glob searches of semlab/ml before its first edit.
