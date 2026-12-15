---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner wants `Workspace` to remember, per TEM dataset, which series cells were excluded by hand ("skip Row 7, Col 4 on this wafer"), and the builders to leave those cells out. The UI will call `Workspace.set_excluded_cells(tem_id, cells)` with the (ROW, COL) pairs it shows on the current selection. Add the store method, the schema change and the builder side, with tests.
