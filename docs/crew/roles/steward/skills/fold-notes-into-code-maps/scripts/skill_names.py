"""Check the code names a lesson skill states against the code (R-131; lessons L-151, L-180).

Two checks over the SKILL.md files given:

- MISS: a backticked code name the skill states that no file under the code folders holds (L-151: a lesson's
  proposal, `report_callback_exception`, written up as if it were code).
- STALE: a line that claims a name is absent ("no `X` is set", "`X` is not set", "`X` ... not ... yet",
  "`X` does not record", "`X` is gone") while the code holds X (L-180: the skill kept saying "no `report_callback_exception` is set" after
  E-215 had set it).

A code name is a backticked identifier with an underscore, a capital letter or a dot (`LOADER_VERSION`,
`App.errors`, `run_steps()`); plain words (`keep`, `always`) and file names (`app.py`) are not checked. Lines
starting with "Why:" or "Example:" are history and are not read for STALE claims. A name that is right to miss
(a pandas name, a planned name) is passed with --known.

Usage: python -I skill_names.py --repo <root> --skills <SKILL.md or folder>... --code <folder>... [--known a,b]
Prints one line per finding and "OK names: ..." or "FAIL names: ..."; exit 1 on any MISS or STALE.
Stdlib only. The --code folders must lie inside --repo ("FAIL names: ... is outside --repo", also for a folder
on another drive, E-300); a --skills file or folder may lie anywhere, so a planted case can stay in scratch.
It reads nothing but --repo's code folders and the --skills paths it was given.
"""
import argparse
import os
import re
import sys

NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*(?:\(\))?$")
TICK = re.compile(r"`([^`\n]+)`")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
FILE_EXT = (".py", ".md", ".json", ".csv", ".txt", ".yaml", ".yml", ".sh", ".ps1", ".log", ".png", ".toml", ".ini")
# each pattern captures the one name the claim says is absent (not every name on the line)
ABSENT = [
    re.compile(r"\bno\s+`([^`\n]+)`\s+(?:is|was|are|exists?|yet)\b"),
    re.compile(r"`([^`\n]+)`\s+(?:is|was)\s+not\s+(?:set|defined|called|there)\b"),
    re.compile(r"`([^`\n]+)`[^`.;\n]{0,40}\bnot\b[^.;\n]{0,40}\byet\b"),
    re.compile(r"`([^`\n]+)`\s+does\s+not\s+record\b"),
    re.compile(r"`([^`\n]+)`\s+is\s+gone\b"),
]
HISTORY = ("why:", "example:")
CODE_EXT = (".py", ".pyw", ".cfg", ".toml", ".ini", ".json")


def is_code_name(tok):
    tok = tok.strip()
    if not NAME.match(tok) or tok.lower().endswith(FILE_EXT):
        return False
    bare = tok[:-2] if tok.endswith("()") else tok
    if len(bare) < 2:  # a placeholder such as `X` in a rule's wording
        return False
    return "_" in bare or "." in bare or any(c.isupper() for c in bare)


def last_part(tok):
    bare = tok[:-2] if tok.endswith("()") else tok
    return bare.split(".")[-1]


def _under(path, root):
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # another drive (Windows): commonpath raises instead of answering
        return False


def inside(root, rel, anywhere=False):
    path = os.path.realpath(os.path.join(root, rel))
    if not anywhere and not _under(path, root):
        sys.exit("FAIL names: %s is outside --repo" % rel)
    return path


def shown(path, root):
    """`path` relative to --repo when it is under it, else as given (a scratch file, another drive)."""
    return os.path.relpath(path, root).replace(os.sep, "/") if _under(path, root) else path.replace(os.sep, "/")


def skill_files(root, items):
    out = []
    for rel in items:
        p = inside(root, rel, anywhere=True)
        if os.path.isfile(p):
            out.append(p)
        elif os.path.isdir(p):
            for d, _, fs in os.walk(p):
                out.extend(os.path.join(d, f) for f in fs if f == "SKILL.md")
        else:
            sys.exit("FAIL names: no such file or folder %s" % rel)
    return sorted(out)


def code_index(root, items):
    """Map each identifier in the code folders to the first file (relative) that holds it."""
    where = {}
    for rel in items:
        p = inside(root, rel)
        walk = [(os.path.dirname(p), [], [os.path.basename(p)])] if os.path.isfile(p) else os.walk(p)
        for d, dirs, fs in walk:
            dirs[:] = [x for x in dirs if x not in ("__pycache__", ".git", ".venv", "node_modules")]
            for f in fs:
                if not f.endswith(CODE_EXT):
                    continue
                fp = os.path.join(d, f)
                try:
                    text = open(fp, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                r = os.path.relpath(fp, root).replace(os.sep, "/")
                # a module is named by its file stem (`test_timing`, `tests.e2e.test_d_alignment`)
                for w in set(WORD.findall(text)) | {os.path.splitext(f)[0]}:
                    where.setdefault(w, r)
    return where


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--skills", nargs="+", required=True)
    ap.add_argument("--code", nargs="+", required=True)
    ap.add_argument("--known", default="", help="names that are right to miss, with commas")
    a = ap.parse_args()
    root = os.path.realpath(a.repo)
    known = {x.strip() for x in a.known.split(",") if x.strip()}
    where = code_index(root, a.code)
    misses, stale, checked = [], [], set()
    for sk in skill_files(root, a.skills):
        rel = shown(sk, root)
        for n, line in enumerate(open(sk, encoding="utf-8", errors="replace").read().splitlines(), 1):
            names = [t.strip() for t in TICK.findall(line) if is_code_name(t)]
            for t in names:
                checked.add(t)
                if t in known or last_part(t) in known:
                    continue
                if last_part(t) not in where:
                    misses.append("MISS %s:%d `%s` is in no file under %s" % (rel, n, t, " ".join(a.code)))
            head = line.lstrip("-* ").lower()
            if head.startswith(HISTORY):
                continue
            claimed = []
            for p in ABSENT:
                claimed.extend(t.strip() for t in p.findall(line) if is_code_name(t))
            for t in dict.fromkeys(claimed):
                if t in known or last_part(t) in known:
                    continue
                if last_part(t) in where:
                    stale.append("STALE %s:%d says `%s` is absent, but %s holds it: %s"
                                 % (rel, n, t, where[last_part(t)], line.strip()[:160]))
    for x in misses + stale:
        print(x)
    word = "FAIL" if misses or stale else "OK"
    print("%s names: %d code name(s) checked, %d miss(es), %d stale absence claim(s)"
          % (word, len(checked), len(misses), len(stale)))
    return 1 if misses or stale else 0


if __name__ == "__main__":
    sys.exit(main())
