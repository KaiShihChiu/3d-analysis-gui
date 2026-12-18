# Lessons behind lessons-builder-ui-ui-code-map

## L-124 — 2026-12-15 — [crew-builder-ui] Adding a seventh tab broke test_app's hard-coded six-tab list
- What: [crew-builder-ui] Adding a seventh tab broke test_app's hard-coded six-tab list => rule: when I add a tab, grep tests/ui for tab counts before running the check.
- Why: in W3-ui-models Models became the seventh tab and the first check run failed in tests/ui/test_app.py, which hard-coded six tabs (`[True] + [False] * 5`) (run 20261215-025647-35ffeb)
- How to apply: after adding a tab to `TAB_SPECS`, grep tests/ui for tab counts (`\* 5`, `n_tabs`, `six`) and update them, or derive them from `len(TAB_SPECS)`, before running the check
- Rule: Before the first full check, grep tests/ui for what your change alters: tab counts when you add a tab, a chart's caption or annotation when you change what it draws
- Source: handoff-rule of run 20261215-025647-35ffeb#6421d9f59c

## L-220 — 2026-12-15 — [crew-builder-ui] A test that put an alignment in use for the project leaked int
- What: [crew-builder-ui] A test that put an alignment in use for the project leaked into the next test of the class => rule: a test that changes project-wide state gets its own ProjectApp class.
- Why: `ProjectApp` shares one workspace across the tests of a class, so a test that put an alignment in use for the project changed what the next test of the class read (run 20261215-131225-ee8ef1)
- How to apply: a test that stores project-wide state (an alignment in use for the project, a name map, a main feature) is a class of its own subclassing `ProjectApp`, as tests/ui/test_tabs.py `AlignmentRoomTest` ("Its own workspace")
- Rule: Give a test that changes project-wide state its own ProjectApp subclass
- Source: handoff-rule of run 20261215-131225-ee8ef1#324460519b

## L-305 — 2026-12-16 — [crew-builder-ui] Changing what a chart draws (a caption where E-376 wanted none
- What: [crew-builder-ui] Changing what a chart draws (a caption where E-376 wanted none) failed an old test in another module => rule: grep tests/ui for the chart's caption or annotation reads before the first full check.
- Why: W7 put the fit words in the parity caption, and tests/ui/test_meta_filter.py test_2 still asserted the empty caption E-376 had asked for; the first full check (run A, 252 tests) failed on it and cost a whole check round (run 20261216-210834-3eeb71).
- How to apply: when you change what a chart draws (a caption, an annotation, a legend), grep tests/ui for its reads (`caption`, `captions`, `left_out`, the chart's test_state key) and update the old assertions before the first `checks/builder-ui.py`.
- Rule: Before the first full check, grep tests/ui for what your change alters: tab counts when you add a tab, a chart's caption or annotation when you change what it draws
- Source: handoff-rule of run 20261216-210834-3eeb71#a49d156912

## L-340 — 2026-12-17 — [crew-builder-ui] Registry file names carry ".csv", so matching a display name e
- What: [crew-builder-ui] Registry file names carry ".csv", so matching a display name edit against the stem failed => rule: in Registry actions, accept both the file name and its stem, and say in test_state which one is reported.
- Why: the Files table lists SEM csv by file name ("W01_LE.csv"), while a test and the display-name work spoke of the stem ("W01_LE"); the first match on the stem found no row and the Display name edit did nothing (W7-ui-csv-label, run 20261217-025230-6f3b81).
- How to apply: a Registry action that takes a file name matches both the name and its stem (`semlab/ui/tabs/registry.py` `_label_table_row` compares `name` with `c["name"][i]` and `os.path.splitext(...)[0]`), and its test_state says which one it reports.
- Rule: In Registry actions accept both the file name and its stem, and say in test_state which one is reported
- Source: handoff-rule of run 20261217-025230-6f3b81#a0d1d9952a

## L-341 — 2026-12-17 — [crew-builder-ui] Cutting a shown text broke a test that parsed it back into a k
- What: [crew-builder-ui] Cutting a shown text broke a test that parsed it back into a key => rule: when a shown text gets cut, test_state gives the whole text and the key beside it, and tests use the key.
- Why: when long wafer names got cut in the Training dies cells, tests/ui/test_model.py SetupTest split the shown text back into lot and wafer and failed in the first check (run 20261217-025230-6f3b81).
- How to apply: when a shown text gets cut, test_state gives the whole text and the key beside it (`semlab/ui/tabs/model.py` test_state `training_dies`: "wafer" whole, "key" the (lot, wafer), "shown" as drawn), and tests read the key, never parse the shown text.
- Rule: When a shown text gets cut, test_state gives the whole text and the key beside it, and tests read the key
- Source: handoff-rule of run 20261217-025230-6f3b81#ad5dec44cb

## L-410 — 2026-12-18 — [crew-builder-ui] A test read `sum_shown` (empty at the Place step) as the summa
- What: [crew-builder-ui] A test read `sum_shown` (empty at the Place step) as the summaries => rule: test the model method (`summaries()`) for what is finished, the page state for what is shown.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-065618-a2f19f#fc0ec0a76c

## L-411 — 2026-12-18 — [crew-builder-ui] test_10 ran before test_1 and found no features => rule: a tes
- What: [crew-builder-ui] test_10 ran before test_1 and found no features => rule: a test class sharing state numbers its tests with a letter after 9 (test_a_...), not 10.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#8d9554d1ba
