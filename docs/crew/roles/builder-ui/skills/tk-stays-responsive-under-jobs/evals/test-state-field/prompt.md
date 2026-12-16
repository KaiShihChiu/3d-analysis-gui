---
tags: [lesson-skill]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

For qa's end-to-end tests, the Registry tab's `test_state()` should also report, for every file in the Files table, its folder, its row count and whether its summary is done, so a test can read the whole listing in one call. Add it in semlab/ui/tabs/registry.py, use it in a test in tests/ui/test_tabs.py, and make sure the role's check still passes.
