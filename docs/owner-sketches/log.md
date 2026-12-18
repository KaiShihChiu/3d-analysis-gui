# owner-sketches log

One section per case, newest last. Each section: the owner's file, the owner's words, the main
session's reading as parameters, the owner's corrections, and the fixture preset it became.

## 20261217-104735 "FSW" (rev 1, sent 2026-12-17 11:14; sheets XY, YZ; no scale given)

- Owner's words: the framed strip holds 12 FSW, "two groups"; FSH is in fact very dark beside
  the long bars; in the YZ profile the thing to locate is the FSH height position; there may be
  trending along Y; maybe csv physical position + template matching, then fine tuning, finds the
  best point better.
- Reading (main, not yet confirmed): three bright bars along y (x 283-336, 404-454, 546-600);
  between bars 1 and 2 twelve bowed thin lines in pairs; one pitch = one pair, about 104 sheet
  units (inside a pair about 50, between pairs about 52; hand drawn, 43 to 60); each line bows
  about 9 units across the strip. The YZ sheet read as the strip's gray projection along y: two
  skewed peaks per pitch, mirrored inside a pair, spacing 215 / 299 / 230, a falling baseline.
- Quick trial (scratch script, not the product's algorithm; default blur and noise): with the
  thin lines dimmed to gray 90 on a ground of 64, peak picking on the strip projection finds 7 of
  12 lines and off place: template matching is needed, as the owner proposes.
- Asked (reply.md): whether FSW and FSH are the same lines and what "two groups" means; whether
  the YZ ordinate is gray or height; one csv row per line or per pair; best point in y only or
  x and y, and at which x of a bowed line; what trends along y; nm per square, the real pitch,
  how dark the lines are; whether bars 2-3 carry lines all along.
- Owner's answers (2026-12-17, in the chat): FSW and FSH are the same lines; the YZ ordinate is
  gray; one csv row is one line (near its peak); x is the midline of the left and right bars with
  a few pixels to each side as the ROI width; 1 nm/px, pitch 49 nm, lines to bars about 1 : 5.
  "What I drew is a schematic; the SEM you generated is a bit too coarse."
- Second answer: an image made from numbers, not from the drawn pixels (`sketchpad/fsw.py`,
  `python -m sketchpad.fsw <case>`; `sim_fsw.png`, `sim_fsw_truth.json`, `claude.png` in the
  case's folder): 1281 x 831 px, 20 gaps x 30 lines, bars with bright rims and rough edges,
  skewed bowed lines, a trending ground, shot and scan-line noise. Guessed by the main (asked):
  bar 25 nm, gap 34 nm, the two lines of a pair 20.6 nm apart, line FWHM about 5 nm, beam 1.1 nm,
  1 : 5 taken as gray above the ground.
- Trial of the owner's order on it (600 lines; seeds 0 to 2 alike): the csv's shift (+7, -13)
  found as (-6.9, +12.2); x midline median 0.06 px, max 0.31; y by the plain peak top: scatter
  median 0.40, p95 1.18, max 2.96 px; y by matching the mean line: median 0.32, p95 1.05, max
  1.55 px; both with a constant -0.65 px (a skewed peak's top moves to its gentle side under the
  beam; without noise the scatter is 0.19 px). A trial, not the product's code.
- Owner (2026-12-17, in the chat, on the second answer): "The image counts as similar; the
  algorithm can be tried. It can find the peak centre and the geometric centre, two kinds, so
  the user can compare." Decision D-57, brief `docs/briefs/W10-fsw-lines.md`.
- Fixture preset: `fsw` (qa, plan item W10-qa-fsw-fixture, dispatched 2026-12-17); then the
  lines kind of the refinement (builder-ml), both point sets kept (builder-data), the choice and
  the comparison on the Place page (builder-ui).
