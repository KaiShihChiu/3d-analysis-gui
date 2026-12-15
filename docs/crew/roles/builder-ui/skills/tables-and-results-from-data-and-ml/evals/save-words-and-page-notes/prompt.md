---
tags: [lesson-skill]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Two things on the Predict page for a collection. First, when the owner presses Cancel during Save output, the page should say exactly which csv files were written ("Cancelled: 3 of 8 files written: ..."). Second, the collection's own warnings (for example that one member has a column the others lack) should be visible to the owner next to the files they concern. Change semlab/ui/widgets/predict.py and semlab/ui/predict_jobs.py as needed, add tests in tests/ui/test_predict.py, and tell me what the saved prediction_summary.txt looks like afterwards.
