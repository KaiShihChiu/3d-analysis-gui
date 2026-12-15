# Lessons behind lessons-builder-plot-chart-text-and-labels

## L-22 — 2026-12-14 — [crew-builder-plot] 95 Tk font measures took 14 ms of a 26 ms die map build at 6
- What: [crew-builder-plot] 95 Tk font measures took 14 ms of a 26 ms die map build at 600 points => rule: measure text through the chart's cached `text_width`, never `font.measure` directly in a draw path.
- Why: one Tk `font.measure` costs about 0.14 ms (E-29), so 600 labels spend more time measuring than drawing; the same strings are measured on every redraw
- How to apply: in semlab/plot, call `Chart.text_width` (cache `Chart._tw_cache`); a grep for `font.measure` under semlab/plot should find only that method
- Rule: Measure text through the chart's cached text_width, never font.measure directly in a draw path
- Source: handoff-rule of run 20261214-211322-5e3263#7bfdff53df

## L-34 — 2026-12-14 — [crew-builder-plot] End-cut feature names read "IMG_Topography3_glcm..." for bot
- What: [crew-builder-plot] End-cut feature names read "IMG_Topography3_glcm..." for both homogeneity and contrast, and only the PNG showed it => rule: cut long feature names in the middle so the end that tells them apart stays.
- Why: image features share long prefixes (IMG_Topography3_glcm_...); an end cut leaves only the shared part, so two different columns carry the same label and the reader cannot tell them apart
- How to apply: shorten labels with `semlab/plot/heatmap.py` `truncate_middle(p, s, max_w)` ("IMG_To...m_homogeneity"), measured through the painter's `text_width`; show the full name in the hover tip
- Rule: Cut long labels in the middle, so the end that tells them apart stays
- Source: handoff-rule of run 20261214-213736-5ee6f8#54f6d4580c

## L-52 — 2026-12-14 — [crew-builder-plot] Chart text was a serif fallback because `nametofont(..., roo
- What: [crew-builder-plot] Chart text was a serif fallback because `nametofont(..., root=)` raises TypeError on Python 3.8 and the except passed "TkDefaultFont" as a family; no test looked at the family => rule: resolve font families against `tkfont.families()` and assert the drawn family in a test.
- Why: Python 3.8's `tkinter.font.nametofont` has no `root` argument, the except passed the name "TkDefaultFont" as a family, and Tk fell back to a serif face (bold in Arial); every test passed and only the main's look at the real application showed it
- How to apply: take families from `semlab/plot/core.py` `ui_family(widget)` (first of `UI_FAMILIES` installed); keep tests/plot/test_plotsize.py `FontFamilyTest`, which reads `Font(font=...).actual("family")` of every text item; for a named font on 3.8 use `tkfont.Font(root=w, name="TkDefaultFont", exists=True)`
- Rule: Resolve font families against tkfont.families() and assert the drawn family in a test
- Source: handoff-rule of run 20261214-220033-127160#8141000de8
