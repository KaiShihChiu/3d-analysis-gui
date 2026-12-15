---
name: lessons-builder-plot-chart-text-and-labels
description: Use when you draw, measure, shorten or thin text in a chart (tick labels, feature names, titles, fonts); open it first, as text bugs here were slow, unreadable or the wrong face and no test saw them.
---

# chart-text-and-labels

Text is where charts are both slowest and least tested: each Tk font measure costs about 0.14 ms, long feature names share their beginnings, and a font that Tk cannot resolve silently becomes a serif face. Tests counted items and extents; none read the family or the cut names.

## Do first

- Measure text only through `self.text_width` / `p.text_width` (the cache `Chart._text_width`), never `font.measure`.
- Take the family from `core.ui_family(widget)`; never pass a named font ("TkDefaultFont") as a family; no `nametofont(..., root=)` on Python 3.8.
- A test that adds text asserts the drawn family (`FontFamilyTest` pattern).
- Shorten long names with `truncate_middle`, never an end cut; the full name goes in the hover tip.
- Run `scripts/text_scan.py --repo .` before hand-back.

## Rules

### Measure text only through the chart's cached text width

Every width a layout needs comes from the chart's cache, keyed by string, size and weight. A direct `font.measure` in a draw path pays 0.14 ms per call on every redraw.

Why: 95 Tk font measures took 14 ms of a 26 ms die-map build at 600 points; `bar.py` later measured its value texts directly until the steward's scan found it (E-37).

Example: `semlab/plot/core.py` `Chart._text_width` is the one `.measure(` under semlab/plot; painters expose it as `p.text_width(s, size, bold)`; `heatmap.truncate_middle(p, s, max_w)` measures through `p`.

Lessons: L-22

### Resolve font families against tkfont.families() and assert the drawn family in a test

Pick the family from the installed list, and assert in a test what Tk actually drew. A name Tk cannot resolve falls back silently, so only reading the family back catches it.

Why: `tkfont.nametofont("TkDefaultFont", root=self)` raises TypeError on Python 3.8 (no `root` argument); the except passed "TkDefaultFont" as a family, and normal text came out in a serif face (bold in Arial). All tests passed; the main saw it in the real application.

Example: `semlab/plot/core.py` `ui_family(widget)` takes the first of `UI_FAMILIES = ("Segoe UI", "Arial", "DejaVu Sans", "Liberation Sans", "Helvetica")` in `tkfont.families()`, else `tkfont.Font(root=widget, name="TkDefaultFont", exists=True).actual("family")`; tests/plot/test_plotsize.py `FontFamilyTest` asserts `Font(font=...).actual("family") == "Segoe UI"` on every text item of the gallery at factor 1.0 and 3.0.

Lessons: L-52

### Cut long labels in the middle so the end that tells them apart stays

Feature names share long prefixes and differ at the end. Cut in the middle to the width available and show the whole name on hover.

Why: end-cut names read "IMG_Topography3_glcm..." for both homogeneity and contrast, so two columns looked the same; only the PNG showed it.

Example: `semlab/plot/heatmap.py` `truncate_middle` gives "IMG_To...m_homogeneity"; the same applies to the sources list path in the UI ("…\sample_da" was cut at its end).

Lessons: L-34

## Before hand-back

- `python -I docs/crew/roles/builder-plot/skills/chart-text-and-labels/scripts/text_scan.py --repo .` prints OK (no measure outside the cache, no `nametofont`, no named font as a family). Its call shape fits `checks/_common.run_steps`.
- New text has a family assert, and long labels were looked at in a PNG.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/text_scan.py`: the scan named in Before hand-back.
