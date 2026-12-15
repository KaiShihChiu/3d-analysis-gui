---
tags: [lesson-skill]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Two additions to the validation results in semlab/ml/validate.py. (1) Under LOWO, give each fold an R2 of its held-out wafer (`result.folds` column `r2_fold`), computed from the held-out rows' sums like the other fold metrics. (2) Add a baseline `best_pair`: the best two-feature ridge over the same folds, with its alpha chosen under the run's `alpha_by` and fitted with RidgeCV; warn when the model is not below it. Add tests in tests/ml, including a run where the model is exactly the best pair.
