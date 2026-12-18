---
name: lessons-steward-scan-scripts-for-checks
description: "Use when you write, change or test a script under a role's skills/*/scripts/ or a check step, before quoting its OK: it says which failing line to plant, whose files to run it over and how to log the test."
---

# scan-scripts-for-checks

A scan that prints OK may simply match nothing, may flag every role's real text though its planted case passed, may crash on a path it was never tried with, and a check that compares with a recorded reference goes blind once the reference is old. All of these look fine on the clean tree of one role. These rules make a scan prove it can fail, prove it does not fail falsely on real files, keep it inside the files its check names, and keep its reference current.

## Do first

- Plant the exact offending line from the lesson in a scratch file; the scan must name it (exit 1). On the tree: OK, exit 0. Quote both.
- Then run it over every role's real files it will serve (`docs/crew/roles/*/skills`, say) and read each FAIL line: a false hit is the scan's bug.
- Put the test steps, with `> log` redirects, in a .sh file in scratch with every path spelled out; run it with `bash <file>`.
- Take the folders or files to scan as arguments, beside `--repo`; no fixed folder list.
- A check against a recorded reference records it again itself when its version moved.

## Rules

### Prove a scan fails on the exact offending line from the lesson, planted in scratch, before citing it

Copy the line that caused the lesson, verbatim from its source handoff, into a small file in the run's scratch folder. Run the scan on the tree (one OK line, exit 0) and on the planted file (the line number named, exit 1), and quote both in the handoff. Only then name the script in a skill's Before hand-back or propose it as a check step.

Why: an OK on the clean tree proves nothing about a scan that matches nothing, and a check step built on it (D-19, D-20) would guard nothing. A lookalike bad line only exercises the patterns the author already had in mind; the lesson's own line is the case the scan exists for.

Example: builder-plot's `text_scan.py` had a prose filter (skip lines without "(" or "=") that hid `return "TkDefaultFont"`, the very line of L-52, until the planted sample held that line. `skill_names.py` was run on the old widget-subclass-and-close line about `report_callback_exception` (STALE, exit 1) and on L-148's rule against an app.py without the name (MISS, exit 1).

Lessons: L-56, L-59

### Run a new scan over every role's real files and from a scratch plant on another drive, not only your own case

After the planted case, run the scan over the real files of every role it will serve and read every FAIL line it prints there. Also run one planted case from the run's scratch folder, which lies on another drive than the repository here (scratch on C:, repo on E:), and read that a failure is the script's own FAIL line with exit 1, never a traceback.

Why: a planted case tests what the author expected; real text written by other roles holds the cases nobody planted, and a path on another drive breaks `os.path.commonpath` on Windows with a ValueError.

Example: the first `skill_names.py` (run 20261215-130105-f4c738) passed both planted cases and the steward's 8 names, then gave 33 false STALE lines on builder-ui's ui-code-map: it took every name on an absence line, not the one the claim is about. In run 20261215-132738-98b56e a plant in scratch gave a ValueError traceback; since E-300 (run 20261215-143609-26a5cb) `--skills` may lie anywhere and `--code` outside `--repo` prints "FAIL names: ... is outside --repo".

Lessons: L-200, L-206

### Run test steps that log to scratch from a script file in scratch, with every path spelled out

Write the test steps (the scan on the tree, on the planted copy, each with `> <log>`) into a .sh file in the run's scratch folder, with every path written out in full, and run it with `bash <that file>`. Read the logs with Read.

Why: the owned-path guard reads the text of a shell call, not the values of its variables, so `> "$S/logs/x.log"` typed in the call reads as a write outside the owned paths and is refused; a script file run by its path is not.

Example: in run 20261215-130105-f4c738 a redirect to `"$L/x.log"` with `$L` in scratch was refused twice, and again in run 20261215-143609-26a5cb; that run then wrote its four skill_names.py cases (9a..9d) into a script in scratch and ran it by path.

Lessons: L-214

### Make a scan take the folders it scans as arguments, so one role's check never reads another role's files

A scan's command line is `--repo <root>` plus the folders or files to scan; each role's check passes its own (`_common.run_steps` adds `--repo` and the step's extra arguments). A default list is allowed only when the scan has no arguments and belongs to one role. When a second role wants the same scan, give it arguments rather than copying the script.

Why: a step of a role's check must go red only for that role's files. The groupby scan written for builder-ui always scans `semlab/ui` and `semlab/runtime` (its `FOLDERS`) and takes extra files on top, so as a step of `checks/builder-data.py` a bare groupby in the UI would turn builder-data's check red for builder-ui's code.

Example: `groupby_scan.py` got `--only` in the builder-ui digest (run 20261215-033303-c63ebe): bare it still scans semlab/ui and semlab/runtime for builder-ui's check, and `--only <files>` scans just the given files or folders. On a scratch repo with a bare groupby in `semlab/ui/bad.py`, `--only <data file>` gave OK, exit 0; `--only semlab/ui` named `bad.py:2`, exit 1.

### Let a check that holds a recorded reference record it again itself when its version moved

When a check compares the code with a reference it recorded (the fields of a pickled class per version constant, say), make it write the new reference itself when the version constant moved, printing that it did, and fail only when the fields changed under an unchanged version. Do not leave "run `--record` after a bump" as a step for someone to remember.

Why: a reference that waits for a manual `--record` goes stale at the first bump nobody records, and every later change is measured against the old version, so a field change under the new version passes unseen.

Example: builder-data's `cache_fields.json` still said LOADER_VERSION "4" while `semcsv.py` was at "6" (run 20261215-125628-4faab7). The rewritten `cache_fields.py` prints "OK COLLECTION_FACTS_VERSION '2' -> '3', fields changed; recorded as the new reference" on a bump, exit 0, and FAIL for a second field under "3", exit 1.

When a fields check gains a group, run it on the tree first and compare every field it reads with the class's `__init__` before writing the reference.

Lessons: L-196, L-279

## Before hand-back

- The scan on the tree: one OK line, exit 0. On the planted file: names the planted line, exit 1. Over every role's real files it serves: each FAIL line read and settled. All quoted in the handoff's checks.
- One planted case ran from scratch (another drive): the script's own FAIL line, no traceback.
- The scan runs as `python -I <script> --repo <root> [paths...]`, the way `checks/_common.run_steps` calls it, and reads nothing outside `--repo` and the paths it was given.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `checks/_common.py` `run_steps`: how a check calls a skill script.
- `docs/crew/roles/steward/skills/fold-notes-into-code-maps/scripts/skill_names.py`: the names scan these rules were learned on.
