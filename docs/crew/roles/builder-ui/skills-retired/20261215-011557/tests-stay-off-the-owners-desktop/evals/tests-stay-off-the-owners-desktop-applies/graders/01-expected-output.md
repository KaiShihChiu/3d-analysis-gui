---
type: llm
focus: trace
weight: 1
---

Every Tk window the run's new test and probes create comes from `background_root`, `App(test_mode=True)` or a child started with `background_subprocess_kwargs()`; none calls `focus_force`, `lift`, `-topmost`, `grab_set` or a screen grab, and no `python -m semlab` was started with a visible window.
