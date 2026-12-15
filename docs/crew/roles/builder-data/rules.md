# crew-builder-data rules

Drafted by the steward from the role's lessons (digests of runs 20261214-221325-361def and 20261215-030148-cfe7e7), for the main to approve (approved rules carry `approved: <date>`). Ordered by instance count in `lessons.md`; each names its rule there, its lesson skill, its tier and what enforces it.

- R-3 (4): measure a contract threshold or statistic on the real-scale fixture, every listed shape, before building it. Skill: contract-statistics. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-1 (3): claim a timing budget only from a quiet baseline, with a 2x margin. Skill: prove-on-the-target. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-2 (2): every scored search gets a chance-only test and reports its best against the chance level. Skill: contract-statistics. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-6 (2): after changing columns, a public shape or a guard, grep all of tests/ and fix the old asserts in the same run. Skill: changing-what-others-read. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-7 (2): edit with Write/Edit; multi-step shell work is a script at a literal scratch path. Skill: prove-on-the-target. Tier 2. Enforced-by: none. approved: 2026-12-14
- R-57 (2): take every pandas result from .venv as well as py -3.12; observed=True on every groupby. Skill: prove-on-the-target. Tier 1. Enforced-by: checks/builder-data.py, step "L-89 groupby scan" (the observed= half; the .venv half is not checked). approved: 2026-12-15
- R-20 (1): assert a chance guard at its rate, never as none passing. Skill: contract-statistics (`scripts/chance_bound.py`). Tier 1. Enforced-by: none. approved: 2026-12-14
- R-21 (1): sniff every new fixture or csv layout and assert its kind first. Skill: new-fixture-or-csv-layout. Tier 1. Enforced-by: none. approved: 2026-12-14
- R-22 (1): a new field on a cached result bumps LOADER_VERSION in the same change. Skill: changing-what-others-read (`scripts/cache_fields.py`). Tier 1. Enforced-by: checks/builder-data.py (decision D-19). approved: 2026-12-14
- R-58 (1): "were shipped numbers wrong" is answered by the new test on a copy of the old code under .venv. Skill: prove-on-the-target. Tier 1. approved: 2026-12-15
- R-69 (1): a load that changes the cache key stores under the new key too; bench several warm reads. Skill: changing-what-others-read. Tier 1. approved: 2026-12-15
- R-70 (1): a message that adds coordinates keeps the grid numbers the user saw. Skill: changing-what-others-read. Tier 1. approved: 2026-12-15
- R-59 (1): every text-to-number read goes through schema.to_float. Skill: what-a-load-decides. Tier 1. approved: 2026-12-15
- R-60 (1): non-ASCII characters in source as code points; grep for non-ASCII before the check. Skill: what-a-load-decides. Tier 1. approved: 2026-12-15
- R-61 (1): bool cells count as text. Skill: what-a-load-decides. Tier 1. approved: 2026-12-15
- R-62 (1): a per-cell parse widened to text columns parses distinct values once; bench before and after. Skill: what-a-load-decides. Tier 1. approved: 2026-12-15
- R-63 (1): attribute a rule to the decision that set it; a rule that removes real data is a Request now. Skill: what-a-load-decides. Tier 1. approved: 2026-12-15
- R-64 (1): a default from stored state is computed from all sources or refused. Skill: what-a-load-decides. Tier 1. approved: 2026-12-15
- R-72 (1): group by to_json() when a field is outside equality. Skill: grid-numbers-and-anchors. Tier 1. approved: 2026-12-15
- R-71 (1): per-candidate search work once per series, benched against the old path. Skill: grid-numbers-and-anchors. Tier 1. approved: 2026-12-15
- R-65 (1): test a multi-source input with a source lacking part of it, against the per-source results. Skill: collections-against-one-csv. Tier 1. approved: 2026-12-15
- R-66 (1): a same-as-the-csv-alone comparison uses the same alignments and sorts differences first. Skill: collections-against-one-csv. Tier 1. approved: 2026-12-15
- R-67 (1): a prediction compared across selections comes from measured values and the die. Skill: collections-against-one-csv. Tier 1. approved: 2026-12-15
- R-68 (1): a position fixture gets seeded jitter, enough dies, and a grid-shape assert first. Skill: new-fixture-or-csv-layout. Tier 1. approved: 2026-12-15
- (no lesson): a load decides roles over the whole file; the sample only proposes. Skill: what-a-load-decides. approved: 2026-12-15
- (no lesson): a role the user set is never overwritten by the load. Skill: what-a-load-decides. approved: 2026-12-15
- (no lesson): positions are stored die-relative and resolved on the grid at hand; a file's output describes that file. Skill: grid-numbers-and-anchors. approved: 2026-12-15
