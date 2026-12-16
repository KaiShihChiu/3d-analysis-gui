#!/usr/bin/env python3
"""Fails when a pickled structure gained or lost a field while its own version stayed the same (L-43, R-22, R-126).

Each cache is a group: the structures it pickles (nested classes included) and the version that names its files.

  LOADER_VERSION            the table cache (semlab/data/cache.py): SemTable and the ColumnRoles it holds
  FACTS_VERSION             a member's facts files (semlab/data/store.py): _MemberFacts, _WholeFacts
  COLLECTION_FACTS_VERSION  a collection's facts file (semlab/data/collfacts.py): CollectionFacts and the
                            DiePitch, PositionGrid, LocationGroup (semlab/data/features.py) it holds
  KEYS_VERSION              a member's keys file (semlab/data/store.py, W3-data-status-time): _MemberKeys
  META_VERSION              a member's meta file (semlab/data/store.py, W5-data-meta-filter): _MemberMeta
  DIES_VERSION              a member's dies file (semlab/data/store.py, W6-data-scope-rows, D-48): _MemberDies

The meta and dies files are `tables/facts/<table key>.meta.pkl` and `.dies.pkl`, named by the table key like
the keys file: the ColumnRoles _MemberMeta keeps as `roles` stays in the LOADER_VERSION group. What these two
groups cannot see: the `counts` _MemberMeta holds and the df _MemberDies holds (which columns, which texts, the
META_KEEP cut); a change there changes the meaning with no field changed, so the version is bumped by hand.

The `roles` both facts hold is a ColumnRoles: it stays in the LOADER_VERSION group, because both facts files
are named by the member's table key, which holds LOADER_VERSION (store.py _whole_facts, _member_summary,
_collection_facts_name), so a LOADER_VERSION bump already sets old facts aside.

The same holds for the SemTable that _MemberKeys keeps as `table` (and the ColumnRoles inside it): it stays in
the LOADER_VERSION group. The keys file is `tables/facts/<table key>.keys.pkl` (store.py _member_keys,
_keep_member_keys), and the table key is cache.table_cache_key, whose text holds LOADER_VERSION; so a field
added to SemTable bumps LOADER_VERSION and the old keys files are no longer found by name. KEYS_VERSION itself
is not in the name: _read_facts compares the pickled `version` with it, and _member_keys builds the file
again when they differ. What this group cannot see: the df _MemberKeys' table holds is cut by _keys_table
(the columns KEY_COLUMNS + SRCROW, the first row of each LOTID, WAFERID, XINDEX, YINDEX, CAREAREA); a change
there changes what the file means with no field changed, so KEYS_VERSION is bumped by hand and the first warm
load over old files stays the proof (R-126).

Fields are read from the source with ast (no import, no pandas): a dataclass's annotated class lines in order, a
plain class's `self.<name> = ...` in __init__ sorted by name. They are compared with cache_fields.json beside this script.

  python cache_fields.py            check; exit 1 when a group's fields changed and its version did not.
                                    A group whose version moved is written as the new reference (fields and
                                    version), so the next change is measured from the bump.
  python cache_fields.py --record   write every group's current fields and version as the reference

Run from the repository root, or pass --repo <root>.
"""
import argparse
import ast
import json
import sys
from pathlib import Path

# version name -> (the file that defines it, {file: [classes]})
GROUPS = {
    "LOADER_VERSION": ("semlab/data/semcsv.py",
                       {"semlab/data/semcsv.py": ["SemTable"], "semlab/data/schema.py": ["ColumnRoles"]}),
    "FACTS_VERSION": ("semlab/data/store.py",
                      {"semlab/data/store.py": ["_MemberFacts", "_WholeFacts"]}),
    "COLLECTION_FACTS_VERSION": ("semlab/data/collfacts.py",
                                 {"semlab/data/collfacts.py": ["CollectionFacts"],
                                  "semlab/data/features.py": ["DiePitch", "PositionGrid", "LocationGroup"]}),
    "KEYS_VERSION": ("semlab/data/store.py",
                     {"semlab/data/store.py": ["_MemberKeys"]}),
    "META_VERSION": ("semlab/data/store.py",
                     {"semlab/data/store.py": ["_MemberMeta"]}),
    "DIES_VERSION": ("semlab/data/store.py",
                     {"semlab/data/store.py": ["_MemberDies"]}),
}
REF = Path(__file__).with_name("cache_fields.json")


def _is_dataclass(node):
    for d in node.decorator_list:
        f = d.func if isinstance(d, ast.Call) else d
        if (isinstance(f, ast.Name) and f.id == "dataclass") or (isinstance(f, ast.Attribute) and f.attr == "dataclass"):
            return True
    return False


def _class_fields(node):
    out = []
    if _is_dataclass(node):
        for s in node.body:
            if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name):
                out.append(s.target.id)
        return out
    for s in node.body:
        if isinstance(s, ast.FunctionDef) and s.name == "__init__":
            for n in ast.walk(s):
                if isinstance(n, ast.Assign):
                    targets = list(n.targets)
                elif isinstance(n, ast.AnnAssign):
                    targets = [n.target]
                else:
                    continue
                flat = []
                while targets:   # `self.a, self.b = ...` (_MemberMeta's groups and counts) names two fields
                    t = targets.pop(0)
                    if isinstance(t, (ast.Tuple, ast.List)):
                        targets = list(t.elts) + targets
                    else:
                        flat.append(t)
                for t in flat:
                    if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self"
                            and t.attr not in out):
                        out.append(t.attr)
    return sorted(out)  # a plain class pickles its __dict__: the order of the lines does not matter


def _version(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def read(root):
    groups = {}
    for vname, (vfile, classes) in GROUPS.items():
        trees, fields = {}, {}
        for rel in list(classes) + [vfile]:
            if rel not in trees:
                trees[rel] = ast.parse((root / rel).read_text(encoding="utf-8"))
        for rel, names in classes.items():
            found = {node.name: node for node in trees[rel].body if isinstance(node, ast.ClassDef)}
            for cls in names:
                fields[cls] = _class_fields(found[cls]) if cls in found else []
        groups[vname] = {"version": _version(trees[vfile], vname), "file": vfile, "fields": fields}
    return groups


def _entry(g):
    return {"version": g["version"], "fields": g["fields"]}


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("--record", action="store_true")
    a = ap.parse_args(argv)
    now = read(Path(a.repo))
    if a.record or not REF.exists():
        REF.write_text(json.dumps({v: _entry(g) for v, g in now.items()}, indent=2) + "\n", encoding="utf-8")
        print("recorded " + "; ".join("%s %r: %s" % (v, g["version"], ", ".join(g["fields"])) for v, g in now.items()))
        return 0
    ref = json.loads(REF.read_text(encoding="utf-8"))
    failed, moved, lines = False, [], []
    for vname, g in now.items():
        old = ref.get(vname)
        if g["version"] is None:
            failed = True
            lines.append("FAIL %s not found in %s" % (vname, g["file"]))
        elif not isinstance(old, dict) or "version" not in old:
            failed = True
            lines.append("FAIL no reference for %s in %s: run cache_fields.py --record" % (vname, REF.name))
        elif g["version"] != old["version"]:
            moved.append(vname)
            lines.append("OK %s %r -> %r%s; recorded as the new reference"
                         % (vname, old["version"], g["version"], "" if g["fields"] == old["fields"] else ", fields changed"))
        elif g["fields"] == old["fields"]:
            lines.append("OK %s %r: fields of %s unchanged" % (vname, g["version"], ", ".join(g["fields"])))
        else:
            failed = True
            for cls in sorted(set(g["fields"]) | set(old["fields"])):
                o, n = old["fields"].get(cls, []), g["fields"].get(cls, [])
                if o != n:
                    lines.append("FAIL %s fields changed (added %s, removed %s) but %s is still %r: bump it in %s"
                                 % (cls, [f for f in n if f not in o], [f for f in o if f not in n],
                                    vname, g["version"], g["file"]))
    if moved and not failed:
        for vname in moved:
            ref[vname] = _entry(now[vname])
        REF.write_text(json.dumps(ref, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
