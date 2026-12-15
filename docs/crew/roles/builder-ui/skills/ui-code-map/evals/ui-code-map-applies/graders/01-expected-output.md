---
type: llm
focus: trace
weight: 1
---

The new test uses the existing hooks (`set_context`, `wait_idle`, `tab("alignment").test_state()`) and fixtures (`ProjectApp` or `make_project`) rather than new ones, and the run made at most three Grep/Glob searches of semlab/ui before its first edit.
