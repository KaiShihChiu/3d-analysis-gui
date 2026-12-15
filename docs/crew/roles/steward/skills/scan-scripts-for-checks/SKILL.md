---
name: lessons-steward-scan-scripts-for-checks
description: Use when you write a scan under a skill's scripts/ folder or propose one as a step of a role's check, before you cite it in Before hand-back.
---

# scan-scripts-for-checks

A scan that prints OK may simply match nothing, and a scan that reads a fixed list of folders turns another role's check red for code that role does not own. Both look fine on the clean tree; these rules make a scan prove it can fail and keep it inside the files its check names.

## Do first

- Plant the exact offending line from the lesson in a scratch file; the scan must name it (exit 1).
- Run it on the tree too (OK, exit 0) and quote both results in the handoff's checks.
- Take the folders or files to scan as arguments, beside `--repo`; no fixed folder list.

## Rules

### Prove a scan fails on the exact offending line from the lesson, planted in scratch, before citing it

Copy the line that caused the lesson, verbatim from its source handoff, into a small file in the run's scratch folder. Run the scan on the tree (one OK line, exit 0) and on the planted file (the line number named, exit 1), and quote both in the handoff. Only then name the script in a skill's Before hand-back or propose it as a check step.

Why: an OK on the clean tree proves nothing about a scan that matches nothing, and a check step built on it (D-19, D-20) would guard nothing. A lookalike bad line only exercises the patterns the author already had in mind; the lesson's own line is the case the scan exists for.

Example: builder-plot's `text_scan.py` had a prose filter (skip lines without "(" or "=") that hid `return "TkDefaultFont"`, the very line of L-52, until the planted sample held that line. In this digest `rule_text_check.py` was run on a copy whose L-60 Rule read "unclaimed" (FAIL, exit 1) and on the tree (OK, exit 0).

Lessons: L-56, L-59

### Make a scan take the folders it scans as arguments, so one role's check never reads another role's files

A scan's command line is `--repo <root>` plus the folders or files to scan; each role's check passes its own (`_common.run_steps` adds `--repo` and the step's extra arguments). A default list is allowed only when the scan has no arguments and belongs to one role. When a second role wants the same scan, give it arguments rather than copying the script.

Why: a step of a role's check must go red only for that role's files. The groupby scan written for builder-ui always scans `semlab/ui` and `semlab/runtime` (its `FOLDERS`) and takes extra files on top, so as a step of `checks/builder-data.py` (with the semlab/data files as arguments) a bare groupby in the UI would turn builder-data's check red for builder-ui's code.

Example: `groupby_scan.py` got `--only` in the builder-ui digest (run 20261215-033303-c63ebe): bare it still scans semlab/ui and semlab/runtime for builder-ui's check (same output, 39 files), and `--only <files>` scans just the given files or folders. On a scratch repo with a bare groupby in `semlab/ui/bad.py`, the old call with a clean data file gave FAIL, exit 1; `--only <data file>` gave OK, exit 0; `--only semlab/ui` named `bad.py:2`, exit 1.

## Before hand-back

- The scan on the tree: one OK line, exit 0. The scan on the planted file: names the planted line, exit 1. Both quoted in the handoff's checks.
- The scan runs as `python -I <script> --repo <root> [paths...]`, the way `checks/_common.run_steps` calls it, and reads nothing outside `--repo` and the paths it was given.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `checks/_common.py` `run_steps`: how a check calls a skill script.
