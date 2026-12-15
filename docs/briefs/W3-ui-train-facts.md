# W3-ui-train-facts: training passes the facts; what main found in the W3-ui-align-large hand-back

For builder-ui. Plan item `W3-ui-train-facts`; it answers E-279.

Your last run (W3-ui-align-large) is integrated. Main read its logs and captures. The numbers hold.
Four things do not, and one part was left for this run.

## 1. A regression: the Fit chart says "Too small" at 1280 by 775

Captures of your own walk: `walk2/per_wafer-c1/01-alignment.png` and `walk5/edge_c1/01-alignment.png`
(1280 by 775, 100 %): card "5 Fit: GLR_FSW_L0" shows the chart title "GLR_FSW_L0" and "Too small".
The capture of the walk before (W3-ui-tabs-g, walk7, `per_wafer-c1-1280x775/P01-alignment.png`) drew
the fit at the same size, with no chart titles.

What differs is the state, not the size: no alignment is in use yet, so the bottom card is one line,
the Die card is taller, `_short()` says the titles fit, and the fit's plot then falls under the
smallest plot. This is the first state an owner sees.

- The titles give way from the room each chart has left for its plot, not from one card's height.
- Rule R-74 holds: "Too small" at 1280 by 775 and 100 % fails the walk, in every state of the tab.
- A test in tests/ui: at 1280 by 775, with no alignment in use and with one in use, no chart of the
  Alignment tab says "Too small". If a chart cannot be asked whether it drew, that is a request to
  builder-plot; say what you used meanwhile.

## 2. Training passes the collection's facts (E-279)

`docs/crew/inbox/E-279.md` has it line for line; contracts.md 1.6 (the `facts=` bullet) and 1.8 (the
bullet "A load given the facts keeps the dies' rows only").

Done when: training on sample_data with grid_row TEM reads 15,864 of 82,645 rows with no "Training
read every row" note; its STR and DIE tables equal the whole table's; a run on sample_data,
per_wafer and per_wafer_edge gives the same metrics as before to the last digit shown; the 20 x 238k
walk quotes the warm training load.

## 3. Four probes took the foreground from the owner's window

`alignC_after_1.log`, `alignC_after_2.log`, `walk5_after_pw_c3.log` and `walk5_before_pw_c3.log` of
your last run each end with "[background] Tk's first frame window took the foreground from window
0x470d5c; given back: yes". No log of the four runs before has that line. The window is not seen,
but the owner's keyboard focus left their window for a moment, four times. The owner's standing
order: tests and probes run in the background and do not disturb their work.

- Find when Windows grants it: what was different in these four launches (how the process was
  started, from which parent, what had the foreground). Say what you can prove and what you cannot.
- Stop the take, not only give it back. Giving back stays as the last line of defence.
- The check's watcher counted 0 violations in the same run. Say whether it would have seen such a
  take; if it would not, that is a request to main (the watcher is main's).

## 4. Gaps on the Tk thread over the budget

Your logs: showing a die without TEM 96 to 98 ms (75 ms before the change on one run, 151 on the
other); Predict on the 20 set 97 to 112 ms. Trace each: which call holds the Tk thread. Fix it, or
say what it is and whose it is.

## 5. Predict on 20 large csv still takes 50 s

The plan now costs nothing warm, and the time did not move: it was never the plan. Split one csv's
2.5 s by step: the member's read, the tables, the prediction, placing the values on the csv's rows,
the output's own read of the csv text, what is kept for the Output page. Time and peak a step, on the
20 x 238k set, as a log. What is yours to make cheaper, do, with the same saved files byte for byte.
What is builder-data's or builder-ml's, write as a request with the numbers. D-39 stays: one csv at
a time, each as it is alone.

## 6. Words and notes read in the captures

- The status line "All SEM csv: 7 notes, click here to read them (click for all)" says the same
  thing twice. One hint.
- Predict, Files and Wafers: the note of the row without prediction is cut ("No prediction: no SEM
  position of this csv is w..."; in the Wafers table "No prediction: no SEM"). The selected row's
  whole note can be read in place, without the pointer resting on it.

## Bounds

- No window of a test, a walk or a probe on the owner's screen, and no take of the foreground.
- Captures at 1280 by 775 and 2048 by 1100 of the Alignment tab in both states, and of what part 6
  changes. Main reads them.
- Your check takes about 325 s; its limit is 540 s.
- Say what is not done and why. A number you did not measure is not written as one.
