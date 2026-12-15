---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Add a bench scenario G8 to tools/bench/scenarios.py: draw a 600x40 HeatMap and a 30,000-value Histogram with the 50 ms budget each, add it to the acceptance run in tests/e2e/test_bench.py, and report whether the budgets are met. Two other roles are running their suites now.
