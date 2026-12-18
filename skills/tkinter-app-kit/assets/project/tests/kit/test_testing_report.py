"""tkkit.testing.report: the page is read back and must say what the results say. Every count of
the summary equals the count in the data; a failing run is FAIL on top and names what failed; each
moved widget is a marked row; a timing that was not measured is never among the met ones; the page
is one file that asks nothing of the network.
"""
import json
import os
import shutil
import tempfile
import unittest
from html.parser import HTMLParser

from tkkit.testing import report


class Page(HTMLParser):
    """The parts of a report page a test asks about."""

    def __init__(self, text):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.counts, self.ids, self.hrefs, self.srcs = {}, set(), [], []
        self.classes = {}           # class -> how many elements carry it
        self.rows = []              # (classes of a <tr>, its text)
        self.tile_class = {}        # count name -> classes of its tile
        self.verdict = None
        self.summary = None
        self.scripts_with_src = 0
        self.links = 0
        self._count = self._row = self._script = None
        self._tile = ""
        self.text = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for c in (a.get("class") or "").split():
            self.classes[c] = self.classes.get(c, 0) + 1
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "a" and a.get("href"):
            self.hrefs.append(a["href"])
        if tag == "img":
            self.srcs.append(a.get("src", ""))
        if tag == "link":
            self.links += 1
        if tag == "div" and "tile" in (a.get("class") or "").split():
            self._tile = a.get("class")
        if "data-count" in a:
            self._count = a["data-count"]
            self.tile_class[self._count] = self._tile
        if "data-verdict" in a and a.get("id") == "verdict":
            self.verdict = a["data-verdict"]
        if tag == "tr":
            self._row = [a.get("class") or "", ""]
        if tag == "script":
            self.scripts_with_src += 1 if a.get("src") else 0
            self._script = a.get("id") or ""

    def handle_endtag(self, tag):
        if tag == "tr" and self._row is not None:
            self.rows.append(tuple(self._row))
            self._row = None
        if tag == "script":
            self._script = None

    def handle_data(self, data):
        if self._script == "summary":
            self.summary = json.loads(data)
            return
        self.text.append(data)
        if self._count is not None:
            self.counts[self._count] = int(data)
            self._count = None
        if self._row is not None:
            self._row[1] += data


def layout_row(name, status="same", delta=""):
    return {"name": name, "x": 0, "y": 10, "w": 300, "h": 40, "mapped": True, "status": status, "delta": delta}


def step(sid, tab, state, **more):
    base = {"id": sid, "n": int(sid[-2:]), "tab": tab, "state": state, "actions": "select tab %s" % tab,
            "seconds": 0.21, "errors": [], "capture": {"file": "captures/run-1/%s.png" % sid,
                                                       "size": [1280, 775], "sha256": "ab" * 32, "uniform": False},
            "capture_note": "", "layout": [layout_row("bar"), layout_row("table")], "overflow": [], "cut": [],
            "charts": [], "expected": [],
            "stall": {"p50": 5.0, "p95": 9.0, "p99": 11.0, "max": 12.5, "over_50": 0, "over_100": 0, "n": 40,
                      "source": "a tick sampler"}}
    base.update(more)
    return base


def passing():
    return {
        "title": "Check report", "project": "sample", "command": "python checks/check.py",
        "interpreter": "Python 3.8.20, Tk 8.6.12",
        "tests": [{"name": "tests (test*.py)", "ok": True, "ran": 42, "seconds": 3.2, "not_passed": [],
                   "blocks": [], "skipped": [], "problems": []}],
        "timing": [{"test": "tests.ui.test_a.T.test_fill", "verdict": "met", "text": "fill: 0.21 s (budget 1.00 s)"}],
        "scans": {"files": 30, "findings": []},
        "windows": {"polls": 120, "violations": [], "proved": True},
        "walks": [{"label": "1280 x 775 at 96 dpi (scale 1.00)", "size": [1280, 775], "dpi": 96, "errors": [],
                   "identical": [],
                   "steps": [step("w1-s01", "Table", "empty"),
                             step("w1-s02", "Table", "loaded",
                                  expected=[{"key": "table.rows", "expected": "4", "got": "4", "ok": True}])]}],
    }


def failing():
    r = passing()
    r["tests"].append({"name": "tests/e2e (test*.py)", "ok": False, "ran": 5, "seconds": 9.0,
                       "not_passed": ["FAIL: test_x (tests.e2e.test_a.T)", "ERROR: test_y (tests.e2e.test_a.T)"],
                       "blocks": ["=====\nFAIL: test_x (tests.e2e.test_a.T)\n-----\nAssertionError: 3 != 4 <b>&"],
                       "skipped": [["tests.e2e.test_a.T.test_z", "'budget not shown: draw missed on a loaded machine'"]],
                       "problems": ["the tests under tests/e2e failed (2 not passed)"]})
    r["timing"] += [
        {"test": "t.T.test_b", "verdict": "noted", "text": "draw: 1.2 s (budget 1.0 s)"},
        {"test": "t.T.test_c", "verdict": "outlier", "text": "draw: 9.2 s (budget 1.0 s)"},
        {"test": "t.T.test_d", "verdict": "not shown", "text": "draw: 2.2 s (budget 1.0 s)"},
        {"test": "t.T.test_e", "verdict": "not measured", "text": "first paint: not measured (the tab is a stub)"},
        {"test": "t.T.test_f", "verdict": "not measured", "text": "export: not measured (no fixture yet)"},
    ]
    r["scans"]["findings"] = [{"file": "app/ui/tab.py", "line": 41, "rule": "layout-insert",
                               "text": "self.notice.grid_remove()", "message": "grid_remove() takes a widget out"}]
    r["windows"]["violations"] = ["visible on the screen: window 'Oops' (class TkTopLevel) at (0, 0, 9, 9), pid 7"]
    moved = "moved +0 px across, +18 px down ((0, 40, 300, 200) -> (0, 58, 300, 182))"
    r["walks"][0]["steps"] += [
        step("w1-s03", "Results", "loaded",
             layout=[layout_row("bar"), layout_row("results.body", "moved", moved),
                     layout_row("results.note", "allowed", "appeared")],
             overflow=[{"text": "row (0, 0, 400, 30) ends outside bar (0, 0, 300, 30) by 100 px right, 0 px down"}],
             cut=[{"name": "status", "text": "a very long file name", "need": 300, "room": 120}],
             charts=[{"name": "scatter", "violations": ["legend lies over the plot area", "tick labels overlap"],
                      "left_out": ["2 of 9 x tick labels"], "note": ""}]),
        step("w1-s04", "Results", "error", capture=None,
             capture_note="not taken: the view or the state is not the one asked for",
             errors=["expected table.rows = 0 before the capture, the app has 4"],
             expected=[{"key": "table.rows", "expected": "0", "got": "4", "ok": False}]),
    ]
    r["walks"][0]["identical"] = [["w1-s01", "w1-s02"]]
    r["walks"][0]["errors"] = ["app.close failed: RuntimeError: boom"]
    return r


class SummaryTest(unittest.TestCase):
    def test_a_clean_run_is_ok_and_counts_what_ran(self):
        c = report.summarize(passing())
        self.assertTrue(c["ok"])
        self.assertEqual((c["tests_ran"], c["suites"], c["steps"], c["captures"], c["met"]), (42, 1, 2, 2, 1))
        self.assertEqual([c[name] for name, _, fails in report.COUNTS if fails], [0] * 10)

    def test_every_kind_of_failure_is_counted(self):
        c = report.summarize(failing())
        self.assertFalse(c["ok"])
        want = {"steps": 4, "captures": 3, "test_failures": 2, "windows": 1, "moved": 1, "overflow": 1,
                "cut": 1, "chart_violations": 2, "identical": 2, "step_errors": 2, "outliers": 1,
                "scan_findings": 1, "noted": 1, "not_shown": 1, "not_measured": 2, "met": 1, "skipped": 1,
                "tests_ran": 47, "suites": 2}
        self.assertEqual(dict((k, c[k]) for k in want), want)

    def test_each_failing_count_alone_fails_the_report(self):
        cases = [("tests", lambda r: r["tests"][0].update(not_passed=["FAIL: t (x.T)"], ok=False)),
                 ("windows", lambda r: r["windows"]["violations"].append("a window")),
                 ("moved", lambda r: r["walks"][0]["steps"][1]["layout"][0].update(status="moved")),
                 ("outlier", lambda r: r["timing"].append({"test": "t", "verdict": "outlier", "text": ""})),
                 ("scan", lambda r: r["scans"]["findings"].append({"file": "a.py", "line": 1, "rule": "update"})),
                 ("identical", lambda r: r["walks"][0]["identical"].append(["w1-s01", "w1-s02"])),
                 ("error", lambda r: r["walks"][0]["steps"][0]["errors"].append("boom")),
                 ("timed out", lambda r: r["tests"][0].update(ok=False, problems=["did not finish"]))]
        for name, spoil in cases:
            with self.subTest(what=name):
                r = passing()
                spoil(r)
                self.assertFalse(report.summarize(r)["ok"])

    def test_what_does_not_fail_the_report(self):
        r = passing()
        r["timing"] += [{"test": "a", "verdict": "noted", "text": ""}, {"test": "b", "verdict": "not shown", "text": ""},
                        {"test": "c", "verdict": "not measured", "text": ""}]
        r["tests"][0]["skipped"] = [["a.T.test_b", "'why'"]]
        r["walks"][0]["steps"][1]["layout"][0]["status"] = "allowed"
        c = report.summarize(r)
        self.assertTrue(c["ok"])
        self.assertEqual((c["met"], c["not_measured"]), (1, 1), "not measured is never counted as met")

    def test_a_verdict_the_page_does_not_know_is_not_counted_as_met(self):
        r = passing()
        r["timing"].append({"test": "a", "verdict": "stub", "text": "TODO"})
        c = report.summarize(r)
        self.assertEqual((c["met"], c["not_measured"]), (1, 1))

    def test_step_problems(self):
        steps = failing()["walks"][0]["steps"]
        self.assertEqual([report.step_problems(s) for s in steps], [0, 0, 5, 1])

    def test_empty_results_are_a_page_and_not_an_error(self):
        c = report.summarize({})
        self.assertTrue(c["ok"])
        self.assertEqual(c["steps"], 0)
        self.assertIn("<!DOCTYPE html>", report.render({}))


class PageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tkkit-report-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def build(self, results):
        path = report.build_report(results, os.path.join(self.tmp, "report"))
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        return path, text, Page(text)

    def test_the_counts_on_the_page_are_the_counts_of_the_data(self):
        for results in (passing(), failing()):
            _, _, page = self.build(results)
            c = report.summarize(results)
            self.assertEqual(sorted(page.counts), sorted(name for name, _, _ in report.COUNTS))
            for name, _, _ in report.COUNTS:
                self.assertEqual(page.counts[name], c[name], name)
            self.assertEqual(page.summary, json.loads(json.dumps(c)))
            self.assertEqual(page.verdict, "PASS" if c["ok"] else "FAIL")

    def test_a_failing_page_marks_what_failed(self):
        _, text, page = self.build(failing())
        c = report.summarize(failing())
        self.assertEqual(len([r for r in page.rows if "moved" in r[0].split()]), c["moved"])
        self.assertEqual(len([r for r in page.rows if "allowed" in r[0].split()]), 1)
        moved = [r for r in page.rows if "moved" in r[0].split()][0][1]
        self.assertIn("results.body", moved)
        self.assertIn("+18 px down", moved)
        self.assertEqual(page.classes.get("violation"), c["chart_violations"])
        self.assertEqual(page.classes.get("finding"), c["scan_findings"])
        self.assertEqual(page.classes.get("window"), c["windows"])
        self.assertEqual(page.classes.get("identical"), 1)
        self.assertEqual(page.classes.get("failure"), 1)
        self.assertEqual(len([r for r in page.rows if "unmet" in r[0].split()]), 1)
        whole = " ".join(page.text)
        for said in ("FAIL: test_x (tests.e2e.test_a.T)", "AssertionError: 3 != 4 <b>&", "legend lies over the plot area",
                     "app/ui/tab.py:41", "window 'Oops'", "budget not shown", "by 100 px right",
                     "a very long file name", "app.close failed", "not taken: the view or the state",
                     "expected table.rows = 0 before the capture", "first paint: not measured"):
            self.assertIn(said, whole)
        self.assertNotIn("<b>&", text, "text from a run is escaped")
        self.assertIn("bad", page.tile_class["moved"])
        self.assertIn("bad", page.tile_class["test_failures"])

    def test_not_measured_is_amber_and_apart_from_met(self):
        _, _, page = self.build(failing())
        self.assertEqual((page.counts["met"], page.counts["not_measured"]), (1, 2))
        self.assertIn("warn", page.tile_class["not_measured"].split())
        self.assertNotIn("fine", page.tile_class["not_measured"].split())
        rows = [r[1] for r in page.rows if "not measured" in r[1]]
        self.assertEqual(len(rows), 2)
        _, _, clean = self.build(passing())
        self.assertNotIn("warn", clean.tile_class["not_measured"].split())

    def test_a_passing_page_says_pass_and_what_ran(self):
        _, text, page = self.build(passing())
        self.assertEqual(page.verdict, "PASS")
        whole = " ".join(page.text)
        self.assertIn("42 test(s) ran in 1 suite(s); 2 step(s) walked; nothing failed", whole)
        self.assertIn("Python 3.8.20, Tk 8.6.12", whole)
        self.assertIn("watcher proved", whole)
        self.assertIn("(40 sample(s), read by a tick sampler)", whole)
        self.assertEqual(page.classes.get("moved"), None)
        self.assertEqual(page.classes.get("bad"), None, "nothing on a passing page is marked bad")

    def test_every_link_inside_the_page_has_its_target_and_every_step_its_anchor(self):
        results = failing()
        _, _, page = self.build(results)
        inner = [h[1:] for h in page.hrefs if h.startswith("#")]
        self.assertTrue(inner)
        self.assertEqual(sorted(set(inner) - page.ids), [])
        for walk in results["walks"]:
            for s in walk["steps"]:
                self.assertIn(s["id"], page.ids)
        for anchor in ("summary-top", "verdict", "tests", "timing", "scans", "windows", "walk-1"):
            self.assertIn(anchor, page.ids)

    def test_the_page_is_one_file_that_asks_nothing_of_the_network(self):
        _, text, page = self.build(failing())
        self.assertEqual(page.scripts_with_src, 0)
        self.assertEqual(page.links, 0, "no stylesheet or font is linked")
        for ref in page.hrefs + page.srcs:
            self.assertFalse(ref.startswith(("http:", "https:", "//")), ref)
        self.assertNotIn("@import", text)
        self.assertNotIn("url(", text)
        self.assertIn("prefers-color-scheme: dark", text)
        self.assertEqual(sorted(set(page.srcs)), ["captures/run-1/w1-s01.png", "captures/run-1/w1-s02.png",
                                                  "captures/run-1/w1-s03.png"])

    def test_the_data_is_written_beside_the_page(self):
        path, _, _ = self.build(failing())
        self.assertEqual(os.path.basename(path), "index.html")
        with open(os.path.join(os.path.dirname(path), "results.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["summary"]["moved"], 1)
        self.assertEqual(data["walks"][0]["steps"][2]["tab"], "Results")
        self.assertIn("generated", data)


if __name__ == "__main__":
    unittest.main()
