# Building in parallel: entry points for subagents

One session can build a small application by the nine steps. A larger one is built faster by
several agents at once, each owning a part. This file says how the work is cut so that they do
not wait on each other or overwrite each other, and `agents/*.md` are the entry points: one
ready brief per part. They work with plain subagents and with a crew of persistent role agents
(agent-crew): the same cut, the same owned paths.

## The parts

| entry point | owns | builds | consumes |
|---|---|---|---|
| `agents/lead.md` | `docs/`, the plan | requirements, the UI spec, the contracts, the design choices; integrates and decides | every hand-back |
| `agents/data.md` | `<package>/data/`, `tests/data/` | loading, parsing, stores, what a job reads | the simulated data and its truth |
| `agents/compute.md` | `<package>/core/`, `tests/core/` | the computations that jobs run | data's public functions |
| `agents/charts.md` | `tkkit/plot/`, `tests/kit/test_plot_*`, `tests/ui/test_charts.py` | chart variants the product needs, the chart rule check on each | `tkkit.theme` |
| `agents/interface.md` | `<package>/ui/`, `tkkit/widgets/`, `tkkit/blocks/`, `tkkit/runtime/`, `tests/ui/` | the shell, the tabs from blocks, the jobs wiring, layout and latency tests | data and compute by contract; charts by their API |
| `agents/test.md` | `tools/`, `tests/e2e/`, `checks/`, `tkkit/testing/`, `sample_data/` | the simulated data and truth, the walk, the acceptance tests, the report | the application as a user would use it |
| `agents/reviewer.md` | nothing (read-only) | a list: crowding, and geometry that depends on data | the report's captures, the layout code |

A product without heavy computation merges compute into data. A product with no new chart type
gives charts to the interface part. Do not merge test into anything: the part that proves the
work must not be the part that built it.

## What makes parallel work possible: the contracts

Agents can build at the same time only against something written down. Before the first
parallel wave the lead writes, in `docs/spec/`:

- `ui.md`: every tab, every panel, its four states, its budgets (stage 3 of the skill).
- `contracts.md`: every function one part calls of another: name, arguments, what it returns,
  what it raises, how long it may take, whether it runs in a thread or a process. The interface
  part codes against these signatures with a stub until the real one lands; the data part
  codes to them. A change to a contract goes through the lead and is told to every reader.
- `acceptance.md`: numbered lines, each provable by a test or the walk.
- The simulated data's `truth.json` layout (with the test part), so data and test agree on what
  is true before either has code.

## The waves

```
wave 0  lead        requirements, scaffold, ui.md, contracts.md, acceptance.md, design.md
wave 1  test        simulated data at real scale + truth, verify           ─┐
        data        loaders on the simulated data, facts a tab needs        │ in parallel
        charts      the variants the spec names, check_chart on each        │
        interface   shell + every tab as a skeleton from blocks, every      │
                    panel in its EmptyState, probe_widgets declared,        │
                    test_layout on the skeleton (it is green on a           │
                    skeleton: that is the baseline)                        ─┘
wave 2  compute     the computations                                       ─┐
        interface   tabs wired to data through jobs; states filled          │ in parallel
        test        the walk's steps, acceptance tests against truth       ─┘
wave 3  interface   results, charts in place, latency tests                ─┐ in parallel
        test        the walk at both sizes, the report                     ─┘
wave 4  reviewer    reads the report and the layout code
        interface   fixes by the modules; check green; lead integrates
```

Then one feature at a time: the lead writes the brief (what the owner said, the states, the
contract, done-when), the parts it touches run in parallel, the test part proves it.

## A hand-back that can be integrated

Every entry point asks for the same shape, so the lead can check it without reading the code:

1. What was built, by file.
2. The check's summary line for the part (`Ran N tests ... OK`, watcher: 0 windows), and the
   BUDGET lines with the machine's state.
3. The numbers the brief's done-when names, measured, not expected.
4. Captures (when the part shows anything) with their hashes, each looked at.
5. What is left, and what did not reproduce.
6. Requests to other parts: "to <part>: <what> => done when: <observable>".
7. Lessons: what went wrong and the rule that came of it.

The lead reruns the part's check before integrating, reads the captures, and routes the requests.

## What went wrong in parallel, and the rule

- **Timing readings taken while another agent ran its suite** read "not shown" for a whole day.
  Timing that must be judged is run alone; `judge_reading` marks a loaded machine, and the lead
  schedules one quiet run of the latency tests before a merge.
- **A shared fixture folder was moved away under another agent's run.** The simulated data is
  regenerated into a scratch folder, compared by hash, and swapped in; nobody deletes
  `sample_data` in place.
- **Two parts' unfinished files went into one commit.** Commit only when every part that is
  running has handed back, or stage by path and leave the running part's files out (and check
  that what is left out is not imported by what goes in).
- **A fix in another part's path.** It is a request with a reproduction, not an edit. The
  owner knows what else reads that code.
- **A test marked "expected failure" naming another part** turns into an unexpected success
  when that part fixes its defect, and the check goes red for the wrong reason. The part that
  fixes tells the part that marked; the lead tracks the mark.
- **Captures handed back without being looked at** (three were the same image). The hand-back
  lists hashes; the lead opens them.
- **A part's check outgrew its time limit** and the integration reported no result. Each
  part's check prints its duration; raise the limit before it is reached.
- **An agent judged its own work done on a loaded machine.** Done-when lines name what must be
  shown and under what machine state.

## With agent-crew

`python <skill>/scripts/crew_roles.py --package <package>` prints the `crew role add` commands
for the six building parts (owned paths as in the table, each with its check
`checks/<role>.py`), to be run after `crew init`. The entry points in `agents/` become each
role's playbook: point the first brief of a role at its file. The reviewer is not a crew role:
it is spawned fresh each time so that it has not seen the work before.

Without a crew: spawn one subagent per part with the entry point's text as the prompt, plus the
brief of the feature; give each the owned paths; integrate in the order the waves show.
