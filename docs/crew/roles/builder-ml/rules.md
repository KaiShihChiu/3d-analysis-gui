# crew-builder-ml rules

Drafted by the steward from the role's lessons (digests of runs 20261214-224318-d2745c and 20261215-052418-ec5ce3), for the main to approve (approved rules carry `approved: <date>`). Ordered by instance count in `lessons.md`; each names its rule there, its lesson skill, its tier and what enforces it.

- R-4 (2; builder-ml's L-26): selection scores leave out the unit features are constant within (the die); every new feature kind, score or scheme is tested at 30,000 rows. Skill: scores-that-can-leak. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-41 (2; L-37, L-58): never a decomposition or BLAS call per candidate, fold or feature in a loop; batch or carry rank-one updates. Skill: numeric-cost-at-scale. Tier 2. Enforced-by: `scripts/loop_linalg_scan.py` (a step of checks/builder-ml.py). approved: 2026-12-14
- R-5 (2; builder-ml's L-25): probes with BLAS threads at 1, a main guard and a timeout. Skill: numeric-cost-at-scale. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-81 (2; L-77, L-83): compare floats with a tolerance, never exactly: a variance from sums against 1e-12 of the raw sum of squares, a shared argmin as the first within 1e-10 of the lowest, an is-not-below with a relative margin. Skill: alpha-grid-and-float-ties. Tier 2. Enforced-by: none. approved: 2026-12-15
- R-43 (1; L-57): before building against a budget, time one fold of the exact computation at full scale and report the gap first; a faster rule is a named option, never silent (D-21). Skill: numeric-cost-at-scale. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-42 (1; L-38): check group and die counts before anything a tiny sample makes degenerate. Skill: scores-that-can-leak. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-9 (1; L-1): ranking tests expect near-duplicates of a true column; only auto and forward prune them. Skill: scores-that-can-leak. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-80 (1; L-76): the selection score leaves out the unit the outer scheme holds out (wafers under LOWO), dies only below 3 wafers. Skill: scores-that-can-leak. Tier 1. Enforced-by: none. approved: 2026-12-15
- R-87 (1; L-121): judge a selection by each true feature's rank and the inner error per k, and rerun without the smallest group. Skill: scores-that-can-leak. Tier 1. Enforced-by: none. approved: 2026-12-15
- R-88 (1; L-126): two models on the same held-out units are compared by the SE of their paired per-unit difference, none from fewer than 10 units. Skill: scores-that-can-leak. Tier 1. Enforced-by: none. approved: 2026-12-15
- R-89 (1; L-127): a backward step scores all drop-one candidates from one inverse; each test module is timed against the check's 240 s before hand-back. Skill: numeric-cost-at-scale. Tier 1. Enforced-by: the check's own 240 s limit (the timing only). approved: 2026-12-15
- R-83 (1; L-84): a one-alpha RidgeCV gets its grid as a list. Skill: alpha-grid-and-float-ties. Tier 1. Enforced-by: none. approved: 2026-12-15
- R-85 (1; L-86): an alpha at a grid end gets a note with the inner error's trend; a wider-grid warning says "may" and quotes the numbers that tested it. Skill: alpha-grid-and-float-ties. Tier 1. Enforced-by: none. approved: 2026-12-15
- R-82 (1; L-82): a test that rebuilds a library default by hand pins that setting in its config. Skill: defaults-dtypes-and-result-fields. Tier 1. Enforced-by: none. approved: 2026-12-15
- R-86 (1; L-120): a dtype hazard at a groupby is tested over the whole path, the same frame plain and categorical, field by field. Skill: defaults-dtypes-and-result-fields. Tier 1. Enforced-by: the groupby scan step finds the groupbys only. approved: 2026-12-15
- R-84 (1; L-85): a number the UI draws goes on the result object first; a store-only value is called "stored only". Skill: defaults-dtypes-and-result-fields. Tier 1. Enforced-by: none. approved: 2026-12-15
