"""tools/scaffold/strip_example.py and the stage-5 gate `example-stripped`: the example's tabs, jobs,
tests and walk steps go together, a file somebody changed is left alone and named, what is kept on
purpose is kept with its reason, and the project stays green. No window is made here except in the
one test that runs the project's own layout test on the stripped copy (an invisible window).

The first classes work on a small made-up project and run anywhere. The last class scaffolds the
kit's real template (scripts/scaffold.py lives in the skill, two folders above the template: in a
project made from it that class skips).
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tkkit.testing import harness

KIT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STRIP_PATH = os.path.join(KIT, "tools", "scaffold", "strip_example.py")
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(KIT)), "scripts", "scaffold.py")

_spec = importlib.util.spec_from_file_location("strip_under_test", STRIP_PATH)
strip = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(strip)


def write(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read(root, rel):
    with open(os.path.join(root, *rel.split("/")), encoding="utf-8") as fh:
        return fh.read()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = fn(*args)
    return code, out.getvalue()


TABS_INIT = '''"""Tabs."""


def tab_specs(session):
    specs = []
    # your own tabs
    # tkkit-example: begin tab data
    from demo.ui.tabs.data import DataTab
    specs.append(DataTab)
    # tkkit-example: end
    # tkkit-example: begin tab fit
    from demo.ui.tabs.fit import FitTab
    specs.append(FitTab)
    # tkkit-example: end
    # tkkit-example: begin
    # tkkit-example: instead if no own tab
    #| from demo.ui.tabs.main import MainTab
    #| specs.append(MainTab)
    # tkkit-example: end
    return specs
'''


class MiniProject(unittest.TestCase):
    """A made-up project: two example tabs, a job, a test, a block of words, a config."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="strip-test-")
        self.addCleanup(shutil.rmtree, self.root, True)
        write(self.root, "demo/__init__.py", "")
        write(self.root, "demo/ui/__init__.py", "")
        write(self.root, "demo/ui/tabs/__init__.py", TABS_INIT)
        for name in ("data", "fit"):
            write(self.root, "demo/ui/tabs/%s.py" % name, "# tkkit-example: file\nNAME = %r\n" % name)
        write(self.root, "demo/ui/app.py", "# tkkit-example: file\nSESSION = True\n")
        write(self.root, "demo/ui/jobs/__init__.py", "")
        write(self.root, "demo/ui/jobs/loading.py", "# tkkit-example: file\nJOB = 1\n")
        write(self.root, "demo/ui/words.py", "keep = 1\n# tkkit-example: begin\nHINT = 'choose a folder in the Data tab'\n"
                                             "# tkkit-example: end\nalso_keep = 2\n")
        write(self.root, "tests/ui/test_tabs.py", "# tkkit-example: file\n")
        strip.write_seal(self.root)

    def exists(self, rel):
        return os.path.exists(os.path.join(self.root, *rel.split("/")))

    def run_strip(self, *args):
        return quiet(strip.main, ["--root", self.root] + list(args))


class BlocksTest(unittest.TestCase):
    def test_a_block_with_its_replacement(self):
        text = "a\n# tkkit-example: begin tab x\nb\n# tkkit-example: instead if no own tab\n    #| new = 1\n# tkkit-example: end\nc\n"
        (b,) = strip.blocks(text)
        self.assertEqual((b["name"], b["begin"], b["end"], b["if_no_own"], b["instead"]),
                         ("tab x", 2, 6, True, ["    new = 1"]))

    def test_an_unclosed_block_and_a_stray_end_are_errors(self):
        with self.assertRaises(ValueError):
            strip.blocks("# tkkit-example: begin\nx\n")
        with self.assertRaises(ValueError):
            strip.blocks("x\n# tkkit-example: end\n")

    def test_the_kit_s_own_files_are_not_scanned(self):
        root = tempfile.mkdtemp(prefix="strip-test-")
        self.addCleanup(shutil.rmtree, root, True)
        for rel in ("tkkit/x.py", "tests/kit/test_x.py", "tools/scaffold/y.py", "report/z.py", "demo/m.py"):
            write(root, rel, "# tkkit-example: file\n")
        self.assertEqual([os.path.relpath(p, root).replace(os.sep, "/") for p in strip.python_files(root)], ["demo/m.py"])


class DryRunAndApplyTest(MiniProject):
    def snapshot(self):
        out = {}
        for folder, _dirs, files in os.walk(self.root):
            for name in files:
                path = os.path.join(folder, name)
                with open(path, "rb") as fh:
                    out[os.path.relpath(path, self.root)] = fh.read()
        return out

    def test_without_apply_nothing_changes(self):
        before = self.snapshot()
        code, said = self.run_strip()
        self.assertEqual(code, 0)
        self.assertIn("delete  demo/ui/tabs/data.py", said)
        self.assertIn("this was a look only", said)
        self.assertEqual(self.snapshot(), before)

    def test_apply_removes_the_example_together_and_leaves_a_skeleton_tab(self):
        code, said = self.run_strip("--apply")
        self.assertEqual(code, 0, said)
        for rel in ("demo/ui/tabs/data.py", "demo/ui/tabs/fit.py", "demo/ui/jobs/loading.py", "tests/ui/test_tabs.py"):
            self.assertFalse(self.exists(rel), rel)
        self.assertEqual(read(self.root, "demo/ui/words.py"), "keep = 1\nalso_keep = 2\n")
        self.assertTrue(self.exists("demo/ui/tabs/main.py"), "no tab of the product's own: a skeleton is left")
        self.assertIn("from demo.ui.tabs.main import MainTab\n    specs.append(MainTab)\n", read(self.root, "demo/ui/tabs/__init__.py"))
        self.assertNotIn("tkkit-example", read(self.root, "demo/ui/tabs/__init__.py"))
        self.assertIn("from demo import APP_TITLE", read(self.root, "demo/ui/app.py"))
        compile(read(self.root, "demo/ui/tabs/__init__.py"), "tabs", "exec")
        self.assertEqual(strip.leftovers(self.root), [])

    def test_with_a_tab_of_its_own_no_skeleton_is_made_and_its_registration_stays(self):
        write(self.root, "demo/ui/tabs/wafer.py", "NAME = 'wafer'\n")
        text = read(self.root, "demo/ui/tabs/__init__.py").replace("    # your own tabs\n", "    # your own tabs\n    specs.append('wafer')\n")
        write(self.root, "demo/ui/tabs/__init__.py", text)
        self.assertEqual(strip.Tree(self.root).own_tabs(), ["wafer"])
        code, _said = self.run_strip("--apply")
        self.assertEqual(code, 0)
        self.assertFalse(self.exists("demo/ui/tabs/main.py"))
        self.assertTrue(self.exists("demo/ui/tabs/wafer.py"))
        self.assertEqual(read(self.root, "demo/ui/tabs/__init__.py"),
                         '"""Tabs."""\n\n\ndef tab_specs(session):\n    specs = []\n    # your own tabs\n'
                         "    specs.append('wafer')\n    return specs\n")

    def test_it_can_be_run_twice(self):
        self.run_strip("--apply")
        code, said = self.run_strip("--apply")
        self.assertEqual(code, 0, said)
        self.assertTrue(self.exists("demo/ui/tabs/main.py"))
        self.assertIn("MainTab", read(self.root, "demo/ui/tabs/__init__.py"))


class ChangedAndKeptTest(MiniProject):
    def test_a_file_that_was_changed_is_left_named_and_its_registration_stays(self):
        write(self.root, "demo/ui/tabs/data.py", "# tkkit-example: file\nNAME = 'data'\nMINE = 1\n")
        code, said = self.run_strip("--apply")
        self.assertEqual(code, 1, said)
        self.assertIn("LEFT    demo/ui/tabs/data.py: changed since the scaffold", said)
        self.assertTrue(self.exists("demo/ui/tabs/data.py"))
        self.assertIn("DataTab", read(self.root, "demo/ui/tabs/__init__.py"), "an unregistered tab file would be dead")
        self.assertFalse(self.exists("demo/ui/tabs/fit.py"))

    def test_a_part_kept_on_purpose_needs_a_reason_and_is_then_accepted(self):
        write(self.root, "checks/config.json", json.dumps({"keep_example": {"data": "ok"}}))
        code, said = self.run_strip("--apply")
        self.assertEqual(code, 2)
        self.assertIn("the reason is missing or too short", said)
        write(self.root, "checks/config.json", json.dumps(
            {"keep_example": {"data": "the product's table of runs is the Data tab, adapted"}}))
        code, said = self.run_strip("--apply")
        self.assertEqual(code, 0, said)
        self.assertIn("kept    demo/ui/tabs/data.py (keep_example)", said)
        self.assertTrue(self.exists("demo/ui/tabs/data.py"))
        self.assertTrue(self.exists("demo/ui/app.py"), "what the kept tab shares stays")
        self.assertEqual(strip.leftovers(self.root), [])

    def test_without_a_seal_nothing_is_deleted(self):
        os.remove(os.path.join(self.root, *strip.SEAL.split(os.sep)))
        code, said = self.run_strip("--apply")
        self.assertEqual(code, 1)
        self.assertIn("not in the seal", said)
        self.assertTrue(self.exists("demo/ui/tabs/data.py"))


@unittest.skipUnless(os.path.isfile(SCRIPT), "scaffold.py is part of the skill, not of a project made from it")
class RealTemplateTest(unittest.TestCase):
    """The kit's real template, scaffolded: strip it, and it still passes its own scans and layout test."""

    @classmethod
    def setUpClass(cls):
        cls.scaffold = load(SCRIPT, "tkkit_scaffold_for_strip")

    def make(self, **kw):
        root = tempfile.mkdtemp(prefix="strip-real-")
        self.addCleanup(shutil.rmtree, root, True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            got = self.scaffold.scaffold(root, "wafermeas", "Wafermeas", say=lambda *a: None, **kw)
        return root, got

    def child(self, root, *args):
        env = dict(os.environ)
        env.pop(harness.CHECK_PID_ENV if hasattr(harness, "CHECK_PID_ENV") else "TKKIT_CHECK_PID", None)
        env["TKKIT_BACKGROUND"] = "1"
        env["TKKIT_QUICK"] = ""
        out = subprocess.run([sys.executable, "-B"] + list(args), cwd=root, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=300, **harness.background_subprocess_kwargs(env))
        return out.returncode, out.stdout.decode("utf-8", "replace")

    def test_the_scaffold_seals_the_example_and_the_gate_fails_until_it_is_stripped(self):
        root, _ = self.make()
        seal = json.loads(read(root, "tools/scaffold/example.seal.json"))["files"]
        self.assertIn("wafermeas/ui/tabs/data.py", seal)
        self.assertIn("wafermeas/ui/app.py", seal)
        stage = load(os.path.join(root, "checks", "stage.py"), "stage_in_copy")
        ctx = stage.Context(root)
        self.addCleanup(ctx.close)
        got = stage.run_gate(ctx, {"id": "example-stripped", "type": "example_stripped", "why": "w", "fix": "f"})
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("no tab of the product's own", got["reason"])
        # a tab of the project's own beside them: named
        write(root, "wafermeas/ui/tabs/wafer.py", "NAME = 'wafer'\n")
        got = stage.run_gate(ctx, {"id": "example-stripped", "type": "example_stripped", "why": "w", "fix": "f"})
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("still registered next to the product's own tab", got["reason"])
        self.assertIn("(tab data)", got["reason"])
        os.remove(os.path.join(root, "wafermeas", "ui", "tabs", "wafer.py"))

    def test_scaffold_with_strip_gives_a_project_that_passes_the_gate_scans_and_layout(self):
        root, got = self.make(strip=True)
        self.assertEqual(got["stripped"], 0)
        for rel in ("wafermeas/ui/tabs/data.py", "wafermeas/ui/jobs/loading.py", "tests/ui/test_tabs.py"):
            self.assertFalse(os.path.exists(os.path.join(root, *rel.split("/"))), rel)
        self.assertTrue(os.path.exists(os.path.join(root, "wafermeas", "ui", "tabs", "main.py")))
        stage = load(os.path.join(root, "checks", "stage.py"), "stage_in_stripped")
        ctx = stage.Context(root)
        self.addCleanup(ctx.close)
        gate = stage.run_gate(ctx, {"id": "example-stripped", "type": "example_stripped", "why": "w", "fix": "f"})
        self.assertEqual((gate["status"], gate["reason"]), ("PASS", "no part of the example is left"))
        words = read(root, "wafermeas/ui/words.py")
        self.assertNotIn("choose a folder in the Data tab", words)
        code, text = self.child(root, os.path.join("checks", "check.py"), "--only", "scans")
        self.assertEqual(code, 0, text[-1500:])
        code, text = self.child(root, "-m", "unittest", "tests.ui.test_layout", "tests.ui.test_charts")
        self.assertEqual(code, 0, text[-1500:])
        self.assertIn("OK", text)

    def test_the_command_line_of_scaffold_takes_strip_example(self):
        root = tempfile.mkdtemp(prefix="strip-real-")
        self.addCleanup(shutil.rmtree, root, True)
        code, text = quiet(self.scaffold.main, [root, "--name", "wafermeas", "--strip-example"])
        self.assertEqual(code, 0, text)
        self.assertIn("the example's tabs, jobs, tests and walk steps are gone", text)


if __name__ == "__main__":
    unittest.main()
