---
name: lessons-qa-running-the-suite-unseen
description: Use when you run or extend the e2e suite, the bench or a probe that opens a window, starts a child process or runs shell commands, which is every run of this role.
---

# running-the-suite-unseen

The owner works on this machine while qa runs the acceptance suite and the bench (D-18). A window that shows or takes the foreground disturbs them and fails the check; a probe without a main guard opens one App per pool worker; a skip the check does not name hides a line; a check started from the wrong shell dies in its own reader after a 450 s run; and a shell call the guard cannot read is refused whole.

## Do first

- Windows via `_support.tk_root`, `scenarios._tk` or `App(test_mode=True)` (cloaked); assert `is_background`/`mode_of`, never a position.
- New window code: alone under a scratch `Watcher` wrapper, body under a main guard; the suite only via `py -3.12 -I checks/qa.py` from Bash.
- Quote its `SKIPPED` lines and `[background] ... 0 violation(s)`; scratch paths in full, multi-step shell in a script.

## Rules

### Make every test and bench window through semlab.ui.background and assert its state, never its position

A test or bench window is mapped and painting but cloaked: `make_background` puts it at the primary screen's corner (`+0+0`, inside the screen, where Windows paints it) and cloaks it, with no activation and no taskbar button; only when cloaking fails does it go outside the screen (`-32000`, `OFF_SCREEN`), where `capture` refuses. The check's window poller (`checks/_watch.py` `Watcher`) watches the foreground and every window the test process shows. Make windows through `make_background` (via `tk_root`, `_tk`, or `App(test_mode=True)`, which backgrounds itself) and assert `bg.is_background(win)` and `bg.mode_of(win) in (bg.CLOAKED, bg.OFF_SCREEN)`. A child process reports its own state; never assert coordinates, and never move a root with `deiconify()`, `lift` or `focus_force` (a size-only `geometry("WxH")` is fine).

Why: A3 asserted the off-screen position of D-18's first build and went red when W3-ui-cloak rebuilt the background as a cloak inside the screen, although the window stayed invisible; `scenarios._resize` also moved roots off the screen, which would have put a cloaked root where `background.capture` refuses. Earlier, two `deiconify()` calls and fixed resizes put 'tk' windows on the owner's screen.

Example: `tools/bench/app_driver.py` `_background_state(root, when)` prints `E2E_BACKGROUND <mapped|closing> <mode> <0|1>` and A3 parses it (`E2E_AT` is information only); A4 (`test_zz_background.py`) asserts the state and that a `background.capture` crop by `widget_box` of a ScatterChart has more than one colour; `_resize` and `test_w_sample.shots` set the size only.

Lessons: L-66

### Run new window code alone under a scratch Watcher wrapper first, its child in UTF-8, and put every scratch script that makes an App or a pool under a main guard

Before a suite run of 300 to 490 s, run the new module, scenario or child alone under the same watcher the check uses, and read the violations. The wrapper sets `PYTHONIOENCODING=utf-8` in the child's env and reads the child's log with `errors="replace"`; judge the run by the child's exit code and the watcher's count. Any scratch script run by path that makes an `App`, a `Workspace` whose jobs use a pool, or a `multiprocessing` / `concurrent.futures` pool keeps its body in `main()` under `if __name__ == "__main__":`; e2e modules are safe because unittest imports them.

Why: the wrapper shows in seconds what the check would flag, without a failed suite run and without a window lingering on the owner's screen. The first W4 flow probe had no main guard: the App's pool spawned workers on Windows, each imported the script again and opened its own App, four extra Apps; they were cloaked, so the watcher saw 0 violations in 2,035 polls, but the probe's numbers were spoilt. In W6-qa-after-scope the child, with no PYTHONIOENCODING, wrote cp950 and the wrapper read UTF-8: it exited 1 after `E_ModelTest` had passed (Ran 5, OK, 0 violations), and "TOO..." showed as mojibake.

Example: a wrapper written into the run's scratch folder (written again each run: the folder is removed at integration) runs a command with `env = checks/_watch.background_env(os.environ)` plus `env["PYTHONIOENCODING"] = "utf-8"`, CREATE_NO_WINDOW and `Watcher` on the child pid, under a main guard, and opens the log with `encoding="utf-8", errors="replace"`; in W5-qa-d45 `test_w_app_flow` alone gave 591 polls and `test_w_by_dataset` 839, all 0 violations, before `checks/qa.py` ran.

Lessons: L-51, L-224, L-298

### Run the whole suite only through checks/qa.py from the Bash tool, and name every skip from its SKIPPED lines

`checks/qa.py` runs the static scan, `unittest discover -v` under the window watcher (`test_seconds=660`; the crew wrapper gives the whole check 800 s), and builder-ui's desktop scan; it prints one `SKIPPED <test>: <reason>` line per skip. Start it as `py -3.12 -I checks/qa.py` from the Bash tool. Quote the SKIPPED lines; the only skip by design is `LargeFewDiesTest` (E26's large case, `SEMLAB_SLOW=1`). Any other skip is a line not shown (a timing skipped as "budget not shown" is not a pass). Run single modules under .venv for speed, but never the whole suite outside the check.

Why: before the check printed skips, its tail read `skipped=1` and a verbose rerun outside the check (no watcher) skipped nothing, so the skipped budget was never named. In W6-qa-sample the check started from PowerShell crashed after the suite in `checks/_common.py`'s reader (`UnicodeDecodeError: 'cp950' codec can't decode byte 0xe2`): PowerShell's environment sets PYTHONIOENCODING, the children wrote UTF-8 and the `-I` parent read cp950; the same check from Bash read it.

Example: the last check of W6-qa-sample, from Bash: `Ran 145 tests in 445.053s`, `OK (skipped=1, expected failures=2)` (G2/G3 budgets and C2's one-wafer line csv), `SKIPPED tests.e2e.test_e_few_dies.LargeFewDiesTest.test_E26_...: 'E26 large case (...): set SEMLAB_SLOW=1'`, `[background] 7065 window poll(s), 0 violation(s)`, `OK (qa)`, `OK desktop scan: 51 file(s), 0 finding(s)`.

Lessons: L-134, L-265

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

- `py -3.12 -I checks/qa.py`, started from Bash, ended `OK (qa)` with `[background] ... 0 violation(s)` and `OK desktop scan`; quote those lines and every `SKIPPED` line.
- Any new window code or child ran first under the scratch `Watcher` wrapper with 0 violations; every scratch script that makes an App or a pool has a main guard.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
