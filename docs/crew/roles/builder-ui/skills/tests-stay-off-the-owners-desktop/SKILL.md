---
name: lessons-builder-ui-tests-stay-off-the-owners-desktop
description: Use when a test, probe or walk creates a Tk root, a Toplevel or a thread near Tk, starts a process, takes a screenshot or copies text, which is every run of this role.
---

# tests-stay-off-the-owners-desktop

The owner works on this machine (2048x1152 at 125 %) while the roles test (D-18). A test window that shows or takes the foreground disturbs the owner even when the test passes, and a Tk object that dies on the wrong thread kills the whole suite without a result. These rules keep every window cloaked, every process yours and every root on its own thread.

## Do first

- Windows only via `background_root` / `App(test_mode=True)` / `follow`, then `desktop_scan.py`.
- Roots only via those (`tkthread.keep`); no Tk object in a job's args or result.
- Probe Tk frame calls on 4x4 off-screen windows; clipboard via hook; kill only your PIDs.

## Rules

### Make every test window through semlab.ui.background and run desktop_scan as soon as the test exists

Create each Tk window of a test or probe through the background helpers, so it is cloaked (`DWMWA_CLOAK`, WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW) before it is mapped inside the screen, and each Toplevel through `background.follow`. Run the scan on the new file at once; a deliberate exception is withdrawn on the same line and marked `# desktop-ok: <reason>`.

Why: test windows at +40+40 and the App on screen disturbed the owner; the -32000 remedy that followed painted nothing, so captures were black. The cloak (W3-ui-cloak) gives real pixels that nobody sees. The scan, run only inside the full check, flagged the deliberate `tk.Toplevel` of tests/ui/test_background.py at the end of a run instead of when it was written.

Example: `tests/ui/helpers.py` `background_root("1000x700")`; `semlab/ui/background.py` `make_background(win, size)`, `follow(top, master, size)`, `is_background(win)`, `mode_of(win)` ("cloaked" or "off screen"). After adding a test: `python docs/crew/roles/builder-ui/skills/tests-stay-off-the-owners-desktop/scripts/desktop_scan.py --repo . <scratch>/probe.py`.

Lessons: L-45, L-65

### Keep every Tk root in semlab.ui.tkthread from creation and release it on its own thread

Tcl must delete an interpreter on the thread that made it. Make every root through `App` or `background.make_background`: both call `semlab/ui/tkthread.py` `keep(root)` right after `tk.Tk`, and `release()` (a `gc.collect()` on this thread, then letting go of each interpreter nothing else holds) runs on the root's own thread, as the last step of `App.close` and before each new background root. A bare `tk.Tk()` in a test or probe skips the keeper. Keep every Tk object (widget, `tkinter.Variable`, `PhotoImage`, a tab's bound method, a closure over `self`) out of job functions, their arguments and their results: a job gets plain data and its callback runs on the Tk thread.

Why: the role's check died intermittently with `Tcl_AsyncDelete: async handler deleted by the wrong thread`, no test result, the process gone. W3-ui-flow found the cause: after a root was destroyed its last reference sat in a garbage cycle (a chart's photo list, a bound method stored on a widget), and the cyclic collector freed it in whatever thread allocated next, here the next test's window watcher, so Tcl was deleted off its thread. In the product it would close the application without a word. With the keeper 4 full suites and 9 partial runs had no crash, and every check since has none in its log.

Example: `semlab/ui/app.py` `tkthread.keep(root)` after `tk.Tk`, and `steps += [self._cancel_pending_afters, self.root.destroy, tkthread.release]` in `close`; `semlab/ui/background.py` `make_background` calls `release()` then `keep(win)`. `tests/ui/test_tkthread.py` runs the child `tests/ui/_tk_cycle_child.py`: the control with `keep` switched off must abort with Tcl_AsyncDelete, with the keeper it prints "alive kept freed 1 kept 0". A thread job is a module-level `def _status_job(ctx, ws, ...)` returning a dict (`semlab/ui/tabs/alignment.py`), never `lambda: self._compute(self.table)`.

Lessons: L-101

### Probe frame-changing Tk calls on a 4x4 off-screen window under the watcher, and never call the real wm transient on a background window

Tk 8.6.12 gives a mapped window a new, uncloaked frame on `transient`, `resizable`, `overrideredirect(False)` and `attributes(...)`. Probe such calls only on a 4x4 window placed off screen, under `checks/_watch.py`. In product code, background Toplevels come from `make_background` or `follow`, whose `_guard` records the master instead of calling `wm transient` and re-cloaks the frame those setters make.

Why: full-size probe windows flashed a TkChild at screen 0,0 when the frame was replaced; a Toplevel made transient before its master was mapped got a new uncloaked frame at the first `update()`, which only the unit test caught.

Example: `semlab/ui/background.py` `_guard(win)` wraps `transient`, `resizable`, `overrideredirect` and `attributes`; under it `win.transient()` returns the recorded master, not Tk's.

Lessons: L-62, L-63

### Probe the premise of a window or foreground remedy before building it

Before building a fix for a Win32 or Tk behaviour, write the smallest probe that measures what the fix assumes, read the state back after the call, and build only what the probe supports.

Why: `wm attributes -disabled 1` looked like a fix for Tk's first-window activation, but the probe showed the disabled wrapper still became the active window; the give-back guard was built instead.

Example: `<scratch>/probe_first.py` read `GetActiveWindow` / `GetForegroundWindow` per thread around the withdrawn root's first `update_idletasks`; the result is `semlab/ui/background.py` `_give_back_foreground(before)` and tests/ui/test_background.py `FirstWindowForegroundTest`.

Lessons: L-71

### Tests never touch the owner's clipboard; they replace the widget's clipboard hook

Copy actions go through a replaceable method; a test swaps it for a list's `append` and asserts on the captured text.

Why: a test read the system clipboard and got another program's text; writing it would also overwrite what the owner copied.

Example: `semlab/ui/widgets/virtualtable.py` `VirtualTable._to_clipboard` (text from `rows_as_tsv`), and `semlab/ui/widgets/jobs.py` `to_clipboard(widget, text)` / `top.semlab_copy` for the dialogs; tests/ui/test_virtualtable.py sets `t._to_clipboard = copied.append`.

Lessons: L-15

### Stop only the process tree of a PID you started

Keep the PID of each process a test or probe starts and stop it by that PID with its children.

Why: a filter on the command line also matched `spawn_main`, the command line of every role's pool workers, and may have killed other roles' work.

Example: `p = subprocess.Popen(..., **background_subprocess_kwargs())` then `taskkill /T /F /PID <p.pid>`; never `taskkill /FI "WINDOWTITLE ..."` or a psutil filter on `cmdline`.

Lessons: L-44

## Before hand-back

- `python docs/crew/roles/builder-ui/skills/tests-stay-off-the-owners-desktop/scripts/desktop_scan.py --repo . <your probe files>` prints OK.
- `checks/builder-ui.py` ends OK with `[background] ... 0 violation(s)`, and no `Tcl_AsyncDelete` in its log; say how many suite runs you made.
- No python process you started is left (`Get-CimInstance Win32_Process`).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/desktop_scan.py`: the scan named in Before hand-back.
- docs/briefs/W3-ui-cloak.md (the cloak); `semlab/ui/tkthread.py` module docstring (the Tcl_AsyncDelete cause and the keeper).
