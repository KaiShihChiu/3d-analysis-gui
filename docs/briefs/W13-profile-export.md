# W13-profile-export: the point in use marked, and a profile the user can save

The owner (2026-12-19), on "the default best point of lines is the peak top": "可以 記得要標示出來
以可以讓使用者輸出完整可視好看的 profile + 抓取的位置". Decision D-61. Only the owner can run real
images, so what they save here is how they will judge the algorithm on their own data: it has to be
complete and readable without the application.

Judged at 1920 x 1080 and 2048 x 1152. Kind "Lines between bars" (D-57), Image features tab, steps
Place / Refine. The grid kind may share the code where that costs nothing; it is not required.

## 1. The point in use is marked

- On the image and on both profiles every found line carries a marker at the point in use. The
  other point (peak top against geometric centre) is shown fainter, so the two can be compared by
  eye. A line asked for and not found is marked differently, at its csv position, and is not
  mistaken for a found one.
- The words say which point is in use and that the peak top is the default ("Best point: peak top
  (default)"); after the user switches, "(chosen by you)". The legend names the three kinds of
  marker and sits outside the plot (the standing rule: nothing covers the plot).
- Colours and sizes from the existing theme; markers stay readable at 76 lines across a 2000 px
  profile (thin ticks or small markers, not blobs that merge).

## 2. "Save profile..."

One button on the Refine step, in a row that exists (D-55: nothing moves or changes size). A
dialog asks for a folder and what to save: this site, or every site of the csv.

For each site saved:

- **A PNG of each profile** (x projection, y projection), drawn for the file, not a copy of the
  screen: the whole profile from end to end (not the zoomed part), wide (for example 2400 x 800 px;
  choose by looking at it), a title with the csv's shown name, care area, site, channel's shown
  name and the point in use; axis titles with units (pixel, and nm when the pixel size is known);
  the markers of point 1 with the legend outside the plot; readable tick labels. Use what
  `semlab.plot` already has (`Chart.export_png`); if it lacks something, ask builder-plot in
  Requests and say what, do not draw around it in `semlab/ui`.
- **A PNG of the image with the markers** when the user ticks "Image with markers" (off by
  default: a 2000 x 2000 image per site is large).
- **`positions.csv`**, one row per line asked for: csv name, care area, site, row, col, the csv's
  own coordinates, the level-2 pixel, the peak top (x, y px), the geometric centre (x, y px), the
  point in use and its x, y, found (yes / no), the match, the height, and the reason when not
  found. One file for the whole save (every site in it), so it can be opened once.
- **`profile_<site>_<x|y>.csv`**: position (px, and nm when known) and value, the smoothed curve
  the peaks were read on beside the raw one when smoothing was used.

File names carry the csv's name, care area and site; a file that exists is asked about once, not
overwritten silently. The save is a job (thread or process, never the Tk thread), with progress and
Cancel for "every site"; images are read one site at a time through `Workspace.image_file` (no
90-site list of arrays). The status line says how many files were written and the folder's name
only (not a full user path).

## Done when

- New tests in `tests/ui`: the markers of the point in use, of the other point and of a line not
  found exist and differ; the words say default / chosen; a save of one site writes the PNGs and
  both csv, and `positions.csv` equals the refined set's numbers; "every site" on `fsw_recipe`
  writes one row per line asked; Cancel stops it; nothing changes place or size
  (`test_layout_stable` covers the row).
- The PNGs looked at by you before handing back: say what you saw. Captures of the Refine step at
  1920 x 1080 and 2048 x 1152, and two saved PNGs (x and y), in
  `docs/crew/roles/builder-ui/captures/W13-profile-export/`.
- Tests and captures in the background; no window takes the foreground. Run the new tests and the
  modules you touched, not the whole suite more than once (it takes about 835 s; the check runs
  it at integration).
- Only tkinter, Python 3.8 (`.venv/Scripts/python.exe`), numpy, pandas, scipy, scikit-learn,
  Pillow and the standard library.
