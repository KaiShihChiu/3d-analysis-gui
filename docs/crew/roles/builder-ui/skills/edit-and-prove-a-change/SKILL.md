---
name: lessons-builder-ui-edit-and-prove-a-change
description: Use when you edit source in semlab/ui, semlab/runtime or tests/ui and then prove it by the check and the walk on sample_data, which is every run of this role.
---

# edit-and-prove-a-change

There is no git history in this repository: a file a script damages is rebuilt by hand. And the role's tests pass on fixtures while the owner's data, the target's pandas and the 1280 window show what they miss. These rules protect the source while you change it and make the proof come from what the owner will run.

## Do first

- A script edits a file: copy it to `<scratch>/bak/` first, even for one line.
- Pandas results from `.venv` (2.0.3); groupby with `observed=True`.
- shots.txt first; walk asserts each step's input; read every capture at both sizes.
- Red mid-run: check the other roles' changes before your own code.

## Rules

### Copy every file a scripted edit touches to the run's scratch folder first, even for one line

Edit source with the Edit tool, one place at a time. When a script or a shell command writes a source file, whatever the size of the change, its first step copies each file it touches to `<scratch>/bak/`; for many places, run it on a second copy, diff it against the original, and only then write it over the source.

Why: a PowerShell `.Replace` loop over a one-element array flattened into a string replaced every "p" with "a" in `semlab/ui/tabs/alignment.py`; there was no backup and no git history, and the file was rebuilt token by token against the repo's vocabulary and a stale .pyc. The rule was taught, and in W3-ui-tabs-e a script still edited `semlab/ui/experiments_jobs.py` before its copy, because the change was "only one line". A slip that recurs after the rule was taught is a case for a guard, not more text.

Example: `cp semlab/ui/tabs/alignment.py <scratch>/bak/alignment.py` before renaming `_status_in` across the file; then either one Edit per call site, or `python <scratch>/rename.py <scratch>/work/alignment.py` and `diff <scratch>/bak/alignment.py <scratch>/work/alignment.py` before copying it back. A one-line scripted change to experiments_jobs.py gets `cp semlab/ui/experiments_jobs.py <scratch>/bak/` as well.

Lessons: L-87, L-150

### Take every result that depends on pandas from .venv, the target, not from py -3.12

Run the walk, and any test or probe whose result passes through pandas, with `.venv\Scripts\python.exe`. A `py -3.12` run may be added; it never replaces the target's run as evidence. Give every groupby whose keys may be categorical (LOTID, WAFERID, CAREAREA of a collection frame) an explicit `observed=True`.

Why: `.venv` has pandas 2.0.3, `py -3.12` has pandas 3.0.1. A groupby on categorical keys without `observed=True` returned phantom groups (every lot x wafer x die product) only on the target; builder-ui's walk showed a phantom "LOT03 / W02" wafer map of empty dies. The groupby scan is now a step of three checks (builder-ui, builder-data, builder-ml).

Example: `semlab/ui/tabs/features.py` `_die_means` and `registry.py` group with `observed=True`; `python docs/crew/roles/builder-ui/skills/edit-and-prove-a-change/scripts/groupby_scan.py --repo .` prints `OK groupby scan: N file(s), 0 finding(s)` for semlab/ui and semlab/runtime. A line that must stay carries `# observed-ok: <reason>`.

### Write the expected numbers before the walk, walk the collection too, and read each capture against them

After a change to a tab, a dialog, the window or the shape of the data a tab reads, write to `shots.txt` the numbers each step should show (features in the pool, wafers, dies, n, R2, the alignment row), taken from the brief, before the first capture. Then drive an in-process cloaked `App(test_mode=True)` on `sample_data/` under `.venv` with the watcher, on the collection ("All SEM csv") as well as a single csv, capture with `background.capture` at 1280x775 and 2048x1100, Read every PNG and write beside each expected line what was seen.

Why: tests assert state on one csv, not pixels on the owner's data. Numbers written first found three real faults that every test passed: the All SEM csv pool listed 3 of 12 features (now `features="union"`); on per_wafer a wafer needed its own alignment (RMSE 1.71 against truth until it had it); and the collection found the TEM at Row 8 where the single csv says Row 7, which went to builder-data as a Request (E-140) and was followed by the anchors the Alignment tab now resolves (`resolve_spec`). Written after the walk, each would have read as "as expected".

Example: `<scratch>/walk1/shots.txt` "08 model setup. Expected 12 features in the pool", then `walk1/{1280x775,2048x1100}/08-model.png`, seen "12 of 12 candidates"; the final walk is `walk10/` with walk1..walk9 kept beside it. A walk is `.venv` python under `checks/_watch.Watcher`, started by `py -3.12 <scratch>/watched.py`.

Lessons: L-64, L-89, L-103

### Make the walk check itself: assert each step's preconditions, and give each fault it finds a test or state key

Before a step's shot, the walk script asserts what the step needs: the target label it chooses is offered, the folders it selects are the count expected, the n it expects is there. A step whose precondition fails is written as failed, with no shot, so its numbers never stand beside shots.txt as if they were the step's. A new tab is done only after its screenshots at 1280 and 2048 are all read, and each fault the walk finds gets an assert in a test or a `test_state` key where a state can say it.

Why: in W3-ui-tabs-e the app offered "All SEM csv (8 wafers)" where the script chose "All SEM csv", so Predict ran on all 8 wafers instead of the 2 unseen ones; and sample_data's images had become two folders, the script selected one, and the run got 25 images (expected 50), 12 of 24 dies, and not the D-36 numbers main asked for. In W3-ui-tabs-d the Images tab's tests passed while the walk found five faults (a zoom digit under the image, a stale selection frame, a one-row folder tree, a size not restored, a cut title).

Example: in the walk script, after choosing the Predict target, check `page.page_state()["target_label"]` is the label meant before the shot; before Extract, check `len(app.tab("images").test_state()["selected_folders"]) == 2` (sample_data has LOT01 / W01 and LOT01 / W02, 125 images each); LargeGridTest now presets thumbnail size 96 and asserts it after the App opens, the fault "size not restored" turned into a test.

Lessons: L-142, L-149

### Act on every to-check status row as the owner would before reading the model's numbers

In a walk, read the Alignment status card first. A wafer marked "to check" is misaligned until shown otherwise: re-align it or press "Use own best" as the owner would, and only then read the Model and Predict numbers against shots.txt.

Why: the per_wafer walk gave RMSE 1.71, then 0.69, against truth.json while LOT01 W02 sat at R2 0.003 "to check"; re-aligned to offset +4 the model reached RMSE 0.302 at noise 0.30. "Use this alignment" had first stored the in-use row again, because the in-use candidate was preselected, which only acting on the row showed.

Example: per_wafer, Align all, status "LOT01 / W02 ... check (chance 0.051)", then "Use own best: LOT01 / W02" ("Row 7, forward, offset +4 (R2 0.99)"), then Model LOWO R2 0.994, RMSE 0.302.

Lessons: L-112

### Never clear an evidence folder; write new captures beside the old ones

Name every capture by walk, step and size, and leave earlier files in place. The handoff names the files and says what was seen in each, not only that they exist.

Why: clearing `shots/` before a re-run deleted the screenshots eight layout fixes were made from, so nobody could check them.

Example: `.../scratchpad/crew/builder-ui/<run>/walk7/1280x775/03-alignment.png`; a re-run writes `walk8/` beside it.

Lessons: L-46

### When the check or the watcher goes red, find out whose it is before reading your own code

Five roles change the tree at once. When a step goes red mid-run or at integration, first see whether something outside your files moved: the files of `semlab/data`, `semlab/ml` or `semlab/plot` with a newer mtime than your run's start, the other roles' handoffs' `## Requests` and `## left`, and that role's own test file run alone. A timing test of yours that fails while another role's suite loads the machine is a load question, answered by `check_budget` (skill tk-stays-responsive-under-jobs), not a product bug. For a watcher violation, read the flagged process's start time and parent before suspecting your windows.

Why: the check went red at integration twice for reasons outside the role: a stall-timing test under another role's load, and the Predict tests while builder-data was mid-edit. Before that, builder-data's care-area change made `ws.alignments` require `carearea=`, and time went into the role's own code first. A violation that named the owner's Spotify came from the watcher adopting a process whose dead parent's pid a suite worker had reused.

Example: `ls -lt semlab/data semlab/ml semlab/plot | head`; `.venv\Scripts\python.exe -m unittest tests.data.test_dataset` for the role that changed; `Get-CimInstance Win32_Process -Filter "ProcessId=13948" | Select CreationDate, ParentProcessId`. A red that is theirs is reported under `## Requests`, not worked around.

Lessons: L-75

## Before hand-back

- `python docs/crew/roles/builder-ui/skills/edit-and-prove-a-change/scripts/groupby_scan.py --repo .` prints OK, or every finding is fixed or marked `# observed-ok: <reason>`.
- The handoff names the interpreter of each result (`.venv` or `py -3.12`), the walk folder at both sizes and, per step, expected against seen from shots.txt.
- Every file you edited by script has its copy under `<scratch>/bak/`, one-line edits included.
- The walk's log has no step written as failed, or the handoff names each failed step and does not quote its numbers as results.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/groupby_scan.py`: the scan named in Before hand-back; `--only <files>` scans just the files given (the step builder-data's and builder-ml's checks use).
