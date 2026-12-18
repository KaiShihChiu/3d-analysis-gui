# The wireframe review loop

Before any tkinter code, the user gets a quick gray-box HTML wireframe of the app. They comment on
each region, circle details with the mouse, and send it back; the session reads the feedback and makes
round 2; this repeats until the user approves. The approved wireframe seeds `docs/spec/ui.md`
(`to_spec`), so it is not thrown away. The tool is in the project (`tools/wireframe/`), standard
library only; it is **not** tkinter and needs no display. The app it describes is.

Contents

1. When to offer it
2. The commands
3. wireframe.json: the schema, with one complete example
4. What the page does
5. feedback.json and feedback.md
6. The loop for the session
7. Density: the first-guess thresholds
8. Browser baseline, and what was not tested in a browser
9. Files

## 1. When to offer it

Offer it at stage 2 (after the scaffold, before the UI spec) when the product has more than one tab or any tab with more than
one panel: the cost of a wrong structure is highest before `docs/spec/ui.md` is written. Skip it for
a one-window tool with one table and one chart; say so and move on. The user decides; "no" is final.
Nothing is built in tkinter until a round is approved (or the user says to go on without).

## 2. The commands

All from the project root; every file is UTF-8.

```
python -m tools.wireframe.render docs/wireframes/<set>                 all rounds of one screen set -> index.html
python -m tools.wireframe.render <wireframe.json> --out docs/wireframes/<set>/round-1     copy in, then render
python -m tools.wireframe.serve  docs/wireframes/<set>                 127.0.0.1 only; prints the URL; stops after Submit
python -m tools.wireframe.next   docs/wireframes/<set>                 round N+1: wireframe.json copy + changes.md
python -m tools.wireframe.to_spec docs/wireframes/<set>/round-N/wireframe.json   skeleton of docs/spec/ui.md sections
python -m tools.wireframe.density docs/wireframes/<set>/round-N/wireframe.json   per-page numbers and flags
```

A screen set is one folder with one folder per round:

```
docs/wireframes/recipe/
  index.html                 the ONE file the user opens: every round, its feedback and answers
  round-1/wireframe.json  feedback.json  feedback.md
  round-2/wireframe.json  changes.md  feedback.json ...
```

`render` rebuilds `index.html` from the round folders; run it after editing a `wireframe.json`, after a
`feedback.json` was dropped into a round folder, and after `next`. `serve` and `next` do it themselves.

## 3. wireframe.json

One source of truth: the page, the density numbers and the spec skeleton are all made from it.

| key | where | meaning |
|---|---|---|
| `schema` | top | `1` (optional) |
| `title` | top | the app's title (required) |
| `sizes` | top | window sizes to preview, `"WxH"` strings; default `["1920x1080", "1280x775"]` |
| `context_bar`, `status_bar` | top | the words shown in those bars; leave `context_bar` out for none |
| `tabs` | top | the main tabs, in order (required) |
| node | a tab, step or page | `id`, `title`, and exactly one of `layout`, `steps`, `pages` |
| `steps` | a node | an ordered step bar of nodes (drawn numbered) |
| `pages` | a node | sub-pages of nodes (drawn as a switch bar) |
| `layout` | a leaf node | a region, or a `{"dir": "row" or "col", "children": [...], "size": ...}` |
| `main` | a leaf node | the id of the region that is the page's main object |
| region | in a layout | `id`, `title`, `kind`, `size`, `controls`, `states` |
| `size` | a region or a row/col | a number is a weight (default 1); `"320px"` is fixed |
| `kind` | a region | table, chart, image, form, controls, text, status, list, placeholder |
| `controls` | a region | `{"label", "type"}`; type: button, primary, dropdown, entry, check, segmented, slider; `options` (list of text) for segmented and dropdown |
| `states` | a region | `empty`, `loading`, `loaded`, `error`: one line of text each, what the region shows in the same room. A `placeholder` may leave them out |

Rules the checker enforces, each with a message that names the place (`tabs[1].steps[0].layout.children[2].kind: ...`):
ids are letters, digits, `-`, `_`, `.` and unique in the whole file (feedback refers to them); a tab or
step has exactly one of layout/steps/pages; `main` is a region of that page; sizes are `WxH`.
Navigation depth is the number of nested nodes from the tab down to a page; a view that
switches content inside a page (a segmented control that swaps panels) is a page in `pages`, not
a control.

Geometry: the window is the optional context bar (36 px), the tab strip (32), one switch bar (32) per
level below the tab, the content, the status bar (24). The content is cut by the layout with 8 px
padding and 8 px gaps; fixed sizes first, the rest by weight. `layout.py` does this once: the page
draws the boxes it computes and `density` measures the same boxes.

One complete example:

```json
{
  "schema": 1,
  "title": "Lab viewer",
  "sizes": ["1920x1080", "1280x775"],
  "context_bar": "Scope: project, dataset",
  "status_bar": "message | jobs | progress",
  "tabs": [
    {"id": "data", "title": "Data", "main": "rows",
     "layout": {"dir": "row", "children": [
       {"id": "filters", "title": "Filters", "kind": "form", "size": "260px",
        "controls": [{"label": "Dataset", "type": "dropdown"},
                     {"label": "Mode", "type": "segmented", "options": ["All", "Mine"]},
                     {"label": "Load", "type": "primary"}],
        "states": {"empty": "controls disabled, hint what to choose first",
                   "loading": "Load shows busy words in the title line",
                   "loaded": "the choices as made",
                   "error": "the message in the notice slot"}},
       {"id": "rows", "title": "Rows", "kind": "table", "size": 3,
        "states": {"empty": "header and a sentence saying what Load does",
                   "loading": "old rows stay, marked stale",
                   "loaded": "rows, columns sized once",
                   "error": "the message in the table's slot"}}]}},
    {"id": "fit", "title": "Fit", "steps": [
      {"id": "fit-choose", "title": "Choose", "main": "fit-chart",
       "layout": {"id": "fit-chart", "title": "Preview", "kind": "chart",
                  "controls": [{"label": "Smoothing", "type": "slider"}],
                  "states": {"empty": "axes without data and the words 'choose a column'",
                             "loading": "the last chart stays",
                             "loaded": "points and fitted line, legend on the right",
                             "error": "the message under the title"}}},
      {"id": "fit-run", "title": "Run", "main": "fit-note",
       "layout": {"id": "fit-note", "title": "To be designed", "kind": "placeholder"}}]}
  ]
}
```

## 4. What the page does

`index.html` is one self-contained file: inline style, script and data; no request of any kind, no
library, no web font, no image file, no absolute path. It shows the gray-box window at true pixel
proportions, scaled to fit, with switches for window size and state, and the tabs, steps and
sub-pages as the bars of the window. A one-line note on the page says it is low fidelity: structure,
density and flow, not the look of the tkinter window.

- **Comment on a region:** click it (or Tab to it and press Enter): a verdict (keep / change / remove) and text.
- **Draw:** switch "Draw" on, choose rectangle or freehand, drag on the window (mouse, touch or pen).
  The mark remembers the view it was made on (size, tab, step, state), its points in window pixels and the
  id of the region under its centre; give it a comment in the list.
- **General comments:** one box for the current page, one for the whole app.
- **All comments:** a list, each editable and removable, kept in the browser's localStorage under the
  title and round number, so a reload loses nothing. (If the browser refuses storage on a file opened from
  disk, the draft lives until the page closes; Send before closing.)
- **Send comments** and **Approve this round** are separate buttons. Approve asks to confirm and warns when
  comments still say change or remove.
- **History:** a round selector (date, state open / commented / approved) shows any round's wireframe, its
  comments and marks, and the answer the next round's `changes.md` gave each one (done / not done and why).
  Only the latest round can be commented; older rounds are read-only and say so. "Compare with the previous
  round" marks, at the same tab, step, state and size, regions that were added (green), changed (amber, with
  what changed) and removed (red, dashed); flipping the selector shows the other round at the same view.
- **Print / PDF:** a print stylesheet hides the controls and lists the comments of the shown round under each view;
  on paper the window is scaled to the page width.
- **Zoom and narrow screens:** "Fit" (default) scales the window to the stage, "100%" shows true pixels and the
  stage scrolls (marks stay in window pixels at either). Under 1100 px of browser width the review panel goes
  under the window, which then gets the full width (a side panel left it about a third of true size at 1024 px).

**Submit.** Served by `tools.wireframe.serve`: a POST to the same address; the server writes
`feedback.json` and `feedback.md` into the latest round's folder, rebuilds `index.html`, and exits. Opened
as a plain file there is no server: Submit downloads `feedback.json`, offers "Download again" and "Copy to
clipboard", and says the exact folder (`<set>/round-N/`) to put it in. Then `render` or `next` reads it.

The server: 127.0.0.1 only on a free port (printed; it never opens a browser); refuses a client that is not
loopback, a foreign Host or Origin; serves `index.html` and nothing else; accepts `/submit` for the latest
round only (a stale page gets 409).

## 5. feedback.json and feedback.md

```
{ "schema": 1, "round": 2, "approved": false, "title": "...", "submitted": "2026-12-18T10:00:00Z",
  "comments": [ {"id": "c3", "scope": "region" | "page" | "whole", "region": "<region id>", "page": "<page id>",
                 "verdict": "keep" | "change" | "remove" | "", "text": "...", "view": VIEW} ],
  "marks":    [ {"id": "m4", "shape": "rect" | "free", "points": [[x, y], ...], "view": VIEW,
                 "region": "<region under the centre or ''>", "text": "..."} ] }
VIEW = {"size": "1920x1080", "tab": "<tab id>", "step": "<step id or ''>", "path": ["tab", "step"], "state": "loaded"}
```

Points are window pixels at the view's size (a rect has two opposite corners; a freehand mark up to 2000
points). `feedback.md` is the same in words, grouped as whole app, pages, regions, marks. Both are UTF-8;
Traditional Chinese comments round-trip unchanged (tested).

## 6. The loop for the session

1. Write `docs/wireframes/<set>/round-1/wireframe.json` from the requirements; run `density` and fix
   what it flags or say why not; `render`; tell the user to run `serve` (or open `index.html`).
2. The user comments and sends. Read `round-N/feedback.json` (verdicts and text first, then marks with
   their region ids and views; `feedback.md` is the quick read).
3. If `approved` is true: `to_spec`, copy the sections into `docs/spec/ui.md`, continue with stage 3 of
   SKILL.md. If not: `python -m tools.wireframe.next docs/wireframes/<set>`.
4. Edit `round-(N+1)/wireframe.json` and answer **every** entry of `changes.md`: `Answer: done` or `Answer:
   not done`, and `Note:` with what changed or why not. A comment that is not answered is a defect; `render`
   prints which are missing. `render` again.
5. Repeat from 2. A comment you disagree with gets "not done" and the reason, not silence.

## 7. Density: the first-guess thresholds

`density` prints, per page: controls, navigation depth, the main object's share of the window area at each
size, and labels used twice on one page. It flags: over 30 controls on a page, navigation deeper than 3
levels, a main object under 35 % of the window, duplicate labels (and a page with no main object named).
**These thresholds are first guesses**, taken from one application whose crowded page had about 45
controls, four levels and a fifth of the window for its main object. They point at pages to look at again;
a flag is not a verdict, and a page without one is not proven good. Change the three constants at the top
of `density.py` when a project's own review says otherwise.

## 8. Browser baseline, and what is tested in a browser

Written to **ES2015 at most, as plain `var`/function code**: no modules, build step, framework, optional
chaining, arrow functions or template literals (a test scans for them). Newer features are detected:
Pointer Events (else mouse and touch events), `localStorage` (in try/catch), Blob download (else
`msSaveBlob`, else the text box), `navigator.clipboard` (else `execCommand('copy')`, else select by hand).
CSS: flexbox with prefixed fallbacks; no grid; `gap` is an enhancement (spacing degrades, layout holds).
That should cover current Chrome, Edge, Firefox and Safari, and versions from about 2016 on (Edge 15,
Chrome 51, Firefox 54, Safari 10), with Internet Explorer 11 not a goal.

**Tested without a browser:** the Python side (schema, geometry, render, history data, server over a real
loopback socket, next, to_spec, density, UTF-8 round trip); the page's script parses (`node --check`);
the generated file has no external URL, no absolute path, no modern-only syntax.

**Tested in headless Chromium** (`tests/browser/test_wireframe_page.py`, Playwright; the page opened as
file:// and through `tools.wireframe.serve`, on a copy of a screen set; every test fails on any console error,
page error, failed request or request to anything but the page and its own `/submit`): drawing every region of
every view against the layout numbers; size, state, tab, step, sub-page and round switches; fit-to-window after
resizes and the 100% zoom; region click, verdicts, save, edit, remove, the list, general comments, Tab / Enter /
Space reach of the forms, tabs and regions; rectangle and freehand marks by mouse at two zoom levels (stored
points equal the dragged window pixels within 1 px, region under the centre right) and by touch events sent
through the Chrome DevTools protocol; localStorage persistence across reload, a damaged draft, and a
`localStorage` that throws; Traditional Chinese text through the editor, the list, the download and the saved
files; Submit served (`feedback.json` and `feedback.md` equal what was entered, the server exits, a dead server
falls back to the download) and as a file (download captured and compared, "Download again", the clipboard with
permission and the legacy copy path); Approve (confirm dialog, `approved`, cancel); round 2 made with `next` with
answers in `changes.md` (selector, read-only older round, answers beside the comments, compare marking an added,
a removed and a changed region); the print stylesheet (comments listed, tools hidden, A4 width); 1024x700,
1366x768 and 2560x1440 (no overlap or cut text in the toolbar, no sideways scroll). Screenshots of the main views
were looked at, not only measured.

**Not tested:** Firefox and WebKit (the tests run them when `WF_ENGINES=chromium,firefox,webkit` names them and
they are installed; on the machine of the last run only Chromium was); Safari, Edge and old versions; real touch
or pen hardware (touch is simulated; no pen); a real printer or the browser's own PDF dialog (Chromium's
`page.pdf` is checked to produce a file, its text is not read); a screen reader; the browser's own download
prompts and clipboard permission prompts (the tests grant or refuse them in code).

**Run the browser tests** (optional: they are not part of the kit's standard check, which runs
`tests/kit/test_testing_*.py` and `tests/e2e`; without `playwright` every test is skipped with a message):

```
py -3.12 -m pip install playwright            # once; then a browser Playwright can start, e.g. its Chromium
py -3.12 -m unittest tests.browser.test_wireframe_page -v          # from the project root; always headless
WF_SET=docs/wireframes/<set> py -3.12 -m unittest tests.browser.test_wireframe_page.RecipeSet   # a real set (copied)
WF_ENGINES=chromium,firefox,webkit  WF_SHOTS=<folder>              # more engines; where screenshots go
```

The stdlib tests in `test_testing_wireframe.py` also pin the page defects the browser run found, so that they
stay fixed without a browser.

## 9. Files

| file | what |
|---|---|
| `tools/wireframe/schema.py` | the schema, validation, walking the tree |
| `tools/wireframe/layout.py` | region boxes in window pixels |
| `tools/wireframe/render.py`, `page.html` | the one-file page (template with CSS and JS) |
| `tools/wireframe/rounds.py`, `feedback.py` | round folders, `changes.md`, feedback schema and files |
| `tools/wireframe/serve.py`, `next.py`, `to_spec.py`, `density.py` | the commands |
| `tests/kit/test_testing_wireframe.py` | their tests (no window, no browser; part of the standard check) |
| `tests/browser/test_wireframe_page.py` | optional headless-browser tests of the page (Playwright; skipped without it) |
