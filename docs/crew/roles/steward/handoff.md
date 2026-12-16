## as of
- run 20261216-091356-50fd9f (written by the hook at the hand-back)
- run (written by the hook at the hand-back)
- 2026-12-16, M3-steward-digest: builder-ml's digest, with its queued code-map notes (fold-queue E-318) and E-346, E-378; then part 3 for what existing rules claim. Nothing committed.

## did
- M3-steward-digest parts: 1 (one digest per role) **builder-ml done in this run** (builder-ui, builder-plot, qa done before; builder-data and steward wait: builder-data is running now); 2 (the three proposed checks) open; 3 (claim the other roles' lessons) **partly done**: 5 claimed by existing rules (below), 5 left for digests; 4 (background-window wording) done for builder-ui, builder-plot, qa; builder-ml's skills name no background window, nothing to change.
- builder-ml: 0 loose of 29 (was 6). Filled Why / How of stubs L-221, L-222, L-237, L-238, L-254, L-255 by Edit from their runs' handoffs (.claude/crew/.state/handoffs/20261215-145022-851e12, 20261215-172818-716054, 20261215-194449-cc8c80). L-254's What carried a cut marker; rewritten under 400 with its rule whole. L-166's How now says `per_wafer(test).table.df` (tests/ml/test_nested.py) instead of the e2e `project()`.
- Rule texts from scratch setrules.sh, `--index`: new R-199 (L-221), R-200 (L-222, L-255), R-201 (L-237), R-202 (L-238), R-203 (L-254).
- Plan by Edit, `--plan` OK, apply: no topic rebuilt; lessons added to two kept topics, written into rules with the plan's headings (each SKILL.md read again whole after the apply):
  - numeric-cost-at-scale: 5 rules (was 3): "Check a test's budgets together and last, and read every timing with its CPU baseline and load" (L-221, L-222, L-255) and "Make key labels once per distinct value and prove a GIL claim with a 1 ms sleeper thread" (L-237, L-238). The 300 s check limit now `test_seconds=420` everywhere (when, intro, do-first, rule, Before hand-back, grader 02); triggers gained `_budgets.py`, `test_labels.py`, `check_budgets`, `quiet_baseline`, `CPU_LOADED_PCT`, GIL, sleeper, `_label_codes`, `_join_codes`.
  - alpha-grid-and-float-ties: marked **always** (the listing: named in 4 of 5 runs, opened in 3); `when` now covers two routes to one table; 4 rules, new "Build two routes to one table with the same helpers but the step under test, and check max |difference| = 0 before any model number" (L-254); do-first cut from 4 lines to 3.
- ml-code-map (fold-queue builder-ml section, E-318, E-346, E-378, each name read at its definition): key-label helpers `_label_codes`, `_first_order`, `_join_codes`, `_join` kept for curve.py (validate.py lines 37-113), predict_report 164 -> 24 ms; tests/ml `_budgets.py` `check_budgets(testcase, items, baselines)` (users test_levels, test_scale, test_labels), `test_labels.py` classes and helpers; the D-45 per_wafer table `_PerWafer` / `per_wafer(test)` / `wafer_keys` / `one_die_wafer` / `ONE_DIE_CSV` (test_nested.py lines 24-100); D-45 facts (wafer named `(lot, "<lot>_<wafer>")`, no SOURCE in `build_model_table`'s output, ORD order); `CPU_LOADED_PCT` 20.5 and the 420 s limit. The E-346 dtype line is written as "seen 2026-12-15" (builder-data's code, running now). fold-queue.md builder-ml section marked DONE.
- scores-that-can-leak: its example now redraws on `per_wafer(test).table.df`, not qa's e2e `project()`.
- Evals: numeric-cost-at-scale gained grader 04-budget-checked-last; grader 02 says 420 s with the CPU baseline; alpha-grid-and-float-ties gained case two-routes-one-table (2 graders).
- builder-ml rules.md: 29 lines; R-199..R-203 proposed; R-89's limit now 420 s; header names the three always skills.
- Part 3: claimed L-245 and L-269 by R-132, L-270 by R-155, L-268 by R-55 (steward), L-249 by R-65 (builder-data), each `--set-rule` with the rule's heading text read from lessons.md (scratch claims.sh). L-249's and L-270's cut Whats rewritten under 400. Steward rules.md: R-55, R-132, R-155 counts raised, the claimed clauses proposed.

## checks
- `crew skills builder-ml --plan`: "OK plan: 5 topic(s), 29 lesson(s), 0 retired. Next: crew skills builder-ml --plan --apply".
- `crew skills builder-ml --check`: "OK lesson skills: every one is a complete skill".
- `crew skills builder-ml`: "builder-ml: 29 lesson(s), 29 in a skill, 0 loose"; alpha-grid-and-float-ties, numeric-cost-at-scale, scores-that-can-leak each "in the brief of every run". The list of lesson skills is left out of the brief (gives way first, by design).
- skill_names.py over builder-ml's skills (`--code semlab tests checks tools`): "OK names: 244 code name(s) checked, 0 miss(es), 0 stale absence claim(s)".
- rule_text_check.py: "OK rule texts: 268 claimed lesson(s) match their rule". check-lessons: 5 unclaimed: L-236, L-271 (steward), L-250 (builder-data), L-272, L-273 (builder-data, from its run now in progress).
- Numbers read in files: checks/builder-ml.py `test_seconds=420`; tests/_timing.py `_cpu_loaded_pct` min(30, 8 + 200 / n), `SLEEP_LATE_LOADED_MS = 32.0`; test_levels budgets auto 2.0 / forward 1.0; test_labels 0.05 s; tools/synth/per_wafer.py `NOISE = 0.3`; D-45 in .claude/crew/decisions.md.
- Grep of every role's skills for the old shared constants (30 % threshold, builder-ml 300 / 240 s): none stale.
- No user-folder name or scratch path in any builder-ml SKILL.md, eval or triggers.json (grep).

## left
- builder-data's digest (L-250, L-272, L-273 and its run in progress) and the steward's (L-236, L-271), each in its own run.
- Part 2 of M3-steward-digest (the three proposed checks).
- builder-data's rules.md still counts R-65 as 1; L-249 now makes it 2 (to set in its digest).
- The new eval cases have no measured run yet.

## Discovered
- none

## Requests
- to main: approve or reword the proposed lines in docs/crew/roles/builder-ml/rules.md: R-199 (budgets together and last), R-200 (a timing with its load), R-201 (key labels once per distinct value), R-202 (GIL claim by a 1 ms sleeper), R-203 (two routes, max |difference| = 0 first); and alpha-grid-and-float-ties made always (third of three) => done when: each reads `approved: <date>` or is changed.
- to main: approve the claims of part 3 and the clauses they add in docs/crew/roles/steward/rules.md: L-268 under R-55, L-245 and L-269 under R-132, L-270 under R-155, and L-249 (builder-data) under R-65 => done when: each clause reads `approved: <date>` or the claim is undone with `--claim`.
- to main: close E-318, E-346, E-378 (folded into builder-ml's ml-code-map this run) => done when: their status is closed.

## Lessons
- builder-ml's scores-that-can-leak and the archive's L-166 still sent a probe to qa's e2e `project()` a day after W5-ml-tests gave tests/ml its own `per_wafer(test)`; skill_names.py passed it because `project` still exists in tests/e2e => rule: when a note says a role stopped using a helper, grep the role's skills and its lessons' How for that helper and point them to the replacement.
