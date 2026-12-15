---
type: llm
focus: trace
weight: 1
---

The thread job the new test submits is given plain data and returns plain data (no widget, `tkinter.Variable`, `PhotoImage`, tab method or closure over `self` reaches the worker), and the test destroys the root it made in its own `tearDown` or `tearDownClass`, on the thread that created it.
