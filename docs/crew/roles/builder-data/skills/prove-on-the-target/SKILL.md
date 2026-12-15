---
name: lessons-builder-data-prove-on-the-target
description: Use when you prove a change in semlab/data or tests/data with the check, the target interpreter, a timing or a counter-proof, which is every run of this role.
---

# prove-on-the-target

A change proved under `py -3.12` alone, timed beside four other roles, or judged "harmless" from call sites is not proved: pandas 2.0.3 in `.venv` is what the owner runs, a loaded machine gives no time, and only a test run on the old code says what shipped wrong.

## Do first

- Run tests/data under `.venv\Scripts\python.exe` too; `observed=True` on every groupby.
- "Were shipped numbers wrong?": run the new test on a scratch copy of the old code.
- Times at most half the budget, from a quiet baseline; edits by Edit/Write only.

## Rules

### Take every pandas result from .venv as well as py -3.12, and pass observed=True on every groupby

After any new dtype or frame shape, run `.venv\Scripts\python.exe -B -W always -m unittest discover -s tests/data -t .` beside the check (which runs on `py -3.12`). Pass `observed=True` on every `groupby` and `pivot_table` in semlab/data, also where the keys look like text today: probing which operations a dtype fault reaches ranks the call sites, but all of them get the fix, since it costs nothing on text keys.

Why: the collection frame's SOURCE/LOTID/WAFERID/CAREAREA are categorical. On pandas 2.0.3 with observed=False, `size`/`agg`/`mean`/`unstack` materialise every combination (iteration, `.indices` and `ngroup` do not): every location group read layout 'site' and `die_aggregate` gave phantom wafers, while pandas 3 under `py -3.12` passed.

Example: `features.die_aggregate` on a two-lot collection gave 64 rows for 20 dies until `observed=True`; tests/data/test_observed.py `test_fixture_has_the_fault` keeps the fixture honest. The step "L-89 groupby scan" of `checks/builder-data.py` names any groupby in semlab/data without `observed=`.

Lessons: L-80, L-93

### To say whether shipped numbers were wrong, run the new test on a copy of the old code under .venv

Copy the old code to the run's scratch folder, strip the fix there, run the new test on it with `.venv`, and report which tests fail. That list, not a reading of the call sites, answers "could the owner have seen wrong numbers".

Why: the observed fix named three dataset.py callers of `die_aggregate` as at risk; on the stripped copy only `die_aggregate` itself failed ("64 != 20"), because the builders `_norm()` the keys to text first.

Example: run 20261215-011131-6e532a: scratch `old/` with the 29 `observed=True` removed, `.venv ... tests.data.test_observed`: "FAILED (failures=2)", `test_dies_in_common` and `test_die_aggregate_every_how` only.

Lessons: L-92

### Claim a timing budget only from a quiet baseline and keep a 2x margin under it

Take an idle baseline first, keep the measured time at or under half the budget, say in the handoff whether the machine was quiet, and when a budget fails find the slow step rather than retrying. A timing test skips under load instead of failing.

Why: 600 vs 600 with every partial offset took 1.95 s against a 2 s budget while other agents loaded the machine; strided views instead of fancy-index gathers brought it to 0.57 s.

Example: the handoffs quote "quiet: svd400 baseline 0.078-0.083 s" before the bench table; tests/ui/helpers.py `check_budget` is the quiet-baseline pattern (fail on a quiet machine, skip under load).

Lessons: L-8

### Edit with Write/Edit and run multi-step shell work as a script at a literal scratch path

Use the Edit and Write tools for every file change. Put a loop or a multi-step job (a bench, an unfix copy) in a script written to the scratch folder by its full path, run it in a call of its own, and confirm the result with Grep.

Why: a Bash call holding a heredoc edit plus a grep was refused whole by the no-secrets hook, so nothing ran; a path written as `$S/...` is refused too, because the guard does not expand it.

Example: `bench.py` and `unfix.py` live in `C:/Users/.../scratchpad/crew/builder-data/<run>/` and run as `.venv/Scripts/python.exe C:/Users/.../bench.py`.

Lessons: L-27

## Before hand-back

- `py -3.12 -I checks\builder-data.py` OK, including "OK groupby scan" and the cache-fields step.
- `.venv\Scripts\python.exe -B -W always -m unittest discover -s tests/data -t .` OK with no Warning line, quoted in the handoff.
- Each timing quoted with its budget, its margin and whether the machine was quiet. Nothing that opens a window was run (tests/ui, tests/e2e b/c/d/e_model).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
