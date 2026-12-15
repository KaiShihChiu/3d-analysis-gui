"""Check that the lesson archive and the rule index agree.

Usage: python rule_text_check.py [--repo ROOT] [--archive docs/lessons.md] [--index lessons.md] [--add-file DRAFT ...]

Reports, one line each:
- a lesson the index lists under R-n whose archive `- Rule:` line is not R-n's exact text
  (L-60: `--claim` writes only the index; L-31: one changed character makes a second rule);
- with --add-file: a draft lesson whose `- What:` is 400 characters or longer (L-30: `--add` cuts it at maxWhat).
Archived Whats that already carry a "[cut here" marker are named in a note line, not failed.
Exit 0 with one OK line when there is nothing, exit 1 otherwise.
"""
import argparse
import re
import sys
from pathlib import Path

MAX_WHAT = 400


def read_archive(path):
    lessons = {}
    cur = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^## (L-\d+)\b", line)
        if m:
            cur = lessons.setdefault(m.group(1), {})
            continue
        if cur is None:
            continue
        for key in ("What", "Rule"):
            prefix = f"- {key}: "
            if line.startswith(prefix) and key not in cur:
                cur[key] = line[len(prefix):].strip()
    return lessons


def read_index(path):
    rules = {}
    cur = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^## (R-\d+): (.*)$", line)
        if m:
            cur = (m.group(1), m.group(2).strip())
            continue
        if cur and line.startswith("- Archive: "):
            ids = [s.strip() for s in line[len("- Archive: "):].split(",") if s.strip()]
            rules[cur] = ids
            cur = None
    return rules


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--archive", default="docs/lessons.md")
    ap.add_argument("--index", default="lessons.md")
    ap.add_argument("--add-file", action="append",
                    help="a draft file for distill-runner.py --add; its What lines are held to the limit")
    a = ap.parse_args(argv)
    root = Path(a.repo)
    lessons = read_archive(root / a.archive)
    rules = read_index(root / a.index)
    findings = []
    for (rid, text), ids in rules.items():
        for lid in ids:
            got = lessons.get(lid, {}).get("Rule")
            if got is None:
                findings.append(f"{lid}: listed under {rid} but not in the archive")
            elif got != text:
                findings.append(f"{lid}: archive Rule {got[:60]!r} is not {rid}'s text {text[:60]!r}")
    cut = [lid for lid, f in lessons.items() if "[cut here" in f.get("What", "")]
    if cut:
        print(f"note: {len(cut)} archived What(s) were cut at maxWhat: {', '.join(cut)}")
    for draft in a.add_file or []:
        text = Path(draft).read_text(encoding="utf-8")
        title = None
        for n, line in enumerate(text.splitlines(), 1):
            if line.startswith("## "):
                title = line[3:].strip()
            elif line.startswith("- What: "):
                what = line[len("- What: "):].strip()
                if len(what) >= MAX_WHAT:
                    findings.append(f"{draft}:{n} ({title}): What is {len(what)} characters (limit {MAX_WHAT}); move the numbers to Why")
    if findings:
        for f in findings:
            print("FAIL " + f)
        return 1
    drafts = f", draft Whats under {MAX_WHAT}" if a.add_file else ""
    print(f"OK rule texts: {sum(len(v) for v in rules.values())} claimed lesson(s) match their rule{drafts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
