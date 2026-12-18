# UI specification

What the window shows and how it behaves. Every tab is written before it is built; the "as built"
lines are added when it lands. A test names the section it proves.

## 1. The window

```
+--------------------------------------------------------------------------+
| context bar: what every tab works on (the scope), always in one place    |
+--------------------------------------------------------------------------+
| tab strip                                                                |
+--------------------------------------------------------------------------+
|                                                                          |
|   the tab stack: every built tab keeps its place, one is raised          |
|                                                                          |
+--------------------------------------------------------------------------+
| status bar: message (fixed room) | jobs indicator | progress slot        |
+--------------------------------------------------------------------------+
```

- Smallest size: 1280 x 720 at 100 %. Design size: (the owner's display, for example 2048 x 1152
  at 125 %).
- The window's minimum size is set from the tabs' minimum sizes, so that no tab can be made
  smaller than its content needs.
- Closing while jobs run: the user is asked once; jobs are cancelled and the window closes
  within one second.

## 2. The context bar

| field | what it sets | values come from | when it changes |
|---|---|---|---|
| | | | every tab is told once; hidden tabs mark themselves stale |

Every field has a fixed width. A value longer than its room is cut with an ellipsis and shown
whole in a tooltip.

## 3. Tabs

One section per tab, in the order of the tab strip. Copy this block.

### 3.n <Tab name>

Purpose: one sentence, what the user decides or does here.

Layout (name every region; these names are the keys of the geometry test):

```
+----------------------+-----------------------------------------------+
| left: controls       | main: the result                              |
| (fixed width 320)    | (takes the rest)                              |
|                      |                                               |
+----------------------+-----------------------------------------------+
| bottom: detail (fixed height 200)                                    |
+----------------------------------------------------------------------+
```

| region | block or module | size rule | scrolls |
|---|---|---|---|
| left | `FormRunPanel` | fixed width 320 | inside, vertical |
| main | `ChartPanel` | takes the rest; minimum from the chart's `min_size()` | no |
| bottom | `FilterTablePanel` | fixed height 200 | inside |

States. The regions have the same place and size in every one of them (the geometry test proves
it); only what is inside a region changes.

| state | when | what each region shows |
|---|---|---|
| empty | nothing loaded | left: controls disabled; main: empty state with what to do first; bottom: empty table with its header |
| loading | a job runs | the last content stays; the busy words are in the card's title line, nothing lies over its body; progress in the status bar |
| loaded | data there | |
| loaded, extreme | the longest names, the most rows, the most series the limits allow | texts cut with an ellipsis; nothing moves |
| error | the job failed | the message in the region's slot: what failed and what to do |
| notice | something the user should know | in the notice slot reserved for it; no row is inserted |

Controls

| control | does | off the Tk thread? | feedback within 50 ms |
|---|---|---|---|
| | | job (thread / process) or instant | pressed look; busy mark |

Texts built from data (each goes through `ui/words.py`): list them with the longest value each
must hold and the room it has.

As built: (date; what differs from the above and why)

## 4. Dialogs

| dialog | opened by | holds | closes with |
|---|---|---|---|
| | | | Enter accepts, Esc cancels; centred on the window; never larger than the screen |

## 5. Charts

| chart | tab | type and variant | legend | what a point's tip says | largest data |
|---|---|---|---|---|---|
| | | scatter with fit | right | | 200,000 points |

Sizes come from `docs/spec/design.md`. Nothing but marks, grid and reference lines is inside a
plot (see the kit's chart rules).

## 6. Keyboard

| key | does |
|---|---|
| Ctrl+1 ... Ctrl+9 | the tabs |
| F5 | reload the tab's data |
| Esc | cancel the dialog; clear the selection |

Every control is reachable by Tab in reading order, and the focus is visible.

## 7. Budgets

| what | budget | measured by |
|---|---|---|
| any stall of the Tk thread while jobs run | p99 under 50 ms, never over 100 ms | `tests/ui/test_latency.py`, stall monitor |
| a control shows it was pressed | under 50 ms | same |
| switching to a built tab paints | under 50 ms | same |
| a table of 100,000 rows scrolls one page | under 50 ms | same |
| a chart of the largest data draws | under 100 ms (Tk thread part) | same |
| first window after start | under 1.5 s | `tests/e2e` |

How a miss is judged: on a quiet machine a reading over its budget is "noted" and fails only when
it is an outlier against that measurement's own history (median + 5 standard deviations); on a
loaded machine it is "not shown". The numbers are printed either way.

## 8. What the window never does

- It never moves a region because data arrived, a job started or a notice appeared.
- It never draws text over a plot.
- It never waits on the Tk thread for a file, a computation or another process.
- It never shows a size that is not a token of the theme.
- It never opens a second top-level window for something a panel can show.
