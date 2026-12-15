#!/usr/bin/env python3
"""Finds small linear algebra paid once per loop iteration in semlab/ml (L-25, L-37, L-58): a call to
np.linalg.* / scipy.linalg.* or np.dot inside the body of a `for` or `while` loop, or of a comprehension.
Each such call wakes the BLAS thread team or runs a LAPACK setup per candidate, fold or feature; batch the work
(np.linalg on a stacked array once, einsum, one matrix product) or carry rank-one updates instead.

  python loop_linalg_scan.py [--repo <root>] [files ...]   default: semlab/ml/*.py; exit 1 on a finding

A loop that must stay (over a handful of alphas, say) carries `# linalg-ok: <reason>` on the call's line.
Reads the source with ast; imports nothing from semlab.
"""
import argparse
import ast
import sys
from pathlib import Path

LINALG_ROOTS = {("np", "linalg"), ("numpy", "linalg"), ("scipy", "linalg"), ("sla",), ("la",)}
DOT_NAMES = {("np", "dot"), ("numpy", "dot"), ("np", "inner"), ("np", "vdot")}
LOOPS = (ast.For, ast.While, ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)


def _chain(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return tuple(reversed(parts))


def _is_small_linalg(call):
    chain = _chain(call.func)
    if len(chain) >= 2 and (chain[:2] in LINALG_ROOTS or chain[:1] in LINALG_ROOTS):
        return ".".join(chain)
    if chain[:2] in DOT_NAMES:
        return ".".join(chain)
    return None


def scan(path, rel):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    found = []
    tree = ast.parse(text)

    def visit(node, depth):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
                visit(child, 0)          # a function defined in a loop is judged where it is called
                continue
            d = depth + (1 if isinstance(child, LOOPS) else 0)
            if isinstance(child, ast.Call) and depth > 0:
                name = _is_small_linalg(child)
                if name and "linalg-ok" not in lines[child.lineno - 1]:
                    found.append("%s:%d: %s inside a loop: batch it or carry updates (L-25, L-37, L-58)"
                                 % (rel, child.lineno, name))
            visit(child, d)

    visit(tree, 0)
    return found


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    root = Path(a.repo).resolve()
    if a.files:
        files = [(Path(f).resolve(), Path(f).as_posix()) for f in a.files]
    else:
        files = [(p, p.relative_to(root).as_posix()) for p in sorted((root / "semlab" / "ml").glob("*.py"))]
    found = []
    for path, rel in files:
        found += scan(path, rel)
    for line in found:
        print(line)
    if found:
        print("FAIL loop linalg scan: %d file(s), %d finding(s)" % (len(files), len(found)))
        return 1
    print("OK loop linalg scan: %d file(s), no linalg or dot call inside a loop" % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
