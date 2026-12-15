#!/usr/bin/env python3
"""Fails when a pickled result gained or lost a field while LOADER_VERSION stayed the same (L-43).

The table cache (semlab/data/cache.py) pickles SemTable, which holds a ColumnRoles. This reads both classes'
fields and LOADER_VERSION from the source with ast (no import, no pandas) and compares them with
cache_fields.json beside this script.

  python cache_fields.py            check; exit 1 when the fields changed and the version did not
  python cache_fields.py --record   write the current fields and version as the new reference (after a bump)

Run from the repository root, or pass --repo <root>.
"""
import argparse
import ast
import json
import sys
from pathlib import Path

CLASSES = {"semlab/data/semcsv.py": ["SemTable"], "semlab/data/schema.py": ["ColumnRoles"]}
REF = Path(__file__).with_name("cache_fields.json")


def read(root: Path):
    fields, version = {}, None
    for rel, names in CLASSES.items():
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name in names:
                fields[node.name] = [s.target.id for s in node.body
                                     if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name)]
            if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "LOADER_VERSION"
                                                     for t in node.targets)):
                version = ast.literal_eval(node.value)
    return {"LOADER_VERSION": version, "fields": fields}


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    now = read(Path(a.repo))
    if a.record or not REF.exists():
        REF.write_text(json.dumps(now, indent=2) + "\n", encoding="utf-8")
        print("recorded LOADER_VERSION %r and the fields of %s" % (now["LOADER_VERSION"], ", ".join(now["fields"])))
        return 0
    ref = json.loads(REF.read_text(encoding="utf-8"))
    if now["fields"] == ref["fields"]:
        print("OK cache fields unchanged (LOADER_VERSION %r)" % now["LOADER_VERSION"])
        return 0
    if now["LOADER_VERSION"] == ref["LOADER_VERSION"]:
        for cls in sorted(set(now["fields"]) | set(ref["fields"])):
            old, new = ref["fields"].get(cls, []), now["fields"].get(cls, [])
            if old != new:
                print("FAIL %s fields %s -> %s but LOADER_VERSION is still %r: bump it in semlab/data/semcsv.py"
                      % (cls, old, new, now["LOADER_VERSION"]))
        return 1
    print("OK fields changed and LOADER_VERSION %r -> %r; run with --record to keep the new reference"
          % (ref["LOADER_VERSION"], now["LOADER_VERSION"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
