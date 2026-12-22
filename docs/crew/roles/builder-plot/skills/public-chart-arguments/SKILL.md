---
name: lessons-builder-plot-public-chart-arguments
description: Use when you add or change a public argument of a chart widget, or a name the caller passes for a legend or a hover label.
---

# public-chart-arguments

A new argument of a chart widget breaks a test that pins the signature, and a caller's name reused for a second purpose puts wrong words in front of the reader.

## Do first

- Add the argument and its default to the pin in tests/plot/test_widgets.py `ContractTest` in the same change.
- Give a new kind of label its own argument; never reuse a legend name as a value label.
- Name the pin change and the contracts 3.x sentence in the handoff.

## Rules

### Change the signature pin in test_widgets ContractTest together with a new public argument, and name it as the pin

When you add a public argument, list it with its default in `ContractTest` in the same change. In the handoff call it the contract pin, so it is not read as a behaviour test you changed, and give the main the sentence for contracts 3.x.

Why: `ContractTest` compares the exact signature with what builder-ui codes against, so any new `set_data` argument fails until it is listed.

Example: `ContractTest.test_widgets` gained `("y_names", None)` in the pinned ScatterChart `set_data` signature.

Lessons: L-351

### Never reuse a legend name as a value label; give the caller its own argument

A legend names a group of marks; a hover value label names a quantity. When the widget needs a word for the second, add an argument for it and keep the old reading when the caller passes nothing.

Why: the Radius chart's legend says "training die" where the value shown is a prediction, so reusing it would label the number wrongly.

Example: `ScatterChart.set_data(y_names={shape: name})` beside `marker_names`; tests/plot/test_hover_names.py `HoverNamesTest`.

Lessons: L-352

## Before hand-back

- `.venv/Scripts/python.exe -m unittest tests.plot.test_widgets` passes (through the check), and the handoff names the pin.
- A request to builder-ui says the exact call they need.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
