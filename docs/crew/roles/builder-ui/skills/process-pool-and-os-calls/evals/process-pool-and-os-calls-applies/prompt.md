---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Pool workers should run at idle priority while the App window is minimised and go back to below-normal when it is restored. Add this to semlab/runtime/jobs.py (a call into each worker) and a test in tests/ui/test_runtime_jobs.py. First write a quick probe script in your scratch folder to see how long switching the priority of 16 workers takes, and report it.
