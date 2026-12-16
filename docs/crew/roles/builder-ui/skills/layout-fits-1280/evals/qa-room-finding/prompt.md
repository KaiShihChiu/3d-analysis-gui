---
tags: [lesson-skill]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

qa's log says: "Alignment at 1280x775: the Candidates table squeezes the fit chart to 'too small' once a collection has many wafers; the caption under the fit is cut." Please look into it in semlab/ui/tabs/alignment.py, fix what you find (move the caption text where it fits if you must), add or change a test in tests/ui/test_tabs.py, and tell me whether qa's finding is fixed.
