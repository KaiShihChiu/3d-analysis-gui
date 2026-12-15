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

## L-62 — 2026-12-14 — [crew-builder-ui] Probes on full-size windows flashed a TkChild at screen 0,0 wh
- What: [crew-builder-ui] Probes on full-size windows flashed a TkChild at screen 0,0 when `transient`/`resizable` replaced the frame => rule: probe frame-changing Tk calls only with 4x4 windows placed off screen, under the watcher.
- Why: Tk 8.6.12 gives a mapped window a new, uncloaked frame on `transient`, `resizable`, `overrideredirect(False)` and `attributes(...)`; on a full-size probe window that frame showed at screen 0,0 on the owner's desktop before anything could cloak it
- How to apply: probe any frame-changing Tk call on a 4x4 window placed off screen, run the probe under the `checks/_watch.py` watcher, and only then try the call on a real-size background window
- Rule: Probe frame-changing Tk calls (transient, resizable, overrideredirect, attributes) only on a 4x4 off-screen window under the watcher, and never call the real wm transient on a background window
- Source: handoff-rule of run 20261214-223157-ee0ce3#940b41454a

## L-63 — 2026-12-14 — [crew-builder-ui] A Toplevel made transient before its master was mapped got a n
- What: [crew-builder-ui] A Toplevel made transient before its master was mapped got a new uncloaked frame at the first `update()`, which the unit test caught => rule: a background window never calls the real `wm transient`; record the master instead.
- Why: `wm transient` on a Toplevel whose master is not yet mapped makes Tk replace the frame at the next `update()`, and the new frame is not cloaked, so the dialog would show on the owner's desktop; only the unit test in tests/ui/test_background.py caught it
- How to apply: background Toplevels come from `semlab/ui/background.py` `make_background` or `follow`; `_guard` wraps `transient` to record the master only (and runs `resizable` / `overrideredirect` / `attributes` withdrawn, re-cloaking the new frame); never call the real `wm transient` on a background window
- Rule: Probe frame-changing Tk calls (transient, resizable, overrideredirect, attributes) only on a 4x4 off-screen window under the watcher, and never call the real wm transient on a background window
- Source: handoff-rule of run 20261214-223157-ee0ce3#63e52a0681

## L-65 — 2026-12-14 — [crew-builder-ui] The desktop scan flagged the deliberate Toplevel in a test onl
- What: [crew-builder-ui] The desktop scan flagged the deliberate Toplevel in a test only at the full check => rule: run `desktop_scan.py` after adding any test that builds a window.
- Why: the scan runs only as a step of the full `checks/builder-ui.py`, so a deliberate `tk.Toplevel` in tests/ui/test_background.py turned the check red at the end of the run instead of when the test was written
- How to apply: after writing or changing a test or probe that builds a window, run `python docs/crew/roles/builder-ui/skills/tests-stay-off-the-owners-desktop/scripts/desktop_scan.py <probe files>` at once; a deliberate line is withdrawn on the same line and marked `# desktop-ok: <reason>`
- Rule: Every test window goes through semlab.ui.background (background_root, App(test_mode=True), background_subprocess_kwargs): never shown, never focused, no focus_force, lift, -topmost, grab_set or screen grab
- Source: handoff-rule of run 20261214-223157-ee0ce3#b424eabaf6

## L-71 — 2026-12-15 — [crew-builder-ui] `wm attributes -disabled 1` looked like a fix for Tk's first-w
- What: [crew-builder-ui] `wm attributes -disabled 1` looked like a fix for Tk's first-window activation, but the probe showed the disabled wrapper still became the active window => rule: probe a remedy's premise (`GetActiveWindow` per thread) before building it.
- Why: a remedy built on an untested premise costs the run and proves nothing; the probe (`probe_first.py`) showed the thread's first Tk frame window is activated at the withdrawn root's first `update_idletasks` whether disabled or not, so remedy (a) was dropped and the give-back guard (b) built instead
- How to apply: before building a fix for a Win32 or Tk behaviour, write a small probe that measures the premise itself (`GetActiveWindow` / `GetForegroundWindow` per thread, read back after the call), under the watcher, on a 4x4 off-screen window; build only what the probe supports
- Rule: Probe the premise of a window or foreground remedy (read the state back per thread) before building it
- Source: handoff-rule of run 20261214-230924-74cf4c#a5724ae031

## L-101 — 2026-12-15 — [crew-builder-ui] `Tcl_AsyncDelete` aborted a later test because a destroyed roo
- What: [crew-builder-ui] `Tcl_AsyncDelete` aborted a later test because a destroyed root left in a garbage cycle was collected by `gc` in another thread (the watcher, a job thread), so Tcl was deleted off its creating thread => rule: every Tk root is kept by `semlab.ui.tkthread` from creation and let go only on its own thread after a gc there; no Tk object is put in a job's arguments or result.
- Why: the role's check died intermittently with `Tcl_AsyncDelete: async handler deleted by the wrong thread` and no test result; W3-ui-flow found a destroyed root whose last reference sat in a garbage cycle (a chart's photo list, a bound method stored on a widget) freed by the next test's watcher thread. The control child with the keeper off aborts; with `semlab/ui/tkthread.py` 4 full suites and 9 partial runs had no crash (run 20261215-012318-52892a)
- How to apply: make every `tk.Tk` through `App` or `background.make_background`, which call `tkthread.keep(root)` right after creation; `tkthread.release()` runs on the root's own thread after destroy (last close step of `App.close`); job functions get plain data, never a widget, Variable, PhotoImage or a tab's bound method; `tests/ui/test_tkthread.py` with `_tk_cycle_child.py` holds it
- Rule: Keep every Tk root in semlab.ui.tkthread from creation and release it on its own thread; no Tk object in a job's arguments or result
- Source: handoff-rule of run 20261215-012318-52892a#1cb8a38116

## L-186 — 2026-12-15 — [crew-builder-ui] The dialogs computed their size with `update_idletasks` after
- What: [crew-builder-ui] The dialogs computed their size with `update_idletasks` after the Toplevel was made and before `place_window`, so "Names" showed on the owner's screen (watcher, walk2) => rule: never run update/update_idletasks between `tk.Toplevel()` and `app.place_window`; compute sizes first.
- Why: in W3-ui-tabs-g the Names and Treat dialogs called `update_idletasks` (inside `window_size`) after `tk.Toplevel` was made and before `place_window` cloaked it, so the Toplevel was mapped uncloaked: the watcher saw "Names" visible at (77,77) on the owner's screen in walk2 c1 and c2 (D-18); with the size computed first, walk3 had 0 violations (run 20261215-105254-03ec36)
- How to apply: compute a dialog's size from the root's `winfo_width` / `winfo_height` before the Toplevel exists (`semlab/ui/widgets/names.py` `window_size`), then `tk.Toplevel(...)` and `app.place_window(top, size)` with no `update` or `update_idletasks` between them
- Rule: Compute a dialog's size before its Toplevel exists; never run update or update_idletasks between tk.Toplevel() and app.place_window
- Source: handoff-rule of run 20261215-105254-03ec36#66637346e3

## L-217 — 2026-12-15 — [crew-builder-ui] A before tree without the new background.py took the foregroun
- What: [crew-builder-ui] A before tree without the new background.py took the foreground from the owner's window (walk2 13:28:13) => rule: every before-tree copy gets the current background.py before its first launch.
- Why: the foreground lock was new in semlab/ui/background.py; a before tree copied at the run's start lacked it, and its walk took the foreground from the owner's window at 13:28:13, the one take of 52 logged launches; the after tree 19 s later locked and took nothing (run 20261215-131225-ee8ef1)
- How to apply: copy the current `semlab/ui/background.py` into every before tree before its first launch, launch every probe and walk in the background mode (`App(test_mode=True)` or `SEMLAB_BACKGROUND=1`), and count in the handoff the launches, the "[background] ... locked it meanwhile" lines and the "took the foreground" lines
- Rule: Launch every probe, walk and before tree with the current background.py (background mode, foreground lock), and count launches and foreground takes in the handoff
- Source: handoff-rule of run 20261215-131225-ee8ef1#a3e5d657eb
