# Lessons behind lessons-qa-running-the-suite-unseen

## L-19 — 2026-12-14 — [crew-qa] The bash guard refused a command whose output path was `$S/...` (the v
- What: [crew-qa] The bash guard refused a command whose output path was `$S/...` (the variable is not expanded) => rule: write scratch paths literally, or put loops in a script in the scratch folder.
- Why: the bash guard checks the literal command text, so it cannot see where `$S/...` points and refuses it; the whole call is lost
- How to apply: write scratch paths in full in Bash calls, or Write a script to the scratch folder and run it alone (same rule as L-27)
- Rule: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Source: handoff-rule of run 20261214-204528-650ec4#4bb4bb9fc4

## L-20 — 2026-12-14 — [crew-qa] The test prints were block-buffered and landed after unittest's summar
- What: [crew-qa] The test prints were block-buffered and landed after unittest's summary, so the check's 25-line tail hid "Ran N ... skipped" => rule: line-buffer stdout in the e2e support module.
- Why: piped stdout is block-buffered, so prints arrive after unittest's own stderr summary and a check that shows only the tail hides the run and skip counts
- How to apply: tests/e2e/_support.py reconfigures stdout to line buffering; any new test support module that prints does the same
- Rule: Line-buffer stdout in test support modules, so a check's tail shows the unittest summary
- Source: handoff-rule of run 20261214-204528-650ec4#259db20009

## L-40 — 2026-12-14 — [crew-qa] `rm -rf large ...` after a `cd` into scratch was refused, because the
- What: [crew-qa] `rm -rf large ...` after a `cd` into scratch was refused, because the guard reads relative paths from the start folder => rule: name scratch paths in full, with no `cd`.
- Why: the guard resolves relative paths from the start folder, not from a `cd` earlier in the same call, so `rm -rf large` after `cd <scratch>` looked like a delete inside the repository and was refused
- How to apply: write every scratch path absolute (`C:/Users/.../scratchpad/crew/qa/<run>/large`) in the command itself; for multi-step work Write a script and run it alone (same rule as L-19, L-27)
- Rule: Edit files with Write/Edit; put multi-step shell work in a script written to a literal scratch path, run it alone and confirm the edit landed (no heredoc edits, no $VAR output paths)
- Source: handoff-rule of run 20261214-213322-1d4a46#dd307a6eab

## L-51 — 2026-12-14 — [crew-qa] Running a probe of a window under the checks' own watcher showed what
- What: [crew-qa] Running a probe of a window under the checks' own watcher showed what a check would flag before the check ran => rule: run any new window-opening code under `_watch.Watcher` from a scratch wrapper before running the suite.
- Why: the check's watcher fails the whole run on one visible or foreground window; a scratch wrapper with the same `Watcher` shows a stray window (the 'tk' windows of two `deiconify()` calls, a resize that moved a root on screen) in seconds, before a 75 s suite run and without disturbing the owner
- How to apply: a scratch `watched.py` runs the new module with `checks/_watch.background_env(os.environ)`, CREATE_NO_WINDOW and `Watcher` on the child pid, and prints the violations; only then run `checks/qa.py`
- Rule: Run any new window-opening code under checks/_watch.Watcher from a scratch wrapper before running the suite
- Source: handoff-rule of run 20261214-221403-9822ea#cc50a1269c
