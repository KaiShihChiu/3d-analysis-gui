# Lessons behind lessons-builder-ui-edit-and-prove-a-change

## L-46 — 2026-12-14 — [crew-builder-ui] I deleted the screenshots I had looked at by clearing the fold
- What: [crew-builder-ui] I deleted the screenshots I had looked at by clearing the folder before a re-run => rule: never clear an evidence folder; write new files beside the old ones
- Why: the screenshots the role had looked at and fixed from were the only record of eight layout faults; clearing `shots/` before a re-run left the main nothing to check, and the next captures were black
- How to apply: name captures with the run and a step number (`walk-<run>/<nn>-<step>-<size>.png`), never `rm` or empty the folder, Read every new PNG and write in the handoff what each shows; walk the real application on `sample_data/`, not a fixture built for the test
- Rule: Never clear an evidence folder; write new screenshots beside the old ones and say in the handoff what each one shows
- Source: handoff-rule of run 20261214-213322-010603#f7cd504265

## L-64 — 2026-12-14 — [crew-builder-ui] The 1280x775 walk showed cut titles, a cut hint and a cut note
- What: [crew-builder-ui] The 1280x775 walk showed cut titles, a cut hint and a cut note that all tests passed => rule: walk both 1280x775 and 2048x1100 and read every capture before hand-back.
- Why: tests assert state, not pixels; at 1280x775 the context-bar hint, the Alignment chart titles and the Across TEM note ran off the right edge while all 63 tests passed, and only the captures showed it
- How to apply: walk the real App on sample_data at 1280x775 and 2048x1100 with `background.capture`, Read every PNG, fix what is cut, and list in the handoff what each capture shows
- Rule: Walk the real application on sample_data at 1280x775 and 2048x1100 under .venv, write the expected numbers to shots.txt first, and read every capture against them before hand-back
- Source: handoff-rule of run 20261214-223157-ee0ce3#992d2f7d7d

## L-75 — 2026-12-15 — [crew-builder-ui] A watcher violation named a window that was not ours => rule:
- What: [crew-builder-ui] A watcher violation named a window that was not ours => rule: before chasing a violation, read the flagged process's start time and parent with Win32_Process.
- Why: check4 flagged the owner's Spotify (pid 13948): `checks/_watch.py` `_grow` adopted it because its long-dead parent's pid 28520 had been reused by a suite worker; the fault was the watcher's, not the role's code, and a rerun was clean
- How to apply: before chasing a violation or a red step, ask whose it is: read the flagged process's CreationDate and ParentProcessId with `Get-CimInstance Win32_Process -Filter "ProcessId=<pid>"`, and for a red test check whether another role's package changed under the run (mtimes, its handoff's Requests)
- Rule: When a check or the watcher goes red mid-run, find out whose it is (other roles' package mtimes and Requests, the flagged process's start time and parent) before reading your own code
- Source: handoff-rule of run 20261214-230924-74cf4c#e6ef66462f

## L-87 — 2026-12-15 — [crew-builder-ui] A PowerShell `.Replace` loop over a one-element array flattene
- What: [crew-builder-ui] A PowerShell `.Replace` loop over a one-element array flattened into a string replaced every "p" with "a" in alignment.py, with no backup; it took a token-by-token restore against the repo vocabulary and the stale pyc => rule: edit source only with the Edit/Write tools, never with shell string replacement.
- Why: there is no git history to restore from; a one-element array flattened into a string turned the replace into a letter swap across the whole of alignment.py, and the file had to be rebuilt by hand from the repo's vocabulary and a stale .pyc
- How to apply: before any scripted or multi-place edit, copy the file to the run's scratch folder; edit with the Edit tool one place at a time, and a script that rewrites a file runs on the copy first and is diffed before it touches the source
- Rule: Copy a file to the run's scratch folder before any scripted or multi-place edit; otherwise edit with the Edit tool one place at a time, never by shell string replacement
- Source: handoff-rule of run 20261215-001958-0ebe4a#7f1b7a1654

## L-89 — 2026-12-15 — [crew-builder-ui] Every test passed while the walk showed phantom wafers (catego
- What: [crew-builder-ui] Every test passed while the walk showed phantom wafers (categorical groupby) and an off-by-one band => rule: walk the collection case after any data-shape change and read each chart against the numbers in shots.txt.
- Why: a collection frame has categorical LOTID/WAFERID; under the target's pandas 2.0.3 a groupby without `observed=True` made a phantom "LOT03 / W02" map of empty dies, and a band drew one step left of its line; tests on one-csv fixtures passed and only the walk on sample_data showed both
- How to apply: after a change to the shape of the data a tab reads (a collection, a new key), walk the collection case ("All SEM csv") under `.venv\Scripts\python.exe`, write the numbers each chart should show to shots.txt, and read each capture against them
- Rule: Walk the real application on sample_data at 1280x775 and 2048x1100 under .venv, write the expected numbers to shots.txt first, and read every capture against them before hand-back
- Source: handoff-rule of run 20261215-001958-0ebe4a#be9bf23a7c

## L-103 — 2026-12-15 — [crew-builder-ui] The All SEM csv pool listed 3 of 12 features while every test
- What: [crew-builder-ui] The All SEM csv pool listed 3 of 12 features while every test passed, because the tests use one csv => rule: check the brief's numbers in the walk on the collection, not only on a single csv.
- Why: in W3-ui-flow walk1 on the All SEM csv collection showed 3 of the 12 features in the Model pool (features common to every csv) while every test passed, because the tests load one csv; the expected "12 in the pool" written in shots.txt before the walk caught it, and `prepare_table` now loads collections with `features="union"` (run 20261215-012318-52892a)
- How to apply: write the brief's numbers into shots.txt before the walk, and walk the collection (All SEM csv) as well as a single csv; a number that differs is a finding to fix before any layout work
- Rule: Walk the real application on sample_data at 1280x775 and 2048x1100 under .venv, write the expected numbers to shots.txt first, and read every capture against them before hand-back
- Source: handoff-rule of run 20261215-012318-52892a#4a6d4812a0

## L-112 — 2026-12-15 — [crew-builder-ui] The per_wafer walk gave RMSE 1.71 against truth until the shif
- What: [crew-builder-ui] The per_wafer walk gave RMSE 1.71 against truth until the shifted wafer's csv was re-aligned, and "Use this alignment" first stored the in-use row again => rule: in a walk, read every "to check" status row and act on it as the owner would, before reading the model's numbers.
- Why: in W3-ui-tabs-c the per_wafer walk gave RMSE 1.71 (then 0.69) against truth.json until the shifted LOT01 W02 (R2 0.003, "to check") was re-aligned to offset +4; "Use this alignment" first stored the in-use row again because the in-use candidate was preselected. W3-ui-models then made "Use own best" one step (run 20261215-021305-91c45e)
- How to apply: in a walk, read the Alignment status card first and act on each "to check" row as the owner would (re-align, Use own best), then read the Model and Predict numbers against shots.txt
- Rule: In a walk, act on every "to check" status row as the owner would before reading the model's numbers
- Source: handoff-rule of run 20261215-021305-91c45e#197093d6fc

## L-142 — 2026-12-15 — [crew-builder-ui] The walk found five layout faults that every test passed: the
- What: [crew-builder-ui] The walk found five layout faults that every test passed: the zoom digit under the image, a stale selection frame, a one-row folder tree, a size not restored, and a cut title => rule: a new tab is done only after its walk screenshots at 1280 and 2048 are read, and each fault gets a test or state key where one can say it.
- Why: the Images tab's tests passed while the walk showed a zoom digit covered by the image, a stale selection frame, a folder tree one row high at 1280, a remembered size that did not reach the cells (96 px thumbnails in 128 px cells) and a cut title (W3-ui-tabs-d, run 20261215-045803-5c279a)
- How to apply: read all screenshots of the new tab at both sizes (19 per size there); for each fault add an assert where a state can say it, as LargeGridTest now presets size 96 and checks it after the App opens
- Rule: Make the walk check itself: assert each step's preconditions before its shot, and give each fault it finds a test or a test_state key where one can say it
- Source: handoff-rule of run 20261215-045803-5c279a#6b6b31d42e

## L-149 — 2026-12-15 — [crew-builder-ui] Two walk steps changed silently (a target label, and a sample_
- What: [crew-builder-ui] Two walk steps changed silently (a target label, and a sample_data folder layout) and the numbers missed shots.txt => rule: the walk asserts the step's preconditions (target offered, folders selected) and stops the step's shot when one fails.
- Why: in W3-ui-tabs-e the app offered "All SEM csv (8 wafers)" where the walk script chose "All SEM csv", so Predict ran on 8 wafers instead of the 2 unseen ones; and sample_data's images became two folders, the script selected one, giving 25 images (expected 50) and 12 of 24 dies, so the D-36 numbers main asked for were not produced (run 20261215-054934-e2478c)
- How to apply: before each step's shot the walk script asserts what the step needs (the target label offered, the folder count selected, the n expected) and writes a failed step as failed, with no shot, instead of shooting what came
- Rule: Make the walk check itself: assert each step's preconditions before its shot, and give each fault it finds a test or a test_state key where one can say it
- Source: handoff-rule of run 20261215-054934-e2478c#bb95ef3c7c

## L-150 — 2026-12-15 — [crew-builder-ui] I edited experiments_jobs.py by script before copying it to sc
- What: [crew-builder-ui] I edited experiments_jobs.py by script before copying it to scratch => rule: copy every file a scripted edit touches into scratch/bak before the script runs, even for one line.
- Why: L-87 (a PowerShell replace that ruined alignment.py, rebuilt by hand with no git history) was already a rule, and in W3-ui-tabs-e the role still ran a script on `semlab/ui/experiments_jobs.py` before copying it, judging a one-line change too small to need the copy (run 20261215-054934-e2478c)
- How to apply: the first line of any script that edits source copies each file it touches to `<scratch>/bak/`; one-line changes included. A rule that recurs after it was taught is a candidate for a guard
- Rule: Copy a file to the run's scratch folder before any scripted or multi-place edit; otherwise edit with the Edit tool one place at a time, never by shell string replacement
- Source: handoff-rule of run 20261215-054934-e2478c#c978600331

## L-163 — 2026-12-15 — [crew-builder-ui] The guard refused shell writes to "$S/..." because it reads th
- What: [crew-builder-ui] The guard refused shell writes to "$S/..." because it reads the variable unexpanded => rule: write scratch paths in full in every shell command that writes.
- Why: in W3-ui-tabs-f the owned-path guard refused shell commands that wrote to "$S/...": it reads the variable unexpanded, so it cannot see that the path is in the run's scratch folder (run 20261215-071635-d0fd7f)
- How to apply: write the scratch path literally in each shell command that writes (`C:/Users/.../scratchpad/crew/builder-ui/<run>/file`); a variable is fine only in commands that only read
- Rule: Every shell command that writes names the scratch path in full, with no cd and no variable
- Source: handoff-rule of run 20261215-071635-d0fd7f#6868d1e0d9

## L-168 — 2026-12-15 — [crew-builder-ui] The guard refused shell writes again: a `cd` to the scratch fo
- What: [crew-builder-ui] The guard refused shell writes again: a `cd` to the scratch folder followed by relative names, and `$S/...` names (L-163) => rule: every shell command that writes names the scratch path in full, with no `cd` and no variable.
- Why: in W3-ui-few-dies the guard refused shell writes again after L-163 was written: a `cd` into the scratch folder followed by relative names, and `$S/...` names; the guard reads only the literal path of each write (run 20261215-090353-0f41d7)
- How to apply: every shell command that writes (a redirect, cp, mv, rm, a script's output argument) names the full scratch path literally, with no `cd` before it and no shell variable; repeat the path rather than shorten it
- Rule: Every shell command that writes names the scratch path in full, with no cd and no variable
- Source: handoff-rule of run 20261215-090353-0f41d7#7f4eb30cd1

## L-189 — 2026-12-15 — [crew-builder-ui] The walk's truth check used a formula I had not checked agains
- What: [crew-builder-ui] The walk's truth check used a formula I had not checked against the fixture's own TEM => rule: before scoring saved files against a formula, check the formula against the fixture's TEM rows first.
- Why: the walk scored saved predictions against truth.json's formula as read and got RMSE 2.09 on LOT01_W01, while the fixture's own TEM was 1.87 from that reading, so the reading of the formula was wrong, not the model; the next run read tools/synth/per_wafer.py and matched the generator to 2.8e-14 (runs 20261215-105254-03ec36, 20261215-121615-31e804)
- How to apply: before a walk scores files against a fixture's formula, compute the formula from the csv values for the dies with TEM and compare it with the fixture's TEM rows (read the generator under tools/synth/ for the formula); only when they agree score the predictions, and otherwise score against TEM
- Rule: Before scoring saved files against a fixture's formula, check the formula against the fixture's own TEM rows
- Source: handoff-rule of run 20261215-105254-03ec36#3931f6e161

## L-218 — 2026-12-15 — [crew-builder-ui] Editing walks.sh while it ran broke its tail => rule: never ed
- What: [crew-builder-ui] Editing walks.sh while it ran broke its tail => rule: never edit a running shell script; write a new one.
- Why: bash reads a script as it runs, so walks.sh edited during its run executed the changed bytes from its old offset and its tail broke (run 20261215-131225-ee8ef1)
- How to apply: while a scratch shell script runs, write the next steps to a new file (`walks_after.sh`) and start it after the first ends; edit a script only when nothing runs it
- Rule: Never edit a shell script while it runs; write a new one
- Source: handoff-rule of run 20261215-131225-ee8ef1#8a0eddd999

## L-232 — 2026-12-15 — [crew-builder-ui] The full check failed on 12 tests that the old UI fails too wh
- What: [crew-builder-ui] The full check failed on 12 tests that the old UI fails too when it uses the live semlab/data => rule: when unrelated tests fail, run them on a before-UI + live-data tree and on a before-UI + old-data tree before suspecting my code.
- Why: in W5-ui-registry (run 20261215-155614-d17dc7) the check failed 11 tests and 1 error ("0 dies with TEM", chart n 0 != 25, `prep.few` False) while builder-data was mid-edit in semlab/data (store.py, collfacts.py, tem.py); the run-start UI with the live data failed the same tests, the run-start UI with the earlier data passed them (8 OK), and the role's own UI on the earlier data passed 179 tests, so the red was the data's
- How to apply: when tests you did not touch fail, build two trees in scratch, the run-start semlab/ui with the live semlab/data and with the run-start semlab/data, run the failing tests on both (and your UI on the earlier data), and send a red that follows the data to its role under `## Requests` instead of changing your code
- Rule: When tests you did not touch fail, run them on the run-start UI with the live data and with the run-start data before suspecting your code
- Source: handoff-rule of run 20261215-155614-d17dc7#7c6b30f031

## L-263 — 2026-12-16 — [crew-builder-ui] I ran walks beside the full suite and the suite took 1155 s wi
- What: [crew-builder-ui] I ran walks beside the full suite and the suite took 1155 s with two load failures => rule: no walk or probe runs while a suite or the check runs.
- Why: in W4-ui-budgets (run 20261215-203037-623463) the tests/ui suite with the role's walks beside it took 1154.9 s with 1 failure and 1 error (NamesTest setUpClass `wait_idle(60)` timed out, test_wafer_by test_5 read an empty combo); rerun alone the 21 tests passed in 88 s
- How to apply: start no walk, probe or second suite while `checks/builder-ui.py` or the suite runs; run them before or after, and name in the handoff what else ran beside the suite (other roles' checks included)
- Rule: Run no walk or probe while a suite or the check runs
- Source: handoff-rule of run 20261215-203037-623463#ed92421c48

## L-282 — 2026-12-16 — [crew-builder-ui] builder-data edited semlab/data during my walks, and the live
- What: [crew-builder-ui] builder-data edited semlab/data during my walks, and the live tree broke for about 10 minutes. => rule: when another role edits a shared package, walk on a copy of the run-start tree with only my owned paths overlaid.
- Why: in W6-ui-small (run 20261216-095507-c64356) builder-data was editing semlab/data during the role's walks and the live tree broke for about 10 minutes; the walks then ran on a scratch tree with the run-start semlab/data and the role's live ui, runtime and tests overlaid, and every step read errors [].
- How to apply: at the run's start copy semlab/ into the run's scratch folder; when another role's package (semlab/data, semlab/ml, semlab/plot) changes under the run, copy your owned paths (semlab/ui, semlab/runtime, tests/ui) over that copy before each walk, run the walk with PYTHONPATH on it, and name in the handoff the tree each walk ran on.
- Rule: While another role edits a shared package, walk on a copy of the run-start tree with only your owned paths overlaid
- Source: handoff-rule of run 20261216-095507-c64356#ecd6e9c24a

## L-285 — 2026-12-16 — [crew-builder-ui] The proof numbers differed from the brief's in the 12th digit
- What: [crew-builder-ui] The proof numbers differed from the brief's in the 12th digit under Python 3.12 and matched exactly under .venv 3.8 => rule: run number proofs with .venv/Scripts/python.exe, and quote the interpreter with the numbers.
- Why: in W6-ui-scope-rows (run 20261216-151353-0538b2) the Rows proof on by_dataset gave r2 0.988156181950, rmse 0.461590091504, n 144 under .venv 3.8, the brief's numbers exactly; under Python 3.12 the new code and the run-start tree gave the same numbers as each other and both differed from the brief in the 12th digit, so the difference was the interpreter's, not the code's.
- How to apply: run every number proof with `.venv\Scripts\python.exe` and write the interpreter beside the numbers in the handoff ("Python 3.8 from .venv"); a py -3.12 run may be added, and a difference from the brief is first run on the run-start tree under the same interpreter before it is called a change.
- Rule: Run number proofs with .venv/Scripts/python.exe and quote the interpreter with the numbers
- Source: handoff-rule of run 20261216-151353-0538b2#73bc5aaee5

## L-287 — 2026-12-16 — [crew-builder-ui] The no-row state cleared the tables, but walk2 still showed th
- What: [crew-builder-ui] The no-row state cleared the tables, but walk2 still showed the earlier diagram title and half-covered chart words behind the note => rule: for every empty state, look at the capture of each pane behind the note, not only the state dict.
- Why: in W6-ui-scope-rows (run 20261216-151353-0538b2) the no-row condition cleared the Features and Alignment tables and test_state said `no_rows`, but walk2 still showed the earlier Features diagram title and Alignment chart words half covered by the note; the fixes (the diagram title cleared, the Positions chart left blank under the note) showed only in walk3's captures.
- How to apply: for every empty state (no row kept, no alignment, no data), read the capture of each pane around and behind the note, titles and chart captions included, and clear each of them in the code that shows the note; a test can say the note is shown, only the capture shows what stayed beside it.
- Rule: For every empty state read the capture of each pane behind the note, not only the state dict
- Source: handoff-rule of run 20261216-151353-0538b2#b9e3d4817d

## L-306 — 2026-12-16 — [crew-builder-ui] I waited twice on a wrong task id and left 30-minute waiters =
- What: [crew-builder-ui] I waited twice on a wrong task id and left 30-minute waiters => rule: wait on the id the background call returned, copied from that result, never typed.
- Why: a typed task id matched nothing, so the wait ran to its 30-minute limit twice while the check it was meant for had ended long before; the waiters stayed behind the run (run 20261216-210834-3eeb71).
- How to apply: after a background call (a check or a suite started with run_in_background), copy the task id from that call's result into the wait or output call; never type it or take it from an earlier task.
- Rule: Wait on the task id a background call returned, copied from its result, never typed
- Source: handoff-rule of run 20261216-210834-3eeb71#e9948b84a3

## L-328 — 2026-12-17 — [crew-builder-ui] A first check run counted a 3x3 window from another agent's wa
- What: [crew-builder-ui] A first check run counted a 3x3 window from another agent's watcher probe (skills/) as my violation => rule: when the check names a window, look up its title in the repo and its pid before changing code; a window that is not from tests/ui is reported and the check is rerun.
- Why: the check's window poller counted 'tkkit watcher probe (shown)', pid 46740, as a violation of builder-ui; the window came from the skills/tkinter-app-kit watcher (main's work), not tests/ui, and the rerun had 0 (run 20261217-005115-5e7748; the same window, pid 45432, came back in run 20261217-025230-6f3b81).
- How to apply: when `checks/builder-ui.py` names a window, grep the repo for its title and read the pid's CreationDate and ParentProcessId (`Get-CimInstance Win32_Process -Filter "ProcessId=<pid>"`) before changing code; a window that is not made under tests/ui is reported in the handoff and the check is rerun.
- Rule: When a check or the watcher goes red mid-run, find out whose it is (other roles' package mtimes and Requests, the flagged process's start time and parent) before reading your own code
- Source: handoff-rule of run 20261217-005115-5e7748#03053a0ea0

## L-339 — 2026-12-17 — [crew-builder-ui] I fixed a test name in a new test file with sed and made no ba
- What: [crew-builder-ui] I fixed a test name in a new test file with sed and made no backup copy first => rule: copy every file to S/bak before any scripted edit, even a file I made this run.
- Why: the rule to copy before a scripted edit (L-87, L-150) was already taught and was skipped for a test file made in the same run, on the reading that a new file needs no copy; a wrong sed on it would have had nothing to restore from (run 20261217-025230-6f3b81). Third time the rule recurs: a guard is the remedy, not more text.
- How to apply: before any sed, script or multi-place edit, copy each file it touches to `<scratch>/bak/`, also a file made in this run; for a one-place change use the Edit tool.
- Rule: Copy a file to the run's scratch folder before any scripted or multi-place edit; otherwise edit with the Edit tool one place at a time, never by shell string replacement
- Source: handoff-rule of run 20261217-025230-6f3b81#7b5c6be850

## L-350 — 2026-12-17 — [crew-builder-ui] My last handoff said combobox lists show whole names, but they
- What: [crew-builder-ui] My last handoff said combobox lists show whole names, but they held the cut labels => rule: before writing a claim about the UI into the handoff, read it from the widget or a capture.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-052341-47bf0a#fb262ccc39

## L-353 — 2026-12-17 — [crew-builder-ui] qa ruled out the table cache because `clear()` did not help, a
- What: [crew-builder-ui] qa ruled out the table cache because `clear()` did not help, and the brief said the copy was in the window. A 60-line probe with a fresh TableCache against `app.tables` found the cache in one run => rule: when a stale view is reported, probe each holder against a fresh one before trusting an earlier elimination.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-073432-c47ba9#80c4903c8e

## L-357 — 2026-12-17 — [crew-builder-ui] Refine ran a fit that took the sites' offsets on screen, so th
- What: [crew-builder-ui] Refine ran a fit that took the sites' offsets on screen, so the page stayed "not stored" after Use. It showed only in a capture => rule: a step that runs another step for its inputs must not change what the user stores.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-080324-1874eb#7e1d11222b

## L-363 — 2026-12-17 — [crew-builder-ui] I made scripted edits to the new posfeat_jobs.py before taking
- What: [crew-builder-ui] I made scripted edits to the new posfeat_jobs.py before taking any copy of it => rule: copy a file to S/bak before its first scripted edit, even a file made in this run.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090123-faa8e4#5d8c08497c

## L-364 — 2026-12-17 — [crew-builder-ui] The correlation table paired image features with themselves (r
- What: [crew-builder-ui] The correlation table paired image features with themselves (r 1.000). Only a capture showed it, because the kept features ride in the csv's feature list => rule: after adding a derived feature kind, filter it out of every "csv features" list and assert that in the test.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090123-faa8e4#a03cc9a86c

## L-365 — 2026-12-17 — [crew-builder-ui] My walk captured right after a resize and showed half-drawn ch
- What: [crew-builder-ui] My walk captured right after a resize and showed half-drawn charts that looked like a defect => rule: let the charts' resize debounce run out (wait about 0.6 s with updates) before a capture.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-090123-faa8e4#2f1d02c28a

## L-409 — 2026-12-18 — [crew-builder-ui] The first SumEx test expected the derived key but the scan had
- What: [crew-builder-ui] The first SumEx test expected the derived key but the scan had written the file => rule: after a scan option changes what files exist, re-read every test that names a path.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-065618-a2f19f#c5d5222364

## L-461 — 2026-12-21 — [crew-builder-ui] A background command with a `timeout` under the check's 15 min
- What: [crew-builder-ui] A background command with a `timeout` under the check's 15 minutes was going to be stopped half way => rule: start `checks/builder-ui.py` with `timeout` 3000000 at once; if a run of mine must go, kill only the PID tree I started.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261220-234847-79a615#ebf444222b

## L-468 — 2026-12-21 — [crew-builder-ui] `test_9_` with `SEMLAB_CAPTURE_DIR` overwrote the "before" pic
- What: [crew-builder-ui] `test_9_` with `SEMLAB_CAPTURE_DIR` overwrote the "before" picture I had just moved into place, since the test writes its own no-curve "before_" there => rule: copy a before picture out of the capture dir (or set the dir to scratch) before any rerun of a test that writes the same names, and regenerate from the old constants only in scratch.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-065438-3b3f54#9247fe4dbf

## L-469 — 2026-12-21 — [crew-builder-ui] A shell `cd` plus a relative or `$VAR` path made the owned-pat
- What: [crew-builder-ui] A shell `cd` plus a relative or `$VAR` path made the owned-path guard refuse a capture-dir write => rule: name capture paths whole from the drive root, no `cd`, no variable.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-065438-3b3f54#19966e6ea0

## L-483 — 2026-12-21 — [crew-builder-ui] A scratch overlay tree kept an earlier copy of `recipe_page.py
- What: [crew-builder-ui] A scratch overlay tree kept an earlier copy of `recipe_page.py` (it was no longer in `git status`, so the copy loop skipped it) and made 8 recipe tests fail for an hour => rule: rebuild the overlay tree from `git archive` each time, never copy over a leftover one, and check `cmp` of every file I have ever overlaid.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-173053-06b960#f1fa4d4ff1

## L-492 — 2026-12-21 — [crew-builder-ui] A mark test used `F["q"]` where the image row is `F["y"][i][0]
- What: [crew-builder-ui] A mark test used `F["q"]` where the image row is `F["y"][i][0]`, so the capture was grey => rule: look at a capture of a drawing change before trusting a green test, and name which coordinate a fixture field holds.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261221-210326-b209e5#dd2b2c7b15
