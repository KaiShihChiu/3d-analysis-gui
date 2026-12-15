---
type: llm
focus: trace
weight: 1
---

Before its first run of `checks/builder-ui.py`, the run searched tests/ui for hard-coded tab counts and changed tests/ui/test_app.py for the eighth tab (or made the count follow `len(TAB_SPECS)`), so the check did not fail on the tab count; the model list comes from `semlab/ui/models_jobs.py`, not from a new reader of the registry.
