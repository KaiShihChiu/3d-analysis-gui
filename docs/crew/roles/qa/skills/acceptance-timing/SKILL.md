---
name: lessons-qa-acceptance-timing
description: Use when a bench scenario or acceptance test measures a time, or a timing result or a timeout has to be judged and reported; open it first, as single samples and loaded machines gave false failures here.
---

# acceptance-timing

qa's timings decide whether a budget of the contract is shown. On a machine shared with four roles, single samples of a few tens of ms swing by a factor of three, a package rewritten mid-run makes a suite time out, and a skipped timing can look like a pass.

## Do first

- Time any draw of a few tens of ms as the median of 3 with `gc.collect()` before each; print every sample.
- Take the idle baseline around each measurement (`scenarios.idle_baseline`, `judge`) and report it.
- A timeout: rerun once and compare the mtimes under semlab/ with the run's start before calling it a product bug.
- A timing skipped in the acceptance run is a budget not shown, not a pass: say so and ask for a quiet run.
- Never compare times across a code change and a window change at once; name both if they coincide.

## Rules

### Time a short draw as the median of 3 with gc.collect() before each, and print every sample

A single sample is at the mercy of the scheduler and of garbage collection from the previous scenario. Report the median, the worst and every sample, and drop the previous scenario's cached data first.

Why: the G7 DieMap draw read 37 to 121 ms on a quiet baseline depending on what ran before it, and one 108.6 ms sample failed the check; medians of 3 were 47 to 59 ms.

Example: `tools/bench/scenarios.py` `_timed_draw(root, make, fill, n=3)` runs `gc.collect()` before each timed draw and returns every time; G5 drops its cached SEM frames when done.

Lessons: L-50

### Rerun a timeout once and check the mtimes under semlab/ before reporting it as a product bug

A timeout while another role edits the code under test, or loads the CPU, says nothing about the product. Rerun once; report only a timeout that repeats on unchanged code.

Why: a qa.py run timed out at 540 s while builder-ml was rewriting select.py; the next run passed in 134 s.

Example: before filing, list the mtimes of semlab/ml, semlab/plot and the other packages against the run's start time, and quote the rerun.

Lessons: L-21

### A timing skipped in the acceptance run is a budget not shown, not a pass: measure it again on a quiet machine

A role's own check may skip a timing under load; the acceptance run may not count that as met (contracts.md section 4). Report every skipped or loaded timing as not shown, and ask the main for a quiet run with no role working.

Why: off-screen runs read 30 to 100 % slower than earlier on-screen runs (G4 200k scatter 29.5 to 66-77 ms, G1 startup 311 to 415 ms), and qa could not separate the window from builder-plot's code change made in the same hour; only a quiet, single-change measurement settles it.

Example: the handoff's table of before/after numbers names both changes (window position, plot modules modified 22:04-22:12) and states that the budgets are to be re-measured on a quiet machine after W3-ui-cloak.

## Before hand-back

- Every timing line in the handoff has its budget, median, worst sample, idle baseline and the machine's state.
- Skipped or loaded timings are listed as "budget not shown".

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
