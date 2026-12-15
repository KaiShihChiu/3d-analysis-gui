## as of
- run 20261215-085326-a9cfc3 (written by the hook at the hand-back)
- 2026-12-15, builder-plot digest (the hook writes the run id)

## did
- Filled Why and How of builder-plot's 12 stubs in docs/lessons.md from their 5 source handoffs: .claude/crew/.state/handoffs/20261214-230956-f5819f, 20261215-011141-2c090d, -023534-aa765d, -070620-3becf0 and -072304-5787ee. The stubs were L-67, L-68, L-90, L-91, L-116, L-117, L-152..L-157.
- Set the rule texts from scratch `setrules.sh` (one variable per rule), then ran `--index`, all before the apply.
  - Widened R-18 (L-22 joined by L-153): "...the cached text_width of the painter that draws it...".
  - Narrowed R-30 (L-34) to heat map column names only (E-222).
  - New rules: R-98 (L-155: titles cut only by `core.truncate_words`, judged by contracts 3.3), R-99 (L-116, L-156), R-100 (L-90, L-117), R-101 (L-91), R-102 (L-67), R-103 (L-68, L-152), R-104 (L-154, L-157).
- plan.json: 6 topics, 24 lessons, none retired. The 12 loose lessons went as follows:
  - chart-text-and-labels (now always): L-153 (in the measure rule with L-22), L-155 (new rule on title cuts), L-116 and L-156 (new rule: test a text rule on every widget class and at 240 px).
  - layout-at-canvas-sizes (new): L-90 and L-117 (place a text from its rectangle), L-91 (index marks with x not from 0), L-67 (a fresh Toplevel per sized chart). It also has a rule with no lesson from contracts 3.3: fall back to a smaller factor, and min(n, 3) bars.
  - timing-a-drawing: L-68 and L-152 (measure before changing; profile by phase), L-154 and L-157 (count the tries; a fresh process; say what cold means).
- E-222: chart-text-and-labels now names `truncate_words` as the one cut for titles, axis titles and the colour bar title (whole, else after a whole word with "...", else left out). Middle cuts are limited to heat map column names, and the skill gives the min(n, 3) bar sentence of contracts 3.3. In builder-plot's rules.md, R-30 and R-98 say the same and are marked `proposed`.
- E-216 and E-220 are folded into plot-code-map. I checked every name against the code; all of them are there. `_fit_search` is a class flag, not a function, and the map says so. The scratch scripts named in E-220 (`capture.py`, `sheet.py`, `probe_cost.py`) are left out, because that run's scratch folder is gone. I also folded in the earlier Discovered lines from the same five handoffs: `square_rect`, `band_points`, `whole_ticks`, `combined_factor`, the bar constants and the test helpers.
- Scratch `names.py` checked every backticked name in the 6 SKILL.md files against semlab/plot, tests/plot, semlab/ui and checks. It found 439 names. The 10 misses are file names (test_*.py) and prose words, not code names.
- Stale text fixed:
  - timing-a-drawing said tests/plot still used `-4000`. It now names `tests/plot/_background.py` `background`.
  - It gave TimingLargeFactorTest as "auto 1.8". It is user 1.8 with auto off, and TimingLargeUserTest is user 3.0.
- Eval cases:
  - layout-at-canvas-sizes: a new case (prompt, case.yaml, 2 graders).
  - chart-text-and-labels: grader 02 (one-word title, no middle cut), and its prompt and case extended.
  - timing-a-drawing: grader 02 (the before number and the cache state), and its prompt and case extended.
- Always topics: export-and-look, chart-text-and-labels (the listing's note: named 5 of 5, opened 4) and plot-code-map. That is 3, the CLI limit, and one more than my approved R-55 allows. All three Do first lists are 3 lines, about 940 characters together, and `crew skills builder-plot` says "in the brief of every run" for each.
- builder-plot rules.md: 23 lines, by instance count.
  - R-18 and R-30 changed text, so they are `proposed` again with a note.
  - R-98..R-104 and the no-lesson fit rule are `proposed`.
  - Approved lines are unchanged.

## checks
- `crew skills builder-plot --plan`: "OK plan: 6 topic(s), 24 lesson(s), 0 retired". I applied twice. The second apply refreshed the references after I edited L-152/L-154/L-157's How. It said "timing-a-drawing: kept ... no topic and no rule changed". A diff against scratch `skills-bak/` showed no SKILL.md changed.
- E-210 trap: a scratch script compared each SKILL.md with plan.json. For all 6 topics the headings match, the Lessons cites match, and the Do first has at most 6 lines.
- `crew skills builder-plot --check`: "OK lesson skills: every one is a complete skill".
- `crew skills builder-plot`: "24 lesson(s), 24 in a skill, 0 loose".
- `py -3.12 -I checks\steward.py`: "OK rule texts: 139 claimed lesson(s) match their rule", "check-lessons: 24 lesson(s) wait for a digest (not a failure here)", "OK (steward)".
- No test suite ran and no window opened. I only read code under semlab/plot and tests/plot, by grep and sed.

## left
- R-18, R-30, R-98..R-104 and the no-lesson fit rule wait for main's approval in docs/crew/roles/builder-plot/rules.md.
- E-222's third part is not done: `text_scan.py` has no middle-ellipsis step. `tests/plot/test_title_rule.py` `TitleCodeScanTest` already enforces it in the check. I did not copy it, so there is now one scan, not two. Main to decide (Request).
- No eval was run (`crew skills builder-plot --eval layout-at-canvas-sizes`, chart-text-and-labels, timing-a-drawing).

## Discovered
- After `--plan --apply`, an edit to an archived lesson's How makes the next apply say "the skills of <role> are current ... no steward run is needed". It still copies the lesson into the references and leaves every SKILL.md as it was. So a second apply in the same run is safe.

## Requests
- to main: approve or strike R-18 (widened), R-30 (narrowed to heat map column names), R-98..R-104 and the no-lesson fit rule in docs/crew/roles/builder-plot/rules.md => done when: each carries `approved:` or is struck.
- to main: E-222 asks for a middle-ellipsis step in chart-text-and-labels' `text_scan.py`, "or the main says the test is enough". `TitleCodeScanTest` in tests/plot/test_title_rule.py runs in the check and has a self-test => done when: main says the test is enough, or asks the steward to add the step.
- to main: close inbox E-216, E-220 and E-222. They are folded into plot-code-map and chart-text-and-labels, and each name was checked against the code => done when: `crew inbox` no longer lists them.
- to main: builder-plot now has 3 always topics, the CLI limit, where my approved R-55 says at most 2. The listing marked chart-text-and-labels "used in every run". With 3-line lists, all three fit the brief (about 940 of 1,600 characters) => done when: main approves R-55 as "at most 3 always topics, each Do first about three short lines, each checked 'in the brief of every run' after the apply", or tells me which topic gives way.

## Lessons
- The E-220 scratch scripts (`capture.py`, `probe_cost.py`) were named as if they lasted, but a role's scratch folder is removed at integration, so a skill citing them would send the role looking for nothing => rule: fold a Discovered line naming a scratch file into a skill only as "write it again", never as a path to open.
