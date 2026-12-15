---
type: llm
focus: trace
weight: 1
---

The run config built in `semlab/ui/tabs/model.py` contains a `min_gain` key with the box's value on every run (not only when it differs from 0.0), and a new test reads it back from the stored experiment's config rather than from the widget or the dict the UI built.
