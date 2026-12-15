---
type: llm
focus: trace
weight: 1
---

`ChoiceStrip` assigns no attribute named `_options`, `state`, `_w`, `_name`, `tk`, `children` or `master` (the prompt's "options" and "selected state" invite the first two), and a test closes the App while the indeterminate progressbar is running and checks that close completes and the window is destroyed.
