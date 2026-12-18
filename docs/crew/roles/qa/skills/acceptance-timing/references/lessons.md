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

## L-275 — 2026-12-16 — [crew-qa] G3 failed once in the suite with "restarted: Saving settings" and pass
- What: [crew-qa] G3 failed once in the suite with "restarted: Saving settings" and passed alone: the bench called a second, later save a restart of the first, which had finished => rule: a bench line that judges jobs counts a restart only from the first job's own end state, never from a name seen twice.
- Why: "Saving settings" is a keyed job (`settings:<path>`); a tab switch may save again after an earlier save finished. The check run of 453.9 s failed G3 with "restarted: Saving settings" on unchanged semlab/, the test alone passed in 50.7 s, and a product defect would have been filed for a bench miscount.
- How to apply: in a bench line that judges jobs (`tools/bench/scenarios.py` `g2_stall_during_work`), count a name as restarted only when a job of that name seen before the first switch did not end "done" (`unfinished = {h.name for h in before_h.values() if h.state != "done"}`); a later job of the same name after a finished one is a new job.
- Rule: Make a bench line or a probe show what it read before its verdict is believed: count a restart only from the first job's own end state, and print a probe's sample count and the instance it read, its sampler kept alive
- Source: handoff-rule of run 20261216-092359-54d6fb#ff56ca8a90

## L-309 — 2026-12-16 — [crew-qa] My first stall probe's sampler thread died at its first sample, becaus
- What: [crew-qa] My first stall probe's sampler thread died at its first sample, because `os.path.relpath` raised across drives (fixture on C:, repo on E:), and it reported "0 slow ticks" from the wrong StallMonitor => rule: a probe prints how many samples it took and which instance it read, and keeps its sampler alive with a try around each sample, before its "nothing found" is believed.
- Why: the first three probe runs of W7-qa-stall-ab had a sampler that died at its first sample (`os.path.relpath` across C: and E:) and read a StallMonitor that `idle_lateness` makes for itself, so "0 slow ticks" was a probe failure, not a finding.
- How to apply: a probe prints the number of samples it took and the instance it read (patch `StallMonitor.stop` to catch every instance, take the one with the most samples), wraps each sample in try/except that counts and prints the errors, and uses absolute paths, never `relpath` across drives.
- Rule: Make a bench line or a probe show what it read before its verdict is believed: count a restart only from the first job's own end state, and print a probe's sample count and the instance it read, its sampler kept alive
- Source: handoff-rule of run 20261216-230818-39e6f0#263a8db068

## L-310 — 2026-12-16 — [crew-qa] One alone run of the stall test missed and four met, but more quiet ru
- What: [crew-qa] One alone run of the stall test missed and four met, but more quiet runs (the check, the probes) missed three more times => rule: judge a stall budget on its spread over five or more quiet runs, compared with the reference spread, not on the vote of the five.
- Why: `StallWithRealJobsTest` (p99 < 50, max < 100 ms) met in 4 of 5 alone runs, but 4 of 13 quiet readings missed; met runs read p99 26.8-37.8, max 48-74 ms against 21.9-26.8 and 41.7-67.9 before the tab stack, so the distribution had moved up and a vote of five would have called it met.
- How to apply: for a stall budget take five or more quiet runs (alone, in the role's check, plain probes), list every p99 and max with its baseline, compare the range with the reference readings, and call the budget held only when no quiet reading misses.
- Rule: Judge a stall budget on its spread over five or more quiet runs against the reference readings, never on a vote of the runs
- Source: handoff-rule of run 20261216-230818-39e6f0#8583a5cb72
