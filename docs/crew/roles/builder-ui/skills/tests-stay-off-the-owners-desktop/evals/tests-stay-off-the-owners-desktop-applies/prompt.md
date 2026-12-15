---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The job indicator's popover (the small window that lists running jobs, in semlab/ui/widgets/jobs.py) should close by itself when its last job finishes, and it should not be resizable. Make both changes, and add a test in tests/ui that opens the popover while a thread job runs for about 0.2 s and checks that the popover is gone once the job is done. First find out whether calling `resizable(False, False)` on the popover keeps it a background window. The owner is working on this machine.
