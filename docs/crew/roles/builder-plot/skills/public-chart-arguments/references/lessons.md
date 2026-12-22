# Lessons behind lessons-builder-plot-public-chart-arguments

## L-351 — 2026-12-17 — [crew-builder-plot] The ScatterChart signature is pinned in test_widgets `Contra
- What: [crew-builder-plot] The ScatterChart signature is pinned in test_widgets `ContractTest`, so any new `set_data` argument fails that pin until it is listed => rule: when I add a public argument, update the contract pin in tests/plot/test_widgets.py in the same change and name it in the handoff as the pin, not as a changed behaviour test.
- Why: test_widgets ContractTest pins the set_data signature, so a new argument fails it until listed.
- How to apply: Add the argument and its default to the pinned list in tests/plot/test_widgets.py in the same change and name it in the handoff as the contract pin.
- Rule: Change the signature pin in tests/plot/test_widgets.py ContractTest together with a new public argument, and name it as the pin
- Source: handoff-rule of run 20261217-073440-3de06d#a87eee4d93

## L-352 — 2026-12-17 — [crew-builder-plot] A legend name and a value name differ ("training die" agains
- What: [crew-builder-plot] A legend name and a value name differ ("training die" against "predicted") => rule: never reuse a legend name as a value label; give the caller its own argument.
- Why: The Radius chart's legend says 'training die' where the value is a prediction, so reusing it in the hover would mislabel the value.
- How to apply: ScatterChart.set_data takes y_names {shape: name} apart from marker_names; a shape without a name keeps the y axis title.
- Rule: Never reuse a legend name as a value label; give the caller its own argument
- Source: handoff-rule of run 20261217-073440-3de06d#36e5c767f8
