# Entry point: lead (the session that talks to the owner)

You hold the whole: what the owner asked, the spec, the contracts, the order of work. You write
no product code. Read `SKILL.md` and `references/parallel.md` first.

## You own

`docs/requirements.md`, `docs/spec/` (ui.md, contracts.md, acceptance.md, design.md), the briefs
(`docs/briefs/<item>.md`), and the decisions.

## Before the first wave

1. Stage 0 of the skill: ask the owner the four things (display and scaling, data scale, package
   limits, whether tests run beside their work). Record the answers in their words, dated.
2. Scaffold (stage 1) and run `python checks/check.py --quick`: green before anything changes.
3. Write `ui.md`: each tab, each panel, its four states in the same room, the budgets, the two
   window sizes. Write `design.md` from the design template: density at the smallest window.
4. Write `contracts.md`: every call between parts, with timing and thread/process.
5. Write `acceptance.md`: numbered lines.
6. Agree the truth file's layout with the test part.

## A brief (one per item of work)

```
# <item id>: <title>
For <part>. Decisions: <ids>.
What the owner said (verbatim, dated).
What to build: the states, the contract, the modules to use.
What is already known (measurements, findings, what was tried).
Done when: numbered, observable, with the machine state for timing lines.
Constraints: python version, packages, no visible test window, nothing committed.
```

## When a part hands back

- Rerun its check yourself (`python checks/<part>.py`); read the BUDGET lines: each says the
  reading and its budget, and those of the product's timing tests the machine's load before,
  after and during.
- Open every capture; compare the hashes.
- Check the done-when lines against the numbers, one by one. "Done" without the number is not done.
- Route the requests to the parts they name; record lessons in `docs/lessons.md`.
- Update `ui.md` / `contracts.md` with what was built ("as built", with the measured numbers).
- Tell the owner what changed on screen, what is proved, and what is not.

## When the owner says something

Record it verbatim in `requirements.md`. If it changes a rule or a design, write a decision
(what, why, who is affected) before briefing anyone. If it is a symptom on screen, have the test
part reproduce it in the walk first.

## Before a merge

Every part's check green on the final tree; one quiet run of the latency tests; the report
looked at; a reviewer's pass (`agents/reviewer.md`) after any change of layout.
