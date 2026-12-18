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
- Rule: Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite, with the child in PYTHONIOENCODING=utf-8 and its log read with errors="replace", and keep the body of every scratch script that makes an App or a process pool under a main guard
- Source: handoff-rule of run 20261214-221403-9822ea#cc50a1269c

## L-66 — 2026-12-14 — [crew-qa] A3 asserted the -32000 position of D-18's first build and went red whe
- What: [crew-qa] A3 asserted the -32000 position of D-18's first build and went red when the background was rebuilt as a cloak inside the screen => rule: a child process reports its window's `mode_of` and `is_background`, and tests assert those, never coordinates.
- Why: D-18 promises a window the owner never sees and that never takes the foreground, not a place; W3-ui-cloak moved the background window from -32000 to a cloak inside the screen, A3 went red while the window stayed invisible, and `scenarios._resize`, which also moved roots to -32000, would have put a cloaked root outside the screen, where `background.capture` refuses
- How to apply: `tools/bench/app_driver.py` `_background_state(root, when)` prints `E2E_BACKGROUND <mapped|closing> <mode> <0|1>`; A3 asserts `is_background` 1 and a mode in (`bg.CLOAKED`, `bg.OFF_SCREEN`) for every state; A4 asserts `bg.is_background(tk)` and `bg.mode_of(tk)`; `E2E_AT` is information only; `_resize` sets the size and leaves the position
- Rule: A test asserts a background window by its state (is_background, mode_of), reported by the child itself, never by its coordinates
- Source: handoff-rule of run 20261214-231007-d53f3a#1abfaba46a

## L-134 — 2026-12-15 — [crew-qa] `qa.py` prints only the tail of unittest's output, so a skip there can
- What: [crew-qa] `qa.py` prints only the tail of unittest's output, so a skip there cannot be named. A verbose rerun outside the check ran without the watcher => rule: name skips from a run of checks/qa.py's own log (ask main for a verbose flag in qa.py) and never run the full e2e suite outside checks/qa.py.
- Why: the check's tail said `skipped=1` without naming it, and the verbose rerun outside the check had no window watcher and no skip, so the skipped budget (a timing on a loaded machine) was never named; the check has since gained a verbose run and prints one `SKIPPED <test>: <reason>` line per skip (checks/_common.py `skipped_tests`)
- How to apply: name each skip from the `SKIPPED` lines of `py -3.12 -I checks\qa.py`'s own output; the one skip by design is `LargeFewDiesTest` (SEMLAB_SLOW); any other skip is a line not shown; run single modules under .venv for speed, the whole suite only through the check
- Rule: Run the whole e2e suite only through checks/qa.py, started from the Bash tool, and name every skip from the SKIPPED lines it prints
- Source: handoff-rule of run 20261215-043442-9c932b#db2d668a57

## L-224 — 2026-12-15 — [crew-qa] My first App probe had no `if __name__ == "__main__":`. The process po
- What: [crew-qa] My first App probe had no `if __name__ == "__main__":`. The process pool's spawned workers re-ran it, and four extra Apps opened (cloaked, so 0 violations), which broke the run => rule: every scratch script that makes an App or a process pool puts its body under a main guard.
- Why: in W4-acceptance (run 20261215-150911-5f2353) the first flow probe made an App in a script run by path with no main guard; the App's process pool spawns its workers on Windows, each worker imported the script again and opened its own App: four extra Apps, cloaked, so the watcher saw 0 violations in 2,035 polls, but the probe's numbers were spoilt and it had to run again
- How to apply: a scratch probe or wrapper that makes an `App`, a `Workspace` whose jobs use a pool, or a `multiprocessing` / `concurrent.futures` pool keeps its body in `main()` under `if __name__ == "__main__":`; e2e modules are safe because unittest imports them, a script run by path is not
- Rule: Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite, with the child in PYTHONIOENCODING=utf-8 and its log read with errors="replace", and keep the body of every scratch script that makes an App or a process pool under a main guard
- Source: handoff-rule of run 20261215-150911-5f2353#b3f42741fe

## L-265 — 2026-12-16 — [crew-qa] The check run from PowerShell crashed in its own reader (cp950 against
- What: [crew-qa] The check run from PowerShell crashed in its own reader (cp950 against UTF-8 children, PYTHONIOENCODING set there), and the same check from bash ran => rule: run `py -3.12 -I checks/qa.py` from the Bash tool, never from PowerShell.
- Why: in W6-qa-sample (run 20261216-072931-743d9a) check run 1, started from PowerShell, crashed after the suite in `checks/_common.py`'s reader with `UnicodeDecodeError: 'cp950' codec can't decode byte 0xe2`: PowerShell's environment sets PYTHONIOENCODING, the test children wrote UTF-8 and the `-I` parent read cp950; runs 2 and 3 from the Bash tool read the same output, so a whole suite run of about 450 s was lost
- How to apply: start `py -3.12 -I checks/qa.py`, and any scratch Watcher wrapper that reads its children's output, from the Bash tool; keep PowerShell for commands whose output no Python reader parses
- Rule: Run the whole e2e suite only through checks/qa.py, started from the Bash tool, and name every skip from the SKIPPED lines it prints
- Source: handoff-rule of run 20261216-072931-743d9a#0d2f42d082

## L-298 — 2026-12-16 — [crew-qa] My scratch Watcher wrapper read the child's log as UTF-8, but the chil
- What: [crew-qa] My scratch Watcher wrapper read the child's log as UTF-8, but the child wrote cp950 (no PYTHONIOENCODING), so the wrapper exited 1 after the tests passed, and "TOO..." showed as mojibake => rule: a scratch wrapper sets PYTHONIOENCODING=utf-8 in the child's env and reads the log with errors="replace".
- Why: without PYTHONIOENCODING a Python child on this machine writes cp950; the wrapper decoded its log as UTF-8 and exited 1 after `E_ModelTest` had passed (Ran 5, OK, 0 violations), so a green run read as a failure.
- How to apply: in the scratch Watcher wrapper, pass `env = checks/_watch.background_env(os.environ)` with `env["PYTHONIOENCODING"] = "utf-8"` to the child, and open its log with `encoding="utf-8", errors="replace"`; judge the run by the child's exit code and the watcher's count, not the wrapper's.
- Rule: Run new window-opening code under checks/_watch.Watcher from a scratch wrapper before the suite, with the child in PYTHONIOENCODING=utf-8 and its log read with errors="replace", and keep the body of every scratch script that makes an App or a process pool under a main guard
- Source: handoff-rule of run 20261216-210042-90bbf5#e86d04f4ba
