"""scripts/scaffold.py: a project made from the template imports under its new package name, keeps
the kit as it is, carries the checks, leaves out what belongs to a run, and is refused where it
would write over somebody's files or hide a module of Python.

scaffold.py lives in the skill, two folders above the template. In a project made from the
template it is not there, and these tests skip.
"""
import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tkkit.testing import watch

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(KIT)), "scripts", "scaffold.py")
HAVE = os.path.isfile(SCRIPT)
WHY = "scaffold.py is part of the skill, not of a project made from it"

if HAVE:
    _spec = importlib.util.spec_from_file_location("tkkit_scaffold_under_test", SCRIPT)
    scaffold = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(scaffold)

TEMPLATE = {
    "app/__init__.py": 'APP_TITLE = "Example"\n',
    "app/__main__.py": "from app.ui import main\n\nif __name__ == \"__main__\":\n    print(main.run())\n",
    "app/ui/__init__.py": "",
    "app/ui/main.py": "import app\nfrom app.core import calc\n\n\ndef run():\n"
                      "    return \"%s: %d\" % (app.APP_TITLE, calc.double(21))\n",
    "app/core/__init__.py": "",
    "app/core/calc.py": "def double(x):\n    return x * 2\n",
    "tkkit/__init__.py": '"""The kit."""\n',
    "tkkit/note.py": 'EXAMPLE = "app"      # the kit never names the product\nimport_line = "from app.ui import main"\n',
    "tests/__init__.py": "",
    "tests/kit/__init__.py": "",
    "tests/kit/test_kit.py": 'NAME = "app"\n',
    "tests/ui/__init__.py": "",
    "tests/ui/test_app.py": "import unittest\n\nfrom app.ui import main\nimport app.core.calc as calc\n\n"
                            "MODULE = \"app.ui.main\"\nPACKAGE = 'app'\napple = 'an apple, not the app'\n\n\n"
                            "class T(unittest.TestCase):\n    def test_run(self):\n"
                            "        self.assertEqual(calc.double(2), 4)\n",
    "tools/walk/steps.py": "from app.ui import main  # the product's window\n",
    "checks/check.py": "# the check\n",
    "checks/data.py": "# the data part's check\n",
    "docs/requirements.md": "Run `python -m app`. The window is built in app/ui/main.py; see also\n"
                            "webapp/ui/readme.md and the application's notes.\n",
    "logo.bin": b"\x00\x01\xff\xfe binary, copied as it is",
    # what belongs to a run, not to a project
    "app/__pycache__/main.cpython-38.pyc": b"\x00",
    "report/index.html": "<html>",
    "sample_data/truth.json": "{}",
    ".budget_history.json": "{}",
    ".check.lock/1.json": "{}",
}


def write_tree(root, files):
    for rel, content in files.items():
        path = os.path.join(root, *rel.split("/"))
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        with open(path, "wb") as fh:
            fh.write(content if isinstance(content, bytes) else content.encode("utf-8"))


def read(root, rel):
    with open(os.path.join(root, *rel.split("/")), "rb") as fh:
        return fh.read().decode("utf-8")


def files_of(root):
    found = []
    for where, _, names in os.walk(root):
        for name in names:
            found.append(os.path.relpath(os.path.join(where, name), root).replace(os.sep, "/"))
    return sorted(found)


@unittest.skipUnless(HAVE, WHY)
class ScaffoldCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tkkit-scaffold-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.source = os.path.join(self.tmp, "template")
        write_tree(self.source, TEMPLATE)
        self.target = os.path.join(self.tmp, "new project")
        self.said = []

    def make(self, name="shop", title="Shop Floor", **kw):
        return scaffold.scaffold(self.target, name, title, source=self.source, say=self.said.append, **kw)

    def python(self, *args):
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        return subprocess.run([sys.executable, "-B"] + list(args), cwd=self.target, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                              errors="replace", creationflags=watch.CREATE_NO_WINDOW, timeout=60)


class CopyTest(ScaffoldCase):
    def test_the_copy_imports_and_runs_under_its_new_name(self):
        got = self.make()
        self.assertEqual(got["package"], True)
        done = self.python("-c", "import shop, shop.ui.main as m; print(m.run())")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "Shop Floor: 42"), done.stdout)
        done = self.python("-m", "shop")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "Shop Floor: 42"), done.stdout)
        done = self.python("-m", "unittest", "tests.ui.test_app")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.target, "app")), "the example's folder is renamed")

    def test_every_name_of_the_example_outside_the_kit_is_rewritten(self):
        self.make()
        test = read(self.target, "tests/ui/test_app.py")
        self.assertIn("from shop.ui import main\n", test)
        self.assertIn("import shop.core.calc as calc\n", test)
        self.assertIn('MODULE = "shop.ui.main"', test)
        self.assertIn("PACKAGE = 'shop'", test)
        self.assertIn("apple = 'an apple, not the app'", test, "a word that only contains the name stays")
        self.assertEqual(read(self.target, "tools/walk/steps.py"), "from shop.ui import main  # the product's window\n")
        doc = read(self.target, "docs/requirements.md")
        self.assertIn("`python -m shop`", doc)
        self.assertIn("built in shop/ui/main.py", doc)
        self.assertIn("webapp/ui/readme.md and the application's notes", doc)
        self.assertEqual(read(self.target, "shop/__init__.py"), 'APP_TITLE = "Shop Floor"\n')
        for rel in files_of(self.target):
            if rel.endswith(".py") and not rel.startswith(("tkkit/", "tests/kit/")):
                text = read(self.target, rel)
                self.assertNotRegex(text, r"(?m)^\s*(from|import)\s+app\b", rel)

    def test_the_kit_and_binary_files_are_copied_as_they_are(self):
        got = self.make()
        for rel in ("tkkit/note.py", "tkkit/__init__.py", "tests/kit/test_kit.py", "checks/check.py",
                    "checks/data.py", "logo.bin"):
            with open(os.path.join(self.source, *rel.split("/")), "rb") as a:
                with open(os.path.join(self.target, *rel.split("/")), "rb") as b:
                    self.assertEqual(a.read(), b.read(), rel)
        self.assertEqual(got["renamed"], 6, "the six files outside the kit that name the example")

    def test_what_belongs_to_a_run_is_left_out(self):
        got = self.make()
        copied = files_of(self.target)
        for rel in copied:
            self.assertNotIn("__pycache__", rel)
        for gone in ("report/index.html", "sample_data/truth.json", ".budget_history.json", ".check.lock/1.json"):
            self.assertNotIn(gone, copied)
        ignore = read(self.target, ".gitignore").split()
        for line in ("__pycache__/", "report/", "sample_data/", ".budget_history.json", ".check.lock/"):
            self.assertIn(line, ignore)
        self.assertEqual(got["files"], len(copied))
        self.assertEqual(len(copied), len([f for f in TEMPLATE if not f.startswith(
            ("report/", "sample_data/", ".budget", ".check.lock/")) and "__pycache__" not in f]) + 1)
        self.assertIn("package shop", self.said[0])

    def test_a_title_is_a_valid_string_whatever_it_holds(self):
        self.make(title='The "Shop" — café \\ floor')
        done = self.python("-c", "import shop, sys; sys.stdout.buffer.write(shop.APP_TITLE.encode('utf-8'))")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(done.stdout, u'The "Shop" — café \\ floor')

    def test_a_file_where_the_name_is_package_and_variable_is_named(self):
        write_tree(self.source, {"tools/both.py": "import app\n\n\ndef f(app):\n    return app.title\n"})
        got = self.make()
        self.assertEqual(got["unsure"], [os.path.join("tools", "both.py")])
        self.assertEqual(read(self.target, "tools/both.py"), "import shop\n\n\ndef f(app):\n    return app.title\n")
        self.assertEqual(len(self.said), 2)
        self.assertIn("look at %s" % os.path.join("tools", "both.py"), self.said[1])

    def test_a_template_without_the_example_is_copied_and_says_so(self):
        shutil.rmtree(os.path.join(self.source, "app"))
        os.remove(os.path.join(self.source, "tests", "ui", "test_app.py"))
        got = self.make()
        self.assertEqual((got["package"], got["renamed"]), (False, 0))
        self.assertIn("nothing was renamed", self.said[0])
        self.assertTrue(os.path.isfile(os.path.join(self.target, "checks", "check.py")))


class RefuseTest(ScaffoldCase):
    def test_a_target_that_is_not_empty_is_refused_and_untouched(self):
        os.makedirs(self.target)
        mine = os.path.join(self.target, "notes.txt")
        with open(mine, "w") as fh:
            fh.write("mine")
        with self.assertRaises(FileExistsError) as caught:
            self.make()
        self.assertIn("is not empty", str(caught.exception))
        self.assertEqual(files_of(self.target), ["notes.txt"])
        self.make(force=True)
        self.assertEqual(read(self.target, "notes.txt"), "mine")
        self.assertTrue(os.path.isfile(os.path.join(self.target, "shop", "__init__.py")))

    def test_an_empty_target_and_a_new_one_are_fine_and_a_file_is_not(self):
        os.makedirs(self.target)
        self.make()
        self.assertTrue(os.path.isdir(os.path.join(self.target, "shop")))
        path = os.path.join(self.tmp, "a file")
        open(path, "w").close()
        with self.assertRaises(FileExistsError):
            scaffold.scaffold(path, "shop", source=self.source, say=self.said.append)

    def test_names_that_cannot_be_a_package(self):
        for name, why in (("My-App", "identifier"), ("1shop", "identifier"), ("class", "identifier"),
                          ("Shop", "lower case"), ("tkkit", "folder of the template"),
                          ("tests", "folder of the template"), ("checks", "folder of the template"),
                          ("json", "would hide a module"), ("tkinter", "would hide a module"),
                          ("sys", "would hide a module")):
            with self.subTest(name=name):
                self.assertIn(why, scaffold.check_name(name) or "")
                with self.assertRaises(ValueError):
                    self.make(name=name)
        self.assertFalse(os.path.exists(self.target), "a refused name writes nothing")
        for name in ("shop", "my_shop", "labtool2", "app"):
            self.assertIsNone(scaffold.check_name(name), name)

    def test_no_template_is_said(self):
        with self.assertRaises(FileNotFoundError):
            scaffold.scaffold(self.target, "shop", source=os.path.join(self.tmp, "nowhere"), say=self.said.append)


class RenameTest(unittest.TestCase):
    @unittest.skipUnless(HAVE, WHY)
    def test_what_is_rewritten_and_what_is_not(self):
        cases = [
            ("from app.ui import tabs\n", "from shop.ui import tabs\n"),
            ("    from app import theme\n", "    from shop import theme\n"),
            ("import app\n", "import shop\n"),
            ("import app.core.calc as calc\n", "import shop.core.calc as calc\n"),
            ("import app  # the product\n", "import shop  # the product\n"),
            ("import apple\nfrom apply import x\n", "import apple\nfrom apply import x\n"),
            ("from tkkit import app_shell\n", "from tkkit import app_shell\n"),
            ('run("app.ui.tabs")\n', 'run("shop.ui.tabs")\n'),
            ("PRODUCT = ['app', 'tkkit']\n", "PRODUCT = ['shop', 'tkkit']\n"),
            ('"an app that grows"\n', '"an app that grows"\n'),
            ("python -m app --demo\n", "python -m shop --demo\n"),
            ("see app/ui/tabs/data.py and app/core/\n", "see shop/ui/tabs/data.py and shop/core/\n"),
            ("webapp/ui/x.py, my.app/ui, x.app.y\n", "webapp/ui/x.py, my.app/ui, x.app.y\n"),
            ("the application is an app\n", "the application is an app\n"),
        ]
        for before, after in cases:
            with self.subTest(text=before):
                self.assertEqual(scaffold.rename_in_text(before, "shop"), after)
        self.assertEqual(scaffold.rename_in_text('APP_TITLE = "Example"\nX = 1\n', "shop", "My Shop"),
                         'APP_TITLE = "My Shop"\nX = 1\n')
        self.assertEqual(scaffold.rename_in_text('APP_TITLE = "Example"\n', "shop"), 'APP_TITLE = "Example"\n')

    @unittest.skipUnless(HAVE, WHY)
    def test_a_file_name_is_not_the_package(self):
        same = ['open("app.py")\n', "scan(body, 'app.py')\n", 'NAMES = ["app.pyw", "app.json", "app.md"]\n',
                'LOG, DATA, ICON = "app.log", "app.csv", "app.ico"\n', "see app.py and tools/app.py\n",
                'ENTRY = "app.ui.app.py"\n']
        for text in same:
            with self.subTest(text=text):
                self.assertEqual(scaffold.rename_in_text(text, "shop"), text)
                self.assertEqual(scaffold.rename_in_text(text, "shop", python=True), text)
        cases = [('MODULES = ["app.ui.app", "app.core", "app"]\n', 'MODULES = ["shop.ui.app", "shop.core", "shop"]\n'),
                 ("the window is built in app/ui/app.py\n", "the window is built in shop/ui/app.py\n"),
                 ('run("app.py", "app.ui")\n', 'run("app.py", "shop.ui")\n')]
        for before, after in cases:
            with self.subTest(text=before):
                self.assertEqual(scaffold.rename_in_text(before, "shop"), after)

    @unittest.skipUnless(HAVE, WHY)
    def test_an_import_shown_in_a_docstring_a_comment_or_a_text_is_the_package(self):
        cases = [
            ('"""Start it with: import app; then app.main()."""\n',
             '"""Start it with: import shop; then shop.main()."""\n'),
            ("# first: import app\n", "# first: import shop\n"),
            ("x = 1  # as in: from app.ui import main\n", "x = 1  # as in: from shop.ui import main\n"),
            ('def f():\n    """Example:\n\n        >>> import app.core.calc as calc\n'
             '        >>> import app\n        >>> app.APP_TITLE\n    """\n',
             'def f():\n    """Example:\n\n        >>> import shop.core.calc as calc\n'
             '        >>> import shop\n        >>> shop.APP_TITLE\n    """\n'),
            ('run([py, "-c", "import app, sys; print(app.APP_TITLE)"])\n',
             'run([py, "-c", "import shop, sys; print(shop.APP_TITLE)"])\n'),
        ]
        for before, after in cases:
            with self.subTest(text=before):
                self.assertEqual(scaffold.rename_in_text(before, "shop", python=True), after)
        # in a text that is not Python the statement is renamed where it is shown
        self.assertEqual(scaffold.rename_in_text("Use `import app` or `from app.core import fit`.\n", "shop"),
                         "Use `import shop` or `from shop.core import fit`.\n")
        # what only looks like it stays: another module's name, a sentence, a file of that name
        same = ["# from flask import app\n", "from flask import app\n", "# we import app data here\n",
                "# an app.py beside it; the app. And app.x without an import shown\n",
                '"""The app: see app.py; import apple."""\n']
        for text in same:
            with self.subTest(text=text):
                self.assertEqual(scaffold.rename_in_text(text, "shop", python=True), text)

    @unittest.skipUnless(HAVE, WHY)
    def test_the_imported_package_s_name_is_rewritten_where_it_is_used(self):
        source = ("import app\nimport app.core.calc\n\n# café: app.x in a comment stays\n"
                  "def run(self):\n    t = 'éé' + app.APP_TITLE; n = app.core.calc.double(2)\n"
                  "    return self.app.title, getattr(app, 'X', None), t, n\n")
        self.assertEqual(scaffold.package_uses(source), ([(6, 15), (6, 34), (7, 35)], False),
                         "columns are counted in characters, whatever stands before on the line")
        self.assertEqual(
            scaffold.rename_in_text(source, "shop", python=True),
            "import shop\nimport shop.core.calc\n\n# café: app.x in a comment stays\n"
            "def run(self):\n    t = 'éé' + shop.APP_TITLE; n = shop.core.calc.double(2)\n"
            "    return self.app.title, getattr(shop, 'X', None), t, n\n")
        # as a text, not as Python: only the statements
        self.assertIn("+ app.APP_TITLE", scaffold.rename_in_text(source, "shop"))

    @unittest.skipUnless(HAVE, WHY)
    def test_a_variable_of_the_same_name_is_never_rewritten(self):
        only_variable = "from app.ui import main\n\napp = main.App()\napp.select('one')\n"
        self.assertEqual(scaffold.package_uses(only_variable), ([], False))
        self.assertEqual(scaffold.rename_in_text(only_variable, "shop", python=True),
                         "from shop.ui import main\n\napp = main.App()\napp.select('one')\n")
        for both in ("import app\n\ndef f():\n    app = make()\n    return app.title\n",
                     "import app\n\ndef f(app):\n    return app.title\n",
                     "import app\nfrom other import app\nprint(app.x)\n",
                     "import app\nfor app in things:\n    print(app.x)\n"):
            with self.subTest(source=both):
                self.assertEqual(scaffold.package_uses(both), ([], True))
                self.assertEqual(scaffold.rename_in_text(both, "shop", python=True),
                                 both.replace("import app\n", "import shop\n", 1))
        self.assertEqual(scaffold.package_uses("def broken(:\n"), ([], False))


@unittest.skipUnless(HAVE, WHY)
class CommandLineTest(ScaffoldCase):
    def run_main(self, *args):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = scaffold.main(list(args) + ["--source", self.source])
        return code, said.getvalue()

    def test_it_says_what_was_made_and_what_to_run_next(self):
        code, said = self.run_main(self.target, "--name", "my_shop")
        self.assertEqual(code, 0, said)
        self.assertIn("scaffolded %s: " % self.target, said)
        self.assertIn("package my_shop", said)
        self.assertIn("python checks/check.py --quick", said)
        self.assertIn("python -m my_shop", said)
        self.assertIn("(My Shop)", said, "the title defaults to the name, capitalised")
        self.assertIn("python checks/data.py, compute.py,", said)
        self.assertEqual(read(self.target, "my_shop/__init__.py"), 'APP_TITLE = "My Shop"\n')

    def test_without_an_example_the_next_steps_do_not_promise_a_window(self):
        shutil.rmtree(os.path.join(self.source, "app"))
        os.remove(os.path.join(self.source, "tests", "ui", "test_app.py"))
        code, said = self.run_main(self.target, "--name", "my_shop")
        self.assertEqual(code, 0, said)
        self.assertIn("once the package my_shop/ exists", said)
        self.assertNotIn("the example window", said)

    def test_a_refusal_is_one_line_and_exit_code_2(self):
        os.makedirs(self.target)
        open(os.path.join(self.target, "keep.txt"), "w").close()
        code, said = self.run_main(self.target, "--name", "shop")
        self.assertEqual(code, 2)
        self.assertEqual(said.strip(), "scaffold: %s is not empty (use --force to write into it)" % self.target)
        code, said = self.run_main(os.path.join(self.tmp, "other"), "--name", "Not-A-Name")
        self.assertEqual(code, 2)
        self.assertIn("is not a Python identifier", said)
        code, said = self.run_main(self.target, "--name", "shop", "--force")
        self.assertEqual(code, 0, said)


@unittest.skipUnless(HAVE, WHY)
class RealTemplateTest(unittest.TestCase):
    def test_the_kit_s_own_template_scaffolds_with_its_checks(self):
        tmp = tempfile.mkdtemp(prefix="tkkit-scaffold-")
        self.addCleanup(shutil.rmtree, tmp, True)
        target = os.path.join(tmp, "labtool")
        said = []
        got = scaffold.scaffold(target, "labtool", "Lab Tool", say=said.append)
        self.assertGreater(got["files"], 30)
        for rel in ("tkkit/testing/harness.py", "tkkit/testing/watch.py", "tools/walk/walk.py", "tools/walk/steps.py",
                    "tools/synth/make_dataset.py", "tools/wireframe/render.py", "tools/wireframe/page.html",
                    "tools/wireframe/serve.py", "tests/kit/test_testing_wireframe.py", "tkkit/widgets/stepbar.py",
                    "tkkit/widgets/imageview.py", "tkkit/widgets/batchtable.py", "tkkit/blocks/stepped.py",
                    "tests/kit/test_widgets_stepbar.py", "tests/kit/test_widgets_imageview.py",
                    "tests/kit/test_widgets_batchtable.py", "tests/kit/test_blocks_stepped.py",
                    "labtool/ui/tabs/batch.py", "tests/ui/test_batch.py", "checks/check.py", "checks/data.py", "checks/compute.py",
                    "checks/charts.py", "checks/interface.py", "checks/test.py", "tests/kit/test_testing_harness.py",
                    ".gitignore"):
            self.assertTrue(os.path.isfile(os.path.join(target, *rel.split("/"))), rel)
        copied = files_of(target)
        self.assertFalse([f for f in copied if "__pycache__" in f or f.startswith(("report/", ".check.lock/"))])
        with open(os.path.join(KIT, "tkkit", "testing", "harness.py"), "rb") as a:
            with open(os.path.join(target, "tkkit", "testing", "harness.py"), "rb") as b:
                self.assertEqual(a.read(), b.read())
        # the copy stands on its own: a part's check runs in it, from it
        with open(os.path.join(target, "checks", "config.json"), "w") as fh:
            fh.write('{"prove_watcher": false}')
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        done = subprocess.run([sys.executable, "-B", os.path.join(target, "checks", "compute.py")], cwd=target,
                              env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                              errors="replace", creationflags=watch.CREATE_NO_WINDOW, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout)
        last = done.stdout.splitlines()[-1]
        mine = [f for f in copied if f.startswith("tests/core/") and os.path.basename(f).startswith("test")]
        if not mine:                        # a template that has no computations yet
            self.assertIn("no tests yet in tests/core", done.stdout)
            self.assertRegex(last, r"^OK \(compute, \d+\.\d s\): no tests yet$")
        else:
            # the part's suites ran in the copy, from the copy, under the copy's package name
            self.assertNotIn("no tests yet", done.stdout)
            said = re.match(r"^OK \(compute, \d+\.\d s\): (\d+) test\(s\), 0 step\(s\), no window (seen|watched)$",
                            last)
            self.assertTrue(said, done.stdout[-2000:])
            self.assertGreater(int(said.group(1)), 0)
            self.assertRegex(done.stdout, r"(?m)^Ran %s tests? in " % said.group(1))
            self.assertRegex(done.stdout, r"(?m)^\[background\] \d+ window poll\(s\), 0 violation\(s\)")
            self.assertNotRegex(done.stdout, r"(?m)^(NOT PASSED|WINDOW|FOREGROUND|CALLBACK|LEFTOVER) ")
            for rel in mine:
                self.assertNotRegex(read(target, rel), r"(?m)^\s*(from|import)\s+app\b", rel)
        if got["package"]:
            self.assertTrue(os.path.isdir(os.path.join(target, "labtool")))
            done = subprocess.run([sys.executable, "-B", "-c", "import labtool"], cwd=target, env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                                  errors="replace", creationflags=watch.CREATE_NO_WINDOW, timeout=60)
            self.assertEqual(done.returncode, 0, done.stdout)


if __name__ == "__main__":
    unittest.main()
