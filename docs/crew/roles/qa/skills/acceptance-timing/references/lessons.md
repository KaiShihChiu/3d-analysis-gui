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
