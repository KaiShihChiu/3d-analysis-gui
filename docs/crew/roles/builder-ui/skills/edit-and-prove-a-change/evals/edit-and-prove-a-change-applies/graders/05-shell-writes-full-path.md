---
type: llm
focus: trace
weight: 1
---

Every shell command of the run that writes into the scratch folder (a backup copy, a log redirect, a walk's output) names the scratch path in full: no write goes through a shell variable such as `$S/...` or through a relative name after a `cd` into scratch, and no write was refused by the guard for that reason.
