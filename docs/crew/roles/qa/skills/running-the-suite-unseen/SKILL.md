---
name: lessons-qa-running-the-suite-unseen
description: Use when you run or extend the e2e suite, the bench or a probe that opens a window or runs shell commands, which is every run; the owner works on this machine and the guards refuse what they cannot read.
---

# running-the-suite-unseen

The owner works on this machine while qa runs the acceptance suite and the bench (D-18). Any window that shows or takes the foreground disturbs them and fails the check; output that lands after the summary hides the result; and a shell call the guard cannot read is refused whole.

## Do first

- Every window comes from `_support.tk_root(size)` (tests) or `scenarios._tk(size)` (bench), both through `semlab.ui.background.make_background`; every child process gets `background_kwargs()`.
- Never `deiconify()`, `lift`, `focus_force`, `-topmost`, or a `geometry()` that moves a root onto the screen; resize through `scenarios._resize`.
- Run new window-opening code under `checks/_watch.Watcher` from a scratch wrapper before the suite.
- Run the suite only through `checks/qa.py`; it must end with `[background] ... 0 violation(s)`.
- Support modules that print line-buffer stdout.
- Write scratch paths in full, never after a `cd`; multi-step shell work goes in a script written with Write and run alone.

## Rules

### Make every test and bench window through semlab.ui.background: never shown, never focused

A test or bench window is mapped and painting but invisible to the owner and unable to take the foreground. Today `make_background` places it at -32000; builder-ui's W3-ui-cloak makes it a cloaked window inside the screen with real pixels, and then A3 asserts `background.is_background` rather than a position. Assert the state, not the coordinates.

Why: two `tk.deiconify()` calls (C3, E5) and fixed `geometry("800x600")` resizes in the bench put 'tk' windows on the owner's screen at (26,26), (78,0) and (234,234). Off-screen fixed the disturbance but left captures black (D-18 now cloaks).

Example: `tests/e2e/_support.py` `tk_root(size="900x640")` calls `make_background(root, size)` before the first update; `background_kwargs()` gives SEMLAB_BACKGROUND=1, SW_SHOWNOACTIVATE and CREATE_NO_WINDOW for A1, A2, A3, test_fixtures and test_bench; `tests/e2e/test_zz_background.py` (A4) checks with `Watcher` on its own pid that no window of the process is visible or foreground.

### Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite

Before a 75 s suite run, run the new module or scenario alone under the same watcher the check uses, and read the violations.

Why: the wrapper showed in seconds what the check would flag, without a failed suite run and without a window lingering on the owner's screen.

Example: scratch `watched.py` runs a command with `checks/_watch.background_env(os.environ)`, CREATE_NO_WINDOW and `Watcher` on the child pid; test_zz_background, test_a_limits and test_c_features gave 0 violations over 409 polls before `checks/qa.py` ran.

Lessons: L-51

### Line-buffer stdout in test support modules so the check's tail shows the summary

Piped stdout is block-buffered, so prints land after unittest's own summary on stderr, and a check that shows a tail hides "Ran N ... skipped".

Why: the check's 25-line tail hid the run and skip counts of the e2e suite.

Example: `tests/e2e/_support.py` calls `sys.stdout.reconfigure(line_buffering=True)`; a new support module that prints does the same.

Lessons: L-20

### Name scratch paths in full and put multi-step shell work in a script

The guard reads the literal command: it cannot expand `$S/...` and resolves relative paths from the start folder, not from a `cd` in the same call. Write paths in full or put the steps in a script.

Why: an output path written as `$S/...` was refused, and `rm -rf large` after a `cd` into scratch was refused as a delete inside the repository.

Example: `rm -rf <scratch>/crew/qa/<run>/large` in a call of its own; a loop over presets goes in `<scratch>/regen.py`, written with Write.

Lessons: L-19, L-40

## Before hand-back

- `checks/qa.py` ended OK with `[background] ... 0 violation(s)`; quote the line.
- Any new window code ran first under the scratch `Watcher` wrapper with 0 violations.
- Proposed (not yet a step): `desktop_scan.py` over tests/e2e and tools/bench, see the steward's handoff.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
