#!/usr/bin/env python3
"""Finds tk/ttk widget subclasses that assign an attribute or define a method named after a tkinter internal
(L-9). Reads the source with ast; opens no window.

  python shadow_scan.py [--repo <root>] [files ...]     default: every .py under semlab/ui; exit 1 on a finding
"""
import argparse
import ast
import sys
from pathlib import Path

# attributes and methods tkinter's Misc/BaseWidget/ttk.Widget keep for themselves
INTERNAL = {"_options", "_w", "_name", "_last_child_ids", "_tclCommands", "tk", "master", "children", "widgetName",
            "state", "instate", "configure", "config", "cget", "keys", "destroy", "_register", "_bind", "_configure",
            "_root", "_nametowidget", "_report_exception", "_windowingsystem"}
BASES = {"tk", "ttk", "tkinter"}


def is_widget_class(node):
    for b in node.bases:
        if isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name) and b.value.id in BASES:
            return True
    return False


def scan(path):
    found = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for cls in [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and is_widget_class(n)]:
        for node in ast.walk(cls):
            if isinstance(node, ast.FunctionDef) and node in cls.body and node.name in INTERNAL - {"destroy", "configure", "config"}:
                found.append((node.lineno, cls.name, "method", node.name))
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self"
                            and t.attr in INTERNAL):
                        found.append((node.lineno, cls.name, "attribute", t.attr))
    return found


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args(argv)
    root = Path(a.repo)
    files = [Path(f) for f in a.files] or sorted((root / "semlab" / "ui").rglob("*.py"))
    n = 0
    for f in files:
        for line, cls, kind, name in scan(f):
            n += 1
            print("%s:%d: %s sets %s `%s`, a tkinter internal: rename it" % (f, line, cls, kind, name))
    print("%s shadow scan: %d file(s), %d finding(s)" % ("FAIL" if n else "OK", len(files), n))
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
