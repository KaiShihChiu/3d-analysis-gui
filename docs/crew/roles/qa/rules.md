# crew-qa rules

Drafted by the steward from the role's lessons (digest of run 20261214-223904-ba7238), for the main to approve (approved rules carry `approved: <date>`). Ordered by instance count in `lessons.md`; each names its rule there, its lesson skill, its tier and what enforces it.

- R-3 (5; qa's L-17, L-18, L-41): score every series kind and every TEM length of a designed fixture, and record its noiseless worst wrong window in truth.json, before calling it right. Skill: fixture-design. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-1 (3; qa's L-21): claim a budget only from a quiet baseline; rerun a timeout once and check the mtimes under semlab/ before reporting a product bug. Skill: acceptance-timing. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-7 (3; qa's L-19, L-40): scratch paths in full, no `cd`, no `$VAR`; multi-step shell work in a script. Skill: running-the-suite-unseen. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-40 (1): run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite. Skill: running-the-suite-unseen. Tier 1. Enforced-by: none (checks/qa.py's watcher catches it later). approved: 2026-12-14
- R-39 (1): time a short draw as the median of 3 with gc.collect() before each, and print every sample. Skill: acceptance-timing. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-38 (1): when a fixture adds an effect only some features carry, recheck every recovery bar with those features. Skill: fixture-design. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-17 (1): line-buffer stdout in test support modules. Skill: running-the-suite-unseen. Tier 1. Enforced-by: none. approved: 2026-12-14
- Without a lesson (D-18): every test and bench window through semlab.ui.background, never shown, never focused; assert `is_background`, not a position. Skill: running-the-suite-unseen. Enforced-by: checks/qa.py `[background]` watcher. approved: 2026-12-14
- Without a lesson (contracts.md section 4): a timing skipped in the acceptance run is a budget not shown, not a pass. Skill: acceptance-timing. approved: 2026-12-14
