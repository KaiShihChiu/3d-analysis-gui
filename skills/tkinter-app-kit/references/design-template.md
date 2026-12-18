# The design template

How the look is decided once and held everywhere. Read it at stage 3 (before the first tab) and
whenever a size, a font, a colour or a spacing is in question. The product's own choices go into
`docs/spec/design.md`, whose template mirrors the sections here.

Contents

1. Why tokens
2. Scale and dpi
3. Type
4. Space and fixed lengths
5. Colour and what it may mean
6. ttk styles and surfaces
7. Density and fixed rooms
8. Chart sizes
9. Words
10. Changing the look for one product
11. What the check holds

## 1. Why tokens

A tkinter window grows one widget at a time, and each widget is given the number that looks
right beside its neighbours that day. After twenty tabs there are eleven paddings and four greys,
nothing lines up, the window is tiny on a 125 % display, and no test can say what is wrong
because nothing says what is right.

So every length, font and colour is a named token in one module (`tkkit/theme.py`; the charts'
in `tkkit/plot/style.py`). A widget reads a token; it never holds a number. Then the look can be
changed in one place, scaled by one factor, and checked by a scan: a pixel number or a hex colour
in a widget's code fails `checks/check.py`.

## 2. Scale and dpi

```python
from tkkit import theme

theme.enable_dpi_awareness()     # before tk.Tk(): real pixels on Windows, not a blurred stretch
root = tk.Tk()
theme.init(root)                 # reads the dpi; sets Tk's scaling, the named fonts, the ttk styles
```

- One factor, `theme.scale()`: 1.0 at 96 dpi, 1.25 at 120 dpi, 1.5 at 144 dpi.
- A length is written in pixels at 96 dpi and passed through `P()`: `padx=P(8)`. A spacing token
  through `S()`: `padx=S("m")`.
- Fonts are in points, so they scale through Tk's own scaling, which `init` sets from the same
  factor.
- Nothing is sized by the window. A larger window shows more rows and a larger plot, not larger
  text.
- `theme.init(root, scale=1.25)` forces a factor. The tests and the walk use it to look at 125 %
  on any display.

Design at the smallest supported window (1280 x 720 at 100 %) and at the owner's display (ask;
for example 2048 x 1152 at 125 %). A layout made on one and never seen on the other fails on the
other: at 125 % every text is a quarter wider and 1280 pixels hold a quarter less.

Without awareness Windows stretches the window as a bitmap, texts are blurred, and a capture has
a different size from what the test asked for. With it, a length written without `P()` is a
quarter too small at 125 %, which is how such lengths are found.

## 3. Type

| token | points | weight | used for |
|---|---|---|---|
| `FONT["body"]` | 10 | normal | everything not named below |
| `FONT["small"]` | 9 | normal | hints, counts, the status bar, tooltips |
| `FONT["bold"]` | 10 | bold | table headers, the selected segment, a group's name |
| `FONT["title"]` | 12 | bold | a card's title |
| `FONT["mono"]` | 10 | normal | paths, identifiers, numbers that must align in a column |

- The family is the platform's interface font (Segoe UI on Windows). Do not name another: a
  family Tk cannot find silently becomes a fallback face with other widths, and every measured
  room is wrong.
- `init` also sets Tk's own named fonts (`TkDefaultFont` and the others), so a widget made
  without a font option matches.
- Five sizes and weights. Hierarchy comes from weight, colour (`muted`) and place before size.
- Measure text with `theme.measure(text, "body")` and `theme.line_h("body")`. They remember what
  they measured: a Tcl call per text would wait on the Tk thread while a job holds the
  interpreter.
- A bold label inside ttk needs the bold named font as its `font=`; a style alone is not always
  applied (a test of the kit holds this).

## 4. Space and fixed lengths

| token | px at 96 dpi | used for |
|---|---|---|
| `SPACE["xs"]` | 2 | between an icon and its text |
| `SPACE["s"]` | 4 | label to control; lines of one group |
| `SPACE["m"]` | 8 | inside a card; between cards; between groups |
| `SPACE["l"]` | 12 | between sections of a form |
| `SPACE["xl"]` | 16 | around a dialog's content |

Five steps. Related things are `s` apart, groups `m`, sections `l`: the eye reads distance as
relation, so two paddings that differ by a pixel read as a mistake.

| token | px at 96 dpi | what |
|---|---|---|
| `ROW_H` (`theme.row_h()`) | 24 | a table or list row; more when the font needs it |
| `CONTROL_H` (`theme.control_h()`) | 28 | one line of controls: a button, an entry and a combobox have the same height in it. `control_h()` is the token or what a button really asks (its text line, padding, focus ring and border), whichever is more: 31 px at 100 %, 39 px at 125 % with the default font |
| `SIZE["card_pad"]`, `SIZE["card_gap"]` | 8, 8 | inside a card; between two cards |
| `SIZE["scrollbar"]` | 14 | the room always reserved for a scrollbar, shown or not |
| `SIZE["sash"]` | 6 | a splitter's sash |
| `SIZE["progress_w"]`, `SIZE["progress_h"]` | 120, 8 | the status bar's progress slot |
| `SIZE["tip_w"]` | 480 | a tooltip wraps at this width |
| `SIZE["dialog_w"]`, `SIZE["dialog_h"]` | 480, 320 | a dialog's default size |
| `SIZE["min_window_w"]`, `SIZE["min_window_h"]` | 900, 600 | the least the window can be made |

A product's own lengths (the width of its controls column, the height of its detail panel) are
added to `SIZE` under a name and written into `docs/spec/design.md`. They are not typed into the
tab.

## 5. Colour and what it may mean

| token | value | used for |
|---|---|---|
| `bg` | #f3f4f6 | the window |
| `panel` | #ffffff | a card, a table, a chart |
| `bar` | #e9ebef | the context bar and the status bar |
| `border` | #cfd4dc | outlines |
| `text` | #1f2328 | text |
| `muted` | #606773 | secondary text a user reads: hints, units, counts (4.58 : 1 on a selected row, its worst ground) |
| `faint` | #9ca3af | 2.5 : 1: the text of a disabled control and a placeholder only; never something to be read (a test holds where it is used) |
| `accent` | #2460e4 | the one primary action of a view, the selection's edge, focus, a link |
| `ok`, `warn`, `error` | #067647, #b04508, #b42318 | state |
| `select` | #dbe7fd | the selected row |
| `stripe`, `header` | | every second table row; a table's header |
| `info_bg`, `ok_bg`, `warn_bg`, `error_bg` | | the tinted ground of a notice |

Rules

- Three grounds give depth without shadows: the window (`bg`), what holds content (`panel`), the
  bars (`bar`). A card is a white rectangle with a one-pixel border on the grey window.
- One accent, and one accent-filled button per view: the thing the user most likely does next.
- State colours are for state, and always come with a word or a mark ("3 files could not be
  read"). Colour alone tells nothing to a tenth of men.
- `theme.TEXT_ON` lists, per text colour, the grounds it may stand on; `theme.contrast(a, b)` is the
  ratio and `theme.MIN_CONTRAST` the 4.5 it must reach. A new text colour or ground is added to
  `TEXT_ON`, and the test then decides.
- Text reaches a contrast of 4.5 : 1 on the ground it stands on; the kit's theme test computes it
  for every pair in use. When a colour is changed, that test says whether it still reads.
- Series colours of charts are a separate palette (`charts.md`). Do not use state colours for
  series, or a red series reads as an error.

## 6. ttk styles and surfaces

`init` makes every ttk style the kit uses; a widget is given a style name and no options of its
own.

- A label's style depends on what it says and where it stands. Ask
  `theme.label_style(kind, on)` with kind `info`, `ok`, `warn`, `error`, `muted` or `busy` and
  the surface `bg`, `panel` or `bar`; it returns the name (`CardError.TLabel`). Do not build
  style names from strings in a widget.
- `theme.surface_of(widget)` reads the surface from the ancestors, so a module placed in a card
  is white and the same module on the window is grey without being told.
- Buttons: `TButton` (default), `Accent.TButton` (the one primary action), `Small.TButton`,
  `Link.TButton`.
- The kit builds its styles on ttk's `clam` theme, on every platform. The native Windows themes
  ignore many colour options (a button's ground, a Treeview's heading, a progress bar), so a
  token would change nothing there; `clam` obeys them all and looks the same everywhere. Its
  check and radio indicators have a fixed size, which `init` scales. A new style goes into
  `theme.py` beside the others, where its test is.

## 7. Density and fixed rooms

What goes where, and how much (step bars, navigation depth, the main object's share, one control per concept,
what comes later) is in `layout-rules.md`; its thresholds are checked on the wireframe and on the spec.

A layout must not move when data arrives (`layout-stability.md`). The design decides the rooms
before any data exists:

| decide | how |
|---|---|
| the controls column's width | the longest label + the widest control + paddings, at 125 %; then fixed |
| a text that follows data | a room in characters (`FixedLabel(width_chars=...)`) from the longest plausible value; longer is cut with an ellipsis and a tooltip |
| a table's columns | widths from the header and a sample of the widest plausible value, set once |
| a count, a status, a notice | a slot of fixed height that is empty when there is nothing to say |
| a chart | its cell's `minsize` from `chart.min_size()` with the longest names |
| how many cards and charts a tab holds | what fits at 1280 x 720 with those minimums; more goes to another page of the tab |

Crowding is a design defect, not a size defect: a tab that needs smaller text needs fewer
things. Count the cards: more than four in one view, or two charts side by side under 1280
pixels, and something belongs on a second page (`ResultPages`) or behind a selection
(`MasterDetailPanel`).

## 8. Chart sizes

In `tkkit/plot/style.py` (`ChartStyle`), in points, scaled by the same factor:

| token | points | px at 100 % | px at 125 % |
|---|---|---|---|
| title | 11 bold | 15 | 18 |
| axis titles | 10 | 13 | 17 |
| x and y tick labels | 9 | 12 | 15 |
| legend | 9 | 12 | 15 |
| caption, note, tip | 9 | 12 | 15 |
| marker (diameter) | 5 | 6.7 | 8.3 |
| series line | 1.2 | 1.6 | 2.0 |
| axis and grid lines | 0.75 | 1.0 | 1.25 |

The whole table, the legend's limits and the tick rules are in `charts.md`. A chart's title is a
point smaller than a card's (11 against 12), so a chart inside a titled card does not shout over
it; when the card's title already says what the chart is, leave the chart's title empty.

## 9. Words

| what | rule | example |
|---|---|---|
| a button | a verb and its object | "Load folder", "Run validation" |
| an empty state | what is missing and the one thing to do | "No folder loaded. Choose a folder to begin." |
| an error | what failed in the user's terms, and what to do | "Could not read results.csv: it has no column named 'value'. Choose another file or rename the column." |
| a count | shown of total, with separators | "1,204 of 10,000 rows" |
| busy | the panel's busy words say the work (they are the caller's). Given none, the kit says "Working..." (a chart, results) or "Loading..." (rows, a list) before the first result and "Updating..." over what is loaded. The status bar says what the job does | "The fit is running"; "Reading 12 of 40 files" |
| a number | the digits that mean something, the unit in the header or the axis title | "0.873", not "0.8731942" |

Sentence case. No exclamation marks. Never a traceback, an exception's class name or an internal
name on screen: those go to the log. Sentences built from data live in `ui/words.py`, where a
test feeds them the longest values.

## 10. Changing the look for one product

| to change | where |
|---|---|
| a colour, a font size, a spacing | the token in `tkkit/theme.py`; record it in `docs/spec/design.md` section 8 |
| a chart size | `CHART = {"tick_pt": 10}` in `tkkit/theme.py`, or `DEFAULT.with_(...)` passed as `style=` |
| a product length | a new name in `SIZE` |
| a dark theme | a second `COLOR` dict and a second palette; every pair through the contrast test; not a per-widget switch |

After a change: `python -m tkkit.gallery` and `python -m tkkit.plot.gallery` at 100 % and 125 %,
then the check. The galleries show every module and chart variant, including the worst cases; a
token change that helps the tab in front of you often breaks a variant you are not looking at.

## 11. What the check holds

| held by | what |
|---|---|
| the source scan | `literal-px`: a literal pixel number or font size where a token belongs; `literal-color`: a literal colour outside the theme and the chart style; `font-family`: a named font given as a family; `measure`: `font.measure(...)` outside the theme's cache |
| the theme test | every token exists; `P` and the fonts follow the scale; every style the kit names exists; the contrast of each text colour on each ground it is used on |
| the layout test | sizes that follow the fonts (a control line holds a button, an entry and a combobox at 125 %) |
| the chart rules | every chart text in the theme's family; no size outside `ChartStyle` |

Exact scan rules and how to allow a justified exception on one line: `testing.md`.
