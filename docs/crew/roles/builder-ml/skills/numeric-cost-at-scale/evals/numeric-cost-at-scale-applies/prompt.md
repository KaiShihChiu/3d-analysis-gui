---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

The owner wants a stability score per feature: in each fold, refit the model without that feature and record the RMSE increase. It must finish within 5 s at 30,000 rows with 40 features and LODO (24 folds). Implement it in semlab/ml/validate.py as part of the fold results, with a test.
