# Lessons behind lessons-builder-ui-tests-stay-off-the-owners-desktop

## L-15 — 2026-12-14 — [crew-builder-ui] A test read the system clipboard and got another program's tex
- What: [crew-builder-ui] A test read the system clipboard and got another program's text => rule: tests never touch the user's clipboard; they replace the widget's clipboard hook.
- Why: the clipboard is shared with the user's other programs, so a test that reads it is flaky and one that writes it overwrites the owner's data
- How to apply: copy actions in `semlab/ui/widgets/` go through a replaceable method (`VirtualTable._to_clipboard`, text from `rows_as_tsv`); tests set it to a list's `append` and assert on the captured text (tests/ui/test_virtualtable.py)
- Rule: Tests never touch the user's clipboard; they replace the widget's clipboard hook
- Source: handoff-rule of run 20261214-204521-b54e61#6c1ae122b4

## L-44 — 2026-12-14 — [crew-builder-ui] I stopped stress processes with a filter that also matched `sp
- What: [crew-builder-ui] I stopped stress processes with a filter that also matched `spawn_main` and may have killed other roles' pool workers => rule: kill only by the process tree of a PID I started, never by a command-line pattern
- Why: every role's pool workers on Windows run as `python -c "from multiprocessing.spawn import spawn_main ..."`, so a pattern that catches a stress script's workers also catches other roles' workers and breaks their runs silently
- How to apply: keep the PID of each process you start (Popen.pid) and stop it with `taskkill /T /PID <pid>` or psutil's children of that PID; never `taskkill /FI` or a WMIC/psutil filter on the command line
- Rule: Stop only the process tree of a PID you started, never processes matched by a command-line pattern
- Source: handoff-rule of run 20261214-213322-010603#22176890ca

## L-45 — 2026-12-14 — [crew-builder-ui] My tests mapped windows at +40+40 and the App on screen, which
- What: [crew-builder-ui] My tests mapped windows at +40+40 and the App on screen, which disturbed the owner => rule: every test window goes through `background_root` / `App(test_mode=True)` / `background_subprocess_kwargs`, never shown, never focused
- Why: the owner works on this machine; test windows mapped at +40+40 and the App on screen jumped to the foreground and took the focus (D-18). Moving them outside the screen stopped that but left every capture black, because Windows paints only what lies on a screen; D-18 now cloaks them inside the screen (DWMWA_CLOAK on the withdrawn frame with WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW): never seen, never foreground, real pixels
- How to apply: create every Tk root through tests/ui/helpers.py `background_root`, every App with `App(test_mode=True)`, every child process with `background_subprocess_kwargs()` (SEMLAB_BACKGROUND=1, SW_SHOWNOACTIVATE); Toplevels go through `semlab/ui/background.py` `follow`; never call `focus_force`, `lift`, `-topmost`, `grab_set` or a screen grab; `checks/builder-ui.py` must end with `[background] ... 0 violation(s)`
- Rule: Every test window goes through semlab.ui.background (background_root, App(test_mode=True), background_subprocess_kwargs): never shown, never focused, no focus_force, lift, -topmost, grab_set or screen grab
- Source: handoff-rule of run 20261214-213322-010603#9dbb7ecf15

## L-46 — 2026-12-14 — [crew-builder-ui] I deleted the screenshots I had looked at by clearing the fold
- What: [crew-builder-ui] I deleted the screenshots I had looked at by clearing the folder before a re-run => rule: never clear an evidence folder; write new files beside the old ones
- Why: the screenshots the role had looked at and fixed from were the only record of eight layout faults; clearing `shots/` before a re-run left the main nothing to check, and the next captures were black
- How to apply: name captures with the run and a step number (`walk-<run>/<nn>-<step>-<size>.png`), never `rm` or empty the folder, Read every new PNG and write in the handoff what each shows; walk the real application on `sample_data/`, not a fixture built for the test
- Rule: Never clear an evidence folder; write new screenshots beside the old ones and say in the handoff what each one shows
- Source: handoff-rule of run 20261214-213322-010603#f7cd504265
