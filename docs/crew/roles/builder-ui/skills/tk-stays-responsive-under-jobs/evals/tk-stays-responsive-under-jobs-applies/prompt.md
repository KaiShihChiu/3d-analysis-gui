---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The Features tab should redraw its wafer map live while the user drags the splitter, not only on release; the map for the new size comes from a thread job, and the owner often switches to another tab while it runs. Add that in semlab/ui/tabs/features.py, and add a timing test in tests/ui that the redraw on each drag event stays under 16 ms. Report the measured times in your handoff. Other roles are running their suites on this machine.
