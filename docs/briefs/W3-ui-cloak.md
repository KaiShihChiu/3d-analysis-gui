# W3-ui-cloak: background windows with real pixels, and what main saw in the real application

Role: builder-ui. Decision D-18. Spec: contracts.md section 4 ("Tests run in the background"),
acceptance A3 and A4, ui.md sections 3 to 5.

## Why

The owner asked that tests run in the background: test windows kept jumping to the foreground. Your
first build put them outside the screen. That stopped the disturbance, and it also left the windows
without pixels: Windows paints only the part of a window that lies on a screen, so every screenshot
of the application was black. Nobody could look at the application any more, and the layout faults
below went unseen by the tests.

Main probed the remedy on this machine (2026-12-14): a window **inside** the screen that is
**cloaked** (`DwmSetWindowAttribute(hwnd, DWMWA_CLOAK = 13, 1)` on the withdrawn frame, together
with `WS_EX_NOACTIVATE` and `WS_EX_TOOLWINDOW`, before `deiconify`) is never seen, never takes the
foreground, and PrintWindow returns its real pixels: 0.998 of the pixels drawn, against 0.000 off
screen (ttk widgets, a Treeview and a Canvas all there). `checks/_watch.py` treats a cloaked window
as not visible (proved on three cases: a 3 by 3 visible window is reported, an off-screen one and a
cloaked on-screen one are not).

## Item 1: `semlab/ui/background.py` cloaks

- `make_background(win, size)`: the frame is cloaked and gets the two styles while withdrawn; the
  window is then mapped at a position inside the primary screen. Where cloaking fails (the call
  returns an error), it goes outside the virtual screen as today.
- `is_background(win)` reads the real state: the two styles and `DWMWA_CLOAKED` (14), or the
  off-screen position in the fallback.
- `capture(win)` returns the real pixels of the **whole frame**. Today `_print_window` asks for the
  frame window but sizes the bitmap from `winfo_width/height` (the client area), so a window with a
  menu bar loses its bottom strip: in every capture main took, the status bar was cut off by the
  height of the menu.
- Tk makes a new frame window when some attributes change (`overrideredirect`, a menu bar set after
  mapping, `-toolwindow`). Find out which of your code paths do that to a background window, and
  apply the treatment again before the window is shown. A test: after building the whole App and
  opening both dialogs, every toplevel of the process is cloaked or off screen.
- Keep the call shapes: qa is moving its e2e tests and bench to `make_background` in parallel.

## Item 2: the walk, with screenshots you look at and keep

Main's walk is in the scratchpad (read it, reuse it):
`<scratch>/main_walk.py`,
its screenshots in `.../scratchpad/walk-2048/`. It runs on `sample_data/` (the `real` preset: 4 SEM
csv, 11 TEM csv, 250 images and the awkward files), not on a fixture made for the test.

Faults main saw there. Each is yours unless marked plot:

1. **A crash.** `semlab/ui/tabs/alignment.py:586`, `_bottom_line`: `KeyError: 'label'`, reported as
   "Alignment search failed: 'label'". Steps: add `sample_data`, create a TEM dataset from
   `tem/grid_row.csv`, context `LOT01_grid` + that dataset, open Features, then Alignment. It fired
   twice before Alignment was first shown.
2. **Stale panes.** After storing Row 7 for the project and switching the context to `LOT02_grid`
   (the TEM dataset has no die of that csv): the die box still names LOT01 / W01 (-3,-2), the
   positions, the candidates table and the fit are LOT01's, and the bottom line says "R2 here 0.88
   (chance 0.04) Rows: 384", which is LOT01's number. Only the small die map says "No TEM". When the
   TEM dataset has no die of the current csv: every pane is cleared and says so, and the inherited
   line shows the alignment without an "R2 here".
3. **Candidates table.** The header "Pairs" is cut to "Pai…", the Slope values to "+0.4…", the
   in-use mark to "in u…", while half of the table's width is empty. Columns take the width their
   content needs.
4. **A file that cannot be read holds the status bar.** "Summary failed: empty.csv has no usable row
   …" stays in red in the status bar for the whole session, and the file's own Status cell says
   "ok". The failure belongs in the file's row (Status) and its details; the status bar is free again
   after the next message.
5. **Registry details.** A combobox with no label floats beside the roles list. Say what it sets.
   Image files no pattern matches are listed as kind "Other": say "Image (no pattern)".
6. **Unstyled pieces.** "Dies that disagree" has a black one-pixel border; the "This die / All dies
   with TEM" radios are tk radios that do not grow with the 125 % display.
7. **Alignment die map.** A colour bar with the single tick "1" (asked of builder-plot: no colour bar
   for a one-valued map; if the fix is on your side, a two-entry legend "TEM / no TEM").
8. **Sources list.** A long path is cut at its end ("…\sample_da"): cut in the middle and show the
   whole path in a tooltip.
9. **Wafer map, all wafers.** The x axis runs on across the wafers (the second wafer's dies sit at
   4, 6, 8): name each wafer under its map.
10. (plot, told to builder-plot) Chart text other than the title is drawn in a serif face.

Do the walk again after the fixes, at 1280x775 and at 2048x1100 (the owner's display is 2048x1152 at
125 %), look at every screenshot, and keep them: write new files beside old ones, never clear the
folder. Say in the handoff what you saw in each, not that they exist.

## Item 3: Features

"Show TEM" on Across structures; small multiples of up to 6 checked features (ui.md section 4).

## Item 4: Registry and the bottom line

Image-folder details with Lot and Wafer pickers (ui.md section 3). The Alignment bottom line says
what its "Rows" number is (pairs of the alignment in use, or rows of the modelling table as ui.md
section 5 has it): one of the two, named.

## Checks

`py -3.12 -I checks\builder-ui.py` ends OK with `[background] ... 0 violation(s)`. A test covers the
crash of fault 1 and the stale panes of fault 2 on a project whose TEM dataset has no die of the
second csv. Run nothing that shows a window: the owner is working on this machine.
