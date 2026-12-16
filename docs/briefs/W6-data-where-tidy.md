# W6-data-where-tidy: one path for the rows condition (after D-48 part B)

Role: builder-data. Answers E-427 and E-428 (both from builder-ui's W6-ui-scope-rows hand-off).

## Why

Decision D-48: the rows condition is part of the data scope and every tab obeys it. Parts A (data)
and B (UI) are integrated. Two things were left on the data side, and each is a second path for the
same condition:

1. `inference_output` writes every row of the care area, so the UI filters the output itself
   (`semlab/ui/predict_jobs.py` `_kept_rows`, with `filter_rows`).
2. The calls still take facts of every row together with a condition (the D-44 path, contract 1.6
   "(D-44, before D-48) `where` does not change what the facts say"). The UI no longer does that:
   it gives facts of its own condition (`project.collection_facts_in_scope`).

## What is asked

### 1. `inference_output(where=)`

`inference_output(..., where=None)`: with a condition, the output holds the kept rows only (the
same rows `filter_rows` keeps), in the order it has now; with `where=None` the output is the one of
before to the last value (prove it on the 20 set and on `by_dataset`, as you did for part A). Say
in the hand-off what the count line and `SEEN` say under a condition. Then ask builder-ui (Requests)
to drop `_kept_rows` and pass `where=`.

### 2. Facts and condition must agree

Main's decision on E-428: a call that is given facts whose condition (`CollectionFacts.where`) is not
the same as the `where` it is given (`same_where`) is a caller's mistake, and the numbers it would
give belong to neither condition. Refuse it with a `ValueError` that names both conditions
(`where_words`). `where=None` with facts of no condition stays what it is.

Before you keep the refusal:

- find every caller in `semlab/` and `tests/` (by reading: `facts=` given beside `where=`);
- run `checks/builder-data.py`, and `checks/builder-ui.py` and `checks/builder-ml.py` as well, in
  the background (no visible window). Do not run tests/e2e: qa is changing it now. The only e2e
  callers of `where=` today are `tests/e2e/test_e_by_dataset.py:608`
  (`load_sem_collection(where=)`, no facts) and `test_w_by_dataset.py:584` (a UI action).

If a test or a caller outside your paths fails on the refusal, do not hand back a red tree and do
not edit the other role's file: hand back with the old path still accepted, and list each caller
(file and line) in Requests to its owner. If nothing fails, keep the refusal.

### 3. Contract text

Main owns docs/spec/contracts.md. Put the exact as-built words for 1.6 and for the
`inference_output` signature in your hand-off (Requests to main), with the measurements.

## Check

`checks/builder-data.py` green at hand-back. Tests in the background: no visible window, nothing
takes the foreground. Quote the interpreter (.venv, Python 3.8) with every proof number.
