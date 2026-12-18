# Brief: <short name of the piece of work>

One file per piece of delegated work (a part for a subagent, a review, a fix). Copy this file to
`docs/briefs/<NN>-<short-name>.md`, fill it, hand it over with the agent's entry point from
`agents/`. The hand-back is written at the bottom of the same file.

## Goal

One or two sentences: what is true when this is done, in the user's terms.

## Stage and gate

The stage this belongs to (`docs/stages.json`) and the gate it must pass:
`python checks/stage.py --stage <N>`.

## Inputs

The files to read first (spec sections, contracts, the decision numbers that apply), and what is
already ruled out.

## Owned paths

The paths this work may change. Anything else is a request to its owner, with a reproduction.

## Not to do

What is out of scope; what must not be run (for example: no test that opens a window while someone
works on the machine).

## Done means

The commands that prove it and the numbers they must print.

## Rerun

(A review brief only.) The decisive tests the reviewer reruns themselves, with the seeds they chose,
and not the builder's report of them.

## Hand-back

(Written by whoever did the work.) What was changed, the commands run with their output lines, what was
not done or not measured, and what a person must look at.
