## as of
- run 20261216-210056-4e5673 (written by the hook at the hand-back)
- run (written by the hook at the hand-back)
- 2026-12-16, builder-ui's digest: the 10 loose lessons of W6-ui-small, W6-ui-scope-rows and W6-ui-after-scope (L-280, L-281, L-282, L-285, L-286, L-287, L-294, L-295, L-296, L-297). Nothing committed. Only builder-ui's digest; the steward's own digest and the open notes were not started.

## did
- docs/lessons.md (Edit): the Why and How of the ten stubs filled from their runs' handoffs (.claude/crew/.state/handoffs/20261216-095507-c64356, 20261216-151353-0538b2, 20261216-180211-3e81fb), each code name read in the code first (`_fit_setup` minsize, `Card._place_busy`, `_hold_ready`, `_hold_rows_line`, `_drop_tcl_commands`, `_freeze_heap`, `draw_turn`, `DRAW_GAP_S`, `_budget_log`, checks/_common.py's own SEMLAB_BUDGET_LOG, `BarFit120`, `SmallWindow120`, contextbar `GAP = 12`). L-280's cut What rewritten under 400 with the rule whole, the numbers moved to Why.
- Rule texts from a scratch setrules.sh, then `--index`: new R-206..R-215, one per lesson.
- Plan by Edit, `--plan` OK, `--plan --apply`: no topic rebuilt; lessons added to three kept topics, each written into rules with the plan's heading:
  - edit-and-prove-a-change (always): the .venv rule now holds number proofs and quoting the interpreter (L-285); the every-state rule holds empty states and reading each pane behind a note (L-287); new rule "While another role edits a shared package, walk on a copy of the run-start tree ..." (L-282). Do-first stays 5 lines; two Before hand-back lines widened.
  - tk-stays-responsive-under-jobs (always): the timing rule keeps every verdict in the budget log (L-297); new rules "When a stall shows only inside the full suite, time the collector and count live Apps ..." (L-294), "Keep a card's size while it is busy or reloading ..." (L-295), and without a lesson, as the main asked, "Run a deferred chart draw through TabBase.draw_turn ..." (one chart draw per Tk pass). Do-first stays 3 lines.
  - layout-fits-1280: rule 1 now "Walk and test 1280x775 at 96 and 120 dpi ..." with the bar-fit case (L-286); new rules "Say client or frame with every window size ..." (L-296) and "Keep a Configure-driven layout from rocking: reserve a toggling scroll bar's width, and run the whole tests/ui ..." (L-280, L-281). Do-first stays 7 lines (two merged); triggers gained BarFit, contextbar, state.json, client, scroll bar, `_fit_setup`.
- ui-code-map: two lines named a removed `kept_rows`; now `_kept` (the context manager that raises `NoRowKept`) and `collection_facts_in_scope`, read in semlab/ui/project.py.
- Evals: tk-stays-responsive-under-jobs case busy-mark-and-suite-stall (3 graders), layout-fits-1280 case top-bar-control-and-scrolled-column (3 graders).
- builder-ui rules.md (30 lines): R-208/R-209/R-211, R-210/R-214/R-206/R-207, R-212/R-213/R-215 and the draw_turn line, all proposed; R-15/R-111 joined R-5's line to stay at 30.

## checks
- `crew skills builder-ui --plan`: "OK plan: 8 topic(s), 90 lesson(s), 0 retired".
- `crew skills builder-ui --check`: "OK lesson skills: every one is a complete skill".
- `crew skills builder-ui`: "90 lesson(s), 90 in a skill, 0 loose"; the three always skills each "in the brief of every run".
- skill_names.py over builder-ui's skills (`--code semlab tests checks tools --known _options,self._options,GetActiveWindow,spawn_main,before_src`): "OK names: 830 code name(s) checked, 0 miss(es), 0 stale absence claim(s)". The known names are tkinter, Win32 and multiprocessing internals and a scratch folder name in older text.
- rule_text_check.py: "OK rule texts: 283 claimed lesson(s) match their rule". check-lessons: 14 unclaimed, none builder-ui's (L-236, L-271, L-274 steward; L-275, L-276, L-288..L-291 and others of qa, builder-plot, builder-data).
- No scratch path in the three edited SKILL.md files (grep). Nothing run that shows a window.

## left
- The steward's own digest (L-236, L-271, L-274) and the other roles' unclaimed lessons in their own digests; part 2 of M3-steward-digest (the three proposed checks).
- process-pool-and-os-calls: hint followed in 2 of 7 runs; its `when` already says why to open it, not changed this run.
- layout-fits-1280, ui-code-map, widget-subclass-and-close and tables-and-results-from-data-and-ml are "used in every run" and stay hinted: the always slots are full.
- The new eval cases have no measured run yet.

## Discovered
- none

## Requests
- to main: approve or reword the proposed lines in docs/crew/roles/builder-ui/rules.md (R-206..R-215 and the draw_turn line) => done when: each reads `approved: <date>` or is changed.

## Lessons
- none
