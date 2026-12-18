# Requirements

What the owner asked for, in the owner's words. The specification (`docs/spec/`) is derived from
this file; when the two disagree, this file is right and the specification is corrected.

## 1. The request

> Paste the first request here, unchanged, in the language it was written in.

Date: YYYY-MM-DD

## 2. What the owner said later

One bullet per statement, newest last. Quote it, date it, then say in one line what it changes
and where that is written (a decision number, a section of the specification, an acceptance
line). A statement that only confirms something is recorded too: it ends a question.

- YYYY-MM-DD "..." → (what it changes; where it is written)

## 3. Limits

What may be used and what may not. A scan in `checks/check.py` holds the import list.

| limit | value |
|---|---|
| Python | 3.8 |
| GUI | tkinter and ttk only |
| packages allowed | standard library, numpy, Pillow (list the others) |
| packages not allowed | (list them) |
| operating systems | (list them) |
| smallest window | 1280 x 720 at 100 % |
| display scales | 100 %, 125 % |
| data scale | (rows per file, files per folder, points per chart: the real numbers) |

## 4. Who uses it and for what

| who | does what | how often | what would make them stop using it |
|---|---|---|---|
| | | | |

## 5. The tasks, in the order a user does them

Each becomes a walk in `tools/walk/steps.py` and a block of lines in `docs/spec/acceptance.md`.

1. TODO the first task, in the order a user does it.

## 6. Open questions to the owner

| no. | question | asked | answer |
|---|---|---|---|
| Q-1 | | YYYY-MM-DD | |

A question stays here until it has an answer in section 2. Work that depends on it is built on
the stated assumption, and the assumption is written beside the question.
