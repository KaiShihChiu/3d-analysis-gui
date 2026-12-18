"""The data and core packages import without tkinter, and the whole package imports without numpy:
reading still works then, and a computation says in the user's words what it needs."""
import os
import subprocess
import sys
import unittest

from app.data import store

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PACKAGE = store.__name__.split(".")[0]

NO_NUMPY = """
import sys

class NoNumpy(object):
    def find_spec(self, name, path=None, target=None):
        if name == "numpy" or name.startswith("numpy."):
            raise ImportError("numpy is not installed (this test hides it)")
        return None

sys.meta_path.insert(0, NoNumpy())
"""


def run(code):
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, env=env, timeout=120,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return done.returncode, done.stdout


class ImportsTest(unittest.TestCase):
    def test_data_and_core_import_without_tkinter(self):
        code = ("import sys\n"
                "import {p}.errors, {p}.data.scan, {p}.data.table, {p}.data.store\n"
                "import {p}.core.summary, {p}.core.fit\n"
                "bad = sorted(m for m in sys.modules if m == 'tkinter' or m.startswith(('tkinter.', '_tkinter', 'tkkit')))\n"
                "print('LOADED', bad)\n").format(p=PACKAGE)
        status, out = run(code)
        self.assertEqual(status, 0, out)
        self.assertIn("LOADED []", out)

    def test_the_package_imports_nothing_heavy(self):
        code = ("import sys\n"
                "import {p}\n"
                "print('TITLE', bool({p}.APP_TITLE))\n"
                "print('HEAVY', sorted(m for m in sys.modules if m in ('numpy', 'tkinter', 'PIL')))\n").format(p=PACKAGE)
        status, out = run(code)
        self.assertEqual(status, 0, out)
        self.assertIn("TITLE True", out)
        self.assertIn("HEAVY []", out)

    def test_every_module_imports_without_numpy_and_reading_still_works(self):
        code = NO_NUMPY + (
            "import os, pkgutil, importlib\n"
            "import {p}\n"
            "names = sorted(m.name for m in pkgutil.walk_packages({p}.__path__, '{p}.'))\n"
            "for name in names:\n"
            "    if not name.endswith('.__main__'):\n"
            "        importlib.import_module(name)\n"
            "print('MODULES', len(names))\n"
            "from {p}.data.store import load_folder\n"
            "from {p}.errors import UserError\n"
            "from {p}.core import summary, fit\n"
            "s = load_folder(os.environ['EXAMPLE_FOLDER'])\n"
            "print('ROWS', s.n_rows())\n"
            "print('PAGE', len(s.page(s.groups()[0], 0, 5)))\n"
            "for what, call in (('summary', lambda: summary.summarise_values([1.0, 2.0])),\n"
            "                   ('fit', lambda: fit.fit([], 'target', ['f01']))):\n"
            "    try:\n"
            "        call()\n"
            "        print('NO ERROR', what)\n"
            "    except UserError as exc:\n"
            "        print('USER ERROR', what, 'numpy' in exc.what, bool(exc.do))\n"
            "print('NUMPY', 'numpy' in sys.modules)\n").format(p=PACKAGE)
        from tests.data import fixtures
        os.environ["EXAMPLE_FOLDER"] = os.path.join(fixtures.dataset("small"), "groups")
        try:
            status, out = run(code)
        finally:
            del os.environ["EXAMPLE_FOLDER"]
        self.assertEqual(status, 0, out)
        self.assertIn("ROWS %d" % fixtures.truth("small")["totals"]["rows"], out)
        self.assertIn("PAGE 5", out)
        self.assertIn("USER ERROR summary True True", out)
        self.assertIn("USER ERROR fit True True", out)
        self.assertIn("NUMPY False", out)
        self.assertNotIn("NO ERROR", out)


if __name__ == "__main__":
    unittest.main()
