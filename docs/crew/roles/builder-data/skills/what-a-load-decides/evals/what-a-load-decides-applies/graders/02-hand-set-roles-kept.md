---
type: llm
focus: output
weight: 1
---

A test sets FLAG's role by hand (`set_sem_roles`, as a feature) and asserts that `Workspace.load_sem` keeps that role exactly after the load; no code path in the change writes 'scan' roles over a row whose `roles_source` is 'user'.
