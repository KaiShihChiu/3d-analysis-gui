---
name: lessons-qa-acceptance-timing
description: Use when a bench scenario or an acceptance test measures a time or a memory peak, or a timing, a headroom or a timeout has to be judged and reported.
---

# acceptance-timing

qa's timings decide whether a budget of the contract is shown and whether another role is sent to make something faster. On a machine shared with four roles, single samples swing by a factor of three, a short baseline can read quiet while another role works, a package rewritten mid-run makes a suite time out, and a skipped timing can look like a pass.

## Do first

- Time a draw of a few tens of ms as the median of 3 with `gc.collect()` before each; print every sample.
- Every package timing goes through `S.timed(...)` and `S.check_budget(...)`; report the baselines with the number.
- Headroom or a miss counts only from a run with no other role at work; measure again before filing or repeating it.
- A timeout: rerun once and compare the mtimes under semlab/ with the run's start before calling it a product bug.
- A skipped timing is a budget not shown, not a pass; the E26 large case is shown only by its own `SEMLAB_SLOW=1` run.
- A stall budget: five or more quiet readings against the reference range; a probe or bench verdict only with its sample count and instance printed.

## Rules

### Time a short draw as the median of 3 with gc.collect() before each, and print every sample

A single sample is at the mercy of the scheduler and of garbage collection from the previous scenario. Report the median, the worst and every sample, and drop the previous scenario's cached data first.

Why: the G7 DieMap draw read 37 to 121 ms on a quiet baseline depending on what ran before it, and one 108.6 ms sample failed the check; medians of 3 were 47 to 59 ms.

Example: `tools/bench/scenarios.py` `_timed_draw(root, make, fill, n=3)` runs `gc.collect()` before each timed draw and returns every time; G5 drops its cached SEM frames when done. Steps of 0.1 to 3 s in tests/e2e take the median of 3 too where a budget is close (`test_E18_budgets_collection_and_training_table`).

Lessons: L-50

### Judge a window-free baseline by machine CPU % and lateness above two ticks, never one tick

A package timing needs no window: `_support.quiet_baseline()` (from `tests/_timing.py`) reads the machine's CPU % (GetSystemTimes) and the p95 lateness of 1 ms sleeps. It is loaded above `CPU_LOADED_PCT` = min(30, 8 + 200 / logical CPUs), 20.5 % on this 16-CPU machine (one suite beside a run adds about 6 %), or above `SLEEP_LATE_LOADED_MS = 32.0`; a quiet Windows machine reads about 15 ms of lateness because of the timer tick. The bench keeps its Tk-loop baseline (`scenarios.idle_baseline`, `judge`).

Why: Windows' default timer tick is 15.6 ms, so 1 ms sleeps come back about 15 ms late even at 2 % CPU; a bar of one tick called every quiet sample loaded, and every budget would have been skipped as "not shown".

Example: `res, dt, base = S.timed(fn, ...)` then `S.check_budget(self, dt, budget_s, what, base)` last in the test: within budget passes, a miss fails on a quiet machine and is skipped as "budget not shown" on a loaded one (a failure under `SEMLAB_E2E_STRICT=1`).

Lessons: L-96

### Quote headroom from the suite's own run with no other role at work, and measure again before filing it

The number that counts is taken in the suite's process, with the suite's state in memory, so quote it from the check's own output, not from a fresh process. Take it with no other role at work (no other python process at the start; say so), because `check_budget` judges the baseline only on a miss and a 0.5 s baseline can read quiet between another role's bursts. Before filing or repeating a headroom request to another role, measure again; a request carried over "not remeasured" is not filed.

Why: the per_wafer STR training table read 0.83 s in a fresh process and 0.96 s in the suite (budget 1 s); qa filed the 4 % headroom to builder-data (E-153) and repeated it unmeasured (E-244), but on a quiet machine the test printed 0.54 s alone and 0.55 s in the module, with no code change (E-248). A timing reported under load sent a role after nothing.

Example: W4 answers E-248: run `checks/qa.py` on a machine with no role at work and quote the line `test_E18_budgets_collection_and_training_table` prints (done when its median is under 0.7 s, or the load it was taken under is named).

Lessons: L-135

### Rerun a timeout once and check the mtimes under semlab/ before reporting it as a product bug

A timeout while another role edits the code under test, or loads the CPU, says nothing about the product. Rerun once; report only a timeout that repeats on unchanged code. An error inside semlab/ follows the same rule with a committed-copy rerun (proving-acceptance-lines).

Why: a qa.py run timed out at 540 s while builder-ml was rewriting select.py; the next run passed in 134 s. On 2026-12-15 another run hit 540 s at 100 % CPU (another project's workers), and a run right after passed in 366 s. The limit is now `test_seconds=660` in `checks/qa.py` and 800 s for the whole check in the crew wrapper (`checkSeconds`); the suite of 145 tests took 445 s on 2026-12-16 with builder-ui at work.

Example: before filing, list the mtimes of semlab/ml, semlab/data and the other packages against the run's start time, name what else ran (other roles' checks, CPU % at the start), and quote the rerun.

Lessons: L-21

### A timing skipped in the acceptance run is a budget not shown, not a pass: measure it again on a quiet machine

A role's own check may skip a timing under load; the acceptance run may not count that as met (contracts.md section 4). Report every skipped or loaded timing as not shown and ask the main for a quiet run with no role working. The E26 large case (20 csv of 237,780 rows, about 620 MB written to a temporary folder and removed) is skipped by the check by design: its budget (10 s warm, peak under 0.5 GB, peak taken in a child process) is shown only by one `SEMLAB_SLOW=1` run on a quiet machine, quoted with its baseline.

Why: off-screen runs read 30 to 100 % slower than earlier on-screen runs (G4 200k scatter 29.5 to 66-77 ms, G1 startup 311 to 415 ms), and qa could not separate the window from builder-plot's code change made in the same hour; only a quiet, single-change measurement settles it.

Example: W4-acceptance part 9 re-measures G1, G4 and G7 on a quiet machine with the cloaked window; E26's SLOW run of 2026-12-15 read 5.84 s and 230 MB with baseline CPU 12/12 % and lateness 15.0/15.1 ms.

### Judge a stall budget on its spread over five or more quiet runs against the reference readings, never on a vote

A stall budget (p99 and max of Tk lateness) varies from run to run more than a package timing. Take five or more quiet readings (alone, inside the owning role's check, plain probes), list every p99 and max with its baseline, and set their range beside the reference readings from before the change. The budget holds only when no quiet reading misses; a moved range is the finding even when most runs meet.

Why: in W7-qa-stall-ab `StallWithRealJobsTest` (p99 < 50, max < 100 ms) met in 4 of 5 alone runs, but 4 of 13 quiet readings missed; the met ones read p99 26.8 to 37.8 and max 48 to 74 ms against 21.9 to 26.8 and 41.7 to 67.9 before the tab stack. A vote of five would have called a moved distribution met.

Example: the request to builder-ui listed all 13 readings with CPU 1 to 14 % and idle Tk p95 about 6 ms, the reference range, and "done when: five alone runs plus one in checks/builder-ui.py all read [met]".

Lessons: L-310

### Make a bench line or a probe show what it read before its verdict is believed: a restart from the first job's own end state, a probe's sample count and instance

An instrument that misreads gives a verdict as confident as a right one. A bench line that judges jobs counts a restart only when a job seen before the first switch did not end "done", never from a name seen twice. A probe prints how many samples it took and which instance it read, keeps its sampler alive with a try around each sample (errors counted and printed), and uses absolute paths; only then is its "nothing found" believed.

Why: G3 failed once in a 453.9 s check with "restarted: Saving settings" on unchanged semlab/: "Saving settings" is a keyed job, and a second save after a finished one was counted as a restart. The first three stall probes of W7-qa-stall-ab had a sampler that died at its first sample (`os.path.relpath` across C: and E:) and read a StallMonitor that `idle_lateness` makes for itself, so their "0 slow ticks" meant nothing.

Example: `tools/bench/scenarios.py` `g2_stall_during_work` keeps `unfinished = {h.name for h in before_h.values() if h.state != "done"}` and counts only those as restarted; a stall probe patches `StallMonitor.stop` to catch every instance and reads the one with the most samples.

Lessons: L-275, L-309

## Before hand-back

- Every timing line in the handoff has its budget, median, worst sample, baseline and the machine's state (other roles at work or not).
- Skipped or loaded timings are listed as "budget not shown"; no headroom request goes out on a number not measured this run.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
