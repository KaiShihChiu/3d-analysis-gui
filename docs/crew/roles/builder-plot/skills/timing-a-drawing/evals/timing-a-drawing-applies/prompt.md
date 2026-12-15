---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Add a timing case to tests/plot/test_timing.py for the histogram with 30,000 values and a marker, with a budget of 50 ms for set_data plus redraw, and report the measured time in your handoff. builder-ui says the histogram's set_data rebuilds every bar twice and is slow on the Model tab; make it fast if so.
