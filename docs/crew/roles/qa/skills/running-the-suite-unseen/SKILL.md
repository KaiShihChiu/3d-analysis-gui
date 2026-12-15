---
name: lessons-qa-running-the-suite-unseen
description: Use when you run or extend the e2e suite, the bench or a probe that opens a window, starts a child process or runs shell commands, which is every run of this role.
---

# running-the-suite-unseen

The owner works on this machine while qa runs the acceptance suite and the bench (D-18). A window that shows or takes the foreground disturbs them and fails the check; a skip the check does not name hides a line; output that lands after the summary hides the result; and a shell call the guard cannot read is refused whole.

## Do first

- Windows only via `_support.tk_root`, `scenarios._tk` or `App(test_mode=True)`; children get `background_kwargs()`; assert `is_background`/`mode_of`, never a position.
- New window code or child: alone under a scratch `Watcher` wrapper first; the whole suite only via `py -3.12 -I checks\qa.py`.
- Read its `SKIPPED` lines and `[background] ... 0 violation(s)`; scratch paths in full, multi-step shell in a script.

## Rules

### Make every test and bench window through semlab.ui.background and assert its state, never its position

A test or bench window is mapped and painting but cloaked inside the screen (fallback: outside it), never activated. Make it through `make_background` (via `tk_root`, `_tk`, or `App(test_mode=True)`, which backgrounds itself), and assert `bg.is_background(win)` and `bg.mode_of(win) in (bg.CLOAKED, bg.OFF_SCREEN)`. A child process reports its own state; never assert coordinates, and never move a root with `geometry()`, `deiconify()`, `lift` or `focus_force`.

Why: A3 asserted the -32000 position of D-18's first build and went red when W3-ui-cloak rebuilt the background as a cloak inside the screen, although the window stayed invisible; `scenarios._resize` still moved roots to -32000, which would have put a cloaked root outside the screen, where `background.capture` refuses. Earlier, two `deiconify()` calls and fixed resizes put 'tk' windows on the owner's screen.

Example: `tools/bench/app_driver.py` `_background_state(root, when)` prints `E2E_BACKGROUND <mapped|closing> <mode> <0|1>` and A3 parses it (`E2E_AT` is information only); A4 (`test_zz_background.py`) asserts the state and that a `background.capture` crop by `widget_box` of a ScatterChart has more than one colour; `_resize` sets the size only.

Lessons: L-66

### Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite

Before a suite run of about 147 s, run the new module, scenario or child alone under the same watcher the check uses, and read the violations.

Why: the wrapper shows in seconds what the check would flag, without a failed suite run and without a window lingering on the owner's screen.

Example: a wrapper written into the run's scratch folder (written again each run: the folder is removed at integration) runs a command with `checks/_watch.background_env(os.environ)`, CREATE_NO_WINDOW and `Watcher` on the child pid; A3 alone gave 36 polls, test_zz_background 20 and test_bench 233, all 0 violations, before `checks/qa.py` ran.

Lessons: L-51

### Run the whole suite only through checks/qa.py and name every skip from its SKIPPED lines

`checks/qa.py` runs the static scan, `unittest discover -v` under the window watcher, and builder-ui's desktop scan; it prints one `SKIPPED <test>: <reason>` line per skip. Quote those lines; the only skip by design is `LargeFewDiesTest` (E26's large case, `SEMLAB_SLOW=1`). Any other skip is a line not shown (a timing skipped as "budget not shown" is not a pass). Run single modules under .venv for speed, but never the whole suite outside the check.

Why: before the check printed skips, its tail read `skipped=1` and a verbose rerun outside the check (no watcher) skipped nothing, so the skipped budget was never named.

Example: today's check: `Ran 103 tests` in about 147 s, `OK (skipped=1)`, `SKIPPED tests.e2e.test_e_few_dies.LargeFewDiesTest.test_E26_twenty_large_csv_a_few_dies_each_under_10_s_and_half_a_GB: 'E26 large case (...): set SEMLAB_SLOW=1'`, `[background] ... 0 violation(s)`, `OK desktop scan`.

Lessons: L-134

### Line-buffer stdout in test support modules so the check's tail shows the summary

Piped stdout is block-buffered, so prints land after unittest's own summary on stderr, and a check that shows a tail hides "Ran N ... skipped".

Why: the check's tail hid the run and skip counts of the e2e suite.

Example: `tests/e2e/_support.py` calls `sys.stdout.reconfigure(line_buffering=True)`; a new support module or child that prints does the same.

Lessons: L-20

### Name scratch paths in full and put multi-step shell work in a script

The guard reads the literal command: it cannot expand `$S/...` and resolves relative paths from the start folder, not from a `cd` in the same call. Write paths in full or put the steps in a script.

Why: an output path written as `$S/...` was refused, and `rm -rf large` after a `cd` into scratch was refused as a delete inside the repository.

Example: `rm -rf <scratch>/crew/qa/<run>/large` in a call of its own; a loop over presets goes in `<scratch>/regen.py`, written with Write.

Lessons: L-19, L-40

## Before hand-back

- `py -3.12 -I checks\qa.py` ended `OK (qa)` with `[background] ... 0 violation(s)` and `OK desktop scan`; quote those lines and every `SKIPPED` line.
- Any new window code or child ran first under the scratch `Watcher` wrapper with 0 violations.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
