---
name: lessons-steward-scan-scripts-for-checks
description: "Use when you write or change a script under a role's skills/*/scripts/ or a check step, before citing it: a scan never seen failing guards nothing, and a fixed folder list turns another role's check red."
---

# scan-scripts-for-checks

A scan that prints OK may simply match nothing, a scan that reads a fixed list of folders turns another role's check red for code that role does not own, and a check that compares with a recorded reference goes blind once the reference is old. All three look fine on the clean tree. These rules make a scan prove it can fail, keep it inside the files its check names, keep its reference current, and get the script into the tree in the run that wrote it.

## Do first

- Another role's skills/ and no digest target or mend for it in the brief: build in scratch, ask main for `crew skills --mend <role>`.
- Plant the exact offending line from the lesson in a scratch file; the scan must name it (exit 1). On the tree: OK, exit 0. Quote both.
- Take the folders or files to scan as arguments, beside `--repo`; no fixed folder list.
- A check against a recorded reference records it again itself when its version moved.

## Rules

### Prove a scan fails on the exact offending line from the lesson, planted in scratch, before citing it

Copy the line that caused the lesson, verbatim from its source handoff, into a small file in the run's scratch folder. Run the scan on the tree (one OK line, exit 0) and on the planted file (the line number named, exit 1), and quote both in the handoff. Only then name the script in a skill's Before hand-back or propose it as a check step.

Why: an OK on the clean tree proves nothing about a scan that matches nothing, and a check step built on it (D-19, D-20) would guard nothing. A lookalike bad line only exercises the patterns the author already had in mind; the lesson's own line is the case the scan exists for.

Example: builder-plot's `text_scan.py` had a prose filter (skip lines without "(" or "=") that hid `return "TkDefaultFont"`, the very line of L-52, until the planted sample held that line. In the steward's second digest `skill_names.py` was run on the old widget-subclass-and-close line about `report_callback_exception` (STALE, exit 1) and on L-148's rule against an app.py without the name (MISS, exit 1); its first version flagged every name on such a line (33 false STALE lines on builder-ui's map) until it took only the name the claim is about.

Lessons: L-56, L-59

### Make a scan take the folders it scans as arguments, so one role's check never reads another role's files

A scan's command line is `--repo <root>` plus the folders or files to scan; each role's check passes its own (`_common.run_steps` adds `--repo` and the step's extra arguments). A default list is allowed only when the scan has no arguments and belongs to one role. When a second role wants the same scan, give it arguments rather than copying the script.

Why: a step of a role's check must go red only for that role's files. The groupby scan written for builder-ui always scans `semlab/ui` and `semlab/runtime` (its `FOLDERS`) and takes extra files on top, so as a step of `checks/builder-data.py` (with the semlab/data files as arguments) a bare groupby in the UI would turn builder-data's check red for builder-ui's code.

Example: `groupby_scan.py` got `--only` in the builder-ui digest (run 20261215-033303-c63ebe): bare it still scans semlab/ui and semlab/runtime for builder-ui's check (same output, 39 files), and `--only <files>` scans just the given files or folders. On a scratch repo with a bare groupby in `semlab/ui/bad.py`, the old call with a clean data file gave FAIL, exit 1; `--only <data file>` gave OK, exit 0; `--only semlab/ui` named `bad.py:2`, exit 1.

### Let a check that holds a recorded reference record it again itself when its version moved

When a check compares the code with a reference it recorded (the fields of a pickled class per version constant, say), make it write the new reference itself when the version constant moved, printing that it did, and fail only when the fields changed under an unchanged version. Do not leave "run `--record` after a bump" as a step for someone to remember.

Why: a reference that waits for a manual `--record` goes stale at the first bump nobody records, and every later change is measured against the old version, so a field change under the new version passes unseen.

Example: builder-data's `cache_fields.json` still said LOADER_VERSION "4" while `semcsv.py` was at "6" (run 20261215-125628-4faab7). The rewritten `cache_fields.py` (in scratch until mended in) prints "OK COLLECTION_FACTS_VERSION '2' -> '3', fields changed; recorded as the new reference" on a bump, exit 0, and FAIL for a second field under "3", exit 1.

Lessons: L-196

### Before editing another role's skill script outside its digest, have main set crew skills --mend ROLE; build in scratch meanwhile

A steward may write a role's `skills/` only while that role is the run's digest target, or its `scripts/` folders under `crew skills --mend <role>`. When a plan item that is not that role's digest changes one of its skill scripts, look in the brief for the digest target or the mend first. If neither names the role, build and test the files in scratch, hand them back with a request to main for the mend (or to copy them), and ask for the mend in the dispatch of such items from then on.

Why: the guard refuses the Write with "not the digest target of this run", and the tested files then wait in scratch for another dispatch; a scratch folder is removed at integration, so they can be lost if the request is missed.

Example: M3-steward-facts-check (run 20261215-125628-4faab7) wrote `cache_fields.py` and its json for builder-data's changing-what-others-read; the Write to `docs/crew/roles/builder-data/skills/changing-what-others-read/scripts/cache_fields.py` was refused, and the run ended with the files in scratch and a request for `crew skills --mend builder-data`.

Lessons: L-197

## Before hand-back

- The scan on the tree: one OK line, exit 0. The scan on the planted file: names the planted line, exit 1. Both quoted in the handoff's checks.
- The scan runs as `python -I <script> --repo <root> [paths...]`, the way `checks/_common.run_steps` calls it, and reads nothing outside `--repo` and the paths it was given.
- A script meant for another role's skill is in the tree, or the handoff names its scratch path and the `--mend` request.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `checks/_common.py` `run_steps`: how a check calls a skill script.
