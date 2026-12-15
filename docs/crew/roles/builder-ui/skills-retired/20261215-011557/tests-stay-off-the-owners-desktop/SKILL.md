---
name: lessons-builder-ui-tests-stay-off-the-owners-desktop
description: Use when a test, probe or walk creates a Tk window, starts a process, takes a screenshot or copies text; the owner works on this machine, and the real app must still be seen in pixels.
---

# tests-stay-off-the-owners-desktop

The owner works on this machine while the roles test (D-18). Test windows that showed up took the foreground; windows moved outside the screen stopped that but painted nothing, so every capture was black and the main found a crash and stale panes in the real application that the role's tests had passed. A test has to stay invisible to the owner and still be looked at.

## Do first

- Make every root with `background_root`, every App with `App(test_mode=True)`, every child process with `background_subprocess_kwargs()`; never `focus_force`, `lift`, `-topmost`, `grab_set` or a screen grab.
- Background means cloaked inside the screen (D-18, W3-ui-cloak), not off screen: real pixels, never seen, never foreground.
- Walk the real application on `sample_data/` at 1280x775 and 2048x1100, capture with `background.capture`, Read every PNG.
- Write captures beside the old ones; never clear an evidence folder. Say in the handoff what each shows.
- Tests replace the widget's clipboard hook; they never read or write the owner's clipboard.
- Stop only the process tree of a PID you started; never kill by a command-line pattern.
- `checks/builder-ui.py` must end with `[background] ... 0 violation(s)`.

## Rules

### Make every test window through semlab.ui.background: never shown, never focused

Create each Tk window of a test or probe through the background helpers, and each Toplevel through `background.follow`, so it is cloaked before it is mapped. A window the owner can see, or one that takes the foreground, is a failure even when the test passes.

Why: tests mapped windows at +40+40 and the App on screen, which disturbed the owner. The first remedy put them at -32000,-32000; Windows paints only what lies on a screen, so PrintWindow returned black and layout faults went unseen. D-18 now cloaks them: `DwmSetWindowAttribute(hwnd, DWMWA_CLOAK=13, 1)` on the withdrawn frame with WS_EX_NOACTIVATE and WS_EX_TOOLWINDOW, then mapped inside the screen (main measured 0.998 of the drawn pixels captured). Tk makes a new frame when `overrideredirect`, a menu bar set after mapping or `-toolwindow` changes, and the treatment must be applied again then.

Example: tests/ui/test_widgets_state.py moved from roots at +40+40 to `tests/ui/helpers.py` `background_root()`; tools/bench/app_driver.py starts the App with `background_subprocess_kwargs()` (SEMLAB_BACKGROUND=1, SW_SHOWNOACTIVATE). `semlab/ui/background.py` `make_background` still places windows at `OFFSCREEN` until W3-ui-cloak lands; `is_background` must read the real cloaked state.

Lessons: L-45

### Walk the real application on sample_data at the owner's sizes and look at every capture

After a change to a tab, a dialog or the window, drive the App on `sample_data/` (the `real` preset: 4 SEM csv, 11 TEM csv, 250 images and the awkward files), take captures at 1280x775 and 2048x1100 (the owner's display is 2048x1152 at 125 %), and open each PNG with Read. Fix what you see before hand-back.

Why: the role's walk ran on a fixture built for the test and its captures were black, so the main found what the tests had not: `KeyError: 'label'` in `semlab/ui/tabs/alignment.py` `_bottom_line`, panes still showing LOT01 after a switch to LOT02_grid, candidate columns cut to "Pai…" beside empty width, a status-bar error that never cleared.

Example: main's walk `<scratch>/main_walk.py` (captures in `.../scratchpad/walk-2048/`): add `sample_data`, create a TEM dataset from `tem/grid_row.csv`, context `LOT01_grid`, Features, then Alignment.

### Never clear an evidence folder; write new captures beside the old ones

Name every capture by run, step and size, and leave earlier files in place. The handoff names the files and says what was seen in each, not only that they exist.

Why: clearing `shots/` before a re-run deleted the screenshots eight layout fixes were made from, so nobody could check them.

Example: `.../scratchpad/crew/builder-ui/<run>/shots/07-alignment-2048x1100.png`; a re-run writes `07b-...` beside it.

Lessons: L-46

### Tests never touch the owner's clipboard; they replace the widget's clipboard hook

Copy actions go through a replaceable method; a test swaps it for a list's `append` and asserts on the captured text.

Why: a test read the system clipboard and got another program's text; writing it would also overwrite what the owner copied.

Example: `semlab/ui/widgets/virtualtable.py` `VirtualTable._to_clipboard` (text from `rows_as_tsv`); tests/ui/test_virtualtable.py sets `t._to_clipboard = copied.append`. `semlab/ui/widgets/jobs.py` (`show_details`), `semlab/ui/widgets/grideditor.py` and `semlab/ui/tabs/features.py` (Copy data) still call `clipboard_append` inline: give them the same hook before a test copies through them.

Lessons: L-15

### Stop only the process tree of a PID you started

Keep the PID of each process a test or probe starts and stop it by that PID with its children.

Why: a filter on the command line also matched `spawn_main`, the command line of every role's pool workers, and may have killed other roles' work.

Example: `p = subprocess.Popen(..., **background_subprocess_kwargs())` then `taskkill /T /F /PID <p.pid>`; never `taskkill /FI "WINDOWTITLE ..."` or a psutil filter on `cmdline`.

Lessons: L-44

## Before hand-back

- `checks/builder-ui.py` ends OK with `[background] ... 0 violation(s)` (it runs the windows cloaked; the owner sees nothing).
- The handoff lists the walk's captures on `sample_data/` at both sizes and what each one showed.
- `python docs/crew/roles/builder-ui/skills/tests-stay-off-the-owners-desktop/scripts/desktop_scan.py <your probe files>` prints OK: no Tk root or Toplevel outside the helpers, no focus or stacking call, screen grab, clipboard read or kill by pattern in tests/ui or the probes.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- docs/briefs/W3-ui-cloak.md: the cloak, the capture of the whole frame and the faults main saw.
- `scripts/desktop_scan.py`: the scan named in Before hand-back.
