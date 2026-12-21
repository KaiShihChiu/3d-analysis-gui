---
name: lessons-builder-data-prove-on-the-target
description: Use when you prove a change in semlab/data or tests/data with the check, the target interpreter, a timing, a profile or a counter-proof on the old code, which is every run of this role.
---

# prove-on-the-target

A change proved under `py -3.12` alone, timed beside four other roles, claimed faster from a plan instead of a profile, or judged "harmless" from call sites is not proved: pandas 2.0.3 in `.venv` is what the owner runs, a loaded machine gives no time, and only a test run on the old code says what shipped wrong.

## Do first

- Run tests/data under `.venv\Scripts\python.exe` too; `observed=True` on every groupby; no pandas "nan" literal.
- "Were shipped numbers wrong?": the new test on a scratch copy of the old code. A second brief item with open questions: hand back after the first.
- Times: quiet machine, half the budget, `check_budget` last, split by step first; no semlab/ edit while others' checks run.

## Rules

### Take every pandas result from .venv as well as py -3.12, pass observed=True on every groupby, and never assert pandas' text of a missing value as a literal

After any new dtype or frame shape, run `.venv\Scripts\python.exe -B -W always -m unittest discover -s tests/data -t .` beside the check (the check runs on whichever interpreter you call it with; run the other one on the touched test files). Pass `observed=True` on every `groupby` and `pivot_table` in semlab/data, also where the keys look like text today: probing which operations a dtype fault reaches ranks the call sites, but all of them get the fix, since it costs nothing on text keys. When an expected value depends on how pandas writes a missing cell as text (`astype(str)`, a string join), compute it with the old code's formula on the same frame, not as a literal.

Why: the collection frame's SOURCE/LOTID/WAFERID/CAREAREA are categorical. On pandas 2.0.3 with observed=False, `size`/`agg`/`mean`/`unstack` materialise every combination (iteration, `.indices` and `ngroup` do not): every location group read layout 'site' and `die_aggregate` gave phantom wafers, while pandas 3 under `py -3.12` passed. The other way round, a test in test_predict_time.py that wrote pandas 2's "nan" for a missing lot passed under `.venv` and failed under pandas 3.0.1.

Example: `features.die_aggregate` on a two-lot collection gave 64 rows for 20 dies until `observed=True`; tests/data/test_observed.py `test_fixture_has_the_fault` keeps the fixture honest. The groupby scan step of `checks/builder-data.py` names any groupby in semlab/data without `observed=`. `Workspace.tem_for` keeps `tem_values`' column dtypes (str under pandas 3) for the same reason.

Lessons: L-80, L-93, L-230

### To say whether shipped numbers were wrong, run the new test on a copy of the old code under .venv

Copy the old code to the run's scratch folder, strip the fix there, run the new test on it with `.venv`, and report which tests fail. That list, not a reading of the call sites, answers "could the owner have seen wrong numbers".

Why: the observed fix named three dataset.py callers of `die_aggregate` as at risk; on the stripped copy only `die_aggregate` itself failed ("64 != 20"), because the builders `_norm()` the keys to text first.

Example: run 20261215-103116-bc5bf2 ran the two new `dies=` guard tests on a scratch `old/` snapshot: both failed there ("SITE are different") and passed on the new code, which is what made the one-die-row fault a shipped fault to report to main.

Lessons: L-92

### Judge a timing only on a quiet machine with a 2x margin, bench the part of a data set the call reads at full size, check the budget as a test's last statement, and remeasure a reported slow budget split by step

Take an idle baseline first (CPU % beside the run), keep the measured time at or under half the budget, and say in the handoff whether the machine was quiet. When a budget names a data set ("the 20 csv set"), first say which part of it the call reads (one csv, one member, one care area, every member) and bench that part at its largest real size. In a timed test, take `quiet_baseline` just before and after the timed call, run every correctness assert, and call `check_budget(self, seconds, budget, what, [before, after])` (tests/_timing.py) as the last statement: it skips under load instead of failing. When a budget is reported slow, run that one test alone on a quiet machine and profile it by step before touching code; act only on a step that is slow there, and answer the report with the quiet numbers.

Why: a search took 1.95 s against a 2 s budget while other agents loaded the machine (0.57 s after the real fix). E-244 reported the E18 STR table at 0.96 s, half of it location_groups; quiet, it ran 0.54 s and location_groups was 0.13 s, so a change to location_groups would have optimised a step that was not slow. A `check_budget` placed before the value asserts would skip them too on a loaded machine, and the test would read as skipped, not failed. W8-image-positions' budget named the 20 csv set, but `site_positions` of one csv reads no other csv: a bench over the set would have measured nothing the call does.

Example: run 20261215-094742-ad9051, part 3: "STR training table of 21 dies (median of 3): 0.54 s (budget 1.00 s); baseline CPU 15/16/17/19/28/15 %", and scratch `prof_e18.py` gave the split; no code changed. W4-budgets-data moved nine tests/data files to one baseline pair per test, checked last; test_scale's `check_time()` is the last line of each search test. Run 20261216-211236-d8da90 benched `site_positions` on one many_large csv of 237,780 rows (0.530 s first call, warm worst 0.0057 s) and said why that is the set's part.

Lessons: L-8, L-175, L-213, L-299

### While other roles' checks run on your change, edit nothing under semlab/, and rerun a timing-only failure's classes alone before calling it yours or noise

Start other roles' checks after your last edit under semlab/; a tweak found while they run waits until they end, or they are started again after it and only the second run is quoted. When such a check fails only on a timing budget (a stall, a p99) with no error raised, rerun just the failing classes alone on a quiet machine and quote both runs; only a class that fails alone too is yours to look into.

Why: a check imports semlab from the shared tree module by module, so a file changed mid-run gives a result of half old, half new code that proves neither. In W6-data-where-tidy `checks/builder-ui.py` failed 2 stall budgets (max 130 ms against 100) beside other roles' runs, and the same classes alone passed at once (max 68 ms); without the rerun it would have been called a fault of the refusal or waved off unproved. The same run edited `semlab/data/rows.py` while that check was importing.

Example: run 20261216-170101-56ef4e quoted "Ran 237 tests in 881.433s, FAILED (failures=2)" and the rerun of `ScopeRowsApp` and `StallWithRealJobsTest` alone, "Ran 9 tests, OK", max 68 ms and 62.5 ms.

When the check prints only a time-out (the 540 s test limit passed, no failing test), run the discover command alone, quote both lines (the check's and the alone run's) and ask the main for a quiet rerun; never call it a pass.

Why: (L-457 is a stub: the archive holds only its What) the suite took 640 s alone, over the check's limit, while builder-ml ran at the same time.

Example: run 20261220-215423-1daf22 met the time-out beside builder-ml and handed back with both lines and a request for a quiet rerun.

Lessons: L-290, L-291, L-457

### Before a speed change, split the slow path by timing each call itself, list what each step and the next call recompute, and say what the change removes

Plan a speed change from a split of the path, not from last run's estimate. Time each call itself (a timer around it labelled by its caller, or cProfile's cumulative time for that function) and write beside each time what the step computes (labels, sorts, copies, grids) and on which rows; a remainder found by subtraction is "the rest", never a step's name. Look for one result made twice, also by the next call on the same frame: hand it on through an optional argument (default None) that is used only when it is the same object (`is`) and ignored otherwise, prove the outputs byte-equal with and without it, and name the caller's lines in a Request. Write in the handoff what the planned change removes in seconds and in MB before building it.

Why: part 4 of W3-data-collection-plan ("one pass") was planned on "about 5 s second read"; the split gave the re-read 2.2 s by subtraction, and the next run, wrapping the call itself, 0.50 s of 16 s, while the peak sat in the lean stack that one pass keeps, so the part was measured instead of built. The same split, listed by what each step computes, showed `position_grid` clustering points that `location_groups` had already labelled; keeping those labels and the other repeats took the cold facts build from 18.5 s and 0.96 GB to 15.7 s and 0.77 GB.

Example: run 20261215-121626-6da6b8 wrote the split as a table ("csv parse in the member summaries 10.08", "lean stack 1.57", "group grids: position_grid labels 0.45", "cache re-read in the lean stack 0.50"), then `features._location_groups(grids=)` and `_grid_of_labels` kept the labels; the new facts were compared field for field with the old. Run 20261215-152332-f661dc's split showed inference_output's `_prep_sem` (0.15 s) and `_GroupData` x3 (0.063 s) remaking what build_predict_table had just made of the same frame; `inference_output(..., predict_table=)` and `build_predict_table(..., groups=)` took inference_output from 1.15 s to 0.38 to 0.41 s a csv, with 600 output files byte-equal with and without them.

For wall time spent in set-up, split it by the timing result class (per test and per class set-up) and by a profile of the biggest test before choosing what to share, and run independent heavy set-ups (generated trees) in child processes while the first tests run.

Why: (L-465 is a stub: the archive holds only its What) the last run called 140 s of set-up "generated more than once" and the plan item named sharing a workspace (75 s), but the profile showed otherwise (the What is cut at that point in the archive).

Example: run 20261221-005647-d45646 split the suite's wall time by class set-up before choosing what to share.

Lessons: L-192, L-194, L-195, L-229, L-465

### Cut what a step reads or turns into Python objects before restructuring it, and profile again before claiming the gain

A restructure is planned from a profile, and its gain is claimed from a second one. Look for what still reads every row (a mask, `notna`, a groupby over a whole member), not only for copies, and quote the split beside the gain. For a pandas C call that holds the GIL too long (read_csv, factorize, astype), probe the holds with a thread that wakes every 1 ms, cut first the columns or rows it turns into Python objects (usecols, only the care area's rows), and chunk only if the probe still shows a hold over the budget.

Why: moving the reindex after the row selection was planned to save 0.4 s of the warm `dies=` load and saved 0.07 s, because the new whole-member notna mask still read every row (0.24 s in the profile). Keeping each group's rows as packbits in the member facts then took the warm load from 5.5 s to 1.9 s. The text read of a 237,780-row csv held the GIL 88 ms with all 22 columns and 21 to 24 ms with the 10 written ones, whatever the chunk size; chunking alone only added 0.03 to 0.1 s.

Example: the handoff of run 20261215-094742-ad9051 gives the warm split "unpickle 0.40, facts read 0.01, `_rows_on_dies` 0.14, kept check 0.24, stack check 0.17, the rest about 0.9". `inference._read_kept` reads only the written columns in `TEXT_CHUNK_ROWS` blocks, each keeping its care area's rows: 0.44 s to 0.30 s a csv.

The same holds for a slow proof test: profile it before touching its fixtures. A faster equality read than pandas' `assert_frame_equal` is allowed only with the pandas assertion kept as its fall-back and a test with one planted difference of each kind.

Why: (L-466 is a stub: the archive holds only its What) the two csv_label proofs spent 13 of 23 s in `assert_frame_equal` over object and categorical columns, not in the product.

Example: run 20261221-005647-d45646 profiled the csv_label proofs and found the 13 s in the comparison.

Lessons: L-174, L-228, L-466

### Edit with Write/Edit, run multi-step shell work as a script at a literal scratch path, and copy the old tree with a Python script there, never cp; search code names holding "key" with output_mode count or files

Use the Edit and Write tools for every file change. Put a loop or a multi-step job (a bench, an unfix copy, an old-against-new compare) in a script written to the scratch folder by its full path, run it in a call of its own (`bash <that file>`), and confirm the result with Grep. In a shell call typed directly, spell every scratch path out in full: a redirect to `"$S/..."` is refused. Copy the old code for a comparison with a Python script in scratch (`shutil.copytree`, both paths as literals), not with `cp`.

Why: a Bash call holding a heredoc edit plus a grep was refused whole by the no-secrets hook, so nothing ran. The owned-path guard reads the text of a call, not the value of a variable, so `> "$S/x.log"` reads as a write outside builder-data's paths; this rule already said so, and run 20261216-095459-0e31e7 still lost a call to it. The same guard reads every path of a `cp` as a target, so `cp` with a repo source was refused as a write into semlab/ (run 20261217-024025-1aed6c).

The Grep tool refuses a content search whose pattern holds a name with "key" in it (`_sem_cache_k...`), because the no-secrets hook reads such names as secrets. Search those names with `output_mode` count or files_with_matches, or with the shell's grep, which prints the lines.

Why: the refusal came on a code search of a cache-key helper name, and nothing ran. The archive holds only the What of L-337 so far.

Example: `same_harness.py`, `bench_scope.py` and `warm_over_old.sh` lived in the run's scratch folder (written as `<scratch>` in a handoff) and ran as `.venv/Scripts/python.exe <scratch>/same_harness.py` or `bash <scratch>/warm_over_old.sh`, with the full path typed out; a scratch script is written again each run, never cited as if it lasted. The old tree is copied by a short Python script in scratch, written again each run. For L-337 (run 20261217-031455-4e1482) the search for a `_sem_cache_k...` name went through the shell's grep.

Lessons: L-27, L-278, L-331, L-337

### Reproduce a claimed count or cause with each reader's own input before naming it, and say which reader differs

When a brief names a cause for a count (an extra row counted), reproduce the count with each reader's own input (the layer's ROW / COL labels, a coordinates-only reader) before you name the cause, and say in the handoff which reader differs.

Why: (L-474 is a stub: the archive holds only its What) the brief's hypothesis did not hold for the layer's own ROW / COL labels: the average joins row 0 / column 0 instead, and only a coordinates-only reader counts 31.

Example: run 20261221-173046-438000 tried the brief's "extra row" on each reader and found only the coordinates-only reader counting 31.

Lessons: L-474

### Before a second plan item in one run, list its open design questions, and hand back after the first if any is open

When a brief holds two items (or two parts) and the first is done and proved, write down the second's open design questions before touching it. If any is open, hand back after the first and put each question under `## Requests` to main, with the options and what each moves (a cache version, a key, a contract line). Only an item with no open question is started in the same run.

Why: a design guessed mid-run is built, tested and then undone when main rules otherwise, and its half-build sits in the tree beside a proved first part; a hand-back with the questions costs one dispatch.

Example: W5-data-single-csv (run 20261215-175909-7013bb) finished part 1 and found two open questions in part 2, W5-data-meta-filter: whether `where=` with `facts=` keeps the whole collection's groups and grids, and whether the per-member meta counts live in a new file with its own version or in `_MemberFacts` (which moves `FACTS_VERSION`). It handed back with both under Requests.

Lessons: L-244

### For a task about what a tool writes, confirm with the main who writes the file before touching the name rules

When a brief is about what a tool "writes" (a file name, a pattern a scan must match), the first reading may name the wrong writer. Ask the main which tool writes the file, and wait for the answer, before you change the scan or the name rules.

Why: the first reading, a third pattern, was built before the main's message corrected it, and the scan and name edits had to be reverted by hand. The archive holds only the What of L-396 so far.

Example: run 20261218-054109-659898 built a third pattern, then reverted the scan and name edits after the main's correction; one question to the main first would have cost one message.

Lessons: L-396

### Build bench paths with os.path.abspath before add_source or folder=

The workspace looks a data folder up by its absolute path. Build every path of a bench script with `os.path.abspath` before `Workspace.add_source` (`semlab/data/store.py`) or a `folder=` argument; forward slashes in a Windows path do not match.

Why: a bench script failed after 4 minutes because its data folder had forward slashes and the lookup is by abspath. The archive holds only the What of L-401 so far.

Example: run 20261218-060432-c92903 lost 4 minutes of a bench to one slash; a first call on a one-csv folder of the same path would have shown it at once.

Lessons: L-401

### Write an expected difference word from the fingerprint a first run prints, not from the settings put in

When a test asserts a word of a fingerprint or signature (what differs between two settings), run it once, read the fingerprint it prints, and write the expected word from that. The settings you put in do not say what the signature carries.

Why: an assertion for a ROI-set reference was written from the roiset, but the signature's `reference` is '' under the norm raw. The archive holds only the What of L-402 so far.

Example: run 20261218-064000-0b4d5a wrote the assertion from the roiset; the fingerprint printed by a first run showed `reference` as '' under norm raw.

Lessons: L-402

## Before hand-back

- `py -3.12 -I checks\builder-data.py` OK within its `test_seconds=420`, including "OK groupby scan" and an OK line for each of the six cache_fields groups.
- `.venv\Scripts\python.exe -B -W always -m unittest discover -s tests/data -t .` OK with no Warning line, quoted in the handoff.
- Each timing quoted with its budget, its margin, the baseline CPU % and, for a speed change, the split by step before and after it (each step timed itself, with what it computes). Nothing that opens a window was run (tests/ui, the e2e modules that open the app).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
