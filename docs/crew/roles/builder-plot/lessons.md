# crew-builder-plot lessons

Role-level lessons (the repo-wide archive is `docs/lessons.md`, indexed by `lessons.md`). One line each: what went wrong, the rule now followed, the lesson id in the archive when it has one.

- A sparse RGBA PhotoImage cost 1.2 s in Tk (RGB: 1.3 ms) => rule: canvas rasters are opaque RGB with the background painted in.
- Withdrawn-window timings skip the paint (3,900 ovals: 19 ms withdrawn, 360 ms on screen) => rule: time drawing with the window mapped, off screen in tests.
- Exported PNGs showed one-tick axes, a hidden band and overlapping labels that passed every test => rule: export the gallery and look at every PNG after a drawing change.
- 95 Tk font measures took 14 ms of a 26 ms die map build => rule: measure text through the chart's cached `text_width` in draw paths.
- Density shading turned value-coded colours away from the colour bar, seen only in a PNG => rule: never shade or blend a colour that encodes a value.
- Thinning tuned for 600 guides over-thinned the small die map's 8 column labels => rule: after tuning for scale, check the small gallery page too.
- End-cut feature names read "IMG_Topography3_glcm..." for both homogeneity and contrast, seen only in a PNG => rule: cut long feature names in the middle so the end that tells them apart stays.
- A 600-row heat map at readable row height showed 12 of 600 rows => rule: above a size where reading each row is no longer the point, draw an overview and let hover name the row.
- Chart text was a serif fallback for months: `nametofont(..., root=)` raises TypeError on Python 3.8 and the except gave Tk the family "TkDefaultFont", which it cannot resolve; no test looked at the family => rule: resolve families against `tkfont.families()` and assert `Font.actual("family")` of drawn text in a test.
- Line widths grown by the factor made 50 x 600-point lines paint in 190 ms (1 px: 15 ms; Tk on Windows uses a slow pen above 1 px) => rule: a crowd of context lines stays 1 screen pixel; time every drawing change at the largest factor too.
- Rings grown by the factor chained into a band at user 2.0, seen only in a PNG => rule: cap any mark that grows with the factor at half the neighbour gap.
