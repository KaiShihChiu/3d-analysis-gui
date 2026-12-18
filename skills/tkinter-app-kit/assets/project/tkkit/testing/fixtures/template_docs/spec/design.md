# Design

The tokens this product uses. Every size, font and colour on screen is a token of
`tkkit/theme.py` (the window) or `tkkit/plot/style.py` (the charts). This file says which values
were chosen and why; a number that is not here and not in those two files does not belong on
screen, and the source scan fails the check when it finds one in a widget.

## 1. Scale

| display | scale | tested |
|---|---|---|
| 96 dpi (100 %) | 1.00 | yes |
| 120 dpi (125 %) | 1.25 | yes |
| (the owner's display) | | yes |

A length is written in 96-dpi pixels and passed through `theme.P()`. Fonts are in points and
scale by themselves. Nothing is sized by the window.

## 2. Type

| token | points | weight | used for |
|---|---|---|---|
| body | 10 | normal | everything that is not named below |
| small | 9 | normal | hints, counts, the status bar, tooltips |
| bold | 10 | bold | table headers, the selected segment, a form's group name |
| title | 12 | bold | a card's title |
| mono | 10 | normal | paths, numbers in columns that must align |

Five and no more. A text that seems to need a sixth size needs another place.

## 3. Space

| token | px at 96 dpi | used for |
|---|---|---|
| xs | 2 | between an icon and its text |
| s | 4 | between a label and its control; between lines of one group |
| m | 8 | inside a card; between cards; between groups |
| l | 12 | between sections of a form |
| xl | 16 | around the content of a dialog |

| token | px at 96 dpi | used for |
|---|---|---|
| ROW_H | 24 | a table or list row |
| CONTROL_H | 28 | one line of controls; `theme.control_h()` gives more when the font needs it (31 px at 100 %, 39 px at 125 %) |
| scrollbar | 14 | the room always reserved for a scrollbar |
| left column | (for example 320) | the controls column of a tab |

## 4. Colour

| token | value | used for |
|---|---|---|
| bg | #f3f4f6 | the window |
| panel | #ffffff | a card, a table, a chart |
| bar | #e9ebef | the context bar, the status bar |
| border | #cfd4dc | outlines |
| text | #1f2328 | text |
| muted | #606773 | secondary text |
| accent | #2460e4 | the one primary action of a view; the selection's edge; focus |
| ok / warn / error | #067647 / #b04508 / #b42318 | state, always with a word, never colour alone |
| select | #dbe7fd | the selected row |

Contrast of text on its ground is at least 4.5 : 1 (`tests/kit/test_widgets_theme.py` holds the
numbers). One accent. State colours are for state.

## 5. Density

| what | choice | why |
|---|---|---|
| rows visible in the main table at 1280 x 720 | | |
| controls column width | | the longest label + the widest control |
| cards per tab | at most (4) | |
| charts per tab | at most (2) at 1280 x 720 | each needs its `min_size()` |

Per page of the approved wireframe (the numbers of `python -m tools.wireframe.spec_density`):
TODO the page, its number of controls, its main object and that object's share of the window at the
smallest size, and what comes later (what the page will need next, so that room is kept).

## 6. Charts

Sizes are the defaults of `tkkit/plot/style.py` unless a row here says otherwise.

| token | default (pt) | this product | why |
|---|---|---|---|
| title_pt | 11 bold | | |
| axis_title_pt | 10 | | |
| tick_pt | 9 | | |
| legend_pt | 9 | | |
| caption_pt | 9 | | |
| marker_pt | 5 | | |
| line_pt | 1.2 | | |

| chart | legend | why there |
|---|---|---|
| | right / bottom / none | |

Series colours: the kit's palette in its order. A colour that means something in this product
(for example a reference group) is fixed here by name, so that it is the same in every chart:

| meaning | colour |
|---|---|
| | |

## 7. Words

| what | rule |
|---|---|
| a button | a verb and its object: "Load folder", "Run validation" |
| an empty state | what is missing and the one thing to do: "No folder loaded. Choose a folder to begin." |
| an error | what failed, in the user's terms, and what to do; never a traceback |
| a count | "1,204 of 10,000 rows" (shown of total), in the count line's fixed room |
| busy | the words of the work where the panel says busy: "Reading...", "The fit is running". Given none, the kit says "Working..." (a chart, results) or "Loading..." (rows, a list) before the first result and "Updating..." over what is loaded. The job's own words in the status bar |

Every sentence built from data is in `ui/words.py`.

## 8. Changes

| date | what | why |
|---|---|---|

## 9. Thresholds not yet shown on real data

Every number set on simulated data (a threshold, a tolerance, a cut-off, a budget that depends on the
data) is listed here, with the value, what it was set on, and what would show it on real data. The
report repeats this list. A threshold is not a finding until it has been shown on real data.

| threshold | value | set on | to be shown by |
|---|---|---|---|

TODO list them, or write "none: no number depends on the data" and say why.

## 10. Sizes and times at the real scale

Before a storage format is chosen: ask the owner for the real image size, rows and sites, and multiply.
The table is in `references/working-method.md` section 2 of the skill.

| what | real size or count | times | total | format chosen and why |
|---|---|---|---|---|

TODO fill one row per kind of data the app stores or reads.
