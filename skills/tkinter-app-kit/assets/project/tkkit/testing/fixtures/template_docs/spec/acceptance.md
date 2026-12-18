# Acceptance

Numbered lines. Each is one sentence that a test or a walk step proves with a number or a
comparison, and names where. A line without a proof is "open"; a line is never proved by a
picture alone.

Status: `proved` (name the test), `open`, `noted` (a timing line over its budget on a quiet
machine and inside its own history), `waived` (who decided, when, why).

## A. Start and shell

| no. | line | proved by | status |
|---|---|---|---|
| A1 | The first window is shown within 1.5 s of the start. | `tests/e2e/test_start.py` | open |
| A2 | No tab is built before it is first shown, and a hidden tab draws nothing. | `tests/ui/test_latency.py` | open |
| A3 | Closing while a job runs cancels it and the process ends within 1 s, leaving no child process. | `tests/e2e/test_close.py` | open |

## B. Data

| no. | line | proved by | status |
|---|---|---|---|
| B1 | Loading the `real` preset (N files, M rows) leaves the Tk thread free: p99 stall under 50 ms. | `tests/ui/test_latency.py` | open |
| B2 | Every value shown for a loaded file equals the truth file's value. | `tests/e2e/test_truth.py` | open |
| B3 | A file of each kind in the `broken` preset is refused with a sentence that says what is wrong and what to do; nothing else stops. | `tests/data/test_broken.py` | open |

## C. One block per task of `docs/requirements.md` section 5

| no. | line | proved by | status |
|---|---|---|---|
| C1 | | walk step `c1_...` + `tests/e2e/...` | open |

## L. Layout (every tab)

| no. | line | proved by | status |
|---|---|---|---|
| L1 | Every named region of every tab has the same place and size in all its states, at 1280 x 720 and at the design size, at 100 % and 125 %. | `tests/ui/test_layout.py` | open |
| L2 | No widget is cut by its parent and no two siblings overlap, in every state and size of L1. | `tests/ui/test_layout.py` | open |
| L3 | Every text built from data fits its room with the longest value of the `extreme` preset, or is cut with an ellipsis and has a tooltip. | `tests/ui/test_layout.py` | open |
| L4 | A notice, a busy mark, a progress bar and an error appear without moving any region. | `tests/ui/test_layout.py` | open |

## P. Charts (every chart)

| no. | line | proved by | status |
|---|---|---|---|
| P1 | `check_chart` returns no violation for every chart in every state its tab can reach, at both sizes and scales. | `tests/ui/test_charts.py` | open |
| P2 | With the largest data of `docs/spec/ui.md` section 5, the chart's draw on the Tk thread is under 100 ms. | `tests/ui/test_latency.py` | open |

## T. Latency

| no. | line | proved by | status |
|---|---|---|---|
| T1 | While the heaviest jobs of the walk run, the Tk thread's stall is p99 under 50 ms and never over 100 ms. | `tests/ui/test_latency.py` | open |
| T2 | Switching between built tabs paints within 50 ms. | same | open |
| T3 | A pressed control shows it within 50 ms. | same | open |
| T4 | A table of 100,000 rows scrolls a page within 50 ms. | same | open |

## W. The unattended run

| no. | line | proved by | status |
|---|---|---|---|
| W1 | `python checks/check.py` runs every group with no window visible or in the foreground at any poll, and exits 0. | the watcher's line in the check's output | open |
| W2 | The walk writes `report/index.html` with every tab in every state, each capture different from the others where the state differs. | `tools/walk` + the report's hash table | open |

## How a line is closed

1. The test or walk step exists and names the line's number in its docstring.
2. It runs in `checks/check.py`.
3. Its number (a time, a count, a difference) is in the output, not only "OK".
4. For a line about what the user sees, one capture in the report has been looked at by a person
   or a reviewing agent, and the capture is of this build.
