# Lessons behind lessons-qa-acceptance-timing

## L-21 — 2026-12-14 — [crew-qa] A qa.py run timed out at 540 s while builder-ml was rewriting select.p
- What: [crew-qa] A qa.py run timed out at 540 s while builder-ml was rewriting select.py, and the next run passed in 134 s => rule: before reporting a timeout as a product bug, rerun once and check the mtimes of the packages under test.
- Why: another role editing a package mid-run, or loading the CPU, can push a run past its timeout (540 s, then 134 s on rerun); reported as a product bug it sends a role after nothing
- How to apply: on a timeout, rerun once and compare the mtimes under semlab/ with the run's start; report only a timeout that repeats on unchanged code (same rule as L-8, L-16)
- Rule: Claim a timing budget only from a run with a quiet idle baseline and keep a 2x margin under it; timing tests skip under load, and a timeout seen while other roles run is rerun once (package mtimes checked) before it is reported as a product bug
- Source: handoff-rule of run 20261214-204528-650ec4#55b043fde2

## L-50 — 2026-12-14 — [crew-qa] The G7 DieMap draw read 30–121 ms on a quiet baseline depending on wha
- What: [crew-qa] The G7 DieMap draw read 30–121 ms on a quiet baseline depending on what ran before it, and one sample failed the check => rule: time any draw of a few tens of ms as the median of 3, with gc.collect() before each, and print every sample.
- Why: a single draw of a few tens of ms is at the mercy of the scheduler and of garbage collection of the previous scenario's frames; the same DieMap read 37 to 121 ms on a quiet baseline, and one sample failed the check while the medians of 3 were 47 to 59 ms
- How to apply: draw through `tools/bench/scenarios.py` `_timed_draw(root, make, fill, n=3)` (gc.collect before each timed draw, median and worst reported); drop cached frames of a heavy scenario (G5) before the next
- Rule: Time any draw of a few tens of ms as the median of 3 samples, with gc.collect() before each, and print every sample
- Source: handoff-rule of run 20261214-221403-9822ea#4bd9593786

## L-96 — 2026-12-15 — [crew-qa] The first window-free baseline flagged every quiet sample as loaded: 1
- What: [crew-qa] The first window-free baseline flagged every quiet sample as loaded: 1 ms sleeps come back about 15 ms late on Windows (timer tick 15.6 ms) at 2 % CPU => rule: judge a window-free baseline by machine CPU % and by lateness above two ticks (32 ms), never by one tick.
- Why: Windows' default timer tick is 15.6 ms, so a 1 ms sleep returns about 15 ms late on a quiet machine (15.0 to 15.4 ms at 1 to 9 % CPU); a bar of one tick called every quiet sample loaded, and every budget would have been skipped as "not shown"
- How to apply: `tests/e2e/_support.py` `quiet_baseline()` takes machine CPU % from GetSystemTimes and the p95 lateness of 1 ms sleeps; `check_budget` calls a baseline loaded above `CPU_LOADED_PCT = 30.0` or `SLEEP_LATE_LOADED_MS = 32.0`; a new baseline elsewhere uses the same two bars
- Rule: Judge a window-free timing baseline by machine CPU % and by sleep lateness above two timer ticks (32 ms), never by one tick
- Source: handoff-rule of run 20261215-012410-ec25f7#ea0fec593d

## L-135 — 2026-12-15 — [crew-qa] The STR table took 0.83 s in a fresh process and 0.96 s inside the sui
- What: [crew-qa] The STR table took 0.83 s in a fresh process and 0.96 s inside the suite on equally quiet baselines => rule: quote a budget's headroom from the suite's own run, since the measurement that counts is taken in that process.
- Why: the STR table read 0.83 s in a fresh process and 0.96 s in the suite (budget 1 s); qa filed the 4 % headroom to builder-data (E-153) and repeated it unmeasured (E-244), but on a quiet machine the test printed 0.54 s alone and 0.55 s in the module with no code change (E-248): a short baseline read quiet while other roles worked
- How to apply: quote headroom from the suite's own run (`test_E18_budgets_collection_and_training_table` prints the median of 3) taken with no other role at work (no other python process at start); measure again before filing or repeating a headroom request, and name the load if the machine was shared
- Rule: Quote the headroom of a budget from a run of the suite itself with no other role at work, and measure it again before filing or repeating a request
- Source: handoff-rule of run 20261215-043442-9c932b#a3ddf97679
