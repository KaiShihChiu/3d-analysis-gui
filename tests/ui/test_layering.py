"""Import rules of the area, read from the source (no import needed).

- semlab/runtime imports no tkinter and nothing of semlab.ui, semlab.data, semlab.ml, semlab.plot.
- semlab/ui imports semlab.data, semlab.ml, semlab.plot, pandas, scipy, sklearn and numpy only inside
  functions, never at module level: the window must be on screen before they load.
"""
import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def py_files(rel):
    for folder, dirs, files in os.walk(os.path.join(ROOT, rel)):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.endswith(".py"):
                yield os.path.join(folder, f)


def module_level_imports(tree):
    """Imports executed when the module is imported: everything outside function bodies."""
    out = []

    def visit(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue
            if isinstance(child, ast.Import):
                out.extend((child.lineno, a.name) for a in child.names)
            elif isinstance(child, ast.ImportFrom) and child.level == 0 and child.module:
                out.append((child.lineno, child.module))
            visit(child)
    visit(tree)
    return out


def all_imports(tree):
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out.extend((node.lineno, a.name) for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.append((node.lineno, node.module))
    return out


class LayeringTest(unittest.TestCase):
    def test_runtime_imports(self):
        bad = []
        for path in py_files("semlab/runtime"):
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for line, name in all_imports(tree):
                top = name.split(".")
                if top[0] in ("tkinter", "_tkinter") or (top[0] == "semlab" and len(top) > 1
                                                         and top[1] in ("ui", "data", "ml", "plot")):
                    bad.append("%s:%d %s" % (path, line, name))
        self.assertEqual(bad, [])

    def test_ui_has_no_heavy_module_level_imports(self):
        heavy = ("pandas", "scipy", "sklearn", "numpy")
        later = ("semlab.data", "semlab.ml", "semlab.plot")
        bad = []
        for path in py_files("semlab/ui"):
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for line, name in module_level_imports(tree):
                if name.split(".")[0] in heavy or any(name == m or name.startswith(m + ".") for m in later):
                    bad.append("%s:%d %s" % (path, line, name))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
