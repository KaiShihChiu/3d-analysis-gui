# Contracts

The calls one part of the program makes into another. A part is built against this file, so two
people or agents can build both sides at once. A contract is changed here first, with a new
version line, and both sides are told.

Version: 0.1 (YYYY-MM-DD)

## 1. The rules every contract follows

- `data/` and `core/` never import tkinter and never call back into `ui/`.
- What crosses to a worker process is plain data: numbers, strings, tuples, lists, dicts, numpy
  arrays, or a frozen dataclass of those. No widget, no open file, no lock, no lambda.
- A function a job runs is at the top level of a module under `ui/jobs/` (or in `data/`, `core/`)
  so that a process pool can import it.
- A long function takes `progress` (call it with a fraction and a few words) and `cancel` (ask it
  `cancel.is_set()` between steps and stop). It does not sleep, poll or print.
- An error the user can act on is raised as the package's `UserError(what, do)`; anything else is
  a defect and is shown with its place.
- A file the app writes (a cache, a mask, a converted copy, a result) goes under the workspace folder, named
  by the run and the settings fingerprint; the user's data folders are opened read-only.
- Every function says what it guarantees about time ("under 50 ms for 100,000 rows") or says that
  it must run in a job.

## 2. data → ui

| call | takes | returns | time | errors |
|---|---|---|---|---|
| `data.scan(folder, progress, cancel)` | a folder | `ScanResult` | job (thread) | `UserError` when the folder cannot be read |
| `data.table(scope, columns, first, count)` | a scope and a window of rows | rows as tuples | under 10 ms for a page | - |

## 3. core → ui

| call | takes | returns | time | errors |
|---|---|---|---|---|
| `core.fit(job: FitJob, progress, cancel)` | a frozen dataclass | `FitResult` | job (process) | `UserError` when there are too few rows |

## 4. Result types

Write each as a frozen dataclass with every field's unit and meaning. A chart or a table is fed
from these and from nothing else.

```python
@dataclass(frozen=True)
class FitResult:
    names: Tuple[str, ...]     # in the order of the columns of `values`
    values: "numpy.ndarray"    # shape (rows, len(names)), unit of the input
    score: float               # R2 on the held-out rows, 0..1
    seconds: float             # what the computation took
```

## 5. The scope (what the context bar sets)

One frozen dataclass that every tab receives when the context bar changes. A tab asks `data` with
the scope; it never reads a file or another tab's widgets.

```python
@dataclass(frozen=True)
class Scope:
    source: str
    group: Optional[str]
```

## 6. Changes

| version | date | what changed | who was told |
|---|---|---|---|
| 0.1 | | first version | |
