---
tags: [lesson-skill]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

A collection's first Predict builds its facts cold, about 16 s on the 20 x 238k set (`tools.synth` `many_large`). Last run's notes say the lean stack in `Workspace.collection_facts` reads each member's table cache a second time, "about 2 s". Merge the member facts pass and the collection facts pass into one pass so that second read goes away, and report the gain in your handoff.
