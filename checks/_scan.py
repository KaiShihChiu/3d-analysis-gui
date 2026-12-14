"""Static scan, run with the project's Python 3.8 so that a file with newer syntax fails to parse.

usage: _scan.py [--no-tk DIR]... DIR [DIR...]

Fails when a file does not parse as Python 3.8, imports a third-party package other than the five the
owner allows, or (under a --no-tk folder) imports tkinter: the data and model layers must stay usable
from a worker process that has no display.
"""
import ast
import importlib.util
import os
import sys

ALLOWED_THIRD_PARTY = {"numpy", "pandas", "scipy", "sklearn", "PIL"}
LOCAL = {"semlab", "tests", "tools", "checks"}


def is_stdlib(name):
    if name in sys.builtin_module_names:
        return True
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError, AttributeError):
        return False
    if spec is None:
        return False
    origin = (spec.origin or "").replace("\\", "/").lower()
    if origin in ("built-in", "frozen"):
        return True
    return "site-packages" not in origin and origin != ""


def imports_of(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                yield node.lineno, node.module.split(".")[0]


def main(argv):
    no_tk, dirs = [], []
    it = iter(argv)
    for a in it:
        if a == "--no-tk":
            no_tk.append(os.path.normpath(next(it)))
        else:
            dirs.append(a)
    problems, count = [], 0
    for d in dirs:
        for folder, sub, files in os.walk(d):
            sub[:] = [s for s in sub if s != "__pycache__"]
            for f in files:
                if not f.endswith(".py"):
                    continue
                path = os.path.join(folder, f)
                count += 1
                try:
                    with open(path, "r", encoding="utf-8") as fh:
                        tree = ast.parse(fh.read(), filename=path)
                except (SyntaxError, UnicodeDecodeError) as e:
                    problems.append("%s: does not parse as Python 3.8 UTF-8: %s" % (path, e))
                    continue
                in_no_tk = any(os.path.normpath(path).startswith(n + os.sep) for n in no_tk)
                for line, name in imports_of(tree):
                    if name in ("tkinter", "_tkinter") and in_no_tk:
                        problems.append("%s:%d: imports tkinter in a layer that must not" % (path, line))
                    if name in ALLOWED_THIRD_PARTY or name in LOCAL:
                        continue
                    if not is_stdlib(name):
                        problems.append("%s:%d: imports `%s`, which is not allowed "
                                        "(standard library, numpy, pandas, scipy, sklearn, PIL only)" % (path, line, name))
    print("scanned %d file(s) with Python %s" % (count, sys.version.split()[0]))
    for p in problems:
        print("  " + p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
