---
name: lessons-builder-ui-edit-and-prove-a-change
description: Use when you edit source in semlab/ui, semlab/runtime or tests/ui and then prove it by the check and the walk on sample_data, which is every run of this role.
---

# edit-and-prove-a-change

There is no git history in this repository: a file a script damages is rebuilt by hand. And the role's tests pass on fixtures while the owner's data, the target's pandas and the 1280 window show what they miss. These rules protect the source while you change it and make the proof come from what the owner will run.

## Do first

- A script or sed edits a file, a new one too: copy to `<scratch>/bak/` first; shell writes name the full scratch path.
- Proofs and pandas results from `.venv` (3.8, pandas 2.0.3), the interpreter quoted; groupby `observed=True`.
- shots.txt first; walk asserts each step's input; read every capture at both sizes.
- "Too small" or a stale word in any state of a touched tab fails, empty states too; the test loops over the states.
- Red mid-run, or a role editing a shared package: run-start trees with your paths overlaid. No walk beside a suite.

## Rules

### Copy every file a scripted edit touches to the run's scratch folder first, even for one line and a file made this run

Edit source with the Edit tool, one place at a time. When a script, `sed` or any shell command writes a source file, whatever the size of the change and whether the file existed at the run's start or not, its first step copies each file it touches to `<scratch>/bak/`; for many places, run it on a second copy, diff it against the original, and only then write it over the source.

Why: a PowerShell `.Replace` loop over a one-element array flattened into a string replaced every "p" with "a" in `semlab/ui/tabs/alignment.py`; there was no backup and no git history, and the file was rebuilt token by token against the repo's vocabulary and a stale .pyc. The rule was taught, and in W3-ui-tabs-e a script still edited `semlab/ui/experiments_jobs.py` before its copy, because the change was "only one line"; in W7-ui-csv-label a `sed` renamed a test in the new tests/ui/test_csv_label.py with no copy, because the file was "new". Each exception felt safe, and each would have left nothing to restore from. In a later run scripted edits again went into the new `posfeat_jobs.py` before any copy of it was taken. A slip that recurs a third time after the rule was taught is a case for a guard, not more text.

Example: `cp semlab/ui/tabs/alignment.py <scratch>/bak/alignment.py` before renaming `_status_in` across the file; then either one Edit per call site, or `python <scratch>/rename.py <scratch>/work/alignment.py` and `diff <scratch>/bak/alignment.py <scratch>/work/alignment.py` before copying it back. A one-line scripted change to experiments_jobs.py gets `cp semlab/ui/experiments_jobs.py <scratch>/bak/` as well, and so does a test file you created an hour ago; better still, rename the test with the Edit tool.

Lessons: L-87, L-150, L-339, L-363

### Never edit a shell script while it runs, and wait on the task id a background call returned, copied from its result

A scratch shell script that drives walks or probes is read by bash while it runs, from the byte offset it has reached. Changing the file under it makes bash execute whatever now stands at that offset. Write the next steps into a new file and start it when the first one ends. When you start a check, a suite or a walk in the background, wait on or read the task id that very call returned, copied from its result; never type an id or reuse one from an earlier task.

Why: in W3-ui-train-facts `walks.sh` was edited while it ran and its tail broke; the follow-up steps went into `walks_after.sh`. In W7-ui-fit-and-radius a typed task id matched nothing, so two waits ran to their 30-minute limit long after the check had ended, and the waiters stayed behind the run.

Example: while `bash <scratch>/walks.sh` runs, the after-tree walks go into `<scratch>/walks_after.sh`, started after walks.sh exits, never appended to walks.sh. `checks/builder-ui.py` started with run_in_background returns its id in the call's result; the wait names that id, pasted from there.

Lessons: L-218, L-306

### Name the scratch path in full in every shell command that writes, with no cd and no variable

Every shell command that writes (a redirect, `cp`, `mv`, `rm`, a script's output argument) names the run's scratch path literally. Do not `cd` into the scratch folder and write relative names, and do not write through `$S/...`. Repeat the path rather than shorten it. A variable is fine in a command that only reads.

Why: the owned-path guard reads only the literal path of each write, so it cannot see that `$S/...` or a name after `cd` is in scratch, and it refuses the command. That cost W3-ui-tabs-f its shell writes. After the lesson was written, W3-ui-few-dies was refused again in both ways.

Example: `cp semlab/ui/project.py <scratch>/crew/builder-ui/<run>/bak/project.py`, not `S=...; cp semlab/ui/project.py $S/bak/` and not `cd $S && cp ... bak/`.

Name capture paths the same way: whole from the drive root, no `cd`, no variable. The owned-path guard refused a capture-dir write made with a `cd` plus a relative or `$VAR` path (L-469; stub: Why from its What only, run 20261221-065438-3b3f54).

Lessons: L-163, L-168, L-469

### Take every number proof and every result that depends on pandas from .venv, the target, and quote the interpreter with the numbers

Run the walk, every number proof (r2, rmse, n against the brief) and any test or probe whose result passes through pandas with `.venv\Scripts\python.exe`, and write the interpreter beside the numbers in the handoff ("Python 3.8 from .venv"). A `py -3.12` run may be added; it never replaces the target's run as evidence, and a number that differs from the brief under it is first run on the run-start tree under the same interpreter before it is called a change. Give every groupby whose keys may be categorical (LOTID, WAFERID, CAREAREA of a collection frame) an explicit `observed=True`.

Why: `.venv` has Python 3.8 and pandas 2.0.3, `py -3.12` has pandas 3.0.1. A groupby on categorical keys without `observed=True` returned phantom groups (every lot x wafer x die product) only on the target; builder-ui's walk showed a phantom "LOT03 / W02" wafer map of empty dies. In W6-ui-scope-rows the Rows proof matched the brief exactly under `.venv` and differed in the 12th digit under 3.12, on the new code and the run-start tree alike: the interpreter's difference, which a proof without its interpreter named would have read as the code's.

Example: the W6-ui-scope-rows proof on by_dataset under `.venv` 3.8: RECIPE = A gives r2 0.988156181950, rmse 0.461590091504, n 144. `semlab/ui/tabs/features.py` `_die_means` and `registry.py` group with `observed=True`; `python docs/crew/roles/builder-ui/skills/edit-and-prove-a-change/scripts/groupby_scan.py --repo .` prints `OK groupby scan: N file(s), 0 finding(s)` for semlab/ui and semlab/runtime. A line that must stay carries `# observed-ok: <reason>`.

Lessons: L-285

### Write the expected numbers before the walk, check a fixture's formula against its TEM, walk the collection too, and read each capture against them

After a change to a tab, a dialog, the window or the shape of the data a tab reads, write to `shots.txt` the numbers each step should show (features in the pool, wafers, dies, n, R2, the alignment row), taken from the brief, before the first capture. Then drive an in-process cloaked `App(test_mode=True)` on `sample_data/` under `.venv` with the watcher, on the collection ("All SEM csv") as well as a single csv, capture with `background.capture` at 1280x775 and 2048x1152 (the owner's screen at 125 %; older walks used 2048x1100), Read every PNG and write beside each expected line what was seen. When the walk scores saved predictions against a fixture's formula (truth.json), first compute that formula from the csv values of the dies with TEM and compare it with the fixture's own TEM rows; score against the formula only when the two agree, else against TEM.

Why: tests assert state on one csv, not pixels on the owner's data. Numbers written first found three real faults that every test passed: the All SEM csv pool listed 3 of 12 features (now `features="union"`); on per_wafer a wafer needed its own alignment (RMSE 1.71 against truth until it had it); and the collection found the TEM at Row 8 where the single csv says Row 7, which went to builder-data as a Request (E-140) and was followed by the anchors the Alignment tab now resolves (`resolve_spec`). Written after the walk, each would have read as "as expected". In W3-ui-tabs-g the formula as read gave RMSE 2.09 on LOT01_W01 and TEM itself was 1.87 from it, so the reading was wrong, not the model.

Example: `<scratch>/walk1/shots.txt` "08 model setup. Expected 12 features in the pool", then `walk1/{1280x775,2048x1100}/08-model.png`, seen "12 of 12 candidates"; the final walk is `walk10/` with walk1..walk9 kept beside it. A walk is `.venv` python under `checks/_watch.Watcher`, started by `py -3.12 <scratch>/watched.py`. For per_wafer, read `tools/synth/per_wafer.py` first (TEM = INTERCEPT + 2.5 FSW + 0.8 BSW + 1.5 SITE_AVG_CD; the site row is RELATIVEID 661): the formula from the csv values matched the generator to 2.8e-14 before LOT02_W02's RMSE 0.677 was quoted.

Look at a capture of a drawing change before trusting a green test, and name which coordinate a fixture field holds: a mark test used `F["q"]` where the image row is `F["y"][i][0]`, so the capture was grey while the test passed (L-492; stub, run 20261221-210326-b209e5).

Lessons: L-64, L-89, L-103, L-189, L-492

### Walk and test every state of each tab you touched at 1280x775, empty states included, and read each pane in the capture, not only the state; read a claim about the UI from the widget or a capture before it goes in the handoff

A claim about the UI (what a combobox list holds, what a page stores, which features a table pairs) is read from the widget, its test_state or a capture before the handoff states it; a remembered claim is not evidence. Two faults showed only in a capture: Refine ran a fit that took the sites' offsets on screen, so the page stayed "not stored" after Use (a step that runs another step for its inputs must not change what the user stores), and the correlation table paired image features with themselves (r 1.000) because the kept features ride in the csv's feature list (after adding a derived feature kind, filter it out of every "csv features" list and assert that in the test).

A tab has states a walk does not pass through by itself: an alignment in use or none, options open or folded, a status table shown or hidden, a note line or none, and its empty states (no row kept, no alignment, no data). List them for each tab the change touches, walk each at 1280x775 (and 2048x1152), and read every chart and pane in each capture: "Too small" in any of them fails the walk, and so does a title or chart word left from the state before. An empty state's note covers part of the tab; read what stands around and behind it, titles and captions included, and clear each in the code that shows the note. The test that holds the fix loops over the same states. At interface 150 % on 1280x775, D-40 allows a chart to say Too small; at 100 % it does not.

Why: the main's finding of 2026-12-15: a regression passed the suite because its test covered one state. In W3-ui-train-facts the old alignment.py drew the fit "Too small" at 1280x775 only with no alignment in use (the Die card was tall enough for the titles, the fit got 140 px), while the state the walks had reached was "in use". In W6-ui-scope-rows the no-row state cleared the tables and test_state said `no_rows`, yet walk2 still showed the earlier Features diagram title and Alignment chart words half covered by the note: a state dict says what the code set, only a capture shows what it left.

Example: tests/ui/test_tabs.py `AlignmentRoomTest.test_no_chart_says_too_small_at_1280x775_with_or_without_an_alignment_in_use` loops `for state in ("none in use", "in use")` and asserts no canvas of wmap, diagram and fit holds "Too small"; on the old alignment.py it fails with "fit: (315, 143, True, 2)". For the no-row state (`app.scope.test_action("apply", where={"TOOL": ["NOPE"]})`), walk3 of W6-ui-scope-rows read the Features chart card and the Alignment Positions chart blank under the note, and `SmallWindow.test_2_the_no_row_note_stays_in_one_card` asserts the note crosses no other card. A handoff line that said combobox lists show whole names was wrong: they held the cut labels, and only reading the widget showed it.

Lessons: L-287, L-350, L-357, L-364

### Make the walk check itself: assert each step's preconditions, give each fault it finds a test or state key, and let the charts' resize debounce run out before a capture

A capture taken right after a resize shows half-drawn charts that look like a defect and are not: wait about 0.6 s with updates, so the charts' resize debounce runs out, before the shot.

Before a step's shot, the walk script asserts what the step needs: the target label it chooses is offered, the folders it selects are the count expected, the n it expects is there. A step whose precondition fails is written as failed, with no shot, so its numbers never stand beside shots.txt as if they were the step's. A new tab is done only after its screenshots at 1280 and 2048 are all read, and each fault the walk finds gets an assert in a test or a `test_state` key where a state can say it.

Why: in W3-ui-tabs-e the app offered "All SEM csv (8 wafers)" where the script chose "All SEM csv", so Predict ran on all 8 wafers instead of the 2 unseen ones; and sample_data's images had become two folders, the script selected one, and the run got 25 images (expected 50), 12 of 24 dies, and not the D-36 numbers main asked for. In W3-ui-tabs-d the Images tab's tests passed while the walk found five faults (a zoom digit under the image, a stale selection frame, a one-row folder tree, a size not restored, a cut title).

Example: in the walk script, after choosing the Predict target, check `page.page_state()["target_label"]` is the label meant before the shot; before Extract, check `len(app.tab("images").test_state()["selected_folders"]) == 2` (sample_data has LOT01 / W01 and LOT01 / W02, 125 images each); LargeGridTest now presets thumbnail size 96 and asserts it after the App opens, the fault "size not restored" turned into a test. After a resize step the walk calls `update()` over about 0.6 s before `background.capture`.

Lessons: L-142, L-149, L-365

### When a stale view is reported, probe each holder (cache, table, window copy) against a fresh one before trusting an earlier elimination

A view that shows old data has several holders: the table cache, `app.tables`, the window's own copy. An earlier "ruled out" (a `clear()` that did not help) is a claim, not a result. Write a short probe that builds a fresh holder of each kind beside the live one and compares them, before you take the elimination as given.

Why: qa ruled out the table cache because `clear()` did not help, and the brief said the copy was in the window; a 60-line probe with a fresh TableCache against `app.tables` found the cache in one run.

Example: a scratch probe that builds a fresh `TableCache` and reads the same table through it and through `app.tables`; the one that differs from the fresh read is the stale holder. Write it again each run.

Lessons: L-353

### Act on every to-check status row as the owner would before reading the model's numbers

In a walk, read the Alignment status card first. A wafer marked "to check" is misaligned until shown otherwise: re-align it or press "Use own best" as the owner would, and only then read the Model and Predict numbers against shots.txt.

Why: the per_wafer walk gave RMSE 1.71, then 0.69, against truth.json while LOT01 W02 sat at R2 0.003 "to check"; re-aligned to offset +4 the model reached RMSE 0.302 at noise 0.30. "Use this alignment" had first stored the in-use row again, because the in-use candidate was preselected, which only acting on the row showed.

Example: per_wafer, Align all, status "LOT01 / W02 ... check (chance 0.051)", then "Use own best: LOT01 / W02" ("Row 7, forward, offset +4 (R2 0.99)"), then Model LOWO R2 0.994, RMSE 0.302.

Lessons: L-112

### Never clear an evidence folder; write new captures beside the old ones

Name every capture by walk, step and size, and leave earlier files in place. The handoff names the files and says what was seen in each, not only that they exist.

Why: clearing `shots/` before a re-run deleted the screenshots eight layout fixes were made from, so nobody could check them.

Example: `<scratch>/crew/builder-ui/<run>/walk7/1280x775/03-alignment.png`; a re-run writes `walk8/` beside it.

A test that writes captures under `SEMLAB_CAPTURE_DIR` overwrites a "before" picture you moved there, since it writes its own `before_` names: copy a before picture out of the capture dir (or set the dir to scratch) before any rerun of such a test, and regenerate from the old constants only in scratch (L-468; stub, run 20261221-065438-3b3f54, `test_9_`).

Lessons: L-46, L-468

### When the check or the watcher goes red or names a window, find out whose it is, on before trees with the live and the run-start data, before reading your own code

Five roles change the tree at once. When a step goes red mid-run or at integration, first see whether something outside your files moved: the files of `semlab/data`, `semlab/ml` or `semlab/plot` with a newer mtime than your run's start, the other roles' handoffs' `## Requests` and `## left`, and that role's own test file run alone. When tests you did not touch fail, build two trees in scratch, the run-start semlab/ui with the live semlab/data and the run-start semlab/ui with the run-start semlab/data, and run the failing tests on both (and your UI on the run-start data): a red that follows the data is that role's. A timing test of yours that fails while another role's suite loads the machine is a load question, answered by `check_budget` (skill tk-stays-responsive-under-jobs), not a product bug. For a watcher violation, read the flagged process's start time and parent before suspecting your windows. When the check's window poller names a window, grep the repo for its title as well: a window that is not made under tests/ui is reported in the handoff and the check is run again, with no code changed.

Why: the check went red at integration twice for reasons outside the role: a stall-timing test under another role's load, and the Predict tests while builder-data was mid-edit. In W5-ui-registry 11 failures and 1 error ("0 dies with TEM", `prep.few` False) came from builder-data's unfinished edits in semlab/data: the run-start UI failed them the same way on the live data and passed them on the earlier data. A violation that named the owner's Spotify came from the watcher adopting a process whose dead parent's pid a suite worker had reused. In W7-ui-layout-stable the poller counted 'tkkit watcher probe (shown)' (pid 46740) against builder-ui; it came from the skills/tkinter-app-kit watcher, not tests/ui, and the rerun had 0. The same window came back in W7-ui-csv-label.

Example: `ls -lt semlab/data semlab/ml semlab/plot | head`; in W5-ui-registry the "mix" tree (run-start UI, live data) failed FeaturesTest and AlignmentTest as the check did and the "before" tree (both run-start) passed them (8 OK), so the red went to builder-data under `## Requests`. `Get-CimInstance Win32_Process -Filter "ProcessId=13948" | Select CreationDate, ParentProcessId` for a violation; for a named window, grep the title ("tkkit watcher probe") over the repo first. A red that is theirs is reported, not worked around.

Lessons: L-75, L-232, L-328

### While another role edits a shared package, walk on a copy of the run-start tree with only your owned paths overlaid

At the run's start copy semlab/ into the run's scratch folder. When another role's package (semlab/data, semlab/ml, semlab/plot) changes under the run, copy your owned paths (semlab/ui, semlab/runtime, tests/ui) over that copy before each walk, run the walk with PYTHONPATH on it, and name in the handoff the tree each walk ran on. The walk then proves your change and not their half-made one; their work reaches your walk at integration.

Why: in W6-ui-small builder-data was editing semlab/data during the role's walks and the live tree broke for about 10 minutes; walks on the live tree would have shown their breakage as yours, or shown nothing. On the run-start data with the live ui overlaid every step read errors [].

Example: W6-ui-small's walks ran on a scratch tree, the run-start semlab/data with the live semlab/ui, semlab/runtime and tests/ui copied over it before each walk, and its handoff said so under checks ("because builder-data was editing semlab/data during the run"). Write the copy step again each run: the scratch folder goes at integration.

Rebuild that overlay tree from `git archive` each time, never copy over a leftover one, and `cmp` every file you have ever overlaid: a leftover copy of `recipe_page.py` (no longer in `git status`, so the copy loop skipped it) made 8 recipe tests fail for an hour (L-483; stub, run 20261221-173053-06b960).

Lessons: L-282, L-483

### Run no walk or probe while the suite or the check runs, and start checks/builder-ui.py with timeout 3000000 at once, never a timeout under its 15 minutes

A walk, a probe or a second suite beside `checks/builder-ui.py` or the tests/ui suite loads the machine the suite times, and its waits time out. Run them before or after, and name in the handoff what else ran beside the suite (other roles' checks included). Start the check in the background with `timeout` 3000000 from the first call: a `timeout` under the check's 15 minutes stops it half way. If a run of yours must go, kill only the PID tree you started.

Why: in W4-ui-budgets the suite with the role's own walks beside it took 1154.9 s with 1 failure and 1 error (NamesTest setUpClass `wait_idle(60)` timed out; a combo read empty); the same 21 tests passed alone in 88 s. L-461 is a stub lesson, written from its What: a background command with a `timeout` under the check's 15 minutes was going to be stopped half way.

Example: start the walk script, wait for it to end, then run `.venv\Scripts\python.exe checks\builder-ui.py` with `timeout` 3000000; not both in two background shells. The handoff says "suite alone; builder-ml's check ran beside it from 10:12" when that is what happened.

Lessons: L-263, L-461

### After a scan option changes which files exist, re-read every test that names a path

A scan option (a derived-file or SumEx switch, say) changes what the scan writes to disk. A test that names a path or a derived key then reads a different tree than the one it was written for. After such a change, grep tests/ui for every test that names a path or key of the scanned files and re-read each against the new tree before the first check.

Why: the first SumEx test expected the derived key, but the scan had already written the file, so the test saw a state its author had not planned for.

Example: after changing the scan option in the SumEx run, `grep -rn "SumEx\|sumex" tests/ui` and read each hit for the path it expects before running `checks/builder-ui.py`.

Lessons: L-409

## Before hand-back

- `python docs/crew/roles/builder-ui/skills/edit-and-prove-a-change/scripts/groupby_scan.py --repo .` prints OK, or every finding is fixed or marked `# observed-ok: <reason>`.
- The handoff names the interpreter of each result (`.venv` or `py -3.12`), the tree each walk ran on, the walk folder at both sizes and, per step, expected against seen from shots.txt.
- The handoff lists the states walked per touched tab at 1280x775, empty states included, with no "Too small" and no stale word in any (D-40 excepted at interface 150 %).
- Every file you edited by script has its copy under `<scratch>/bak/`, one-line edits included.
- The role's check (`checks/builder-ui.py`, `test_seconds=900`) passed, with no walk or probe beside it; a long case is a `SEMLAB_SLOW=1` test or a scratch script, not a new default test.
- The walk's log has no step written as failed, or the handoff names each failed step and does not quote its numbers as results.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/groupby_scan.py`: the scan named in Before hand-back; `--only <files>` scans just the files given (the step builder-data's and builder-ml's checks use).
