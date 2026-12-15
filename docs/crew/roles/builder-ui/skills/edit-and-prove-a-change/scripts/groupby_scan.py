#!/usr/bin/env python3
"""Scans semlab/ui (and any extra files given) for a pandas groupby without an explicit `observed=` (L-89).

A collection frame has categorical LOTID / WAFERID; under the target's pandas 2.0.3 (`.venv`) a groupby on
categorical keys without `observed=True` returns every product of the categories, so phantom wafers and empty dies
appear in charts while pandas 3 under `py -3.12` hides it. Write `observed=True` (or `observed=False` on purpose);
a line that must stay as it is carries `# observed-ok: <reason>`. Opens no window and imports nothing from semlab.

  python groupby_scan.py [--repo <root>] [extra.py ...]            semlab/ui, semlab/runtime and the extras
  python groupby_scan.py [--repo <root>] --only <file|folder> ...  just the paths given (another role's check)
exit 1 when a call is found. builder-ui's check runs the first form; builder-data's and builder-ml's checks run
the second with their own files, so a groupby in the UI never turns their checks red (and the reverse).
"""
import argparse
import ast
import sys
from pathlib import Path

FOLDERS = ("semlab/ui", "semlab/runtime")


def scan_file(path, rel):
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return ["%s:%s: does not parse: %s" % (rel, exc.lineno, exc.msg)]
    lines = text.splitlines()
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "groupby"):
            continue
        if any(k.arg == "observed" for k in node.keywords):
            continue
        end = getattr(node, "end_lineno", node.lineno) or node.lineno
        span = lines[node.lineno - 1:end]
        if any("observed-ok" in s for s in span):
            continue
        found.append("%s:%d: groupby without observed=: %s" % (rel, node.lineno, lines[node.lineno - 1].strip()[:100]))
    return found


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--only", action="store_true",
                    help="scan only the files and folders given, not semlab/ui and semlab/runtime")
    ap.add_argument("extra", nargs="*")
    a = ap.parse_args(argv)
    root = Path(a.repo).resolve()
    if a.only and not a.extra:
        print("FAIL groupby scan: --only needs the files or folders to scan")
        return 2
    files = []
    if not a.only:
        for folder in FOLDERS:
            files += sorted((root / folder).rglob("*.py"))
    for p in a.extra:
        path = Path(p)
        if not path.is_absolute():
            path = root / path
        path = path.resolve()
        files += sorted(path.rglob("*.py")) if path.is_dir() else [path]
    found = []
    for f in files:
        try:
            rel = f.relative_to(root).as_posix()
        except ValueError:
            rel = str(f)
        found += scan_file(f, rel)
    for line in found:
        print(line)
    print("%s groupby scan: %d file(s), %d finding(s)" % ("FAIL" if found else "OK", len(files), len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
