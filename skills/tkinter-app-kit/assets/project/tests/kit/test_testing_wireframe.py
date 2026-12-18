"""tools/wireframe: the schema's messages, the one-file history page, the local server, the next round,
the spec skeleton and the density numbers. No window and no browser: the page's script is not run
here (see references/wireframe.md for what that leaves untested).
"""
import copy
import io
import json
import os
import re
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from tools.wireframe import density, feedback, layout, next as next_round, render, rounds, schema, serve, to_spec

TOOL = os.path.dirname(os.path.abspath(render.__file__))
CHINESE = "把表格欄位加寬，第二列太擠 — 中文字"


def region(id_, title="T", kind="table", size=None, controls=None, main_states=True):
    r = {"id": id_, "title": title, "kind": kind}
    if size is not None:
        r["size"] = size
    if controls:
        r["controls"] = controls
    if main_states:
        r["states"] = {"empty": "nothing yet", "loading": "busy words in the title", "loaded": "rows", "error": "message"}
    return r


def example():
    return {
        "schema": 1, "title": "Example app", "sizes": ["1000x600", "800x500"],
        "tabs": [
            {"id": "data", "title": "Data", "main": "table",
             "layout": {"dir": "row", "children": [
                 region("filters", "Filters", "form", "200px", [{"label": "Load", "type": "primary"},
                                                                  {"label": "Reset", "type": "button"}]),
                 region("table", "Rows", "table", 3, [{"label": "Export", "type": "button"}])]}},
            {"id": "fit", "title": "Fit", "steps": [
                {"id": "choose", "title": "Choose", "main": "choose-chart",
                 "layout": region("choose-chart", "Chart", "chart", None,
                                  [{"label": "Load", "type": "button"}, {"label": "load", "type": "button"}])},
                {"id": "run", "title": "Run", "layout": region("run-form", "Run", "placeholder", None, None, False)}]},
        ]}


def feedback_for(round_no, approved=False, text=CHINESE):
    view = {"size": "1000x600", "tab": "data", "step": "", "path": ["data"], "state": "loaded"}
    return {"schema": 1, "round": round_no, "approved": approved, "title": "Example app",
            "submitted": "2026-12-18T10:00:00Z",
            "comments": [{"id": "c1", "scope": "region", "region": "table", "page": "data", "verdict": "change",
                          "text": text, "view": view},
                         {"id": "whole", "scope": "whole", "region": "", "page": "", "verdict": "", "text": "ok overall",
                          "view": view}],
            "marks": [{"id": "m2", "shape": "rect", "points": [[10, 20], [300, 200]], "view": view,
                       "region": "table", "text": "this corner"}]}


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wf-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.set_dir = os.path.join(self.tmp, "recipe")

    def make_round(self, n, data=None):
        folder = rounds.round_dir(self.set_dir, n)
        os.makedirs(folder, exist_ok=True)
        rounds.write_text(os.path.join(folder, "wireframe.json"),
                          json.dumps(data or example(), ensure_ascii=False, indent=1))
        return folder

    def embedded(self):
        with io.open(os.path.join(self.set_dir, "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        m = re.search(r'<script id="wf-data" type="application/json">(.*?)</script>', html, re.S)
        return html, json.loads(m.group(1))


class SchemaTest(unittest.TestCase):
    def test_the_example_is_valid(self):
        self.assertIs(schema.validate(example())["title"], "Example app")

    def problems(self, mutate):
        d = example()
        mutate(d)
        with self.assertRaises(schema.WireframeError) as cm:
            schema.validate(d)
        return str(cm.exception)

    def test_messages_name_the_place_and_the_choices(self):
        msg = self.problems(lambda d: d["tabs"][0]["layout"]["children"][0].update(kind="tabel"))
        self.assertIn("tabs[0].layout.children[0].kind", msg)
        self.assertIn("'tabel' is not one of table, chart", msg)

    def test_a_missing_state_is_named(self):
        msg = self.problems(lambda d: d["tabs"][0]["layout"]["children"][1]["states"].pop("error"))
        self.assertIn("tabs[0].layout.children[1].states.error: needs one line of text", msg)

    def test_duplicate_ids_are_refused_across_tabs_pages_and_regions(self):
        msg = self.problems(lambda d: d["tabs"][1]["steps"][0]["layout"].update(id="filters"))
        self.assertIn("'filters' is used twice", msg)

    def test_main_must_be_a_region_of_the_page(self):
        msg = self.problems(lambda d: d["tabs"][0].update(main="nope"))
        self.assertIn("tabs[0].main: 'nope' is not a region of this page (its regions: filters, table)", msg)

    def test_bad_size_and_bad_extent_and_missing_layout(self):
        def mutate(d):
            d["sizes"] = ["big"]
            d["tabs"][0]["layout"]["children"][0]["size"] = "wide"
            d["tabs"][1].pop("steps")
        msg = self.problems(mutate)
        self.assertIn("sizes[0]: 'big' is not a window size like '1920x1080'", msg)
        self.assertIn("neither a weight", msg)
        self.assertIn("needs exactly one of layout, steps, pages (has none)", msg)
        self.assertIn("3 problems", msg)

    def test_bad_control_type_and_non_object(self):
        msg = self.problems(lambda d: d["tabs"][0]["layout"]["children"][0]["controls"].append({"label": "X", "type": "knob"}))
        self.assertIn("controls[2].type: 'knob' is not one of button, primary, dropdown", msg)
        with self.assertRaises(schema.WireframeError):
            schema.validate([])

    def test_a_placeholder_may_leave_its_states_out_but_a_table_may_not(self):
        d = example()
        self.assertEqual(schema.problems_of(d), [])
        d["tabs"][0]["layout"]["children"][1].pop("states")
        self.assertTrue(schema.problems_of(d))

    def test_load_reports_bad_json_with_the_position(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = os.path.join(tmp, "w.json")
        with open(p, "w") as fh:
            fh.write('{"title": ')
        with self.assertRaises(schema.WireframeError) as cm:
            schema.load(p)
        self.assertIn("not valid JSON", str(cm.exception))


class LayoutAndDensityTest(unittest.TestCase):
    def test_fixed_then_weights(self):
        lay = {"dir": "row", "children": [region("a", size="200px"), region("b", size=1), region("c", size=3)]}
        got = layout.place(lay, (0, 0, 1000, 500))
        self.assertEqual(got["a"], (8, 8, 200, 484))
        avail = 984 - 200 - 2 * layout.GAP                     # the rest after the fixed one and two gaps
        self.assertAlmostEqual(got["b"][2] + got["c"][2], avail, delta=2)
        self.assertAlmostEqual(got["c"][2] / float(got["b"][2]), 3.0, places=1)
        self.assertEqual(got["c"][0] + got["c"][2], 992)

    def test_fixed_larger_than_the_room_is_cut_down(self):
        lay = {"dir": "col", "children": [region("a", size="900px"), region("b", size="900px")]}
        got = layout.place(lay, (0, 0, 400, 400))
        self.assertLessEqual(got["b"][1] + got["b"][3], 400)

    def test_density_numbers_on_the_example(self):
        rows = density.measure(example())
        data_page = rows[0]
        self.assertEqual((data_page["controls"], data_page["depth"]), (3, 1))
        # 1000x600, tab strip 32, status bar 24: content 544 high; the page's padding is 8 on each side
        # and one gap of 8 between the two regions; the table has 3 of the 4 weights
        inner_w = 984 - layout.GAP
        w = (inner_w - 200) * 3.0 / 3
        self.assertAlmostEqual(data_page["shares"]["1000x600"], round(w) * 528 / 600000.0, places=3)
        self.assertEqual(data_page["flags"], [])
        choose = rows[1]
        self.assertEqual(choose["depth"], 2)
        self.assertEqual(choose["duplicates"], ["load"])
        self.assertIn("duplicate labels: load", choose["flags"])
        self.assertEqual(rows[2]["flags"], ["no main object named"])

    def test_flags_for_crowding_depth_and_a_small_main_object(self):
        d = example()
        d["tabs"][0]["layout"]["children"][0]["controls"] = [{"label": "b%d" % i, "type": "button"} for i in range(31)]
        d["tabs"][0]["layout"]["children"][0]["size"] = 1
        d["tabs"][0]["layout"]["children"][1]["size"] = 0.05
        flags = density.measure(d)[0]["flags"]
        self.assertIn("over 30 controls", flags)
        self.assertTrue([f for f in flags if f.startswith("main object under 35%")])
        deep = {"id": "t", "title": "T", "pages": [{"id": "p", "title": "P", "steps": [
            {"id": "s", "title": "S", "pages": [{"id": "q", "title": "Q", "main": "r1", "layout": region("r1")}]}]}]}
        d2 = {"title": "x", "tabs": [deep]}
        self.assertEqual(density.measure(schema.validate(d2))[0]["depth"], 4)
        self.assertIn("navigation deeper than 3 levels", density.measure(d2)[0]["flags"])

    def test_table_prints_every_page(self):
        text = density.table(example())
        self.assertIn("Fit > Choose", text)
        self.assertIn("first guesses", text)


class RenderAndHistoryTest(Sandbox):
    def test_every_region_id_is_in_the_page_and_nothing_external(self):
        self.make_round(1)
        path, notes = render.render(self.set_dir)
        html, data = self.embedded()
        for rid in ("filters", "table", "choose-chart", "run-form"):
            self.assertIn('"%s"' % rid, html)
        self.assertEqual(sorted(data["rounds"][0]["regions"]), ["choose-chart", "filters", "run-form", "table"])
        self.assertNotIn("http://", html.replace("'http:' + '//www.w3", ""))
        self.assertNotIn("https://", html)
        self.assertNotRegex(html, r"""(?i)\b(src|href)\s*=\s*["']?(https?:|//)""")
        self.assertNotRegex(html, r"(?i)<link\b")
        self.assertNotRegex(html, r"@import|(?<![\w.])url\(")
        self.assertEqual(notes, [])
        self.assertEqual(path, os.path.join(os.path.abspath(self.set_dir), "index.html"))

    def test_the_output_names_no_drive_or_user_folder(self):
        self.make_round(1)
        rounds.write_text(os.path.join(rounds.round_dir(self.set_dir, 1), "feedback.json"),
                          json.dumps(feedback_for(1), ensure_ascii=False))
        render.render(self.set_dir)
        html, _ = self.embedded()
        self.assertNotRegex(html, r"[A-Za-z]:[\\/]")
        self.assertNotRegex(html, r"(?i)[\\/](users|home)[\\/]")
        self.assertNotIn(self.tmp, html)
        self.assertNotIn(self.tmp.replace("\\", "/"), html)
        self.assertNotIn(os.path.expanduser("~"), html)
        self.assertTrue(all(ord(ch) < 128 for ch in html), "the file is plain ASCII (non-ASCII text is escaped)")

    def test_the_history_embeds_all_rounds_with_their_feedback_and_answers(self):
        self.make_round(1)
        r1 = rounds.round_dir(self.set_dir, 1)
        rounds.write_text(os.path.join(r1, "feedback.json"), json.dumps(feedback_for(1), ensure_ascii=False))
        changed = example()
        changed["tabs"][0]["layout"]["children"][1]["title"] = "Rows, wider"
        r2 = self.make_round(2, changed)
        rounds.write_text(os.path.join(r2, "changes.md"),
                          "# Changes\n\n## c1 | region table | change\n> text\nAnswer: done\nNote: widened by 40 px\n\n"
                          "## whole | whole app | no verdict\nAnswer: not done\nNote: nothing to do\n\n"
                          "## m2 | mark\nAnswer:\nNote:\n")
        _, notes = render.render(self.set_dir)
        _, data = self.embedded()
        self.assertEqual(data["latest"], 2)
        self.assertEqual([r["n"] for r in data["rounds"]], [1, 2])
        first, second = data["rounds"]
        self.assertEqual((first["state"], second["state"]), ("commented", "open"))
        self.assertEqual(first["feedback"]["comments"][0]["text"], CHINESE)
        self.assertEqual(first["feedback"]["marks"][0]["points"], [[10, 20], [300, 200]])
        self.assertEqual(first["answers"]["c1"], {"answer": "done", "note": "widened by 40 px"})
        self.assertEqual(first["answers"]["whole"]["answer"], "not done")
        self.assertEqual(first["answers"]["m2"]["answer"], "")
        self.assertEqual(second["answers"], {})
        self.assertIsNone(second["feedback"])
        self.assertEqual(second["regions"]["table"]["title"], "Rows, wider")
        self.assertEqual(first["regions"]["table"]["title"], "Rows")
        self.assertEqual(notes, ["round 1: 1 of 3 comment(s) not answered in round-2/changes.md"])

    def test_only_the_latest_round_can_be_edited_in_the_page(self):
        self.make_round(1)
        self.make_round(2)
        render.render(self.set_dir)
        html, data = self.embedded()
        self.assertIn("function editable() { return S.round === LATEST; }", html)
        self.assertIn("is read-only: the latest is round", html)
        self.assertIn("Older rounds are read-only", html)
        self.assertEqual(data["latest"], max(r["n"] for r in data["rounds"]))

    def test_non_ascii_survives_the_embedded_history(self):
        d = example()
        d["title"] = "設計草圖"
        self.make_round(1, d)
        rounds.write_text(os.path.join(rounds.round_dir(self.set_dir, 1), "feedback.json"),
                          json.dumps(dict(feedback_for(1), title=d["title"]), ensure_ascii=False))
        render.render(self.set_dir)
        html, data = self.embedded()
        self.assertEqual(data["title"], d["title"])
        self.assertEqual(data["rounds"][0]["feedback"]["comments"][0]["text"], CHINESE)
        self.assertIn("<title>Wireframe review: ", html)

    def test_html_is_rebuilt_after_a_new_round_and_after_new_feedback(self):
        self.make_round(1)
        render.render(self.set_dir)
        _, one = self.embedded()
        self.assertEqual(len(one["rounds"]), 1)
        rounds.write_text(os.path.join(rounds.round_dir(self.set_dir, 1), "feedback.json"),
                          json.dumps(feedback_for(1), ensure_ascii=False))
        render.render(self.set_dir)
        _, two = self.embedded()
        self.assertEqual(two["rounds"][0]["state"], "commented")
        next_round.make_next(self.set_dir)
        render.render(self.set_dir)
        _, three = self.embedded()
        self.assertEqual([r["n"] for r in three["rounds"]], [1, 2])
        self.assertEqual(three["latest"], 2)

    def test_render_cli_with_a_wireframe_file_and_out(self):
        src = os.path.join(self.tmp, "w.json")
        rounds.write_text(src, json.dumps(example()))
        out = os.path.join(self.set_dir, "round-1")
        self.assertEqual(render.main([src, "--out", out]), 0)
        self.assertTrue(os.path.isfile(os.path.join(out, "wireframe.json")))
        self.assertTrue(os.path.isfile(os.path.join(self.set_dir, "index.html")))

    def test_render_refuses_an_invalid_wireframe_with_its_message(self):
        bad = example()
        bad["tabs"][0]["layout"]["children"][0]["kind"] = "x"
        self.make_round(1, bad)
        self.assertEqual(render.main([self.set_dir]), 2)


class ServeTest(Sandbox):
    def start(self):
        self.make_round(1)
        render.render(self.set_dir)
        srv = serve.make_server(self.set_dir)
        t = threading.Thread(target=srv.serve_forever)
        t.daemon = True
        t.start()

        def stop():
            if t.is_alive():
                srv.shutdown()
            t.join(10)
            srv.server_close()
        self.addCleanup(stop)
        self.srv, self.thread = srv, t
        self.base = "http://127.0.0.1:%d" % srv.server_address[1]
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(self, path, body=None, headers=None):
        req = urllib.request.Request(self.base + path, data=body, headers=headers or {})
        try:
            with self.opener.open(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def post(self, obj, headers=None):
        h = {"Content-Type": "application/json; charset=utf-8"}
        h.update(headers or {})
        return self.call("/submit", json.dumps(obj, ensure_ascii=False).encode("utf-8"), h)

    def test_binds_to_loopback_only(self):
        self.start()
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")
        with self.assertRaises(ValueError):
            serve.Server(self.set_dir, "0.0.0.0")

    def test_client_allowed_only_for_loopback(self):
        for ok in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            self.assertTrue(serve.client_allowed(ok), ok)
        for bad in ("192.168.1.5", "10.0.0.2", "8.8.8.8", "::2", ""):
            self.assertFalse(serve.client_allowed(bad), bad)

    def test_a_non_loopback_client_is_refused(self):
        self.start()
        self.srv.client_ok = lambda address: serve.client_allowed("192.168.1.5")    # as if it came from the LAN
        self.assertEqual(self.call("/")[0], 403)
        self.assertEqual(self.post(feedback_for(1))[0], 403)
        self.assertFalse(os.path.exists(os.path.join(rounds.round_dir(self.set_dir, 1), "feedback.json")))

    def test_foreign_host_and_origin_are_refused(self):
        self.start()
        self.assertEqual(self.call("/", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.post(feedback_for(1), {"Origin": "http://evil.example"})[0], 403)

    def test_only_index_is_served(self):
        self.start()
        code, body = self.call("/")
        self.assertEqual(code, 200)
        self.assertIn(b"wf-data", body)
        for path in ("/round-1/wireframe.json", "/..%2f..%2fetc", "/../", "/round-1/", "/%2e%2e/"):
            self.assertEqual(self.call(path)[0], 404, path)

    def test_submit_writes_json_and_md_with_non_ascii_then_the_server_stops(self):
        self.start()
        code, body = self.post(feedback_for(1))
        self.assertEqual(code, 200, body)
        self.thread.join(10)
        self.assertFalse(self.thread.is_alive(), "the server exits after a successful submit")
        folder = rounds.round_dir(self.set_dir, 1)
        with io.open(os.path.join(folder, "feedback.json"), encoding="utf-8") as fh:
            saved = json.loads(fh.read())
        self.assertEqual(saved["comments"][0]["text"], CHINESE)
        self.assertEqual(saved["marks"][0]["points"], [[10, 20], [300, 200]])
        with io.open(os.path.join(folder, "feedback.md"), encoding="utf-8") as fh:
            md = fh.read()
        self.assertIn(CHINESE, md)
        self.assertIn("changes wanted", md)
        self.assertIn("region table", md)
        self.assertIn("x 10-300, y 20-200 px", md)
        # the page was rebuilt with the feedback, and the round says so
        _, data = self.embedded()
        self.assertEqual(data["rounds"][0]["state"], "commented")
        self.assertEqual(data["rounds"][0]["feedback"]["comments"][0]["text"], CHINESE)

    def test_approval_is_recorded(self):
        self.start()
        self.assertEqual(self.post(feedback_for(1, approved=True))[0], 200)
        self.thread.join(10)
        self.assertEqual(rounds.read_feedback(rounds.round_dir(self.set_dir, 1))["approved"], True)
        self.assertIn("approved", rounds.read_text(os.path.join(rounds.round_dir(self.set_dir, 1), "feedback.md")))

    def test_a_bad_or_stale_submit_is_refused_and_the_server_goes_on(self):
        self.start()
        bad = feedback_for(1)
        bad["comments"][0]["verdict"] = "maybe"
        code, body = self.post(bad)
        self.assertEqual(code, 400)
        self.assertIn(b"comments[0].verdict", body)
        self.assertEqual(self.post(feedback_for(5))[0], 409)
        self.assertEqual(self.call("/submit", b"not json", {"Content-Type": "application/json"})[0], 400)
        self.assertTrue(self.thread.is_alive())
        self.assertFalse(os.path.exists(os.path.join(rounds.round_dir(self.set_dir, 1), "feedback.json")))


class FeedbackTest(unittest.TestCase):
    def test_validation_messages(self):
        fb = feedback_for(1)
        fb["marks"][0]["points"] = [[1, 2]]
        fb["comments"][0]["scope"] = "page-ish"
        with self.assertRaises(feedback.FeedbackError) as cm:
            feedback.validate(fb)
        msg = str(cm.exception)
        self.assertIn("comments[0].scope: 'page-ish' is not one of region, page, whole", msg)
        self.assertIn("marks[0].points: a rect has two points", msg)

    def test_a_valid_feedback_passes_and_free_marks_need_points(self):
        fb = feedback_for(2)
        feedback.validate(fb)
        fb["marks"].append({"id": "m9", "shape": "free", "points": [[1, 1]], "view": fb["marks"][0]["view"],
                            "region": "", "text": ""})
        self.assertTrue(feedback.problems_of(fb))


class NextAndSpecTest(Sandbox):
    def test_next_makes_round_two_with_a_changes_skeleton(self):
        r1 = self.make_round(1)
        with self.assertRaises(ValueError) as cm:
            next_round.make_next(self.set_dir)
        self.assertIn("no feedback.json", str(cm.exception))
        feedback.write(r1, feedback_for(1))
        dest = next_round.make_next(r1)
        self.assertEqual(os.path.basename(dest), "round-2")
        with io.open(os.path.join(dest, "wireframe.json"), encoding="utf-8") as a, \
                io.open(os.path.join(r1, "wireframe.json"), encoding="utf-8") as b:
            self.assertEqual(json.loads(a.read()), json.loads(b.read()))
        with io.open(os.path.join(dest, "changes.md"), encoding="utf-8") as fh:
            text = fh.read()
        for entry in ("## c1 | region table | change", "## whole | whole app | no verdict", "## m2 | mark (rect) on region table"):
            self.assertIn(entry, text)
        self.assertIn(CHINESE, text)
        self.assertEqual(text.count("\nAnswer:\n"), 3)     # one empty answer line per comment and mark
        self.assertEqual(rounds.parse_changes(text)["c1"], {"answer": "", "note": ""})
        with self.assertRaises(ValueError):
            next_round.make_next(r1)                           # r1 is no longer the latest

    def test_an_approved_round_has_no_next_round(self):
        r1 = self.make_round(1)
        feedback.write(r1, feedback_for(1, approved=True))
        with self.assertRaises(ValueError) as cm:
            next_round.make_next(self.set_dir)
        self.assertIn("approved", str(cm.exception))
        self.assertTrue(os.path.isdir(next_round.make_next(self.set_dir, force=True)))

    def test_to_spec_lists_tabs_regions_four_states_and_the_main_object(self):
        text = to_spec.build(example())
        for needle in ("## 3. Tabs", "### 3.1 Data", "### 3.2.1 Fit > Choose", "`filters`", "fixed 200 px",
                       "Load (primary); Reset (button)", "| empty | loading | loaded | error |",
                       "Main object: **Rows** (`table`)", "nothing yet | busy words in the title | rows | message",
                       "Main object: **Chart** (`choose-chart`)", "TODO: not named in the wireframe"):
            self.assertIn(needle, text)

    def test_to_spec_cli_writes_and_does_not_overwrite(self):
        src = os.path.join(self.tmp, "w.json")
        rounds.write_text(src, json.dumps(example()))
        out = os.path.join(self.tmp, "docs", "spec", "ui.wireframe.md")
        self.assertEqual(to_spec.main([src, "--out", out]), 0)
        self.assertTrue(os.path.isfile(out))
        self.assertEqual(to_spec.main([src, "--out", out]), 2)
        self.assertEqual(to_spec.main([src, "--out", out, "--force"]), 0)


class ParseChangesTest(unittest.TestCase):
    def test_answers_and_notes(self):
        text = ("## c1 | region a | change\n> why\nAnswer: Done - widened\nNote: and more\ncontinues here\n\n"
                "## c2 | x\nAnswer: not done\nNote: later\n\n## c3 | y\nAnswer:\n")
        got = rounds.parse_changes(text)
        self.assertEqual(got["c1"], {"answer": "done", "note": "widened and more continues here"})
        self.assertEqual(got["c2"], {"answer": "not done", "note": "later"})
        self.assertEqual(got["c3"]["answer"], "")


class ToolIsNotTkinterTest(unittest.TestCase):
    def test_no_module_of_the_tool_imports_tkinter(self):
        for name in sorted(os.listdir(TOOL)):
            if name.endswith(".py"):
                with io.open(os.path.join(TOOL, name), encoding="utf-8") as fh:
                    src = fh.read()
                self.assertNotRegex(src, r"(?m)^\s*(import|from)\s+(tkinter|Tkinter|turtle)\b", name)

    def test_the_page_script_has_no_modern_only_syntax(self):
        with io.open(os.path.join(TOOL, "page.html"), encoding="utf-8") as fh:
            html = fh.read()
        script = html.split("<script>", 1)[1]
        for pattern in (r"\?\.", r"\?\?", r"=>", r"\bimport\s*\(", r"\basync\b", r"\bawait\b", r"`", r"\.\.\."):
            self.assertNotRegex(script, pattern, pattern)
        self.assertNotRegex(html, r"(?i)<script[^>]+\bsrc=")
        self.assertNotIn("fetch(", html)

    def test_page_defects_found_in_a_real_browser_stay_fixed(self):
        """Each pin names a defect the headless browser run found (tests/browser/test_wireframe_page.py)."""
        with io.open(os.path.join(TOOL, "page.html"), encoding="utf-8") as fh:
            html = fh.read()
        # tabs, steps and pages answer Space as well as Enter, and the keyboard keeps its place
        self.assertIn("function isActivate(ev)", html)
        self.assertNotIn("ev.key === 'Enter' || ev.keyCode === 13) { go(); }", html)
        self.assertIn("data-nav", html)
        # the print list follows every edit (it was rebuilt only with the comment list)
        self.assertRegex(html, r"(?s)function saveDraft\(\).*?renderPrint\(\);")
        # a verdict changed from the list updates aria-pressed too
        self.assertRegex(html, r"(?s)function syncItem.*?setAttribute\('aria-pressed'")
        # a failed POST says so instead of being overwritten by the download message
        self.assertIn("offerFile(text, 'The server did not answer. ')", html)
        # the window box is content-box: its pixels are the wireframe's pixels, the border lies outside them
        self.assertRegex(html, r"#win \{ box-sizing: content-box;")
        self.assertIn("winEl.clientLeft * S.scale", html)
        # narrow screens stack the panel under the window; paper scales by width; the draw layer never prints
        self.assertIn("@media (max-width: 1100px)", html)
        self.assertIn("matchMedia('(max-width: 1100px)')", html)
        self.assertIn("'beforeprint'", html)
        self.assertRegex(html, r"@media print \{\s*#bar, #panel, #layer")
        # a new mark redraws the stage, so the region's comment badge counts it
        self.assertIn("saveDraft(); renderStage(); renderList(); renderPanelEditor();", html)
        # the answer to Send is scrolled into view in the (scrolling) panel
        self.assertIn("scrollIntoView", html)
        # the region body fills what the controls leave (no guessed offset)
        self.assertNotIn("top = 24 + 26", html)

    def test_the_reference_example_is_valid(self):
        ref = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(TOOL)))),
                           "references", "wireframe.md")
        if not os.path.isfile(ref):
            self.skipTest("references/wireframe.md is part of the skill, not of a project made from it")
        with io.open(ref, encoding="utf-8") as fh:
            text = fh.read()
        m = re.search(r"```json\n(\{\s*\"schema\".*?)\n```", text, re.S)
        self.assertIsNotNone(m, "the reference holds one complete example")
        schema.validate(json.loads(m.group(1)))


if __name__ == "__main__":
    unittest.main()
