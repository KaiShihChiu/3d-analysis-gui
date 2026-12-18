"""Headless-browser tests of the wireframe review page (tools/wireframe/page.html).

OPTIONAL: these are not part of the kit's standard check. They need the `playwright` Python package
and a Chromium it can start (nothing is downloaded here). Without them every test is skipped and
says why. Run from the project root with a Python that has playwright:

    py -3.12 -m unittest tests.browser.test_wireframe_page -v

Always headless. Chromium by default; WF_ENGINES=chromium,firefox,webkit adds the others when they are
installed. The page is opened both as file:// and through tools.wireframe.serve, on a COPY of a screen
set in a temp folder (a built-in fixture; WF_SET=<screen set folder> adds a real set, copied). WF_SHOTS=<folder>
keeps the screenshots (default: a temp folder, printed at the end).

Every test fails on any console error or warning, page error, failed request, or a request to anything
but the page itself and its own /submit.
"""
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))           # the project root (holds tools/)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    from playwright.sync_api import sync_playwright  # tkkit: allow import - optional, the test skips without it
    HAVE_PW = True
except ImportError:                                      # pragma: no cover
    sync_playwright = None
    HAVE_PW = False

from tools.wireframe import feedback, layout, render, rounds, schema, serve   # noqa: E402
from tools.wireframe import next as wf_next                                      # noqa: E402

ZH = "結構測試：這個區域要改，請加大「表格」"      # Traditional Chinese
ZH2 = "整個程式的意見：可以。✓ \U0001F600"

FIXTURE = {
    "schema": 1,
    "title": "Lab viewer 實驗室",
    "sizes": ["1920x1080", "1280x775"],
    "context_bar": "Scope: project, dataset",
    "status_bar": "message | jobs | progress",
    "tabs": [
        {"id": "data", "title": "Data", "main": "rows",
         "layout": {"dir": "row", "children": [
             {"id": "filters", "title": "Filters", "kind": "form", "size": "260px",
              "controls": [{"label": "Dataset", "type": "dropdown"},
                           {"label": "Mode", "type": "segmented", "options": ["All", "Mine"]},
                           {"label": "Load", "type": "primary"}, {"label": "Smooth", "type": "slider"},
                           {"label": "Name", "type": "entry"}, {"label": "Keep", "type": "check"}],
              "states": {"empty": "controls disabled", "loading": "busy", "loaded": "the choices", "error": "the message"}},
             {"id": "rows", "title": "Rows", "kind": "table", "size": 3,
              "states": {"empty": "header and a sentence", "loading": "old rows stale", "loaded": "rows", "error": "message in slot"}},
             {"dir": "col", "size": 2, "children": [
                 {"id": "side-chart", "title": "Side chart", "kind": "chart", "size": 2,
                  "states": {"empty": "axes", "loading": "last chart", "loaded": "points", "error": "message"}},
                 {"id": "side-info", "title": "Info", "kind": "text", "size": 1,
                  "states": {"empty": "nothing", "loading": "wait", "loaded": "text", "error": "message"}}]}]}},
        {"id": "fit", "title": "Fit", "steps": [
            {"id": "fit-choose", "title": "Choose", "main": "fit-chart",
             "layout": {"id": "fit-chart", "title": "Preview", "kind": "chart",
                        "controls": [{"label": "Smoothing", "type": "slider"}],
                        "states": {"empty": "axes", "loading": "last", "loaded": "points", "error": "message"}}},
            {"id": "fit-run", "title": "Run", "main": "fit-note",
             "layout": {"id": "fit-note", "title": "To be designed", "kind": "placeholder"}}]},
        {"id": "model", "title": "Model", "pages": [
            {"id": "m-val", "title": "Validate", "main": "m-table",
             "layout": {"dir": "col", "children": [
                 {"id": "m-table", "title": "Scores", "kind": "table", "size": 2,
                  "states": {"empty": "e", "loading": "l", "loaded": "scores", "error": "x"}},
                 {"id": "m-list", "title": "Folds", "kind": "list", "size": 1,
                  "states": {"empty": "e", "loading": "l", "loaded": "folds", "error": "x"}}]}},
            {"id": "m-cmp", "title": "Compare", "main": "m-img",
             "layout": {"id": "m-img", "title": "Image", "kind": "image",
                        "states": {"empty": "e", "loading": "l", "loaded": "an image", "error": "x"}}}]},
    ],
}

_PW = {}
SHOTS = {}


def io_open(path):
    return io.open(path, "r", encoding="utf-8")


def _engines():
    names = [n.strip() for n in os.environ.get("WF_ENGINES", "chromium").split(",") if n.strip()]
    return [n for n in names if n in ("chromium", "firefox", "webkit")] or ["chromium"]


def setUpModule():
    if not HAVE_PW:
        return
    SHOTS["dir"] = os.environ.get("WF_SHOTS") or tempfile.mkdtemp(prefix="wf-shots-")
    if not os.path.isdir(SHOTS["dir"]):
        os.makedirs(SHOTS["dir"])
    _PW["pw"] = sync_playwright().start()
    _PW["browsers"] = {}
    for name in _engines():
        try:
            _PW["browsers"][name] = getattr(_PW["pw"], name).launch(headless=True)
        except Exception as e:                           # not installed: say so, test the others
            sys.stderr.write("wireframe browser tests: %s not available (%s)\n" % (name, str(e).splitlines()[0]))
    if not _PW["browsers"]:
        _PW["pw"].stop()
        _PW.clear()
        raise unittest.SkipTest("no headless browser could be started by playwright")


def tearDownModule():
    for b in _PW.get("browsers", {}).values():
        b.close()
    if _PW.get("pw"):
        _PW["pw"].stop()
    if SHOTS.get("dir"):
        sys.stderr.write("wireframe browser tests: screenshots in %s\n" % SHOTS["dir"])


def write_fixture(set_dir, data=None, n=1):
    folder = os.path.join(set_dir, "round-%d" % n)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(os.path.join(folder, "wireframe.json"), "w", encoding="utf-8") as fh:
        json.dump(data or FIXTURE, fh, ensure_ascii=False, indent=2)
    return folder


def titles_of(data, path):
    """The titles of the nodes of a leaf page path (leaf_pages gives the nodes)."""
    return [n["title"] for n in path]


class Served(object):
    """tools.wireframe.serve on a screen set, in a thread."""

    def __init__(self, set_dir):
        self.server = serve.make_server(set_dir)
        self.url = "http://127.0.0.1:%d/" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.daemon = True
        self.thread.start()
        self.closed = False

    def exited(self, wait=5.0):
        self.thread.join(wait)
        return not self.thread.is_alive()

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.thread.is_alive():
            self.server.shutdown()
            self.thread.join(5)
        self.server.server_close()


class PageCase(unittest.TestCase):
    """One browser context and page per test; any console or page error, failed or foreign request fails it."""
    engine = "chromium"
    mode = "file"                  # "file" or "served"
    viewport = (1600, 900)
    touch = False
    init_scripts = ()
    expect_failed_requests = False

    @classmethod
    def setUpClass(cls):
        if not HAVE_PW:
            raise unittest.SkipTest("playwright is not importable (pip install playwright; this suite downloads no browser)")
        if cls.engine not in _PW.get("browsers", {}):
            raise unittest.SkipTest("%s is not installed for playwright" % cls.engine)

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wf-page-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.set_dir = os.path.join(self.tmp, "set")
        self.prepare_set()
        render.render(self.set_dir)
        self.served = None
        if self.mode == "served":
            self.served = Served(self.set_dir)
            self.addCleanup(self.served.close)
        self.problems = []
        self.requests = []
        self.dialogs = []
        kw = {"viewport": {"width": self.viewport[0], "height": self.viewport[1]}, "accept_downloads": True}
        if self.touch:
            kw["has_touch"] = True
        self.ctx = _PW["browsers"][self.engine].new_context(**kw)
        self.addCleanup(self.ctx.close)
        for s in self.init_scripts:
            self.ctx.add_init_script(s)
        self.page = self.ctx.new_page()
        self.page.set_default_timeout(5000)
        self.page.on("console", self._console)
        self.page.on("pageerror", lambda e: self.problems.append("pageerror: %s" % e))
        self.page.on("request", self._request)
        self.page.on("requestfailed", self._failed)
        self.page.on("dialog", self._dialog)

    def prepare_set(self):
        write_fixture(self.set_dir)

    def _dialog(self, d):
        self.dialogs.append((d.type, d.message))
        d.accept()

    def _console(self, msg):
        if msg.type in ("error", "warning"):
            self.problems.append("console %s: %s" % (msg.type, msg.text))

    def _failed(self, r):
        if not self.expect_failed_requests:
            self.problems.append("request failed: %s" % r.url)

    def _request(self, req):
        url = req.url
        self.requests.append((req.method, url))
        if url.startswith(("file:", "blob:", "data:", "about:")):
            return
        if self.served and url.startswith(self.served.url):
            return
        self.problems.append("foreign request: %s %s" % (req.method, url))

    def tearDown(self):
        self.assertEqual([], self.problems, "console / page errors or foreign requests")

    # ---- helpers ----
    def open(self):
        if self.served:
            url = self.served.url
        else:
            url = "file:///" + os.path.join(self.set_dir, "index.html").replace("\\", "/").lstrip("/")
        self.page.goto(url)
        self.page.wait_for_selector("#win .region")

    def shot(self, name):
        path = os.path.join(SHOTS["dir"], "%s-%s-%s.png" % (self.engine, self.mode, name))
        self.page.screenshot(path=path)
        return path

    def js(self, expr, arg=None):
        return self.page.evaluate(expr) if arg is None else self.page.evaluate(expr, arg)

    def regions_dom(self):
        return self.js("""() => { var o = {}; var n = document.querySelectorAll('#win .region');
            for (var i = 0; i < n.length; i++) { var s = n[i].style;
              o[n[i].getAttribute('data-region')] = [parseFloat(s.left), parseFloat(s.top), parseFloat(s.width), parseFloat(s.height)]; }
            return o; }""")

    def nav(self, level, title):
        """Click a tab (level 0), step or sub-page (level 1...) of the window by its title."""
        if level == 0:
            loc = self.page.locator("#win .bar:not(.sw):not(.ctx):not(.status) .nav")
        else:
            loc = self.page.locator("#win .bar.sw").nth(level - 1).locator(".nav")
        loc.filter(has_text=title).first.click()

    def go(self, path_titles):
        for i, t in enumerate(path_titles):
            self.nav(i, t)

    def size_button(self, key):
        self.page.locator("#g-size button", has_text=key).click()

    def state_button(self, key):
        self.page.locator("#g-state button", has_text=key).click()

    def draw_button(self):
        return self.page.locator("#g-draw button").first

    def win_geometry(self):
        return self.js("""() => { var r = document.getElementById('win').getBoundingClientRect();
            return {left: r.left, top: r.top, width: r.width, height: r.height}; }""")

    def region_client(self, rid):
        return self.js("""(id) => { var r = document.querySelector('#win .region[data-region="' + id + '"]').getBoundingClientRect();
            return {left: r.left, top: r.top, width: r.width, height: r.height}; }""", rid)

    def draft(self):
        """The one saved draft (comments, marks) in localStorage, or None."""
        got = self.js("""() => { try { var k = Object.keys(localStorage); return k.length ? localStorage.getItem(k[0]) : null; } catch (e) { return null; } }""")
        return json.loads(got) if got else None

    def storage_keys(self):
        return self.js("() => Object.keys(localStorage)")

    def drag_in_region(self, rid, dx0, dy0, dx1, dy1, steps=4):
        """Mouse drag from offsets (client pixels) inside a region."""
        rc = self.region_client(rid)
        self.page.mouse.move(rc["left"] + dx0, rc["top"] + dy0)
        self.page.mouse.down()
        self.page.mouse.move(rc["left"] + dx1, rc["top"] + dy1, steps=steps)
        self.page.mouse.up()


class Behaviour(object):
    """The tests every opening mode (file:// and served) runs."""

    def test_loads_and_draws_every_region_of_every_view(self):
        self.open()
        data = schema.load(os.path.join(self.set_dir, "round-1", "wireframe.json"))
        leafs = list(schema.leaf_pages(data))
        checked = 0
        for size_key, w, h in schema.sizes_of(data):
            self.size_button(size_key)
            self.assertEqual("on", self.page.locator("#g-size button", has_text=size_key).get_attribute("class"))
            for path, pg in leafs:
                self.go(titles_of(data, path))
                want = layout.page_rects(data, path, pg, w, h)
                got = self.regions_dom()
                self.assertEqual(sorted(want), sorted(got), "regions of %s at %s" % (path, size_key))
                for rid, box in want.items():
                    self.assertEqual([float(v) for v in box], got[rid], "box of %s" % rid)
                self.assertEqual(w, int(self.js("parseFloat(document.getElementById('win').style.width)")))
                checked += 1
        self.assertEqual(len(leafs) * len(data["sizes"]), checked)
        self.assertEqual(sum(1 for _ in schema.regions_of(leafs[-1][1]["layout"])), self.js("document.querySelectorAll('#win .region').length"))

    def test_state_switch_changes_the_captions(self):
        self.open()
        for state, text in (("empty", "header and a sentence"), ("loading", "old rows stale"),
                            ("loaded", "rows"), ("error", "message in slot")):
            self.state_button(state)
            self.assertEqual(text, self.js("document.querySelector('#win .region[data-region=rows] .cap').textContent"))
            self.assertEqual(state, self.page.locator("#g-state button.on").inner_text())
        self.state_button("error")
        self.assertEqual(0, self.js("document.querySelectorAll('#win .region[data-region=rows] .sk').length"))
        self.state_button("loaded")
        self.assertEqual(1, self.js("document.querySelectorAll('#win .region[data-region=rows] .sk').length"))

    def test_fit_to_window_follows_the_viewport(self):
        self.open()
        scales = []
        for vw, vh in ((1600, 900), (1100, 700), (2400, 1300), (1024, 700)):
            self.page.set_viewport_size({"width": vw, "height": vh})
            self.page.wait_for_timeout(120)
            g = self.win_geometry()
            wrap = self.js("""() => { var r = document.getElementById('stagewrap').getBoundingClientRect(); return {r: r.right, b: r.bottom}; }""")
            self.assertLessEqual(g["left"] + g["width"], wrap["r"] + 0.5, "window inside the stage at %dx%d" % (vw, vh))
            self.assertLessEqual(g["top"] + g["height"], wrap["b"] + 0.5, "window inside the stage at %dx%d" % (vw, vh))
            self.assertAlmostEqual(g["width"] / g["height"], 1920.0 / 1080.0, delta=0.02)
            scales.append(g["width"] / 1920.0)
            self.assertFalse(self.js("document.documentElement.scrollWidth > window.innerWidth + 1"), "page scrolls sideways")
        self.assertGreater(scales[0], scales[1])
        self.assertGreater(scales[2], scales[0])

    def test_zoom_100_percent_scrolls_and_marks_stay_in_window_pixels(self):
        self.open()
        self.page.locator("#g-zoom button", has_text="100%").click()
        g = self.win_geometry()
        self.assertAlmostEqual(1922, g["width"], delta=1)
        self.assertTrue(self.js("document.getElementById('stagewrap').scrollWidth > document.getElementById('stagewrap').clientWidth"))
        self.draw_button().click()
        base = self.regions_dom()["filters"]
        rc = self.region_client("filters")
        self.page.mouse.move(rc["left"] + 20, rc["top"] + 60)
        self.page.mouse.down()
        self.page.mouse.move(rc["left"] + 120, rc["top"] + 160, steps=4)
        self.page.mouse.up()
        pts = self.draft()["marks"][0]["points"]
        self.assertAlmostEqual(base[0] + 20, pts[0][0], delta=1.01)
        self.assertAlmostEqual(base[1] + 60, pts[0][1], delta=1.01)
        self.assertAlmostEqual(100, pts[1][0] - pts[0][0], delta=1.01)
        self.page.locator("#g-zoom button", has_text="Fit").click()
        self.assertLess(self.win_geometry()["width"], 1700)
        self.assertEqual("rect", self.js("document.querySelector('#marks rect') ? 'rect' : ''"))

    def test_tab_step_page_navigation(self):
        self.open()
        self.go(["Fit", "Run"])
        self.assertEqual(["fit-note"], sorted(self.regions_dom()))
        self.nav(1, "Choose")
        self.assertEqual(["fit-chart"], sorted(self.regions_dom()))
        self.go(["Model", "Compare"])
        self.assertEqual(["m-img"], sorted(self.regions_dom()))
        self.go(["Data"])
        self.assertIn("rows", self.regions_dom())
        self.assertEqual("Data", self.js("document.querySelector('#win .bar:not(.sw):not(.ctx) .nav.on').textContent"))

    def test_region_click_opens_editor_verdict_save_edit_remove(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.assertIn("Region: Rows", self.js("document.getElementById('editor').textContent"))
        self.assertEqual("region-text", self.js("document.activeElement.id"))
        self.page.locator("#editor .verdicts .v-change").click()
        self.assertEqual("true", self.page.locator("#editor .v-change").get_attribute("aria-pressed"))
        self.page.locator("#region-text").fill(ZH)
        item = self.page.locator("#list .item")
        self.assertEqual(1, item.count())
        self.assertEqual(ZH, item.locator("textarea").input_value())
        self.assertIn("Region rows", item.locator("strong").inner_text())
        self.assertEqual("1", self.page.locator("#win .region[data-region=rows] .cnt").inner_text())
        item.locator("textarea").fill(ZH + "!")                      # edit from the list; the editor follows
        self.page.locator("#win .region[data-region=rows]").click()
        self.assertEqual(ZH + "!", self.page.locator("#region-text").input_value())
        item.locator(".v-remove").click()
        self.assertEqual("true", self.page.locator("#list .item .v-remove").get_attribute("aria-pressed"))
        self.assertEqual("remove", self.draft()["comments"][0]["verdict"])
        self.assertEqual(ZH + "!", self.draft()["comments"][0]["text"])
        self.page.locator("#editor .v-remove").click()                # toggles off; the text keeps the comment
        self.assertEqual("", self.draft()["comments"][0]["verdict"])
        self.page.locator("#list .item button", has_text=re.compile("^Remove$")).click()
        self.assertEqual(0, self.page.locator("#list .item").count())
        self.assertEqual(0, self.page.locator("#win .region[data-region=rows] .cnt").count())
        self.assertEqual([], self.draft()["comments"])

    def test_clearing_text_and_verdict_drops_the_comment(self):
        self.open()
        self.page.locator("#win .region[data-region=filters]").click()
        self.page.locator("#editor .v-keep").click()
        self.assertEqual(1, self.page.locator("#list .item").count())
        self.page.locator("#editor .v-keep").click()
        self.assertEqual(0, self.page.locator("#list .item").count())
        self.page.locator("#region-text").fill("abc")
        self.page.locator("#region-text").fill("")
        self.assertEqual(0, self.page.locator("#list .item").count())

    def test_typing_one_key_at_a_time_keeps_focus_and_text(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#region-text").type("hello world", delay=5)
        self.assertEqual("hello world", self.page.locator("#region-text").input_value())
        self.assertEqual("region-text", self.js("document.activeElement.id"))
        self.assertEqual("hello world", self.page.locator("#list .item textarea").input_value())
        self.page.locator("#general textarea").first.type("page note", delay=5)
        self.assertEqual("page note", self.page.locator("#general textarea").first.input_value())
        self.assertEqual("TEXTAREA", self.js("document.activeElement.tagName"))

    def test_keyboard_reaches_every_form(self):
        self.open()
        seen = []
        self.page.locator("#ttl").click()
        for _ in range(70):
            self.page.keyboard.press("Tab")
            seen.append(self.js("""() => { var a = document.activeElement; return [a.tagName, a.id || '', a.getAttribute('data-region') || '', (a.textContent || '').slice(0, 20)].join('|'); }"""))
        text = "\n".join(seen)
        for want in ("BUTTON|||Draw", "SPAN|||Data", "DIV||rows|", "SELECT|round-sel", "TEXTAREA", "BUTTON|||Send comments", "BUTTON|||Approve this round"):
            self.assertIn(want, text, "Tab never reached %s" % want)
        self.page.focus("#win .region[data-region=rows]")          # Enter on a region: editor, focus in the text
        self.page.keyboard.press("Enter")
        self.assertEqual("region-text", self.js("document.activeElement.id"))
        self.page.keyboard.press("Shift+Tab")
        self.assertEqual("remove", self.js("document.activeElement.textContent"))
        self.page.keyboard.press("Shift+Tab")
        self.page.keyboard.press("Space")
        self.assertEqual("true", self.page.locator("#editor .v-change").get_attribute("aria-pressed"))
        self.page.focus("#win .bar:not(.sw):not(.ctx) .nav >> text=Fit")     # Enter and Space on tabs and steps
        self.page.keyboard.press("Enter")
        self.assertEqual(["fit-chart"], sorted(self.regions_dom()))
        self.assertEqual("fit", self.js("document.activeElement.getAttribute('data-nav')"), "the keyboard keeps its place on the tab")
        self.page.focus("#win .bar.sw .nav >> text=Run")
        self.page.keyboard.press("Space")
        self.assertEqual(["fit-note"], sorted(self.regions_dom()))
        self.assertEqual("fit-run", self.js("document.activeElement.getAttribute('data-nav')"))
        self.assertEqual("true", self.js("document.activeElement.getAttribute('aria-pressed')"))
        self.page.focus("#win .bar:not(.sw):not(.ctx) .nav >> text=Data")
        self.page.keyboard.press("Space")
        self.assertIn("rows", self.regions_dom())
        self.page.focus("#win .region[data-region=rows]")
        self.page.keyboard.press("Space")
        self.assertEqual("region-text", self.js("document.activeElement.id"))

    def _draw_at_known_place(self, shape, viewport):
        """Draw at known window-pixel places (found from the region's own on-screen box) and compare."""
        self.page.set_viewport_size({"width": viewport[0], "height": viewport[1]})
        self.page.wait_for_timeout(150)
        if self.draw_button().inner_text() == "Draw":
            self.draw_button().click()
        self.page.locator("#g-draw button", has_text="Rectangle" if shape == "rect" else "Freehand").click()
        base = self.regions_dom()["rows"]                      # x, y, w, h in window pixels
        rc = self.region_client("rows")
        scale = rc["width"] / float(base[2])
        a, b = (base[0] + 40, base[1] + 60), (base[0] + base[2] - 40, base[1] + base[3] - 50)
        if shape == "rect":
            pts = [a, b]
        else:
            pts = [a, (a[0] + 80, a[1] + 20), (a[0] + 150, a[1] + 120), (a[0] + 60, a[1] + 200), b]
        px = [(rc["left"] + (x - base[0]) * scale, rc["top"] + (y - base[1]) * scale) for x, y in pts]
        sy0 = self.js("window.pageYOffset")
        self.page.mouse.move(*px[0])
        self.page.mouse.down()
        for p in px[1:]:
            self.page.mouse.move(p[0], p[1], steps=6)
        self.page.mouse.up()
        sy1 = self.js("window.pageYOffset")           # a narrow page scrolls down to the new mark's text box
        marks = self.draft()["marks"]
        self.assertTrue(marks, "no mark stored")
        m = marks[-1]
        self.assertEqual(shape, m["shape"])
        if shape == "rect":
            self.assertEqual(2, len(m["points"]))
            for got, want in zip(m["points"], pts):
                self.assertAlmostEqual(got[0], want[0], delta=1.01)
                self.assertAlmostEqual(got[1], want[1], delta=1.01)
        else:
            self.assertGreater(len(m["points"]), 5)
            for want in pts:
                near = min(abs(p[0] - want[0]) + abs(p[1] - want[1]) for p in m["points"])
                self.assertLessEqual(near, 4, "freehand point near %s missing" % (want,))
            self.assertAlmostEqual(min(p[0] for p in m["points"]), min(p[0] for p in pts), delta=1.01)
        self.assertEqual("rows", m["region"], "the region under the centre")
        self.assertEqual({"size": "1920x1080", "tab": "data", "step": "", "path": ["data"], "state": "loaded"}, m["view"])
        self.assertEqual(1, self.js("document.querySelectorAll('#marks %s').length" % ("rect" if shape == "rect" else "polyline")))
        # the drawn shape sits where the mouse was: its on-screen box equals the dragged box
        sc = self.js("""() => { var s = document.querySelector('#marks rect, #marks polyline').getBoundingClientRect(); return [s.left, s.top, s.right, s.bottom]; }""")
        self.assertAlmostEqual(sc[0], min(p[0] for p in px), delta=3.0)
        self.assertAlmostEqual(sc[1], min(p[1] for p in px) + sy0 - sy1, delta=3.0)
        return m

    def test_rectangle_mark_in_window_pixels_at_two_zoom_levels(self):
        self.open()
        m1 = self._draw_at_known_place("rect", (1600, 900))
        self.page.locator("#list .item button", has_text=re.compile("^Remove$")).first.click()
        self.assertEqual(0, self.js("document.querySelectorAll('#marks rect').length"))
        m2 = self._draw_at_known_place("rect", (1100, 700))
        for a, b in zip(m1["points"], m2["points"]):
            self.assertAlmostEqual(a[0], b[0], delta=2.01)
            self.assertAlmostEqual(a[1], b[1], delta=2.01)
        self.shot("rect-mark")

    def test_freehand_mark_in_window_pixels_at_two_zoom_levels(self):
        self.open()
        m1 = self._draw_at_known_place("free", (1500, 850))
        self.page.locator("#list .item button", has_text=re.compile("^Remove$")).first.click()
        m2 = self._draw_at_known_place("free", (1000, 650))
        self.assertAlmostEqual(min(p[0] for p in m1["points"]), min(p[0] for p in m2["points"]), delta=2.01)
        self.assertAlmostEqual(max(p[1] for p in m1["points"]), max(p[1] for p in m2["points"]), delta=2.01)

    def test_mark_on_other_size_and_view_and_its_comment(self):
        self.open()
        self.size_button("1280x775")
        self.go(["Fit", "Choose"])
        self.state_button("empty")
        self.draw_button().click()
        self.drag_in_region("fit-chart", 20, 20, 120, 90)
        m = self.draft()["marks"][-1]
        self.assertEqual({"size": "1280x775", "tab": "fit", "step": "fit-choose", "path": ["fit", "fit-choose"], "state": "empty"}, m["view"])
        self.assertEqual("fit-chart", m["region"])
        self.assertEqual("TEXTAREA", self.js("document.activeElement.tagName"), "the new mark's text box is focused")
        self.page.keyboard.type("circle this")
        self.assertEqual("circle this", self.draft()["marks"][-1]["text"])
        self.draw_button().click()                                # draw off: the layer would cover the tabs
        self.state_button("loaded")                               # a mark belongs to its view
        self.assertEqual(0, self.js("document.querySelectorAll('#marks rect').length"))
        self.go(["Data"])
        self.page.locator("#list .item button", has_text="Show").click()
        self.assertEqual(1, self.js("document.querySelectorAll('#marks rect').length"))
        self.assertEqual("empty", self.page.locator("#g-state button.on").inner_text())

    def test_a_new_mark_is_counted_in_its_region_badge(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#editor .v-keep").click()
        self.assertEqual("1", self.page.locator("#win .region[data-region=rows] .cnt").inner_text())
        self.draw_button().click()
        self.drag_in_region("rows", 30, 40, 130, 120)
        self.assertEqual("2", self.page.locator("#win .region[data-region=rows] .cnt").inner_text())

    def test_tiny_drag_makes_no_mark_and_draw_mode_blocks_region_click(self):
        self.open()
        self.draw_button().click()
        self.drag_in_region("rows", 50, 50, 52, 52, steps=1)
        self.assertEqual([], self.draft()["marks"] if self.draft() else [])
        self.assertEqual(0, self.page.locator("#editor h2").count())      # nothing was selected by the click
        self.draw_button().click()                                          # off again
        self.page.locator("#win .region[data-region=rows]").click()
        self.assertIn("Region: Rows", self.js("document.getElementById('editor').textContent"))

    def test_touch_drawing_by_cdp_events(self):
        if self.engine != "chromium":
            self.skipTest("CDP touch events are Chromium only")
        cdp = self.ctx.new_cdp_session(self.page)
        cdp.send("Emulation.setTouchEmulationEnabled", {"enabled": True, "maxTouchPoints": 2})
        self.open()
        self.draw_button().click()
        self.page.locator("#g-draw button", has_text="Freehand").click()
        rc = self.region_client("rows")
        pts = [(rc["left"] + 30 + i * 18, rc["top"] + 40 + (i % 5) * 14) for i in range(14)]
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": pts[0][0], "y": pts[0][1]}]})
        for p in pts[1:]:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": p[0], "y": p[1]}]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        self.page.wait_for_timeout(100)
        marks = self.draft()["marks"]
        self.assertEqual(1, len(marks))
        base = self.regions_dom()["rows"]
        scale = rc["width"] / float(base[2])
        for got, want in zip(marks[0]["points"], pts):
            self.assertAlmostEqual(got[0], base[0] + (want[0] - rc["left"]) / scale, delta=1.5)
            self.assertAlmostEqual(got[1], base[1] + (want[1] - rc["top"]) / scale, delta=1.5)
        self.assertEqual("rows", marks[0]["region"])

    def test_general_comments_per_page_and_for_the_app(self):
        self.open()
        gen = self.page.locator("#general textarea")
        gen.nth(0).fill("page one note")
        gen.nth(1).fill(ZH2)
        self.assertEqual(2, self.page.locator("#list .item").count())
        labels = self.page.locator("#list .item strong").all_inner_texts()
        self.assertEqual(["Whole app", "Page data"], labels)
        self.go(["Model", "Compare"])
        self.assertEqual("", self.page.locator("#general textarea").nth(0).input_value())     # a different page
        self.assertEqual(ZH2, self.page.locator("#general textarea").nth(1).input_value())    # the same app comment
        self.page.locator("#general textarea").nth(0).fill("second page")
        self.assertEqual(3, self.page.locator("#list .item").count())
        self.page.locator("#list .item", has=self.page.locator("strong", has_text="Whole app")).locator("textarea").fill("changed in list")
        self.assertEqual("changed in list", self.page.locator("#general textarea").nth(1).input_value())
        self.page.locator("#general textarea").nth(0).fill("")                                 # clearing removes it from the list
        self.assertEqual(2, self.page.locator("#list .item").count())
        self.assertEqual(["page-data", "whole"], sorted(c["id"] for c in self.draft()["comments"]))

    def test_comment_list_shows_everything_and_show_goes_to_the_view(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#region-text").fill("one")
        self.page.locator("#win .region[data-region=filters]").click()
        self.page.locator("#editor .v-keep").click()
        self.draw_button().click()
        self.drag_in_region("side-chart", 10, 10, 60, 60, steps=3)
        self.assertEqual(3, self.page.locator("#list .item").count())
        self.draw_button().click()
        texts = self.page.locator("#list .item strong").all_inner_texts()
        self.assertTrue(any("Region rows" in t for t in texts))
        self.assertTrue(any(t.startswith("Mark m") for t in texts))
        self.go(["Model", "Compare"])
        self.assertNotIn("rows", self.regions_dom())
        self.page.locator("#list .item", has=self.page.locator("strong", has_text="Region rows")).locator("button", has_text="Show").click()
        self.assertIn("rows", self.regions_dom())
        self.assertIn("Region: Rows", self.js("document.getElementById('editor').textContent"))
        self.assertEqual(["rows"], self.js("Array.prototype.map.call(document.querySelectorAll('#win .region.sel'), function (n) { return n.getAttribute('data-region'); })"))

    def test_persistence_across_reload(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#editor .v-change").click()
        self.page.locator("#region-text").fill(ZH)
        self.page.locator("#general textarea").nth(1).fill(ZH2)
        self.draw_button().click()
        self.drag_in_region("rows", 30, 40, 130, 120)
        before = self.draft()
        self.page.reload()
        self.page.wait_for_selector("#win .region")
        self.assertEqual(3, self.page.locator("#list .item").count())
        self.assertEqual(1, self.js("document.querySelectorAll('#marks rect').length"))
        self.page.locator("#win .region[data-region=rows]").click()
        self.assertEqual(ZH, self.page.locator("#region-text").input_value())
        self.assertEqual("true", self.page.locator("#editor .v-change").get_attribute("aria-pressed"))
        self.assertEqual(before, self.draft())
        self.js("() => { localStorage.setItem(Object.keys(localStorage)[0], '{not json'); }")     # a damaged draft is ignored
        self.page.reload()
        self.page.wait_for_selector("#win .region")
        self.assertEqual(0, self.page.locator("#list .item").count())

    def test_chinese_text_end_to_end_on_the_screen(self):
        self.open()
        self.page.locator("#win .region[data-region=side-info]").click()
        self.page.locator("#region-text").fill(ZH + "\n" + ZH2)
        self.assertEqual(ZH + "\n" + ZH2, self.page.locator("#list .item textarea").input_value())
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#win .region[data-region=side-info]").click()
        self.assertEqual(ZH + "\n" + ZH2, self.page.locator("#region-text").input_value())
        self.shot("chinese")

    def test_print_stylesheet_lists_the_comments_and_hides_only_the_tools(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#editor .v-change").click()
        self.page.locator("#region-text").fill(ZH)
        self.page.locator("#general textarea").nth(1).fill("whole text")
        self.draw_button().click()
        self.drag_in_region("rows", 30, 40, 130, 120)
        self.page.keyboard.type("mark words")
        self.page.emulate_media(media="print")
        vis = self.js("""() => { function v(s) { var n = document.querySelector(s); if (!n) { return 'missing'; } var r = n.getBoundingClientRect(); var c = getComputedStyle(n);
            return (c.display === 'none' || c.visibility === 'hidden' || r.width === 0 || r.height === 0) ? 'hidden' : 'shown'; }
            return { bar: v('#bar'), panel: v('#panel'), win: v('#win'), print: v('#print'), region: v('#win .region[data-region=rows]'), marks: v('#marks') }; }""")
        self.assertEqual("hidden", vis["bar"])
        self.assertEqual("hidden", vis["panel"])
        for k in ("win", "print", "region", "marks"):
            self.assertEqual("shown", vis[k], k)
        text = self.js("document.getElementById('print').innerText")
        for want in (ZH, "whole text", "mark words", "[change]", "Whole app", "View: 1920x1080 / data / loaded"):
            self.assertIn(want, text)
        self.assertFalse(self.js("document.documentElement.scrollWidth > window.innerWidth + 1"), "print overflows sideways")
        if self.engine == "chromium":
            self.assertGreater(len(self.page.pdf(width="210mm", height="297mm", print_background=True)), 1000)
        self.shot("print")
        self.page.emulate_media(media="screen")
        self.assertEqual("none", self.js("getComputedStyle(document.getElementById('print')).display"))

    def test_print_on_paper_scales_the_window_to_the_page_width(self):
        self.open()
        self.page.emulate_media(media="print")
        self.page.set_viewport_size({"width": 794, "height": 1123})          # A4 portrait at 96 dpi
        self.page.wait_for_timeout(150)
        g = self.win_geometry()
        self.assertLessEqual(g["left"] + g["width"], 794.5)
        self.assertGreater(g["width"], 600)
        self.assertGreaterEqual(g["left"], -0.5)
        self.page.emulate_media(media="screen")

    def test_the_send_answer_is_scrolled_into_view(self):
        self.page.set_viewport_size({"width": 1100, "height": 560})
        self.open()
        self.page.locator("#general textarea").nth(1).fill("x")
        if self.served:
            self.page.locator("#submit button", has_text="Send comments").click()
            self.page.wait_for_function("document.getElementById('status').textContent.indexOf('Saved as') === 0")
        else:
            with self.page.expect_download():
                self.page.locator("#submit button", has_text="Send comments").click()
        r = self.js("""() => { var s = document.getElementById('status').getBoundingClientRect(); var p = document.getElementById('panel').getBoundingClientRect();
            return {sTop: s.top, sBottom: s.bottom, pTop: p.top, pBottom: p.bottom}; }""")
        self.assertGreaterEqual(r["sTop"], r["pTop"] - 1)
        self.assertLessEqual(r["sBottom"], r["pBottom"] + 1)

    def test_nothing_overlaps_or_is_cut_at_narrow_and_large_viewports(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#region-text").fill("comment")
        for vw, vh, tag in ((1024, 700, "narrow"), (2560, 1440, "large"), (1366, 768, "laptop")):
            self.page.set_viewport_size({"width": vw, "height": vh})
            self.page.wait_for_timeout(150)
            bad = self.js("""() => {
              var out = [];
              var items = Array.prototype.slice.call(document.querySelectorAll('#bar h1, #bar .group > span, #bar button, #note'));
              var rects = items.map(function (n) { return [n, n.getBoundingClientRect()]; });
              for (var i = 0; i < rects.length; i++) {
                var a = rects[i][1], n = rects[i][0];
                if (a.right > window.innerWidth + 0.5 || a.left < -0.5) { out.push('off screen: ' + n.textContent.slice(0, 20)); }
                if (n.scrollWidth > n.clientWidth + 1 && n.tagName === 'BUTTON') { out.push('cut text: ' + n.textContent); }
                for (var j = i + 1; j < rects.length; j++) {
                  var b = rects[j][1];
                  if (a.width && b.width && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) {
                    out.push('overlap: ' + n.textContent.slice(0, 16) + ' / ' + rects[j][0].textContent.slice(0, 16)); }
                }
              }
              var bar = document.getElementById('bar').getBoundingClientRect(), wrap = document.getElementById('stagewrap').getBoundingClientRect();
              if (bar.bottom > wrap.top + 0.5) { out.push('toolbar overlaps the stage'); }
              var panel = document.getElementById('panel').getBoundingClientRect();
              var stacked = window.innerWidth <= 1100;      /* narrow: the panel is under the window and the page scrolls down */
              if (stacked ? panel.top < wrap.bottom - 0.5 : panel.left < wrap.right - 0.5) { out.push('panel overlaps the stage'); }
              if (!stacked && document.documentElement.scrollHeight > window.innerHeight + 1) { out.push('the page itself scrolls vertically'); }
              if (document.documentElement.scrollWidth > window.innerWidth + 1) { out.push('the page itself scrolls sideways'); }
              var w = document.getElementById('win').getBoundingClientRect();
              if (w.right > wrap.right + 0.5 || w.bottom > wrap.bottom + 0.5) { out.push('window cut by the stage'); }
              var tx = document.querySelectorAll('#panel textarea'); for (var k = 0; k < tx.length; k++) { if (tx[k].getBoundingClientRect().width < 150) { out.push('textarea too narrow'); } }
              return out; }""")
            self.assertEqual([], bad, "%s %dx%d" % (tag, vw, vh))
            self.shot("layout-%s" % tag)
        self.page.set_viewport_size({"width": 1024, "height": 700})
        self.page.wait_for_timeout(100)
        self.assertGreater(self.win_geometry()["width"] / 1920.0, 0.45)      # under 1100 px the window gets the full width

    def test_send_and_approve_are_two_different_buttons(self):
        self.open()
        self.assertEqual(["Send comments", "Approve this round"], self.page.locator("#submit .row button").all_inner_texts())
        self.assertEqual(2, len(set(self.page.locator("#submit .row button").evaluate_all("function (b) { return b.map(function (x) { return x.className; }); }"))))

    def test_empty_send_is_refused_politely(self):
        self.open()
        self.page.locator("#submit button", has_text="Send comments").click()
        self.assertIn("Nothing to send", self.page.locator("#status").inner_text())
        self.assertEqual([], [r for r in self.requests if r[0] == "POST"])


class FileMode(Behaviour, PageCase):
    mode = "file"

    def test_submit_download_fallback_and_clipboard(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#editor .v-change").click()
        self.page.locator("#region-text").fill(ZH)
        self.page.locator("#general textarea").nth(1).fill(ZH2)
        with self.page.expect_download() as dl:
            self.page.locator("#submit button", has_text="Send comments").click()
        path = os.path.join(self.tmp, "got.json")
        dl.value.save_as(path)
        self.assertEqual("feedback.json", dl.value.suggested_filename)
        with io_open(path) as fh:
            got = json.load(fh)
        feedback.validate(got)
        self.assertEqual(1, got["round"])
        self.assertFalse(got["approved"])
        by = dict((c["id"], c) for c in got["comments"])
        self.assertEqual(["c1", "whole"], sorted(by))
        self.assertEqual(ZH, by["c1"]["text"])
        self.assertEqual("change", by["c1"]["verdict"])
        self.assertEqual("rows", by["c1"]["region"])
        self.assertEqual(ZH2, by["whole"]["text"])
        self.assertIn("downloaded", self.page.locator("#status").inner_text())
        self.assertIn("set/round-1/", self.page.locator("#status").inner_text())
        self.assertEqual(got, json.loads(self.page.locator("#fallback textarea").input_value()))
        with self.page.expect_download() as dl2:
            self.page.locator("#fallback button", has_text="Download again").click()
        dl2.value.save_as(path)
        with io_open(path) as fh:
            self.assertEqual(got, json.load(fh))
        self.page.locator("#fallback button", has_text="Copy to clipboard").click()      # reachable; says what happened
        self.page.wait_for_timeout(300)
        said = self.page.locator("#status").inner_text()
        self.assertTrue(said.startswith("Copied") or said.startswith("Select the text"), said)
        self.assertEqual([], [r for r in self.requests if r[0] == "POST"])
        self.shot("submitted-file")

    def test_clipboard_with_permission_copies_the_json(self):
        if self.engine != "chromium":
            self.skipTest("clipboard permissions are set up for Chromium only")
        self.ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        self.open()
        self.page.locator("#general textarea").nth(1).fill(ZH2)
        with self.page.expect_download():
            self.page.locator("#submit button", has_text="Send comments").click()
        self.page.locator("#fallback button", has_text="Copy to clipboard").click()
        self.page.wait_for_function("document.getElementById('status').textContent.indexOf('Copied') === 0", timeout=3000)
        clip = self.js("navigator.clipboard.readText()")
        self.assertEqual(json.loads(self.page.locator("#fallback textarea").input_value()), json.loads(clip))

    def test_legacy_copy_when_the_clipboard_api_is_missing(self):
        self.page.add_init_script("try { Object.defineProperty(navigator, 'clipboard', {get: function () { return undefined; }}); } catch (e) {}")
        self.open()
        self.page.locator("#general textarea").nth(1).fill("x")
        with self.page.expect_download():
            self.page.locator("#submit button", has_text="Send comments").click()
        self.page.locator("#fallback button", has_text="Copy to clipboard").click()
        said = self.page.locator("#status").inner_text()
        self.assertTrue(said.startswith("Copied") or said.startswith("Select the text"), said)

    def test_approve_sets_approved_and_asks_to_confirm(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#editor .v-change").click()
        with self.page.expect_download() as dl:
            self.page.locator("#submit button", has_text="Approve this round").click()
        self.assertEqual(1, len(self.dialogs))
        self.assertEqual("confirm", self.dialogs[0][0])
        self.assertIn("1 comment(s) still say change or remove", self.dialogs[0][1])
        path = os.path.join(self.tmp, "ap.json")
        dl.value.save_as(path)
        with io_open(path) as fh:
            self.assertTrue(json.load(fh)["approved"])

    def test_approve_cancelled_sends_nothing(self):
        self.open()
        self.page.remove_listener("dialog", self._dialog)
        self.page.on("dialog", lambda d: d.dismiss())
        self.page.locator("#general textarea").nth(1).fill("x")
        self.page.locator("#submit button", has_text="Approve this round").click()
        self.page.wait_for_timeout(200)
        self.assertEqual(0, self.page.locator("#fallback textarea").count())

    def test_opening_a_file_page_makes_only_file_requests(self):
        self.open()
        self.assertTrue(all(u.startswith("file:") for m, u in self.requests), self.requests)


class ServedMode(Behaviour, PageCase):
    mode = "served"

    def _enter(self):
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#editor .v-change").click()
        self.page.locator("#region-text").fill(ZH)
        self.page.locator("#general textarea").nth(0).fill("page words")
        self.page.locator("#general textarea").nth(1).fill(ZH2)
        self.draw_button().click()
        self.drag_in_region("rows", 30, 40, 130, 120)
        self.page.keyboard.type("圈這裡")

    def test_submit_writes_exactly_what_was_entered_and_the_server_exits(self):
        self.open()
        self._enter()
        with self.page.expect_request(lambda r: r.method == "POST") as rq:
            self.page.locator("#submit button", has_text="Send comments").click()
        sent = json.loads(rq.value.post_data)
        self.page.wait_for_function("document.getElementById('status').textContent.indexOf('Saved as') === 0", timeout=5000)
        self.assertTrue(self.served.exited(), "the server did not stop after Submit")
        folder = os.path.join(self.set_dir, "round-1")
        with io_open(os.path.join(folder, "feedback.json")) as fh:
            saved = json.load(fh)
        self.assertEqual(sent["comments"], saved["comments"])
        self.assertEqual(sent["marks"], saved["marks"])
        self.assertFalse(saved["approved"])
        by = dict((c["id"], c) for c in saved["comments"])
        self.assertEqual(ZH, by["c1"]["text"])
        self.assertEqual("change", by["c1"]["verdict"])
        self.assertEqual("page words", by["page-data"]["text"])
        self.assertEqual(ZH2, by["whole"]["text"])
        self.assertEqual(1, len(saved["marks"]))
        self.assertEqual("圈這裡", saved["marks"][0]["text"])
        self.assertEqual("rows", saved["marks"][0]["region"])
        with io_open(os.path.join(folder, "feedback.md")) as fh:
            md = fh.read()
        self.assertIn(ZH, md)
        self.assertIn(ZH2, md)
        with io_open(os.path.join(self.set_dir, "index.html")) as fh:
            self.assertIn("commented", fh.read())
        self.shot("submitted-served")

    def test_approve_in_served_mode_sets_approved(self):
        self.open()
        self.page.locator("#general textarea").nth(1).fill("fine")
        self.page.locator("#submit button", has_text="Approve this round").click()
        self.page.wait_for_function("document.getElementById('status').textContent.indexOf('Saved as') === 0", timeout=5000)
        self.assertTrue(self.served.exited())
        folder = os.path.join(self.set_dir, "round-1")
        self.assertTrue(rounds.read_feedback(folder)["approved"])
        self.assertEqual("approved", rounds.round_state(rounds.read_feedback(folder)))

    def test_a_dead_server_falls_back_to_the_download(self):
        self.expect_failed_requests = True
        self.open()
        self.page.locator("#general textarea").nth(1).fill("x")
        self.served.close()
        with self.page.expect_download():
            self.page.locator("#submit button", has_text="Send comments").click()
        self.page.wait_for_selector("#fallback textarea")
        self.assertIn("did not answer", self.page.locator("#status").inner_text())
        self.problems[:] = [p for p in self.problems if "ERR_CONNECTION" not in p]


class StorageRefused(PageCase):
    """localStorage that throws on every use (what some browsers do for file:// or in private modes)."""
    init_scripts = ("Object.defineProperty(window, 'localStorage', {get: function () { throw new Error('denied'); }});",)

    def test_page_still_works_without_storage(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").click()
        self.page.locator("#region-text").fill(ZH)
        self.assertEqual(1, self.page.locator("#list .item").count())
        self.draw_button().click()
        self.drag_in_region("rows", 30, 40, 130, 120)
        self.assertEqual(2, self.page.locator("#list .item").count())
        if self.served:
            self.page.locator("#submit button", has_text="Send comments").click()
            self.page.wait_for_function("document.getElementById('status').textContent.indexOf('Saved as') === 0")
            path = os.path.join(self.set_dir, "round-1", "feedback.json")
        else:
            with self.page.expect_download() as dl:
                self.page.locator("#submit button", has_text="Send comments").click()
            path = os.path.join(self.tmp, "ns.json")
            dl.value.save_as(path)
        with io_open(path) as fh:
            got = json.load(fh)
        self.assertEqual(ZH, got["comments"][0]["text"])
        if not self.served:
            self.page.reload()
            self.page.wait_for_selector("#win .region")
            self.assertEqual(0, self.page.locator("#list .item").count())


class StorageRefusedServed(StorageRefused):
    mode = "served"


class TouchContext(PageCase):
    touch = True

    def test_touch_context_draws_a_rectangle_by_touch(self):
        if self.engine != "chromium":
            self.skipTest("CDP touch events are Chromium only")
        self.open()
        cdp = self.ctx.new_cdp_session(self.page)
        self.draw_button().tap()
        rc = self.region_client("rows")
        a, b = (rc["left"] + 40, rc["top"] + 50), (rc["left"] + 200, rc["top"] + 160)
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": a[0], "y": a[1]}]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": (a[0] + b[0]) / 2, "y": (a[1] + b[1]) / 2}]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": b[0], "y": b[1]}]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        self.page.wait_for_timeout(100)
        marks = self.draft()["marks"]
        self.assertEqual(1, len(marks))
        base = self.regions_dom()["rows"]
        scale = rc["width"] / float(base[2])
        self.assertAlmostEqual(marks[0]["points"][1][0], base[0] + (b[0] - rc["left"]) / scale, delta=1.5)
        self.assertAlmostEqual(marks[0]["points"][1][1], base[1] + (b[1] - rc["top"]) / scale, delta=1.5)

    def test_region_tap_opens_the_editor(self):
        self.open()
        self.page.locator("#win .region[data-region=rows]").tap()
        self.assertIn("Region: Rows", self.js("document.getElementById('editor').textContent"))


class History(PageCase):
    """Round 1 answered by round 2: selector, read-only older round, answers, compare."""

    def prepare_set(self):
        write_fixture(self.set_dir)
        view = {"size": "1920x1080", "tab": "data", "step": "", "path": ["data"], "state": "loaded"}
        fb = {"schema": 1, "round": 1, "approved": False, "title": FIXTURE["title"], "submitted": "2026-12-17T10:00:00Z",
              "comments": [
                  {"id": "c1", "scope": "region", "region": "rows", "page": "data", "verdict": "change", "text": ZH, "view": view},
                  {"id": "c2", "scope": "region", "region": "side-chart", "page": "data", "verdict": "remove", "text": "drop it", "view": view},
                  {"id": "whole", "scope": "whole", "region": "", "page": "", "verdict": "", "text": ZH2, "view": view},
                  {"id": "c4", "scope": "region", "region": "filters", "page": "data", "verdict": "keep", "text": "never answered", "view": view}],
              "marks": [{"id": "m3", "shape": "rect", "points": [[300, 200], [500, 340]], "view": view, "region": "rows", "text": "this corner"}]}
        feedback.write(os.path.join(self.set_dir, "round-1"), fb)
        dest = wf_next.make_next(self.set_dir)
        notes = {"c1": ("done", "table is bigger now 表格已加大"), "c2": ("done", "removed"),
                 "whole": ("not done", "later"), "m3": ("done", "moved")}
        with io_open(os.path.join(dest, "changes.md")) as fh:
            text = fh.read()
        out, cur = [], None
        for line in text.split("\n"):
            if line.startswith("## "):
                cur = line[3:].split()[0]
            if line.startswith("Answer:") and cur in notes:
                line = "Answer: " + notes[cur][0]
            elif line.startswith("Note:") and cur in notes:
                line = "Note: " + notes[cur][1]
            out.append(line)
        rounds.write_text(os.path.join(dest, "changes.md"), "\n".join(out))
        with io_open(os.path.join(dest, "wireframe.json")) as fh:
            data = json.load(fh)
        kids = data["tabs"][0]["layout"]["children"]
        col = kids[2]["children"]
        col[:] = [c for c in col if c["id"] != "side-chart"]                                   # removed
        col.append({"id": "side-new", "title": "Brand new", "kind": "list", "size": 1,         # added
                    "states": {"empty": "e", "loading": "l", "loaded": "new", "error": "x"}})
        kids[1]["title"] = "Rows renamed"                                                       # altered
        kids[1]["controls"] = [{"label": "Export", "type": "button"}]
        write_fixture(self.set_dir, data, 2)

    def test_round_selector_older_round_is_read_only_with_answers(self):
        self.open()
        opts = self.page.locator("#round-sel option").all_inner_texts()
        self.assertEqual(2, len(opts))
        self.assertIn("commented", opts[0])
        self.assertIn("open", opts[1])
        self.assertIn("(latest)", opts[1])
        self.assertEqual("2", self.page.locator("#round-sel").input_value())
        self.assertNotIn("side-chart", self.regions_dom())
        self.assertIn("side-new", self.regions_dom())
        self.page.locator("#round-sel").select_option("1")
        self.assertIn("side-chart", self.regions_dom())
        self.assertNotIn("side-new", self.regions_dom())
        self.assertIn("read-only", self.page.locator("#panel .banner").first.inner_text())
        self.assertEqual(0, self.page.locator("#panel textarea:not([readonly])").count())
        self.assertEqual(0, self.page.locator("#list button", has_text=re.compile("^Remove$")).count())
        self.assertEqual(0, self.page.locator("#list .verdicts").count())
        self.assertTrue(self.draw_button().is_disabled())
        self.assertEqual(0, self.page.locator("#submit button").count())
        self.page.locator("#win .region[data-region=rows]").click()
        self.assertIn("Verdict: change", self.js("document.getElementById('editor').textContent"))
        self.assertEqual(0, self.page.locator("#editor textarea").count())
        self.assertEqual(5, self.page.locator("#list .item").count())
        txt = self.js("document.getElementById('list').innerText")
        self.assertIn(ZH, txt)
        self.assertIn("Round 2 answer: done - table is bigger now 表格已加大", txt)
        self.assertIn("Round 2 answer: not done - later", txt)
        self.assertIn("Round 2 answer: done - moved", txt)
        self.assertIn("Not answered in round 2.", txt)
        self.assertEqual(1, self.js("document.querySelectorAll('#marks rect').length"))
        self.assertEqual(["300", "200"], self.js("(function () { var r = document.querySelector('#marks rect'); return [r.getAttribute('x'), r.getAttribute('y')]; })()"))
        self.shot("older-round")
        self.page.locator("#round-sel").select_option("2")
        self.assertEqual(1, self.page.locator("#submit button", has_text="Send comments").count())
        self.assertEqual(0, self.page.locator("#list .item").count())
        self.assertFalse(self.draw_button().is_disabled())

    def test_older_round_cannot_be_changed_by_drawing_or_typing(self):
        self.open()
        self.page.locator("#round-sel").select_option("1")
        self.drag_in_region("rows", 20, 20, 90, 90, steps=3)
        self.assertEqual(1, self.js("document.querySelectorAll('#marks rect').length"))
        self.assertEqual(5, self.page.locator("#list .item").count())
        self.assertEqual([], self.storage_keys())

    def test_compare_view_marks_added_removed_changed(self):
        self.open()
        self.assertEqual(1, self.page.locator("#panel input[type=checkbox]").count())
        self.page.locator("#panel input[type=checkbox]").check()
        self.assertEqual(["side-new"], self.js("Array.prototype.map.call(document.querySelectorAll('#win .region.cmp-added'), function (n) { return n.getAttribute('data-region'); })"))
        changed = self.js("Array.prototype.map.call(document.querySelectorAll('#win .region.cmp-changed'), function (n) { return n.getAttribute('data-region') + ':' + n.querySelector('.cmpflag').textContent; })")
        names = dict(c.split(":", 1) for c in changed)
        self.assertIn("rows", names)
        self.assertIn("title", names["rows"])
        self.assertIn("controls", names["rows"])
        self.assertEqual(["removed: Side chart"], self.js("Array.prototype.map.call(document.querySelectorAll('#win .ghost'), function (n) { return n.textContent; })"))
        summary = self.js("document.getElementById('cmp-sum').textContent")
        self.assertIn("1 added", summary)
        self.assertIn("1 removed", summary)
        self.shot("compare")
        self.page.locator("#panel input[type=checkbox]").uncheck()
        self.assertEqual(0, self.js("document.querySelectorAll('#win .cmp-added, #win .ghost').length"))
        self.page.locator("#round-sel").select_option("1")
        self.assertEqual(0, self.page.locator("#panel input[type=checkbox]").count())

    def test_round_two_draft_is_stored_under_round_two(self):
        self.open()
        self.page.locator("#general textarea").nth(1).fill("second round words")
        keys = self.storage_keys()
        self.assertEqual(1, len(keys))
        self.assertTrue(keys[0].endswith(":r2"))


class RecipeSet(PageCase):
    """A real screen set (WF_SET=<folder>), copied to a temp folder first."""

    @classmethod
    def setUpClass(cls):
        super(RecipeSet, cls).setUpClass()
        if not (os.environ.get("WF_SET") and os.path.isdir(os.environ["WF_SET"])):
            raise unittest.SkipTest("set WF_SET=<screen set folder> to test a real set (a copy is used)")

    def prepare_set(self):
        shutil.copytree(os.environ["WF_SET"], self.set_dir, ignore=shutil.ignore_patterns("index.html", "screens", "feedback.*"))

    def test_every_view_of_the_set_draws_its_regions(self):
        self.open()
        data = schema.load(os.path.join(self.set_dir, "round-1", "wireframe.json"))
        n = 0
        for size_key, w, h in schema.sizes_of(data):
            self.size_button(size_key)
            for path, pg in schema.leaf_pages(data):
                self.go(titles_of(data, path))
                want = layout.page_rects(data, path, pg, w, h)
                self.assertEqual(sorted(want), sorted(self.regions_dom()), "%s %s" % (size_key, path))
                n += 1
        self.assertGreater(n, 4)
        self.go(["Model", "Compare with image features"])
        self.shot("recipe-compare")


def load_tests(loader, tests, pattern):
    """FileMode and ServedMode again for every other engine named in WF_ENGINES."""
    suite = unittest.TestSuite()
    suite.addTests(tests)
    for eng in _engines():
        if eng == "chromium":
            continue
        for base in (FileMode, ServedMode):
            cls = type("%s_%s" % (base.__name__, eng), (base,), {"engine": eng})
            suite.addTests(loader.loadTestsFromTestCase(cls))
    return suite


if __name__ == "__main__":
    unittest.main()
