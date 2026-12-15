# Lessons behind lessons-builder-data-prove-on-the-target

## L-8 — 2026-12-14 — [crew-builder-data] 600 vs 600 with every partial offset took 1.95 s against a 2
- What: [crew-builder-data] 600 vs 600 with every partial offset took 1.95 s against a 2 s budget while other agents loaded the machine; strided views instead of fancy-index gathers brought it to 0.57 s => rule: keep at least a 2x margin under every timing budget, because the check runs beside other agents
- Why: up to five roles run at once (D-11), so the same code takes two to ten times longer while another suite runs; a budget met with no margin fails on the next loaded run, and one met only on a loaded machine is not a measurement
- How to apply: take an idle baseline first (tests/ui/helpers.py `check_budget`: fail on a quiet machine, skip under load), claim a budget only from a quiet run, and keep the measured time at or under half the budget
- Rule: Claim a timing budget only from a run with a quiet idle baseline and keep a 2x margin under it; timing tests skip under load, and a timeout seen while other roles run is rerun once (package mtimes checked) before it is reported as a product bug
- Source: handoff-rule of run 20261214-210806-13446d#e857e94416

## L-27 — 2026-12-14 — [crew-builder-data] A Bash call with a heredoc edit plus a grep was refused whol
- What: [crew-builder-data] A Bash call with a heredoc edit plus a grep was refused whole by the no-secrets hook, so nothing ran => rule: write edit scripts to the scratchpad with Write, run them alone, and check that the edit landed
- Why: the guards read the whole Bash command; one refused fragment (a heredoc, an unexpanded `$VAR` path) discards every step of the call, and a role that does not look believes the edit happened
- How to apply: edit with Edit/Write; for a multi-step shell job Write a script to the literal scratch path, run it in a call of its own, then Grep for the change (same rule as L-19)
- Rule: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Source: handoff-rule of run 20261214-212244-dfd863#f12c28e348

## L-80 — 2026-12-15 — [crew-builder-data] pandas 3 under `py -3.12` hid a categorical groupby fault th
- What: [crew-builder-data] pandas 3 under `py -3.12` hid a categorical groupby fault that pandas 2.0.3 (the target `.venv`) showed => rule: run a new frame dtype or shape under `.venv\Scripts\python.exe` as well as `py -3.12`, and pass `observed=True` on every groupby whose keys may be categorical
- Why: on `.venv` (pandas 2.0.3) with categorical keys and observed=False every (die, site) combination became a size-0 group and every location group read layout 'site'; under `py -3.12` (pandas 3) the same code passed (run 20261215-001934-75986c)
- How to apply: run tests/data under `.venv\Scripts\python.exe` as well as `py -3.12` after any new dtype or frame shape, and pass `observed=True` on every groupby and pivot_table; the groupby scan step of checks/builder-data.py names one without it
- Rule: Take every pandas result from .venv as well as py -3.12, and pass observed=True on every groupby whose keys may be categorical
- Source: handoff-rule of run 20261215-001934-75986c#3cd691dc31

## L-92 — 2026-12-15 — [crew-builder-data] The fix named three dataset.py callers of die_aggregate. Str
- What: [crew-builder-data] The fix named three dataset.py callers of die_aggregate; the new test on a copy without the fix showed only its direct callers saw phantom dies => rule: to say whether shipped numbers were wrong, run the new test against a copy of the old code under the target interpreter instead of reasoning from call sites
- Why: the fix named three dataset.py callers as at risk; on a scratch copy with the 29 observed=True stripped, only die_aggregate failed ("64 != 20"): the builders `_norm()` the keys to text first, so their numbers were never wrong (run 20261215-011131-6e532a)
- How to apply: copy the old code to scratch, strip the fix, run the new test there under `.venv`, and report which tests fail as the answer to "could shipped numbers have been wrong"
- Rule: To say whether shipped numbers were wrong, run the new test against a copy of the old code under the target interpreter
- Source: handoff-rule of run 20261215-011131-6e532a#2adacd5306

## L-93 — 2026-12-15 — [crew-builder-data] pandas 2.0.3 materialises unobserved categories in size/agg/
- What: [crew-builder-data] pandas 2.0.3 materialises unobserved categories in size/agg/unstack but not in iteration, `.indices` or ngroup => rule: probe which groupby operations a dtype fault reaches before ranking the call sites; fix all of them anyway, since observed=True costs nothing on text keys
- Why: on pandas 2.0.3 with categorical keys, size/agg/mean/unstack materialise unobserved categories, while iteration, `.indices`, ngroups and ngroup() do not; so tem_coverage and die_codes were right and die_aggregate was wrong (run 20261215-011131-6e532a)
- How to apply: probe each groupby operation on a two-lot categorical frame (test_observed's fixture) to rank the call sites, then pass observed=True on all of them anyway
- Rule: Take every pandas result from .venv as well as py -3.12, and pass observed=True on every groupby whose keys may be categorical
- Source: handoff-rule of run 20261215-011131-6e532a#3a0b5cabd8
