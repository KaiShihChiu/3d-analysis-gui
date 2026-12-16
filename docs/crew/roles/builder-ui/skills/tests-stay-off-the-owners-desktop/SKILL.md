---
name: lessons-builder-ui-tests-stay-off-the-owners-desktop
description: Use when a test, probe or walk creates a Tk root, a Toplevel or a thread near Tk, starts a process, takes a screenshot or copies text, which is every run of this role.
---

# tests-stay-off-the-owners-desktop

The owner works on this machine (2048x1152 at 125 %) while the roles test (D-18). A test window that shows or takes the foreground disturbs the owner even when the test passes: on 2026-12-15 the owner's windows lost the focus 4 and then 9 times to probes of two roles. A Tk object that dies on the wrong thread kills the whole suite without a result. These rules keep every window cloaked and off the foreground, every process yours and every root on its own thread.

## Do first

- Every probe, walk and before tree: background mode (`App(test_mode=True)`, `background_root`, `SEMLAB_BACKGROUND=1`) with the current background.py; handoff counts launches, locks, takes.
- Windows (cloaked at 0,0; -32000 only if cloaking fails) only via those and `follow`; no `update` between `tk.Toplevel()` and `place_window`; then `desktop_scan.py`.
- Roots via `tkthread.keep`; no Tk object in a job. Frame calls on 4x4 off-screen windows; clipboard via hook; kill only your PIDs.

## Rules

### Make every test window through semlab.ui.background and run desktop_scan as soon as the test exists

Create each Tk window of a test or probe through the background helpers, and each Toplevel through `background.follow`. What holds today: a background window is cloaked (`DWMWA_CLOAK`, WS_EX_NOACTIVATE|WS_EX_TOOLWINDOW) on the withdrawn frame and then mapped at the primary screen's corner, 0,0 (`INSIDE = "+0+0"`), where Windows paints it and nobody sees it; it is not moved to -32000. `OFFSCREEN` (-32000) is only the fallback when cloaking fails, and `capture` then refuses. Every window the suite's processes make is watched by the check's window poller (`checks/_watch.py` `Watcher`, every 40 ms; "[background] N window poll(s), 0 violation(s)"). Run the scan on the new file at once; a deliberate exception is withdrawn on the same line and marked `# desktop-ok: <reason>`.

Why: test windows at +40+40 and the App on screen disturbed the owner; the -32000 remedy that followed painted nothing, so captures were black. The cloak at 0,0 (W3-ui-cloak) gives real pixels that nobody sees. The scan, run only inside the full check, flagged the deliberate `tk.Toplevel` of tests/ui/test_background.py at the end of a run instead of when it was written.

Example: `tests/ui/helpers.py` `background_root("1000x700")`; `semlab/ui/background.py` `make_background(win, size)`, `follow(top, master, size)`, `is_background(win)`, `mode_of(win)` ("cloaked", or "off screen" only in the fallback). After adding a test: `python docs/crew/roles/builder-ui/skills/tests-stay-off-the-owners-desktop/scripts/desktop_scan.py --repo . <scratch>/probe.py`.

Lessons: L-45, L-65

### Launch every probe, walk and before tree in the background mode with the current background.py, and count launches and foreground takes in the handoff

Tk activates the first frame window a process makes, and that reaches the real foreground whenever Windows has just granted the process the right. Only `semlab/ui/background.py` `make_background` stops it: it locks the foreground (`_lock_foreground`, `LockSetForegroundWindow(LSFW_LOCK)`) while the frame is made, unlocks in `finally` and gives a taken foreground back (`_give_back_foreground`). So every Tk root of a probe, a walk or a before/after comparison goes through the background mode: an in-process `App(test_mode=True)` or `background_root`, a child process with `background_subprocess_kwargs()` (`SEMLAB_BACKGROUND=1`). A tree copied at the run's start (a before tree, `before_src`) gets the current background.py before its first launch. Keep every launch's stderr, and write in the handoff how many windows were launched, how many "[background] ... locked it meanwhile" lines and how many "[background] Tk's first frame window took the foreground" lines they printed.

Why: on 2026-12-15 the owner's windows lost the focus 4 and then 9 times to probes of two roles. In W3-ui-train-facts a before tree copied before the lock existed took the foreground at 13:28:13, the one take of 52 logged launches; the after tree 19 s later printed a lock line and took nothing. The watcher polls every 40 ms and can miss a take of a few ms, so the counted stderr lines are the evidence.

Example: W3-ui-train-facts' handoff: "52 logged window launches (walk1-6: 43; probe20: 9) ... Takes: 1 (the before tree without the lock) ... Lock lines: 10. Takes after the lock: 0." `cp semlab/ui/background.py <scratch>/before_src/semlab/ui/background.py` right after copying the tree; `grep -c "took the foreground" <scratch>/walk*/walk.log`.

Lessons: L-217

### Compute a dialog's size before its Toplevel exists; nothing updates Tk between tk.Toplevel() and place_window

`app.place_window(top, size)` is what cloaks a dialog in test mode. Any `update` or `update_idletasks` after `tk.Toplevel(...)` and before `place_window` maps the Toplevel as Tk made it: visible, uncloaked, on the owner's screen. Compute every size from the root's `winfo_width` / `winfo_height` first, then make the Toplevel and place it at once.

Why: in W3-ui-tabs-g the Names and Treat dialogs called `update_idletasks` inside `window_size` between the two, and the watcher saw "Names" visible at (77,77) in walk2; with the size computed first walk3 had 0 violations.

Example: `semlab/ui/widgets/names.py` `window_size(app, w, h)` reads the root's size and carries the comment "never update_idletasks here"; `NamesDialog` does `size = window_size(app, 900, 600)`, then `tk.Toplevel(app.root)`, then `app.place_window(top, size)`.

Lessons: L-186

### Keep every Tk root in semlab.ui.tkthread from creation and release it on its own thread

Tcl must delete an interpreter on the thread that made it. Make every root through `App` or `background.make_background`: both call `semlab/ui/tkthread.py` `keep(root)` right after `tk.Tk`, and `release()` (a `gc.collect()` on this thread, then letting go of each interpreter nothing else holds) runs on the root's own thread, as the last step of `App.close` and before each new background root. A bare `tk.Tk()` in a test or probe skips the keeper. Keep every Tk object (widget, `tkinter.Variable`, `PhotoImage`, a tab's bound method, a closure over `self`) out of job functions, their arguments and their results: a job gets plain data and its callback runs on the Tk thread.

Why: the role's check died intermittently with `Tcl_AsyncDelete: async handler deleted by the wrong thread`, no test result, the process gone. W3-ui-flow found the cause: after a root was destroyed its last reference sat in a garbage cycle (a chart's photo list, a bound method stored on a widget), and the cyclic collector freed it in whatever thread allocated next, here the next test's window watcher, so Tcl was deleted off its thread. In the product it would close the application without a word. With the keeper 4 full suites and 9 partial runs had no crash, and every check since has none in its log.

Example: `semlab/ui/app.py` `tkthread.keep(root)` after `tk.Tk`, and `steps += [self._cancel_pending_afters, self.root.destroy, tkthread.release]` in `close`; `semlab/ui/background.py` `make_background` calls `release()` then `keep(win)`. `tests/ui/test_tkthread.py` runs the child `tests/ui/_tk_cycle_child.py`: the control with `keep` switched off must abort with Tcl_AsyncDelete, with the keeper it prints "alive kept freed 1 kept 0". A thread job is a module-level `def _status_job(ctx, ws, ...)` returning a dict (`semlab/ui/tabs/alignment.py`), never `lambda: self._compute(self.table)`.

Lessons: L-101

### Probe frame-changing Tk calls on a 4x4 off-screen window under the watcher, and never call the real wm transient on a background window

Tk 8.6.12 gives a mapped window a new, uncloaked frame on `transient`, `resizable`, `overrideredirect(False)` and `attributes(...)`, and that frame flashes at 0,0, the very corner where background windows lie cloaked. Probe such calls only on a 4x4 window placed off screen (a probe window, not a background one), under `checks/_watch.py`. In product code, background Toplevels come from `make_background` or `follow`, whose `_guard` records the master instead of calling `wm transient` and re-cloaks the frame those setters make.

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
- The handoff counts the window launches of your probes and walks, their lock lines and their "took the foreground" lines; any take is named with its launch and time.
- No python process you started is left (`Get-CimInstance Win32_Process`).

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/desktop_scan.py`: the scan named in Before hand-back.
- docs/briefs/W3-ui-cloak.md (the cloak); `semlab/ui/tkthread.py` module docstring (the Tcl_AsyncDelete cause and the keeper).
