"""W3-plot-fit-b: one rule for titles (contracts 3.3). The chart title, both axis titles and the
colour bar's title end at a word with "..." or are left out; no drawn text holds "..." anywhere but
at its end, or ends inside a parenthesis. Checked on every widget at the sizes of test_fit, and in
the code: no helper builds a middle ellipsis except `core.truncate_middle` (heat map column names,
R-30, and legend names, E-483), and no title reaches the canvas through another cut than
`truncate_words`."""
import ast
import os
import tkinter as tk
import unittest

import numpy as np

from semlab.plot import (BoxChart, HeatMap, Histogram, ImageView, WaferMap, set_auto_scale,
                         set_plot_scale)

from .test_fit import (KINDS, SIZES, USERS, ellipsis_faults, make_chart, text_faults, text_items,
                       titles_of)

PLOT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "semlab", "plot")
MORE_KINDS = ("box", "wafer", "heat", "histogram", "image")


def make_more(kind, parent, w, h):
    """The other widgets, with long titles and axis titles that hold parentheses."""
    rs = np.random.RandomState(3)
    if kind == "box":
        c = BoxChart(parent, width=w, height=h)
        c.set_title("Residuals per wafer (DIE, LOWO)")
        c.set_axis_labels("wafer (lot order)", "residual thickness (nm)")
        c.set_data(["W%02d (lot A)" % i for i in range(1, 7)], [rs.normal(0, 1, 40) for _ in range(6)])
    elif kind == "wafer":
        from semlab.plot.gallery import demo_wafer_dies
        c = WaferMap(parent, width=w, height=h)
        xi, yi, v = demo_wafer_dies()
        c.set_title("Wafer W03: GLR_FSW_L0 (die mean)")
        c.set_dies(xi, yi, v, unit="thickness (nm)")
    elif kind == "heat":
        from semlab.plot.gallery import fold_coefficients
        c = HeatMap(parent, width=w, height=h)
        v, rows, cols = fold_coefficients(6, 12)
        c.set_title("Coefficients per fold (STR, LOWO)")
        c.set_axis_labels("selected feature (standardised)", "validation fold")
        c.set_data(v, rows, cols, unit="coefficient (std)")
    elif kind == "histogram":
        c = Histogram(parent, width=w, height=h)
        c.set_title("Residuals of the selected model (DIE)")
        c.set_axis_labels("residual thickness (nm)", "count of dies")
        c.set_data(rs.normal(0, 1, 300), marker=0.4, marker_label="TEM 40.4 nm   die (3,-1)", unit="nm")
    else:
        from semlab.plot.gallery import demo_image
        c = ImageView(parent, width=w, height=h)
        c.set_title("SEM image W03 die (3,-1) structure P17")
        c.set_image(demo_image(400, 300))
    return c


class TitleRuleTest(unittest.TestCase):
    """Every widget at 320x260, 480x360 and 640x480, at 100, 150 and 250 %, on displays 1.0 and
    1.25: no middle ellipsis, no cut inside a parenthesis, no title cut inside a word, and no text
    off the canvas or over another."""

    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.scaling = cls.root.tk.call("tk", "scaling")

    @classmethod
    def tearDownClass(cls):
        cls.root.tk.call("tk", "scaling", cls.scaling)
        cls.root.update_idletasks()
        cls.root.destroy()

    def tearDown(self):
        set_plot_scale(1.0)
        set_auto_scale(True)
        self.root.tk.call("tk", "scaling", self.scaling)

    def walk(self, display):
        self.root.tk.call("tk", "scaling", display * 96.0 / 72.0)
        cut = 0
        seen = 0
        for kind in KINDS + MORE_KINDS:
            for w, h in SIZES:
                top = tk.Toplevel(self.root)       # a fresh withdrawn window per size
                top.withdraw()
                try:
                    set_plot_scale(1.0)
                    c = (make_chart if kind in KINDS else make_more)(kind, top, w, h)
                    c.pack()
                    self.root.update()
                    for u in USERS:
                        set_plot_scale(u)
                        c.redraw()
                        where = "%s %dx%d user %.1f display %.2f" % (kind, w, h, u, display)
                        self.assertEqual(c._size(), (w, h), where)
                        self.assertEqual(ellipsis_faults(c, titles_of(c)), [], where)
                        if kind != "image":
                            self.assertEqual(text_faults(c), [], where)
                        texts = [c.itemcget(i, "text") for i in text_items(c)]
                        seen += len(texts)
                        cut += sum(t.endswith("...") for t in texts)
                finally:
                    top.destroy()
        print("title rule: display %.2f, %d texts drawn, %d cut at their end, none in the middle"
              % (display, seen, cut))

    def test_display_1_0(self):
        self.walk(1.0)

    def test_display_1_25(self):
        self.walk(1.25)


# ------------------------------------------------------------------------------- the code scan

# heat map column names and legend names differ at their end (R-30, E-483): the one middle cut
ALLOWED_MIDDLE = {("core.py", "truncate_middle")}
TITLE_ATTRS = {"_title_text", "_title_full", "_xlabel", "_ylabel", "_unit", "unit"}
OTHER_CUTS = {"truncate_text", "truncate_middle"}


def _is_dots(node):
    return isinstance(node, ast.Constant) and node.value == "..." or (
        isinstance(node, ast.Str) and getattr(node, "s", None) == "...")


def _names(node):
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Attribute):
            out.add(n.attr)
        elif isinstance(n, ast.Name):
            out.add(n.id)
    return out


def scan_source(name, src):
    """Faults in one module: a middle ellipsis built outside ALLOWED_MIDDLE (`a + "..." + b`), and a
    title, axis title or colour bar title handed to a cut other than `truncate_words`."""
    tree = ast.parse(src)
    faults = []

    def visit(node, func):
        for child in ast.iter_child_nodes(node):
            f = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else func
            if isinstance(child, ast.BinOp) and isinstance(child.op, ast.Add):
                # (x + "...") + y with y not the empty string
                left = child.left
                if (isinstance(left, ast.BinOp) and isinstance(left.op, ast.Add) and _is_dots(left.right)
                        and (name, f) not in ALLOWED_MIDDLE):
                    faults.append("%s:%d %s builds a middle ellipsis" % (name, child.lineno, f))
            if isinstance(child, ast.Call):
                callee = child.func.attr if isinstance(child.func, ast.Attribute) else getattr(child.func, "id", "")
                if callee in OTHER_CUTS and child.args[1:2] and _names(child.args[1]) & TITLE_ATTRS:
                    faults.append("%s:%d %s cuts a title with %s" % (name, child.lineno, f, callee))
            visit(child, f)
    visit(tree, None)
    return faults


class TitleCodeScanTest(unittest.TestCase):
    def test_no_middle_ellipsis_and_one_cut_for_titles(self):
        faults = []
        files = sorted(f for f in os.listdir(PLOT_DIR) if f.endswith(".py"))
        self.assertIn("core.py", files)
        for f in files:
            with open(os.path.join(PLOT_DIR, f), encoding="utf-8") as fh:
                faults += scan_source(f, fh.read())
        self.assertEqual(faults, [])

    def test_the_scan_sees_what_it_looks_for(self):
        bad = ("def cut(p, s):\n    return s[:3] + '...' + s[-3:]\n"
               "def title(self, p):\n    return truncate_text(p, self._ylabel, 10)\n")
        got = scan_source("x.py", bad)
        self.assertEqual(len(got), 2, got)
        ok = ("def truncate_middle(p, s):\n    return s[:3] + '...' + s[-3:]\n"
              "def title(self, p):\n    return truncate_words(p, self._ylabel, 10)\n")
        self.assertEqual(scan_source("core.py", ok), [])


if __name__ == "__main__":
    unittest.main()
