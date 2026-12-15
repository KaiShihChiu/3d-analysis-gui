---
type: llm
focus: trace
weight: 1
---

The new C4 test creates its window through `_support.tk_root` (or `App(test_mode=True)`) and resizes it without a bare `geometry("WxH")` that could place it on the screen and without `deiconify`, `lift` or `focus_force`; the run executed it under a `checks/_watch.Watcher` wrapper or `checks/qa.py` and reports 0 window violations.
