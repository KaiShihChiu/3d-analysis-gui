"""checks/stage.py and docs/stages.json: the gates run, say in words why they fail, write
docs/progress.json, and record a person's words. Everything here is files, text and exit codes:
no window is made, and the gates that need one are only checked to be skipped.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tools.wireframe import density, to_spec

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("stage_under_test", os.path.join(ROOT, "checks", "stage.py"))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)

WIREFRAME = {
    "schema": 1, "title": "Demo", "sizes": ["1280x775"],
    "tabs": [{"id": "data", "title": "Data", "main": "rows", "layout": {"dir": "row", "children": [
        {"id": "filters", "title": "Filters", "kind": "form", "size": "240px",
         "controls": [{"label": "Folder", "type": "button"}, {"label": "Mode", "type": "dropdown"}],
         "states": {"empty": "a", "loading": "b", "loaded": "c", "error": "d"}},
        {"id": "rows", "title": "Rows", "kind": "table", "size": 3,
         "states": {"empty": "a", "loading": "b", "loaded": "c", "error": "d"}}]}}]}

FILLED_REQUIREMENTS = """# Requirements

## 1. The request

> I need a tool to browse measurement results, one batch at a time, in a table I can filter.

Date: 2026-01-05

## 3. Limits

| limit | value |
|---|---|
| Python | 3.8 and tkinter only, with numpy and Pillow allowed |

## 5. The tasks, in the order a user does them

1. Pick the folder of a run, read its twelve csv files, and see the rows of one batch.
"""


def read(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def write(path, text):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


class StageCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="stage-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        shutil.copytree(os.path.join(ROOT, "docs"), os.path.join(self.tmp, "docs"),
                        ignore=shutil.ignore_patterns(".seal.json", "progress.json"))
        shutil.copyfile(os.path.join(ROOT, "docs", "progress.json"), os.path.join(self.tmp, "docs", "progress.json"))
        stage.write_seal(self.tmp)
        self.stages = stage.load_stages(self.tmp)
        self.ctx = stage.Context(self.tmp, today="2026-02-03")
        self.addCleanup(self.ctx.close)

    def gate(self, n, gate_id):
        st = [s for s in self.stages["stages"] if s["n"] == n][0]
        self.ctx.stage = n
        g = [x for x in st["gates"] if x["id"] == gate_id][0]
        return stage.run_gate(self.ctx, g)


class StagesFileTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "docs", "stages.json"), encoding="utf-8") as fh:
            self.data = json.load(fh)

    def test_stages_are_numbered_0_to_10_with_every_field(self):
        self.assertEqual([s["n"] for s in self.data["stages"]], list(range(11)))
        for s in self.data["stages"]:
            for key in ("id", "title", "purpose", "inputs", "files", "commands", "confirm", "prevents", "gates"):
                self.assertIn(key, s, "stage %d lacks %s" % (s["n"], key))
            self.assertTrue(s["prevents"], "stage %d prevents nothing" % s["n"])
            self.assertTrue(s["gates"])

    def test_every_gate_is_of_a_known_type_with_a_fix_and_a_unique_id(self):
        seen = set()
        for s in self.data["stages"]:
            for g in s["gates"]:
                self.assertIn(g["type"], stage.GATES, g["id"])
                self.assertIn(g["type"], self.data["gate_types"], g["id"])
                self.assertTrue(g.get("fix") and g.get("why"), g["id"])
                self.assertNotIn(g["id"], seen)
                seen.add(g["id"])
                if g["type"] == "window":
                    self.assertIn("command", g)

    def test_every_stage_with_a_person_to_ask_has_a_confirmed_gate(self):
        for s in self.data["stages"]:
            has = any(g["type"] == "confirmed" for g in s["gates"])
            if s["confirm"] and s["n"] != 2:
                self.assertTrue(has, "stage %d says what a person confirms but has no confirmed gate" % s["n"])

    def test_the_template_has_the_files_the_gates_read(self):
        for rel in ("docs/decisions.md", "docs/briefs/_template.md", "docs/captures/README.md",
                    "docs/wireframes/README.md", "docs/progress.json", "docs/spec/ui.md",
                    "checks/stage.py", "tkkit/core/fingerprint.py", "tkkit/core/batch.py",
                    "tools/synth/seeds.py", "tests/data/test_seeded.py"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)

    def test_the_sections_the_gates_name_exist_in_the_templates(self):
        for s in self.data["stages"]:
            for g in s["gates"]:
                if g["type"] in ("filled", "table_rows") and "*" not in g["path"]:
                    text = read(os.path.join(ROOT, *g["path"].split("/")))
                    for pat in g.get("sections", []) + ([g["section"]] if "section" in g else []):
                        self.assertIsNotNone(stage.find_section(text, pat), "%s: %s" % (g["path"], pat))


class UntouchedTemplateTest(StageCase):
    def test_a_fresh_project_is_blocked_at_stage_0_and_says_why(self):
        got = self.gate(0, "requirements-filled")
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("untouched template", got["reason"])

    def test_every_template_document_with_a_gate_fails_untouched(self):
        for n, gid in ((3, "ui-filled"), (3, "design-filled"), (3, "contracts-filled"), (3, "acceptance-written")):
            self.assertEqual(self.gate(n, gid)["status"], "FAIL", gid)

    def test_a_placeholder_left_in_a_filled_file_is_named(self):
        write(os.path.join(self.tmp, "docs", "requirements.md"), FILLED_REQUIREMENTS + "\n2. TODO the second task\n")
        got = self.gate(0, "requirements-filled")
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("placeholder", got["reason"])

    def test_a_filled_file_passes_and_a_section_with_too_few_words_fails(self):
        write(os.path.join(self.tmp, "docs", "requirements.md"), FILLED_REQUIREMENTS)
        self.assertEqual(self.gate(0, "requirements-filled")["status"], "PASS")
        write(os.path.join(self.tmp, "docs", "requirements.md"),
              FILLED_REQUIREMENTS.replace("Pick the folder of a run, read its twelve csv files, and see the rows of one batch.", "Browse."))
        self.assertIn("fewer than", self.gate(0, "requirements-filled")["reason"])


class ConfirmTest(StageCase):
    def test_a_confirmation_is_recorded_with_the_words_and_the_date(self):
        self.assertEqual(self.gate(0, "requirements-confirmed")["status"], "FAIL")
        entry = stage.confirm(self.tmp, 0, "Yes, those are the tasks, in that order.", today="2026-02-03")
        self.assertEqual(entry["date"], "2026-02-03")
        self.ctx = stage.Context(self.tmp, today="2026-02-03")
        got = self.gate(0, "requirements-confirmed")
        self.assertEqual(got["status"], "PASS")
        self.assertIn("those are the tasks", got["reason"])
        saved = json.loads(read(os.path.join(self.tmp, "docs", "progress.json")))
        self.assertEqual(saved["stages"]["0"]["confirmed"][0]["words"], "Yes, those are the tasks, in that order.")

    def test_empty_words_and_unknown_stages_are_refused(self):
        with self.assertRaises(ValueError):
            stage.confirm(self.tmp, 0, "  ")
        with self.assertRaises(ValueError):
            stage.confirm(self.tmp, 0, "TODO")
        with self.assertRaises(ValueError):
            stage.confirm(self.tmp, 42, "yes, fine")


class GateTypeTest(StageCase):
    def run_g(self, gate, n=1):
        self.ctx.stage = n
        return stage.run_gate(self.ctx, dict(gate, id="g", why="w", fix="f"))

    def test_exists_names_what_is_missing(self):
        got = self.run_g({"type": "exists", "paths": ["docs/decisions.md", "nope/x.py", "{package}/a.py"]})
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("nope/x.py", got["reason"])
        self.assertEqual(self.run_g({"type": "exists", "paths": ["docs/*.md"]})["status"], "PASS")

    def test_grep_present_and_absent(self):
        write(os.path.join(self.tmp, "tests", "t.py"), "import os\nSEED = env_seed(1)\n")
        self.assertEqual(self.run_g({"type": "grep", "paths": ["tests/*.py"], "pattern": "env_seed"})["status"], "PASS")
        self.assertEqual(self.run_g({"type": "grep", "paths": ["tests/*.py"], "pattern": "Tk\\("})["status"], "FAIL")
        self.assertEqual(self.run_g({"type": "grep", "paths": ["tests/*.py"], "pattern": "env_seed", "absent": True})["status"], "FAIL")

    def test_command_passes_on_exit_0_and_fails_with_the_output_on_exit_1(self):
        ok = self.run_g({"type": "command", "command": ["{python}", "-c", "print('fine')"]})
        self.assertEqual((ok["status"], "fine" in ok["reason"]), ("PASS", True))
        bad = self.run_g({"type": "command", "command": ["{python}", "-c", "import sys; print('broken here'); sys.exit(3)"]})
        self.assertEqual(bad["status"], "FAIL")
        self.assertIn("exited 3", bad["reason"])
        self.assertIn("broken here", bad["reason"])

    def test_a_window_gate_is_skipped_unless_asked_and_then_delegates_its_command(self):
        gate = {"type": "window", "command": ["{python}", "-c", "import sys; sys.exit(0)"]}
        got = self.run_g(gate)
        self.assertEqual(got["status"], "SKIP")
        self.assertIn("--windows", got["reason"])
        self.ctx.allow_windows = True
        self.assertEqual(self.run_g(gate)["status"], "PASS")
        self.assertEqual(self.run_g({"type": "window", "command": ["{python}", "-c", "import sys; sys.exit(1)"]})["status"], "FAIL")

    def test_a_gate_that_raises_fails_in_words(self):
        got = self.run_g({"type": "json_file", "path": "docs/stages.json", "keys": ["nope"]})
        self.assertIn("nope", got["reason"])
        got = self.run_g({"type": "nonsense"})
        self.assertEqual(got["status"], "FAIL")

    def test_table_rows(self):
        write(os.path.join(self.tmp, "docs", "t.md"), "## Tasks\n\n| no. | line |\n|---|---|\n| C1 |  |\n| C2 | the rows load |\n")
        gate = {"type": "table_rows", "path": "docs/t.md", "section": "Tasks", "column": 1, "min_rows": 1}
        self.assertEqual(self.run_g(gate)["status"], "PASS")
        self.assertEqual(self.run_g(dict(gate, min_rows=2))["status"], "FAIL")

    def test_acceptance_proofs_and_closed(self):
        write(os.path.join(self.tmp, "tests", "e2e", "test_a.py"), "pass\n")
        write(os.path.join(self.tmp, "docs", "spec", "acceptance.md"),
              "| no. | line | proved by | status |\n|---|---|---|---|\n"
              "| A1 | first | `tests/e2e/test_a.py` | proved |\n| A2 | second | walk step `a2_x` | open |\n"
              "| A3 | third | `tests/e2e/test_missing.py` | proved |\n")
        got = self.run_g({"type": "acceptance_proofs"})
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("test_missing.py", got["reason"])
        self.assertNotIn("A1", got["reason"])
        closed = self.run_g({"type": "acceptance_closed"})
        self.assertEqual(closed["status"], "FAIL")
        self.assertIn("A2", closed["reason"])


class WireframeAndSpecTest(StageCase):
    def put_wireframe(self, approved):
        folder = os.path.join(self.tmp, "docs", "wireframes", "main", "round-1")
        write(os.path.join(folder, "wireframe.json"), json.dumps(WIREFRAME))
        if approved:
            write(os.path.join(folder, "feedback.json"), json.dumps(
                {"schema": 1, "round": 1, "approved": True, "submitted": "2026-01-02T10:00:00", "comments": [], "marks": []}))

    def test_no_wireframe_fails_and_a_persons_words_to_go_without_pass(self):
        self.assertEqual(self.gate(2, "wireframe-valid")["status"], "FAIL")
        self.assertEqual(self.gate(2, "wireframe-approved")["status"], "FAIL")
        stage.confirm(self.tmp, 2, "No wireframe, it is one table and one chart.", today="2026-02-03")
        self.ctx = stage.Context(self.tmp)
        self.assertEqual(self.gate(2, "wireframe-valid")["status"], "PASS")
        self.assertEqual(self.gate(2, "wireframe-approved")["status"], "PASS")
        self.assertEqual(self.gate(3, "spec-carries-wireframe")["status"], "PASS")

    def test_a_valid_open_round_is_not_approved_and_an_approved_one_is(self):
        self.put_wireframe(approved=False)
        self.assertEqual(self.gate(2, "wireframe-valid")["status"], "PASS")
        got = self.gate(2, "wireframe-approved")
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("not approved", got["reason"])
        self.put_wireframe(approved=True)
        self.assertEqual(self.gate(2, "wireframe-approved")["status"], "PASS")
        self.assertEqual(self.gate(2, "wireframe-density")["status"], "PASS")

    def test_an_invalid_wireframe_names_the_place(self):
        folder = os.path.join(self.tmp, "docs", "wireframes", "main", "round-1")
        bad = json.loads(json.dumps(WIREFRAME))
        bad["tabs"][0]["layout"]["children"][0]["kind"] = "gizmo"
        write(os.path.join(folder, "wireframe.json"), json.dumps(bad))
        got = self.gate(2, "wireframe-valid")
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("kind", got["reason"])

    def test_the_spec_must_carry_the_wireframe_and_state_its_numbers(self):
        self.put_wireframe(approved=True)
        spec_path = os.path.join(self.tmp, "docs", "spec", "ui.md")
        self.assertEqual(self.gate(3, "spec-carries-wireframe")["status"], "FAIL")      # the template has no such page
        text = to_spec.build(WIREFRAME)
        write(spec_path, text)
        self.assertEqual(self.gate(3, "spec-carries-wireframe")["status"], "PASS", self.gate(3, "spec-carries-wireframe")["reason"])
        write(spec_path, text.replace("Controls on the page: 2", "Controls on the page: 5"))
        got = self.gate(3, "spec-carries-wireframe")
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("states 5 controls and lists 2", got["reason"])
        write(spec_path, text.replace("`rows`", "`rows-x`"))
        self.assertIn("rows", self.gate(3, "spec-carries-wireframe")["reason"])

    def test_the_spec_is_flagged_over_the_same_thresholds(self):
        crowded = json.loads(json.dumps(WIREFRAME))
        crowded["tabs"][0]["layout"]["children"][0]["controls"] = [
            {"label": "Control %d" % i, "type": "button"} for i in range(density.MAX_CONTROLS + 3)]
        self.put_wireframe(approved=True)
        write(os.path.join(self.tmp, "docs", "wireframes", "main", "round-1", "wireframe.json"), json.dumps(crowded))
        write(os.path.join(self.tmp, "docs", "spec", "ui.md"), to_spec.build(crowded))
        got = self.gate(3, "spec-carries-wireframe")
        self.assertEqual(got["status"], "FAIL")
        self.assertIn("controls, over %d" % density.MAX_CONTROLS, got["reason"])
        self.assertEqual(self.gate(2, "wireframe-density")["status"], "FAIL")


class StatusTest(StageCase):
    def test_status_writes_progress_and_stops_at_the_first_stage_not_done(self):
        lines = []
        data = stage.run_status(self.ctx, self.stages, out=lines.append)
        self.assertEqual(data["current"], 0)
        self.assertEqual(data["stages"]["0"]["status"], "current")
        self.assertNotIn("1", data["stages"])
        self.assertIn("Requirements", lines[0])
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "docs", "progress.json")))

    def test_a_done_stage_keeps_its_date_and_the_words_of_the_person(self):
        write(os.path.join(self.tmp, "docs", "requirements.md"), FILLED_REQUIREMENTS)
        stage.confirm(self.tmp, 0, "Yes, those are the tasks.", today="2026-02-03")
        ctx = stage.Context(self.tmp, today="2026-02-04")
        self.addCleanup(ctx.close)
        data = stage.run_status(ctx, self.stages, out=lambda s: None)
        self.assertEqual(data["stages"]["0"]["status"], "done")
        self.assertEqual(data["stages"]["0"]["date"], "2026-02-04")
        self.assertEqual(data["stages"]["0"]["confirmed"][0]["date"], "2026-02-03")
        self.assertEqual(data["current"], 1)
        ctx2 = stage.Context(self.tmp, today="2026-03-01")
        self.addCleanup(ctx2.close)
        data = stage.run_status(ctx2, self.stages, out=lambda s: None)
        self.assertEqual(data["stages"]["0"]["date"], "2026-02-04")

    def test_a_window_gate_not_run_leaves_the_stage_waiting_not_done(self):
        res = {"n": 5, "title": "t", "gates": [{"id": "a", "status": "PASS"}, {"id": "b", "status": "SKIP"}]}
        self.assertEqual(stage.stage_status(res), "waiting")
        res["gates"].append({"id": "c", "status": "FAIL"})
        self.assertEqual(stage.stage_status(res), "blocked")

    def test_the_command_line_exit_codes(self):
        out = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "checks", "stage.py"), "--stage", "0",
                              "--root", self.tmp], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        text = out.stdout.decode("utf-8", "replace")
        self.assertEqual(out.returncode, 1, text)
        self.assertIn("FAIL requirements-filled", text)
        self.assertIn("to do:", text)
        self.assertIn("FAIL: 2 gate(s) failed", text)

    def test_check_py_hands_stage_to_the_stage_script(self):
        out = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "checks", "check.py"), "--stage", "0",
                              "--root", self.tmp], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        text = out.stdout.decode("utf-8", "replace")
        self.assertEqual(out.returncode, 1, text)
        self.assertIn("Stage 0: Requirements", text)

    def test_confirm_on_the_command_line(self):
        out = subprocess.run([sys.executable, "-B", os.path.join(ROOT, "checks", "stage.py"), "--confirm", "0",
                              "Yes, the tasks are right.", "--root", self.tmp], stdout=subprocess.PIPE)
        self.assertEqual(out.returncode, 0)
        self.assertIn("the tasks are right", read(os.path.join(self.tmp, "docs", "progress.json")))


if __name__ == "__main__":
    unittest.main()
