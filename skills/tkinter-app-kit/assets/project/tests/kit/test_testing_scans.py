"""tkkit.testing.scans: every rule fires on a sample of the defect it names, is silenced only by an
allow comment that names the rule and gives a reason, and stays silent on code written the way the
kit asks. The samples are texts: nothing of them is imported or run.
"""
import os
import shutil
import tempfile
import textwrap
import unittest

from tkkit.testing import scans

# rule -> (kind, options of scan_source, a sample that must fire it, the line that fires)
SAMPLES = {
    "mainloop": ("product", {}, """
        import tkinter as tk
        class Dialog(object):
            def show(self):
                self.win.mainloop()
        """, "self.win.mainloop()"),
    "update": ("product", {}, """
        import tkinter as tk
        def refresh(frame):
            frame.update()
        """, "frame.update()"),
    "sleep": ("product", {}, """
        import time
        import tkinter as tk
        def on_click(self):
            time.sleep(0.5)
        """, "time.sleep(0.5)"),
    "literal-px": ("product", {}, """
        import tkinter as tk
        def build(parent):
            tk.Label(parent, text="Rows", padx=12).pack()
        """, 'tk.Label(parent, text="Rows", padx=12).pack()'),
    "literal-color": ("product", {}, """
        import tkinter as tk
        def build(parent):
            tk.Label(parent, text="Rows", background="#ffffff").pack()
        """, 'tk.Label(parent, text="Rows", background="#ffffff").pack()'),
    "layout-insert": ("product", {}, """
        import tkinter as tk
        class Panel(object):
            def on_rows(self, rows):
                self.notice.grid_remove()
        """, "self.notice.grid_remove()"),
    "canvas-text": ("product", {}, """
        import tkinter as tk
        class Badge(object):
            def draw(self, canvas):
                canvas.create_text(10, 10, text="new")
        """, 'canvas.create_text(10, 10, text="new")'),
    "shadow": ("product", {}, """
        from tkinter import ttk
        class Card(ttk.Frame):
            def __init__(self, parent):
                ttk.Frame.__init__(self, parent)
                self._name = "card"
        """, 'self._name = "card"'),
    "no-tk": ("product", {"no_tk": True}, """
        import tkinter
        def load(path):
            return path
        """, "import tkinter"),
    "font-family": ("product", {}, """
        import tkinter as tk
        from tkinter import font as tkfont
        def build(parent):
            return tkfont.Font(family="TkDefaultFont", weight="bold")
        """, 'return tkfont.Font(family="TkDefaultFont", weight="bold")'),
    "measure": ("product", {}, """
        import tkinter as tk
        class Axis(object):
            def draw(self, labels):
                return [self.font.measure(text) for text in labels]
        """, "return [self.font.measure(text) for text in labels]"),
    "test-window": ("test", {}, """
        import tkinter as tk
        import unittest
        class T(unittest.TestCase):
            def test_it(self):
                root = tk.Tk()
        """, "root = tk.Tk()"),
    "test-focus": ("test", {}, """
        import unittest
        class T(unittest.TestCase):
            def test_it(self):
                self.win.focus_force()
        """, "self.win.focus_force()"),
    "test-mainloop": ("test", {}, """
        import unittest
        class T(unittest.TestCase):
            def test_it(self):
                self.root.mainloop()
        """, "self.root.mainloop()"),
    "test-grab": ("test", {}, """
        import unittest
        from PIL import ImageGrab
        class T(unittest.TestCase):
            def test_it(self):
                pass
        """, "from PIL import ImageGrab"),
    "test-clipboard": ("test", {}, """
        import unittest
        class T(unittest.TestCase):
            def test_it(self):
                text = self.root.clipboard_get()
        """, "text = self.root.clipboard_get()"),
    "budget-last": ("test", {}, """
        import unittest
        from tkkit.testing.timing import check_budget, timed
        class T(unittest.TestCase):
            def test_it(self):
                out, seconds, baselines = timed(build)
                check_budget(self, seconds, 1.0, "the build", baselines)
                self.assertEqual(len(out), 3)
        """, 'check_budget(self, seconds, 1.0, "the build", baselines)'),
    "syntax": ("support", {}, """
        def broken(:
            pass
        """, "def broken(:"),
    "import": ("support", {}, """
        import requests
        def fetch(url):
            return requests.get(url)
        """, "import requests"),
    "main-guard": ("support", {}, """
        from concurrent.futures import ProcessPoolExecutor
        def work(x):
            return x * 2
        pool = ProcessPoolExecutor(4)
        """, "pool = ProcessPoolExecutor(4)"),
    "kill-pattern": ("support", {}, """
        import os
        def stop_everything():
            os.system("taskkill /F /IM python.exe")
        """, 'os.system("task' + 'kill /F /IM python.exe")'),      # in two parts: this file is scanned too
}


def scan(sample, kind="product", **options):
    return scans.scan_source(textwrap.dedent(sample).lstrip("\n"), "sample.py", kind, **options)


def rules_of(findings):
    return sorted(set(f.rule for f in findings))


class RuleTest(unittest.TestCase):
    def test_every_rule_has_a_sample(self):
        self.assertEqual(sorted(SAMPLES), sorted(scans.RULES))

    def test_each_rule_fires_on_its_sample_and_names_the_line(self):
        for rule, (kind, options, sample, line) in sorted(SAMPLES.items()):
            with self.subTest(rule=rule):
                found = [f for f in scan(sample, kind, **options) if f.rule == rule]
                self.assertEqual(len(found), 1, "%s: %r" % (rule, found))
                self.assertEqual(found[0].text, line)
                self.assertEqual(found[0].file, "sample.py")
                self.assertTrue(found[0].message)
                shown = scans.format_finding(found[0])
                self.assertTrue(shown.startswith("sample.py:%d: [%s] " % (found[0].line, rule)), shown)
                self.assertTrue(shown.endswith(line), shown)

    def test_an_allow_comment_with_a_reason_silences_only_its_rule(self):
        for rule, (kind, options, sample, line) in sorted(SAMPLES.items()):
            if rule == "syntax":
                continue                    # a file that does not parse has no comment to honour
            text = textwrap.dedent(sample).lstrip("\n")
            with self.subTest(rule=rule, where="same line"):
                allowed = text.replace(line, line + "  # tkkit: allow %s - a sample for this test" % rule)
                self.assertNotIn(rule, rules_of(scans.scan_source(allowed, "s.py", kind, **options)))
            with self.subTest(rule=rule, where="line above"):
                indent = [ln for ln in text.splitlines() if ln.strip() == line][0]
                indent = indent[:len(indent) - len(indent.lstrip())]
                above = text.replace(indent + line, "%s# tkkit: allow %s - a sample for this test\n%s%s"
                                     % (indent, rule, indent, line))
                self.assertNotIn(rule, rules_of(scans.scan_source(above, "s.py", kind, **options)))
            with self.subTest(rule=rule, where="no reason"):
                bare = text.replace(line, line + "  # tkkit: allow %s" % rule)
                self.assertIn(rule, rules_of(scans.scan_source(bare, "s.py", kind, **options)))
            with self.subTest(rule=rule, where="another rule"):
                other = text.replace(line, line + "  # tkkit: allow some-other-rule - not this one")
                self.assertIn(rule, rules_of(scans.scan_source(other, "s.py", kind, **options)))

    def test_allow_names(self):
        self.assertEqual(scans.allowed_rules("x()  # tkkit: allow update, sleep - a modal wait"),
                         {"update", "sleep"})
        self.assertEqual(scans.allowed_rules("x()  # tkkit: allow update"), set())
        self.assertEqual(scans.allowed_rules("x()  # an ordinary comment"), set())


class ProductRuleTest(unittest.TestCase):
    def test_code_written_the_kit_s_way_has_no_finding(self):
        clean = """
            import tkinter as tk
            from tkinter import ttk
            from tkkit import theme
            from tkkit.theme import P

            class Slot(ttk.Frame):
                def hide(self):
                    self.content.grid_remove()

            class Results(ttk.Frame):
                def __init__(self, parent):
                    ttk.Frame.__init__(self, parent, padding=P(8))
                    self.title = ttk.Label(self, text="Results", font=theme.font("heading"))
                    self.title.grid(row=0, column=0, padx=P(4), pady=(0, P(8)))
                    self.table.fit_columns()

                def on_rows(self, rows):
                    self.table.set_rows(rows)
                    self.after(0, self.update_idletasks)

                def text_width(self, text):
                    return theme.measure(text, "body")

                def layout(self):
                    return self._layout

                def draw(self, canvas):
                    canvas.create_text(P(10), P(10), text="n = 3")

            def main():
                root = tk.Tk()
                Results(root).grid()
                root.mainloop()

            if __name__ == "__main__":
                main()
            """
        self.assertEqual(scan(clean, local=("tkkit",)), [])

    def test_the_entry_point_may_call_mainloop(self):
        for body in ("def main():\n    root.mainloop()\n",
                     "if __name__ == '__main__':\n    root.mainloop()\n"):
            self.assertNotIn("mainloop", rules_of(scans.scan_source("import tkinter\n" + body, "app.py")))
        found = scans.scan_source("import tkinter\ndef helper():\n    root.mainloop()\n", "__main__.py")
        self.assertNotIn("mainloop", rules_of(found))

    def test_sleep_outside_the_interface_is_not_a_finding(self):
        self.assertEqual(scan("import time\ndef wait():\n    time.sleep(1)\n"), [])

    def test_literal_sizes(self):
        src = """
            import tkinter as tk
            def build(p):
                tk.Frame(p, width=300, height=40)
                tk.Label(p, text="x", font=("Segoe UI", 10))
                tk.Label(p, text="y", width=12)
                tk.Label(p, text="z", padx=1, pady=(0, 6))
            """
        found = [f for f in scan(src) if f.rule == "literal-px"]
        self.assertEqual([f.line for f in found], [3, 4, 6], "one finding a line; padx=1 is a hairline")
        self.assertIn("is a number of pixels", found[0].message)
        self.assertIn("literal size", found[1].message)
        self.assertEqual(scans.scan_source(textwrap.dedent(src), "theme.py"), [],
                         "the theme's own file is where the numbers live")

    COLOURS = """
        import tkinter as tk
        from tkinter import ttk
        from tkkit.theme import COLOR
        ACCENT = "#1f6feb"
        def build(p, canvas, style, on):
            tk.Label(p, text="a", bg="white", fg="#222")
            canvas.create_rectangle(0, 0, 9, 9, fill="Dodger Blue 3", outline="")
            canvas.itemconfigure("bar", activefill="grey80")
            style.configure("Card.TFrame", background="SystemButtonFace")
            style.map("TButton", foreground=[("disabled", "gray60"), ("active", COLOR["accent"])])
            p["highlightcolor"] = "red" if on else COLOR["line"]
            tk.Frame(p, background=COLOR["red"]).pack(fill="x")
            canvas.create_line(0, 0, 9, 9, fill=COLOR["line"] if on else "", tags=("red", "#1"))
            tk.Label(p, text="white", name="gold", background=blend(COLOR["bg"], 0.5))
            return "see issue #12 and the colour #1f6feb in the notes"
        """

    def test_literal_colours(self):
        found = [f for f in scan(self.COLOURS, local=("tkkit",)) if f.rule == "literal-color"]
        self.assertEqual([f.line for f in found], [4, 6, 7, 8, 9, 10, 11],
                         "one finding a line; a token read, no colour at all, a pack side, a tag, a text and a "
                         "widget name are none")
        for f in found:
            self.assertTrue(f.message.startswith("a literal colour where a token of the theme belongs: "), f.message)
        said = [f.message.split(": ", 1)[1] for f in found]
        self.assertEqual(said, ["'#1f6feb'", "bg='white'", "fill='Dodger Blue 3'", "activefill='grey80'",
                                "background='SystemButtonFace'", "foreground='gray60'", "highlightcolor='red'"])
        self.assertEqual([r for r in rules_of(scan(self.COLOURS, local=("tkkit",))) if r != "literal-color"], [])

    def test_colours_are_at_home_where_tokens_are_defined(self):
        src = textwrap.dedent(self.COLOURS)
        for home in ("tkkit/theme.py", "tkkit/plot/style.py", "tkkit/plot/palette.py", "app/ui/tokens.py"):
            self.assertEqual(scans.scan_source(src, home, local=("tkkit",)), [], home)
        named = ("app/ui/look.py", "app.ui.look", "look.py")
        for name in named:
            self.assertEqual(scans.scan_source(src, "app/ui/look.py", local=("tkkit",), token_modules=(name,)), [], name)
            self.assertTrue(scans.scan_source(src, "app/ui/outlook.py", local=("tkkit",), token_modules=(name,)), name)
        sizes = "import tkinter as tk\ndef build(p):\n    tk.Label(p, padx=12)\n"
        self.assertEqual(rules_of(scans.scan_source(sizes, "app/ui/look.py")), ["literal-px"])
        self.assertEqual(scans.scan_source(sizes, "app/ui/look.py", token_modules=("app.ui.look",)), [],
                         "a module named as the tokens' home holds the sizes too")
        self.assertEqual(scans.scan_source(src, "tests/test_x.py", "test", local=("tkkit",)), [],
                         "a test may paint its sample widgets as it likes")

    def test_what_is_a_colour_written_out(self):
        for text in ("#fff", "#1F6FEB", "#123456789", "#123456789abc", "white", "Black", "grey50", "gray100",
                     "light slate gray", "DodgerBlue3", "navy", "SystemWindow", "systemButtonFace"):
            self.assertTrue(scans.is_color_literal(text), text)
        for text in ("", "#12", "#1234", "#ggg", "x", "both", "none", "accent", "bg", "active", "disabled",
                     "#1", "whiteboard", "reddish", "system", "Systemic risk", 7, None):
            self.assertFalse(scans.is_color_literal(text), text)

    def test_layout_that_follows_the_data(self):
        src = """
            import tkinter as tk
            class Tab(object):
                def fill(self, rows):
                    self.table.fit_columns()
                def build(self):
                    self.table.fit_columns()
                def clear(self):
                    self.extra.pack_forget()
            """
        found = [f for f in scan(src) if f.rule == "layout-insert"]
        self.assertEqual([f.line for f in found], [4, 8])
        self.assertIn("sized once", found[0].message)
        self.assertEqual(scans.scan_source("class X(object):\n    def hide(self):\n        self.w.grid_remove()\n",
                                           "slot.py"), [])

    def test_canvas_text_is_fine_where_a_layout_can_check_it(self):
        chart = """
            import tkinter as tk
            class Bars(tk.Canvas):
                def draw(self):
                    self.create_text(1, 1, text="a")
                def layout(self):
                    return self._layout
            """
        self.assertEqual(scan(chart), [])
        self.assertEqual(scans.scan_source("def draw(c):\n    c.create_text(1, 1, text='a')\n",
                                           "app/plot/marks.py"), [])

    def test_shadowed_internals(self):
        src = """
            import tkinter as tk
            from tkinter import Frame
            class A(tk.Frame):
                def state(self):
                    return 1
                def destroy(self):
                    tk.Frame.destroy(self)
            class B(Frame):
                def __init__(self, p):
                    Frame.__init__(self, p)
                    self.children = []
                    self.rows = []
            class C(object):
                def __init__(self):
                    self._name = "not a widget"
            """
        found = [f for f in scan(src) if f.rule == "shadow"]
        self.assertEqual([f.line for f in found], [4, 11])
        self.assertIn("`state`", found[0].message)
        self.assertIn("`children`", found[1].message)

    def test_named_fonts_as_families(self):
        src = """
            import tkinter as tk
            def build(p, canvas):
                tk.Label(p, text="x", font=("TkDefaultFont", 9, "bold"))
                canvas.itemconfigure(1, font=("TkFixedFont", 9))
                tk.Label(p, text="y", font="TkDefaultFont")
            """
        found = [f for f in scan(src) if f.rule == "font-family"]
        self.assertEqual([f.line for f in found], [3, 4])
        self.assertIn("'TkDefaultFont'", found[0].message)

    def test_measure_is_fine_inside_the_cache(self):
        self.assertEqual(scan("def draw(self, theme, t):\n    return theme.measure(t, 'body')\n"), [])
        self.assertEqual(scan("def measure_text(self, t):\n    return self.font.measure(t)\n"), [])
        self.assertEqual(scans.scan_source("def w(f, t):\n    return f.measure(t)\n", "theme.py"), [])
        found = scan("def draw(self, t):\n    return self.tk.call('font', 'measure', 'TkDefaultFont', t)\n")
        self.assertEqual(rules_of(found), ["measure"])

    def test_no_tk_layer(self):
        self.assertEqual(scan("import tkinter\n"), [], "allowed in the interface")
        self.assertEqual(rules_of(scan("from tkinter import ttk\n", no_tk=True)), ["no-tk"])
        self.assertEqual(scan("import json\n", no_tk=True), [])


class TestRuleTest(unittest.TestCase):
    def test_windows_through_the_harness_are_fine(self):
        good = """
            import tkinter as tk
            import unittest
            from tkkit.testing import harness
            class T(harness.HeadlessCase):
                def test_it(self):
                    top = harness.make_toplevel(self.root)
                    tk.Label(top, text="x").pack()
                    self.pump(20)
            """
        self.assertEqual(scan(good, "test", local=("tkkit",)), [])

    def test_windows_and_focus_calls(self):
        bad = """
            import tkinter as tk
            from tkinter import Toplevel
            def test_it(self):
                top = Toplevel(self.root)
                top.attributes("-topmost", True)
                top.lift()
                top.attributes("-alpha")
            """
        found = scan(bad, "test")
        self.assertEqual([(f.line, f.rule) for f in found],
                         [(4, "test-window"), (5, "test-focus"), (6, "test-focus")])

    def test_a_budget_check_must_end_its_test(self):
        src = """
            from tkkit.testing import timing
            class T(object):
                def test_last(self):
                    self.assertEqual(self.out, 3)
                    timing.check_budget(self, 0.1, 1.0, "x", [])
                def test_last_inside_with(self):
                    with self.subTest("a"):
                        self.assertTrue(self.ok)
                        timing.check_readings(self, True, "x", [])
                def test_in_a_loop(self):
                    for n in (1, 2):
                        timing.check_budget(self, 0.1, 1.0, "x %d" % n, [])
                def test_then_more(self):
                    timing.not_measured(self, "x", "a stub")
                    self.assertTrue(self.ok)
                def helper(self):
                    timing.check_budget(self, 0.1, 1.0, "x", [])
                    return 1
                def test_judge_does_not_skip(self):
                    verdict = timing.judge_reading(self, "k", 1.0, 2.0, "x", [])
                    self.assertEqual(verdict, "met")
            """
        found = [f for f in scan(src, "test", local=("tkkit",)) if f.rule == "budget-last"]
        self.assertEqual([f.line for f in found], [12, 14])
        self.assertIn("loop", found[0].message)
        self.assertIn("not the last statement", found[1].message)

    def test_grabs_of_the_screen(self):
        for line in ("import pyautogui", "import mss", "from PIL import ImageGrab", "import PIL.ImageGrab"):
            with self.subTest(line=line):
                self.assertIn("test-grab", rules_of(scan(line + "\n", "test", allowed_imports=("PIL", "pyautogui", "mss"))))
        self.assertIn("test-grab", rules_of(scan("def f(ImageGrab):\n    return ImageGrab.grab()\n", "test")))


class EveryFileRuleTest(unittest.TestCase):
    def test_syntax_of_a_newer_python_is_a_finding(self):
        newer = "def f(x):\n    match x:\n        case 1:\n            return 1\n"
        found = scans.scan_source(newer, "new.py", "support")
        self.assertEqual(rules_of(found), ["syntax"])
        self.assertIn("Python 3.8", found[0].message)

    def test_imports(self):
        src = "import os\nimport numpy\nfrom PIL import Image\nimport myapp.core\nimport pandas\nfrom . import x\n"
        found = scans.scan_source(src, "a.py", "support", local=("myapp",))
        self.assertEqual([(f.line, f.rule) for f in found], [(5, "import")])
        self.assertIn("`pandas`", found[0].message)
        strict = scans.scan_source("import numpy\n", "a.py", "support", allowed_imports=())
        self.assertEqual(rules_of(strict), ["import"])
        self.assertTrue(scans.is_stdlib("json") and scans.is_stdlib("tkinter"))
        self.assertFalse(scans.is_stdlib("surely_not_a_module_of_python"))

    def test_main_guard(self):
        guarded = """
            import tkinter as tk
            from concurrent.futures import ProcessPoolExecutor
            def main():
                root = tk.Tk()
                with ProcessPoolExecutor(2) as pool:
                    pool.map(abs, [1])
                root.mainloop()
            class App(object):
                def start(self):
                    self.pool = ProcessPoolExecutor(2)
            later = lambda: tk.Tk()
            if __name__ == "__main__":
                main()
            """
        self.assertEqual(scan(guarded, "support"), [])
        bare = """
            import multiprocessing
            import tkinter as tk
            def main():
                pass
            root = tk.Tk()
            workers = multiprocessing.Pool(4)
            main()
            """
        found = scan(bare, "support")
        self.assertEqual([(f.line, f.rule) for f in found], [(5, "main-guard"), (6, "main-guard"), (7, "main-guard")])
        self.assertIn("a window", found[0].message)
        self.assertIn("worker processes", found[1].message)
        self.assertEqual(rules_of(scan("import unittest\nunittest.main()\n", "test")), ["main-guard"])

    def test_kills_by_name_in_every_form(self):
        src = """
            import subprocess
            def stop(pid, proc):
                subprocess.run(["taskkill", "/F", "/IM", "python.exe"])
                subprocess.run("pkill -f walk.py", shell=True)
                subprocess.run(["powershell", "-c", "Stop-Process -Name python"])
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"])
                proc.kill()
            """
        for kind in ("product", "test", "support"):
            with self.subTest(kind=kind):
                found = [f for f in scan(src, kind) if f.rule == "kill-pattern"]
                self.assertEqual([f.line for f in found], [3, 4, 5], "a kill by pid is the right way")


class TreeTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="tkkit-scans-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def write(self, rel, text):
        path = os.path.join(self.root, *rel.split("/"))
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(textwrap.dedent(text).lstrip("\n"))

    def test_a_project_is_scanned_by_what_each_folder_is(self):
        self.write("app/__init__.py", "")
        self.write("app/ui/tab.py", """
            import tkinter as tk
            def fill(self):
                self.box.pack_forget()
            """)
        self.write("app/data/loader.py", """
            import tkinter
            import helper
            """)
        self.write("app/data/helper.py", "import csv\n")
        self.write("app/__pycache__/junk.py", "this is not python at all (\n")
        self.write("tests/__init__.py", "")
        self.write("tests/test_tab.py", """
            import tkinter as tk
            def test_it():
                tk.Tk()
                box.pack_forget()
            """)
        self.write("tools/make.py", """
            import app.data.loader
            import yaml
            """)
        self.write("notes.txt", "not scanned")
        found, n = scans.scan_tree(self.root, product=["app"], tests=["tests"], support=["tools", "missing"],
                                   no_tk=["app/data"])
        self.assertEqual(n, 7)
        self.assertEqual([(f.file, f.line, f.rule) for f in found], [
            ("app/data/loader.py", 1, "no-tk"),
            ("app/ui/tab.py", 3, "layout-insert"),
            ("tests/test_tab.py", 3, "test-window"),
            ("tools/make.py", 2, "import"),
        ])
        only, _ = scans.scan_tree(self.root, product=["app"], tests=["tests"], no_tk=["app/data"],
                                  rules=("no-tk",))
        self.assertEqual([f.rule for f in only], ["no-tk"])

    def test_a_tests_folder_inside_the_product_is_scanned_as_tests(self):
        self.write("app/__init__.py", "")
        self.write("app/testing/helper.py", """
            def hide(w):
                w.grid_remove()
            """)
        self.write("app/tests/test_x.py", """
            def test_it(root):
                root.mainloop()
            """)
        found, n = scans.scan_tree(self.root, product=["app"], tests=["app/tests"], support=["app/testing"])
        self.assertEqual(n, 3)
        self.assertEqual([(f.file, f.rule) for f in found], [("app/tests/test_x.py", "test-mainloop")])

    def test_a_file_that_is_not_utf8_is_a_finding_and_not_a_crash(self):
        path = os.path.join(self.root, "bad.py")
        with open(path, "wb") as fh:
            fh.write(b"x = '\xff\xfe latin'\n")
        found = scans.scan_file(path, "support", self.root)
        self.assertEqual([(f.file, f.rule) for f in found], [("bad.py", "syntax")])


class OwnFilesTest(unittest.TestCase):
    def test_the_testing_tools_pass_their_own_scans(self):
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        # the project's own folders, whatever the package is called (the scaffold renames app)
        local = tuple(n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)) and not n.startswith("."))
        found = []
        for folder in ("tkkit/testing", "tools", "checks"):
            for path in scans.python_files(os.path.join(root, folder)):
                found += scans.scan_file(path, "support", root, local=local)
        for path in scans.python_files(os.path.join(root, "tests", "kit")):
            if os.path.basename(path).startswith("test_testing_"):
                found += scans.scan_file(path, "test", root, local=local)
        self.assertEqual([scans.format_finding(f) for f in found], [])


if __name__ == "__main__":
    unittest.main()
