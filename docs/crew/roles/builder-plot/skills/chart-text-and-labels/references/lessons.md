# Lessons behind lessons-builder-plot-chart-text-and-labels

## L-22 — 2026-12-14 — [crew-builder-plot] 95 Tk font measures took 14 ms of a 26 ms die map build at 6
- What: [crew-builder-plot] 95 Tk font measures took 14 ms of a 26 ms die map build at 600 points => rule: measure text through the chart's cached `text_width`, never `font.measure` directly in a draw path.
- Why: one Tk `font.measure` costs about 0.14 ms (E-29), so 600 labels spend more time measuring than drawing; the same strings are measured on every redraw
- How to apply: in semlab/plot, call `Chart.text_width` (cache `Chart._tw_cache`); a grep for `font.measure` under semlab/plot should find only that method
- Rule: Measure text through the cached text_width of the painter that draws it, never font.measure directly in a draw path
- Source: handoff-rule of run 20261214-211322-5e3263#7bfdff53df

## L-34 — 2026-12-14 — [crew-builder-plot] End-cut feature names read "IMG_Topography3_glcm..." for bot
- What: [crew-builder-plot] End-cut feature names read "IMG_Topography3_glcm..." for both homogeneity and contrast, and only the PNG showed it => rule: cut long feature names in the middle so the end that tells them apart stays.
- Why: image features share long prefixes (IMG_Topography3_glcm_...); an end cut leaves only the shared part, so two different columns carry the same label and the reader cannot tell them apart
- How to apply: shorten labels with `semlab/plot/heatmap.py` `truncate_middle(p, s, max_w)` ("IMG_To...m_homogeneity"), measured through the painter's `text_width`; show the full name in the hover tip
- Rule: Cut in the middle only heat map column names and legend names, with core.truncate_middle, a cut legend name whole on hover; never a title
- Source: handoff-rule of run 20261214-213736-5ee6f8#54f6d4580c

## L-52 — 2026-12-14 — [crew-builder-plot] Chart text was a serif fallback because `nametofont(..., roo
- What: [crew-builder-plot] Chart text was a serif fallback because `nametofont(..., root=)` raises TypeError on Python 3.8 and the except passed "TkDefaultFont" as a family; no test looked at the family => rule: resolve font families against `tkfont.families()` and assert the drawn family in a test.
- Why: Python 3.8's `tkinter.font.nametofont` has no `root` argument, the except passed the name "TkDefaultFont" as a family, and Tk fell back to a serif face (bold in Arial); every test passed and only the main's look at the real application showed it
- How to apply: take families from `semlab/plot/core.py` `ui_family(widget)` (first of `UI_FAMILIES` installed); keep tests/plot/test_plotsize.py `FontFamilyTest`, which reads `Font(font=...).actual("family")` of every text item; for a named font on 3.8 use `tkfont.Font(root=w, name="TkDefaultFont", exists=True)`
- Rule: Resolve font families against tkfont.families() and assert the drawn family in a test
- Source: handoff-rule of run 20261214-220033-127160#8141000de8

## L-116 — 2026-12-15 — [crew-builder-plot] Bar value labels were placed in the plot and the margin mask
- What: [crew-builder-plot] Bar value labels were placed in the plot and the margin mask cut them, so "-1.24" read ".24"; no test looked at a label's extent against the plot => rule: for every text drawn beside a mark, test that its bbox lies inside the area that shows it, at 240 px wide as well as the reference.
- Why: the value labels "1.86" and "-1.24" were cut at 200, 240 and 250 px wide, so a negative coefficient read as a positive one; tests counted labels and never compared a label's extent with the plot (run 20261215-023534-aa765d)
- How to apply: a text beside a mark is whole or absent: draw it only when it fits (`semlab/plot/bar.py` `_labels_fit`, `_share_shown`; the hover keeps the value); tests/plot/test_ticks_labels.py and test_fit.py `text_faults` assert each text's bbox inside its area at 240, 320 and 480 px
- Rule: Test a text rule on every widget class and at 240 px wide: each text beside a mark lies whole inside the area that shows it, or is not drawn
- Source: handoff-rule of run 20261215-023534-aa765d#863dad2594

## L-153 — 2026-12-15 — [crew-builder-plot] The fit search measured with Tk widths, but the export rende
- What: [crew-builder-plot] The fit search measured with Tk widths, but the export rendered with Pillow widths. The export of a die map that fitted with 1 px to spare then said "Too small" => rule: a decision taken from text widths is taken with the widths of the painter that draws it.
- Why: Tk and Pillow widths of the same text differ by a pixel or two; the export of the die map at 2.15 fitted by Tk widths with 1 px to spare and said "Too small" when Pillow drew it (run 20261215-070620-3becf0)
- How to apply: pass the painter whose widths decide: `semlab/plot/core.py` `_fit_scale(w, h, want, painter=None)` takes the canvas painter by default, and `export_png` passes the Pillow one; any fit, cut or thinning decision reads `p.text_width` of the painter `p` that draws
- Rule: Measure text through the cached text_width of the painter that draws it, never font.measure directly in a draw path
- Source: handoff-rule of run 20261215-070620-3becf0#be2b9fed1d

## L-155 — 2026-12-15 — [crew-builder-plot] The last run read its own contact sheets and wrote down "Pre
- What: [crew-builder-plot] The last run read its own contact sheets and wrote down "Pre...m)" as following rule R-30, but the contract said titles end at a word; the main caught it => rule: before calling a cut text right, check it against the contract sentence for that kind of text, not against a rule for another kind.
- Why: R-30 (cut in the middle) was written for heat map column names; read as a rule for titles it made the middle cut "Pre...m)" look right, while contracts 3.3 says a title is whole, else cut after a whole word, else left out (run 20261215-072304-5787ee)
- How to apply: find the contracts 3.3 sentence for the kind of text (title, axis or colour bar title: `core.truncate_words`; legend and category names: `truncate_text`, an end cut; heat map column names only: `heatmap.truncate_middle`) and judge each cut text in a capture against it
- Rule: Check a cut text against the contracts 3.3 sentence for its kind: a title, an axis title or a colour bar title is cut only by core.truncate_words (whole, else after a whole word with "...", else left out)
- Source: handoff-rule of run 20261215-072304-5787ee#3418e550bb

## L-156 — 2026-12-15 — [crew-builder-plot] The new all-widget walk found overlapping colour bar ticks o
- What: [crew-builder-plot] The new all-widget walk found overlapping colour bar ticks on a 320x260 heat map that no earlier test covered => rule: a text rule gets a walk over every widget class, not only the charts the bug was seen in.
- Why: the fit tests built four charts (parity, die map, bars, line); the heat map's colour bar ticks ("-0.5" over "0.0") at 320x260 lay outside them until `tests/plot/test_title_rule.py` walked all 9 widget classes (run 20261215-072304-5787ee)
- How to apply: a test of a text rule loops over every widget class (tests/plot/test_title_rule.py `make_more` plus test_fit.py `make_chart`) at 320x260, 480x360 and 640x480, 100/150/250 %, displays 1.0 and 1.25, and asserts `text_faults` and `ellipsis_faults` empty
- Rule: Test a text rule on every widget class and at 240 px wide: each text beside a mark lies whole inside the area that shows it, or is not drawn
- Source: handoff-rule of run 20261215-072304-5787ee#dba1d18145

## L-251 — 2026-12-15 — [crew-builder-plot] At display 1.25 the walk found two overlaps the 1.0 walk mis
- What: [crew-builder-plot] At display 1.25 the walk found two overlaps the 1.0 walk missed: the heat scroll hint over "Fold 1" and "Col 0" over a y tick label => rule: every layout test of text placement runs at tk scaling 1.0 and 1.25.
- Why: in W5-plot-outside (run 20261215-190159-18a0ca) the audit at display 1.25 found the heat map's scroll hint over "Fold 1" and the die map's "Col 0" over the top y tick label; the same audit at 1.0 had found neither, and the owner's display is 125 %
- How to apply: a test or walk of where text stands runs at tk scaling 1.0 and 1.25 (tests/plot/test_outside.py `GalleryOutsideTest.test_at_the_owners_display`, test_title_rule.py `TitleRuleTest`); a probe of placement does the same
- Rule: Every layout test of text placement runs at tk scaling 1.0 and 1.25
- Source: handoff-rule of run 20261215-190159-18a0ca#49c1097456

## L-336 — 2026-12-17 — [crew-builder-plot] Approved R-30 and test_title_rule allowed a middle cut only
- What: [crew-builder-plot] Approved R-30 and test_title_rule allowed a middle cut only for heat map columns; E-483 needed one for legend names => rule (draft, changes R-30): legend names and heat map column names are cut in the middle by `core.truncate_middle` only, a cut legend name shows whole on hover; titles never.
- Why: Approved R-30 and test_title_rule allowed a middle cut only for heat map columns while E-483 needed it for legend names; the draft was approved (R-30 reads so since 2026-12-17 in rules.md).
- How to apply: semlab/plot/core.py _legend_name cuts with truncate_middle and shows the whole name in a tooltip; test_title_rule.py ALLOWED_MIDDLE allows that one helper.
- Rule: Cut in the middle only heat map column names and legend names, with core.truncate_middle, a cut legend name whole on hover; never a title
- Source: handoff-norule of run 20261217-024033-84bce8#b86f75bb0e
