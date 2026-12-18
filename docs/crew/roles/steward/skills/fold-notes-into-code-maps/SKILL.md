---
name: lessons-steward-fold-notes-into-code-maps
description: Use when you fold inbox notes, Discovered lines or a lesson's How into a role's skill, or a skill states a code name, a number or a behaviour, which is every run of the steward.
---

# fold-notes-into-code-maps

A code map is read as fact, so a wrong line in it sends the role looking for a hook that was never written, trusting a behaviour or a limit a later decision changed, or opening a scratch file that was deleted at integration. Inbox notes and lessons are written at one moment and the code moves on; these rules check each statement against the code as it is when you fold it in, and get it into the right role's folder.

## Do first

- `scripts/skill_names.py` over the skills; settle each MISS/STALE. Numbers: compare with checks/ and budgets.
- A behaviour: read the code and newer decisions first. A scratch file: "write it again", never a path.
- Another role's skills, not the digest target: no Write; hand back the exact line per file for `--mend`.

## Rules

### Check every code name a skill states against the code, names said to exist and names said to be absent, and name no removed or invented name

Before the skill states a name, look it up in the role's code folders, whether it came from an inbox note, a Discovered line or a lesson's own Rule or How: a lesson can name what it proposes as if it were code. Look up the other direction as well: every line that says a name is absent ("no `X` is set", "not ... yet", "does not record", "is gone") is checked, because the code may have gained it since. Say what replaced a removed name without writing the old one in backticks, and take every example name from a file that holds it. `scripts/skill_names.py` does both checks; a MISS that is right (a tkinter or pandas name, a Win32 call) is passed with `--known`, a wrong one is fixed in the text.

Why: a names check that only looks for missing names passes a claim of absence that has gone stale, and a lesson's proposal written as code sends the role after a hook that does not exist. The script reads every backticked name as a claim that it exists, so a removed name written to say it is gone, or an invented example, is a MISS and sends a reader looking for it.

Example: L-148's rule named `report_callback_exception` as if the App set it; it was absent, so the skill said so. E-215 then set it (`semlab/ui/app.py`, `root.report_callback_exception = self._on_tk_error`), and widget-subclass-and-close kept saying it was not set for a run. In the builder-ui digest (run 20261215-151202-8481dd) the sentence saying members.py's old class was gone and an invented example name each gave a MISS; the text now names `Plan` and `plan_collection`, and the example is `_buttons`.

Lessons: L-151, L-180, L-223

### Compare every number a skill takes from checks/ or a contract with the current file

Grep the role's SKILL.md files and graders for numbers with a unit or a limit word (s, ms, rows, limit, budget, max) and look each one up in `checks/<role>.py`, the role's budget file (`tests/ml/_budgets.py` for builder-ml) or the contract it names. Fix the text to the file's value and name the file it came from.

Why: the names check passes a stale number, because the name it hangs on still exists; only reading the file shows the value moved.

Example: builder-ml's numeric-cost-at-scale said the check limit is 240 s in its `when`, do-first and grader for several runs, while `checks/builder-ml.py` has had `test_seconds=300` since D-36 (found in run 20261215-132141-800d8d).

When a shared file's constant changed (`tests/_timing.py`, `checks/_common.py`), grep every role's skills for it and list the stale ones.

Lessons: L-204, L-270

### Read the function's current code and the decisions that name it before folding a behaviour from a note

A name that exists is not a behaviour that holds. For each behaviour a note states (how many rows a function reads, what it groups, what it warns), open the function's current code or docstring and grep docs/decisions.md for its name in decisions newer than the note. Fold in only what still holds; name what you left out, and why, in the handoff. When a role is mid-wave on that code, fold only what its last integrated run left, and list the rest as open.

Why: inbox notes are written in the morning and a decision can change the behaviour by the afternoon, while the function keeps its name; a names check then passes a false statement, and the code map teaches the role something the code no longer does.

Example: in the qa digest (run 20261215-111324-aa617e) E-130 said `detect_roles` decides roles from a 50-row sample (D-33 made it whole-file), E-179 said `location_groups` groups only exactly the same rows (D-35: `GROUP_SHARE = 0.9`) and that `load_sem_csv` raises a DtypeWarning (`semcsv.py` now reads with `low_memory=False`). All three names still existed; all three behaviours were left out of qa-code-map.

Write a tuple, dataclass or signature from its definition line, and read a held function's callers as they are now.

Lessons: L-184, L-245, L-269

### When a note says a role stopped using a helper, grep its skills and lessons' How for the helper and point to the replacement

Grep the role's SKILL.md files and the How lines of its lessons for the helper's name; where one still sends a probe or test to it, change the text to the replacement.

Why: the names check passes the old helper while it still exists elsewhere in the code, so only the grep finds the stale pointer.

Example: builder-ml's scores-that-can-leak and L-166 still sent a probe to qa's e2e `project()` after W5-ml-tests gave tests/ml its own `per_wafer(test)`; skill_names.py passed because `project` still exists in tests/e2e (L-274).

Lessons: L-274

### Fold a note naming a scratch file only as write it again, never as a path to open

When a Discovered line or an inbox note names a file in a run's scratch folder, write into the skill what the tool did (its input, what it printed) and that the role writes it again when it needs it. Do not cite the path, and do not cite it as a script of the skill unless you copy it into `scripts/` and test it there.

Why: a role's scratch folder is removed when its run is integrated, so a path into it is gone by the time any later run reads the skill.

Example: E-220 named `capture.py`, `sheet.py` and `probe_cost.py` in a builder-plot scratch folder (run 20261215-085326-a9cfc3); plot-code-map says what they measured and to write them again. The names check of this topic was a scratch `names.py` written again in five digests; it is now `scripts/skill_names.py` here.

Lessons: L-164

### Write another role's skills only as its digest target or under a mend; otherwise hand back the exact lines per file

A steward may write a role's `skills/` only while that role is the run's digest target, or under `crew skills --mend <role>`. Look in the brief for the digest target or a mend first. If neither names the role, do not try the Write: build and test any script in scratch, and hand back, per note, the SKILL.md path and the exact line to add or replace, with a request to main for `crew skills --mend <role>`.

Why: the guard refuses the Write with "not the digest target of this run", and work kept only in scratch is removed at integration if the request is missed; exact lines per file let the next run with the mend copy them without reading the notes again.

Example: M3-steward-facts-check (run 20261215-125628-4faab7) wrote `cache_fields.py` for builder-data's changing-what-others-read; the Write into builder-data's skills was refused, and the run ended with the files in scratch and a request for `crew skills --mend builder-data`.

Lessons: L-197

## Before hand-back

- `python -I docs/crew/roles/steward/skills/fold-notes-into-code-maps/scripts/skill_names.py --repo . --skills docs/crew/roles/<role>/skills --code semlab tests checks tools` (add `docs/crew/roles` when a skill names a skill script's constant): OK, or each MISS passed with `--known` and the reason in the handoff's checks.
- Each number from checks/ or a budget file, and each behaviour folded from a note: the file, decision or code line you read is named in the handoff; what was left out is listed.
- No path into a scratch folder in any SKILL.md you wrote (grep for `scratchpad` and `scratch/`); no Write into a role's skills/ that is not the digest target or mended.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/skill_names.py`: MISS (a code name in no file of the code folders) and STALE (an absence claim the code contradicts); history lines starting "Why:" or "Example:" are not read for STALE.
