---
name: lessons-builder-plot-chart-text-and-labels
description: Use when you draw, measure, cut or thin any text in a chart (titles, axis titles, tick and value labels, legends, fonts), which is nearly every run of this role.
---

# chart-text-and-labels

Text is where charts are slowest and least tested: each Tk font measure costs about 0.14 ms, Tk and Pillow widths differ by a pixel, each kind of text has its own cut in contracts 3.3, and a font Tk cannot resolve silently becomes a serif face. Tests counted items; the faults (cut numbers, middle-cut titles, the wrong face) showed only in pictures.

## Do first

- Widths only via `p.text_width` of the painter that draws (`Chart._text_width` cache).
- Titles, axis and colour bar titles: `core.truncate_words` only (whole, at a word, or left out).
- Test text on all 9 widget classes, 240 px wide, display 1.0 and 1.25; run `scripts/text_scan.py`.

## Rules

### Measure text through the cached text width of the painter that draws it

Every width a layout, fit or cut needs comes from `p.text_width(s, size, bold)` of the painter `p` that will draw the text: the canvas painter reads the chart's cache, the Pillow painter its own fonts. Never call `font.measure` in a draw path, and never decide an export from screen widths.

Why: 95 Tk font measures took 14 ms of a 26 ms die-map build at 600 points. Later the fit search measured with Tk widths while the export drew with Pillow's, which differ by a pixel or two: a die map that fitted at 2.15 with 1 px to spare said "Too small" in its PNG.

Example: `semlab/plot/core.py` `Chart._text_width` (cache `_tw_cache`) is the one `.measure(` under semlab/plot; `export_png` calls `_fit_scale(w, h, want, lambda k: _PilPainter(1, 1, scale, k=k))` so the export decides with Pillow widths.

Lessons: L-22, L-153

### Resolve font families against tkfont.families() and assert the drawn family in a test

Pick the family from the installed list, and assert in a test what Tk actually drew. A name Tk cannot resolve falls back silently, so only reading the family back catches it.

Why: `tkfont.nametofont("TkDefaultFont", root=self)` raises TypeError on Python 3.8 (no `root` argument); the except passed "TkDefaultFont" as a family, and normal text came out in a serif face. All tests passed; the main saw it in the real application.

Example: `semlab/plot/core.py` `ui_family(widget)` takes the first of `UI_FAMILIES` in `tkfont.families()`, else `tkfont.Font(root=widget, name="TkDefaultFont", exists=True).actual("family")`; tests/plot/test_plotsize.py `FontFamilyTest` asserts `Font(font=...).actual("family")` on every text item.

Lessons: L-52

### Cut a title, an axis title or a colour bar title only with truncate_words, and judge every cut against the contract sentence for its kind

Contracts 3.3 gives each kind of text its own cut. A chart's title, both axis titles and the colour bar's title go through `core.truncate_words`: whole, else cut after a whole word with "...", else left out; never inside a word or a parenthesis, never in the middle (a one-word axis title that does not fit is left out). Category names use `truncate_text`, an end cut that never ends inside a parenthesis; legend names follow the middle-cut rule below. Before you call a cut in a capture right, find the sentence for that kind and compare.

Why: a run read "Pre...m)" in its own contact sheets and called it right under R-30, a rule written for heat map column names; the contract said titles end at a word, and the main caught it.

Example: "Predicted against TEM (DIE, LOWO)" becomes "Predicted against TEM..." or, at 250 % on 320 px, no y title at all; "GLR_FSW_L0" as a y title is whole or absent, never "GLR_...SW_L0". The same sentence: a bar chart's value labels and share column give way before its bars, and it counts as drawn only with min(n, 3) bars in view (see layout-at-canvas-sizes).

Lessons: L-155

### Cut in the middle only heat map column names and legend names, a cut legend name whole on hover, never a title

These two kinds of name differ at their end, so they, and only they, are cut in the middle with `core.truncate_middle`. A cut legend name shows whole in a tooltip. A middle ellipsis anywhere else is a fault.

Why: end-cut heat map names read "IMG_Topography3_glcm..." for both homogeneity and contrast, so two columns looked the same. E-483 then needed the same cut for legend names, which the rule of that time did not allow.

Example: `semlab/plot/core.py` `truncate_middle(p, s, max_w)` (heatmap imports it) gives "IMG_To...m_homogeneity"; `_legend_name` cuts a legend name with it and `name_tip_boxes()` gives the tooltip boxes; tests/plot/test_title_rule.py `TitleCodeScanTest` allows `a + "..." + b` only in that function.

Lessons: L-34, L-336

### Test a text rule on every widget class, at 240 px wide and at display 1.0 and 1.25: a text beside a mark is whole inside its area or not drawn

A value label, caption, name or tick is drawn only when its box lies whole inside the area that shows it and over no other text; otherwise it is left out and the hover keeps it. Test such a rule over all 9 widget classes, at 240 px wide as well as the reference, and at tk scaling 1.0 and 1.25 (the owner's display is 125 %), not only on the chart where the fault was seen.

Why: bar value labels placed in the plot were cut by the margin mask, so "-1.24" read ".24", and no test compared a label's box with the plot. The first walk over all widget classes found the heat map's colour bar ticks ("-0.5" over "0.0") overlapping at 320x260, a chart no earlier test built. In W5-plot-outside the audit at display 1.25 found the heat map's scroll hint over "Fold 1" and the die map's "Col 0" over the top y tick label, which the 1.0 audit had missed.

Example: tests/plot/test_title_rule.py `TitleRuleTest` (`make_more` for box, wafer, heat, histogram, image, plus test_fit.py `make_chart` for the other four) at 320x260, 480x360 and 640x480, 100/150/250 %, displays 1.0 and 1.25, asserting `text_faults` and `ellipsis_faults` empty; tests/plot/test_outside.py `moved_text_faults` and `GalleryOutsideTest.test_at_the_owners_display`; `semlab/plot/bar.py` `_labels_fit` drops value labels that do not fit, and `_category.py` `_draw_scroll_items` keeps the scroll hint within the plot's width.

Lessons: L-116, L-156, L-251

## Before hand-back

- `python -I docs/crew/roles/builder-plot/skills/chart-text-and-labels/scripts/text_scan.py --repo .` prints OK (no measure outside the cache, no `nametofont`, no named font as a family). The middle-ellipsis scan is `tests/plot/test_title_rule.py` `TitleCodeScanTest`, run by the check.
- Each cut text in the captures was judged against its contracts 3.3 sentence; new text has a family assert.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/text_scan.py`: the scan named in Before hand-back.
- docs/spec/contracts.md section 3.3: the sentence for each kind of text.
