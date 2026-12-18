"""The gallery: every module of the kit in every variant on one window, and nothing moves while
"Simulate data" takes all of them through empty -> busy -> loaded -> error; a hidden page does
nothing until it is shown; closing leaves nothing behind."""
import importlib
import io
import os
import pickle
import pkgutil
import subprocess
import sys
import unittest

from tests.kit import _a_helper as h
from tkkit import gallery as g
from tkkit import theme
from tkkit.runtime import errors

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The variants the gallery does not show, each with its reason. Anything else that a class of
# tkkit.widgets or tkkit.blocks names in VARIANTS and the gallery lacks fails the test.
NOT_SHOWN = {
    ("shell", "AppShell", "tabs only"):
        "the gallery is one window and its own shell has the context bar and the notice line; a "
        "shell with tabs only is every shell of tests/kit/test_blocks_tab.py",
}


def kit_variants():
    """(module, class, variant) of every public class with VARIANTS in tkkit.widgets and
    tkkit.blocks."""
    out = set()
    for package_name in ("tkkit.widgets", "tkkit.blocks"):
        package = importlib.import_module(package_name)
        for info in pkgutil.iter_modules(package.__path__):
            module = importlib.import_module(package_name + "." + info.name)
            for name, obj in vars(module).items():
                if (isinstance(obj, type) and obj.__module__ == module.__name__
                        and not name.startswith("_") and name != "Panel"):
                    for variant in getattr(obj, "VARIANTS", ()) or ():
                        out.add((info.name, name, variant))
    return out


def _short_waits(on):
    """Windows rounds every short wait up to its 15.6 ms timer tick, and `wait_idle` waits 2 ms
    between two looks: some hundred state changes are then mostly waiting. For the time of a
    class the tick is 1 ms (the call is counted by Windows and given back at the end)."""
    if sys.platform == "win32":
        import ctypes
        try:
            (ctypes.windll.winmm.timeBeginPeriod if on else ctypes.windll.winmm.timeEndPeriod)(1)
        except Exception:  # noqa: BLE001 - only speed depends on it
            pass


class GalleryCase(unittest.TestCase):
    """One gallery for the whole class, in a background root."""

    SIZE = (1280, 800)
    SCALE = 1.0

    @classmethod
    def setUpClass(cls):
        _short_waits(True)
        cls.root = h.make_root(cls.SIZE, cls.SCALE)
        cls.callback_errors = errors.record(cls.root)
        cls.gallery = g.build(cls.root)
        h.settle(cls.root, 4)

    @classmethod
    def tearDownClass(cls):
        raised = list(cls.callback_errors.errors)
        cls.gallery.close()
        h.close(cls.root)
        cls.root = cls.gallery = None
        _short_waits(False)
        if h.WATCH.violations():
            raise AssertionError("a test window was visible or took the foreground: %s" % h.WATCH.violations())
        if raised:
            raise AssertionError("an exception was raised in a Tk callback: %s" % raised)

    def idle(self):
        self.assertTrue(self.gallery.shell.wait_idle(20.0), "the gallery did not become idle: %s"
                        % (self.gallery.shell._pending,))
        h.settle(self.root, 2)

    def cycle(self, steps):
        """Show every page and take it through `steps` (a state name, or None for what the
        button does): no probe may move against its first box, and none may end outside its page."""
        gallery = self.gallery
        for page in gallery.pages():
            with self.subTest(page=page, scale=self.SCALE, size=self.SIZE):
                tab = gallery.show(page)
                self.idle()
                first = None
                for step in steps:
                    if step is None:
                        gallery.next_state()
                    else:
                        gallery.set_state(step)
                    self.idle()
                    self.assertEqual(tab.applied, gallery.state_name, "the shown page did not draw the state")
                    boxes = h.snapshot(gallery.probe_widgets(page))
                    if first is None:
                        first = boxes
                        self.assertGreater(len(first), 3)
                    self.assertEqual(h.moved(first, boxes), [], "%s moved in the state %r"
                                     % (page, gallery.state_name))
                    self.assertEqual(h.moved(self.shell_rows, h.snapshot(gallery.shell.row_widgets())), [],
                                     "a row of the window moved in the state %r" % gallery.state_name)
                for name, widget in gallery.probe_widgets(page).items():
                    if widget.winfo_ismapped():
                        self.assertEqual(h.ends_outside(widget, tab.frame), 0,
                                         "%s ends outside its page (%s)" % (name, h.box(widget)))
                frame = tab.frame
                self.assertLessEqual(frame.winfo_reqwidth(), frame.winfo_width(), "%s asks for more width" % page)
                self.assertLessEqual(frame.winfo_reqheight(), frame.winfo_height(), "%s asks for more height" % page)

    def setUp(self):
        self.shell_rows = h.snapshot(self.gallery.shell.row_widgets())


class Geometry(GalleryCase):
    """1280 x 800 at 100 %: the four states by name, then the four by the button; and that the
    gallery is complete."""

    def test_nothing_moves_through_the_states_on_any_page(self):
        self.cycle(g.STATES + (None, None, None, None))
        self.assertEqual(self.gallery.shell.errors, [])

    def test_the_states_come_in_order_from_the_button_and_the_bar(self):
        gallery = self.gallery
        gallery.set_state("empty")
        self.assertEqual([gallery.next_state() for _ in range(5)], ["busy", "loaded", "error", "empty", "busy"])
        gallery.button.invoke()
        self.assertEqual(gallery.state_name, "loaded")
        gallery.shell.context_bar.pick("state", "Error")
        self.assertEqual(gallery.state_name, "error")
        self.idle()
        self.assertEqual(gallery.shell.status_bar.test_state()["message"][:14], g.LONG_ERROR[:14])
        self.assertTrue(gallery.shell.notice_slot.text.startswith(g.LONG_ERROR[:14]))
        with self.assertRaises(ValueError):
            gallery.set_state("nearly")
        gallery.set_state("empty")
        self.idle()
        self.assertEqual(gallery.shell.notice_slot.text, "")

    def test_a_hidden_page_does_nothing_until_it_is_shown(self):
        gallery = self.gallery
        gallery.show("text")
        hidden = gallery.page("tables")
        gallery.set_state("empty")
        self.idle()
        draws = hidden.draw_count
        gallery.set_state("loaded")
        self.idle()
        gallery.set_state("error")
        self.idle()
        self.assertEqual(hidden.draw_count, draws, "a hidden page drew")
        self.assertNotEqual(hidden.applied, "error")
        self.assertEqual(hidden.tables["plain"].counts()[1], 0, "a hidden page was given rows")
        gallery.show("tables")
        self.idle()
        self.assertEqual(hidden.draw_count, draws + 1, "two states missed are one draw")
        self.assertEqual(hidden.applied, "error")

    def test_loaded_is_hostile_and_the_state_cycle_starts_no_job(self):
        gallery = self.gallery
        tables = gallery.show("tables")
        gallery.set_state("loaded")
        self.idle()
        for variant, table in tables.tables.items():
            self.assertEqual(table.counts(), (g.BIG_ROWS, g.BIG_ROWS), variant)
        self.assertEqual(tables.lists["plain"].test_state()["visible_count"], g.MANY_ITEMS)
        gallery.set_state("busy")
        self.idle()
        self.assertEqual(gallery.shell.jobs.active_jobs(), [], "the busy state left a job running")
        self.assertFalse(gallery.test_state()["busy"])
        text = gallery.show("text")
        self.idle()
        gallery.set_state("loaded")
        self.idle()
        label = text.labels[0].test_state()
        self.assertEqual(text.labels[0].text, g.LONG)
        self.assertLess(len(text.labels[0].shown_text), len(g.LONG), "a long text was not cut: %s" % (label,))

    def test_test_state(self):
        gallery = self.gallery
        gallery.show("cards")
        gallery.set_state("empty")
        self.idle()
        state = gallery.test_state()
        self.assertEqual((state["state"], state["page"], state["applied"]["cards"]), ("empty", "cards", "empty"))
        self.assertEqual(state["pages"], [cls.name for cls in g.PAGES])
        self.assertEqual(state["entries"], len(gallery.entries()))
        self.assertIn("shell.status_bar", gallery.probe_widgets())
        self.assertIn("cards.card_plain", gallery.probe_widgets())

    # -- every module in every variant (in this class because it has every page built already)

    def test_every_variant_of_the_kit_is_in_the_gallery(self):
        kit = kit_variants()
        shown = set(self.gallery.entries())
        self.assertGreater(len(kit), 40)
        self.assertEqual(sorted(kit - shown - set(NOT_SHOWN)), [], "variants the gallery does not show")
        self.assertEqual(sorted(shown - kit), [], "entries of the gallery that no class names")
        self.assertEqual(sorted(set(NOT_SHOWN) - kit), [], "exceptions that no class names any more")
        self.assertEqual(sorted(set(NOT_SHOWN) & shown), [], "exceptions the gallery does show")
        self.assertEqual(len(self.gallery.entries()), len(shown), "an entry is listed twice")

    def test_every_page_makes_what_it_lists(self):
        gallery = self.gallery
        for page in gallery.pages():
            tab = gallery.page(page)
            self.assertEqual(sorted(set(tab.made)), sorted(tab.SHOWS), page)
        shell = gallery.shell
        self.assertIsNotNone(shell.context_bar, "with context bar")
        self.assertIsNotNone(shell.notice_slot, "with notice line")
        parked = [gallery.page(p).park_when_hidden for p in gallery.pages()]
        self.assertIn(True, parked, "no parked page")
        self.assertIn(False, parked, "no stacked page")

    def test_the_parked_page_is_unmapped_while_hidden(self):
        gallery = self.gallery
        chart = gallery.show("chart")
        self.idle()
        self.assertTrue(chart.frame.winfo_ismapped())
        text = gallery.show("text")
        self.idle()
        gallery.show("cards")
        self.idle()
        self.assertFalse(chart.frame.winfo_ismapped(), "the parked page stayed mapped")
        self.assertTrue(text.frame.winfo_ismapped(), "a stacked page was unmapped")


class GeometryAt125(GalleryCase):
    """1280 x 800 at 125 %: the button's cycle, from the state the class starts in."""

    SCALE = 1.25

    def test_nothing_moves_through_the_states_on_any_page(self):
        self.cycle((None, None, None, None))
        self.assertEqual(self.gallery.shell.errors, [])


class GeometrySmall(GalleryCase):
    """1024 x 700 at 100 %: the two states with the longest content, out of order (the full
    cycles are the two classes above; this one is the small window)."""

    SIZE = (1024, 700)

    def test_nothing_moves_through_the_states_on_any_page(self):
        self.cycle(("error", "loaded"))
        self.assertEqual(self.gallery.shell.errors, [])


class Demos(GalleryCase):
    """The pages that do something when pressed."""

    def test_thread_job_reports_progress_and_ends(self):
        page = self.gallery.show("runtime")
        self.idle()
        seen = []
        slot = page.progress
        real = slot.set
        slot.set = lambda fraction, text=None: (seen.append(fraction), real(fraction, text))[1]
        try:
            job = page.test_action("thread", steps=6, pause_s=0.005)
            self.assertTrue(self.gallery.shell.busy())
            self.idle()
        finally:
            del slot.set
        self.assertEqual((job.state, job.result), ("done", 6))
        self.assertTrue(seen and seen[-1] == 1.0, "no progress arrived: %s" % seen)
        self.assertIn("ended after 6 steps", page.job_result.text)
        self.assertFalse(page.progress.active)

    def test_thread_job_is_cancelled(self):
        page = self.gallery.show("runtime")
        job = page.test_action("thread", steps=400, pause_s=0.01)
        self.assertTrue(h.wait_for(self.root, lambda: job.state == "running", 5.0))
        self.assertEqual(page.test_action("cancel"), 1)
        self.idle()
        self.assertEqual(job.state, "cancelled")
        self.assertIn("cancelled", page.job_result.text)

    def test_debounced_field_runs_once_and_throttle_runs_at_both_ends(self):
        page = self.gallery.show("runtime")
        self.idle()
        runs = page.typed_runs
        page.test_action("type", text="abcdef")
        self.assertTrue(self.gallery.shell.busy(), "the shell does not know of the waiting timer")
        self.idle()
        self.assertEqual(page.typed_runs, runs + 1)
        self.assertIn("'abcdef'", page.typed_result.text)
        before = page.throttle.runs
        for value in range(10):
            page.throttle.call(value)
        self.assertEqual(page.throttle.runs, before + 1, "the first call of a gesture runs at once")
        self.assertTrue(h.wait_for(self.root, lambda: page.throttle.runs == before + 2, 5.0))
        self.assertIn("the value is 9", page.moved_result.text)

    def test_error_in_a_callback_reaches_the_status_bar(self):
        gallery = self.gallery
        page = gallery.show("runtime")
        self.idle()
        stream, gallery.shell.error_log.stream = gallery.shell.error_log.stream, io.StringIO()
        try:
            before = len(gallery.shell.errors)
            page.raise_button.invoke()
            self.assertEqual(len(gallery.shell.errors), before + 1)
            self.assertIn("raised on purpose", gallery.shell.errors[-1])
            self.assertIn("act_raise", gallery.shell.errors[-1])
            self.assertIn("Internal error", gallery.shell.status_bar.test_state()["message"])
        finally:
            gallery.shell.error_log.stream = stream
            self.callback_errors.clear()               # raised on purpose

    def test_a_note_of_a_whole_set_is_said_once(self):
        page = self.gallery.show("runtime")
        self.assertTrue(page.test_action("note_once"))
        self.assertIn("12 of 120,000 rows", self.gallery.shell.status_bar.test_state()["message"])
        self.gallery.shell.set_status("something else")
        self.assertFalse(page.test_action("note_once"))
        self.assertEqual(self.gallery.shell.status_bar.test_state()["message"], "something else")

    def test_the_form_runs_a_real_job(self):
        page = self.gallery.show("form")
        self.gallery.set_state("loaded")
        self.idle()
        boxes = h.snapshot(self.gallery.probe_widgets("form"))
        self.assertTrue(page.form.run(), "Run did not start")
        self.assertEqual(page.form.state_name, "busy")
        self.assertTrue(page.job.active)
        self.idle()
        self.assertEqual((page.job.state, page.form.state_name), ("done", "loaded"))
        self.assertIn("Done: 40 steps", page.form.test_state()["result"])
        self.assertEqual(h.moved(boxes, h.snapshot(self.gallery.probe_widgets("form"))), [])

    def test_dialogs_answer_without_a_modal_wait(self):
        page = self.gallery.show("dialogs")
        self.idle()
        service = page.services["native"]
        self.assertTrue(service.test_mode, "under a background window the window's service is in test mode")
        for kind, _text in page.ASKS:
            answer = page.test_action("ask", kind=kind)
            self.assertEqual(answer, page.SCRIPTED[kind], kind)
        self.assertEqual([call[0] for call in service.calls], [kind for kind, _text in page.ASKS])
        self.assertIn("scripted", page.answer.text)
        page.mode.press("test")
        page.test_action("ask", kind="confirm")
        self.assertEqual(len(page.services["test"].calls), 1)
        page.mode.press("native")

    def test_a_dialog_is_sized_before_it_is_shown_and_closes_with_its_result(self):
        page = self.gallery.show("dialogs")
        self.idle()
        dialog = page.test_action("open", modal=True)
        h.pump(self.root, 30)
        state = dialog.test_state()
        self.assertEqual(state["size"], (theme.P(g.DIALOG_SIZE[0]), theme.P(g.DIALOG_SIZE[1])))
        self.assertTrue(state["background"], "the dialog of a background window is not one")
        self.assertEqual((state["variant"], state["buttons"], state["default"]), ("modal", ["Apply", "Close"], "Apply"))
        dialog.press("Apply")
        self.assertIn("closed with 'apply'", page.closed_with.text)
        other = page.test_action("open", modal=False)
        h.pump(self.root, 30)
        self.assertEqual(other.test_state()["variant"], "modeless")
        other.cancel()
        self.assertIn("closed with None", page.closed_with.text)
        self.assertEqual(page.services["native"].open_dialogs, [])


class Module(unittest.TestCase):
    """What holds without a window."""

    def test_importing_makes_no_window_and_does_not_load_the_charts(self):
        code = ("import sys, tkinter\n"
                "import tkkit.gallery\n"
                "print(tkinter._default_root is None, 'tkkit.plot' in sys.modules, "
                "'tkkit.blocks.panels' in sys.modules, 'tkkit.widgets.virtualtable' in sys.modules)\n")
        out = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, timeout=60,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.assertEqual(out.returncode, 0, out.stderr.decode("utf-8", "replace"))
        self.assertEqual(out.stdout.decode().split(), ["True", "False", "False", "False"])

    def test_the_process_job_can_be_sent_to_a_worker(self):
        self.assertIs(pickle.loads(pickle.dumps(g.sum_of_squares)), g.sum_of_squares)
        self.assertEqual(g.sum_of_squares(4), 14)
        with io.open(g.__file__.replace(".pyc", ".py"), encoding="utf-8") as f:
            source = f.read()
        guard = source.rindex('if __name__ == "__main__":')
        self.assertIn("freeze_support()", source[guard:])
        self.assertNotIn("main()", source[:guard].split("def main(")[0], "main() is called outside the guard")

    def test_the_sample_rows_cost_nothing_to_make(self):
        rows = g.sample_rows(1000000)
        self.assertEqual(len(rows), 1000000)
        self.assertEqual(rows[999999][0], 999999)
        self.assertIn("999999", rows[999999][1])
        self.assertEqual(len(rows.column(1)[10:13]), 3)

    def test_the_entry_point_refuses_what_it_does_not_know_before_any_window(self):
        err, sys.stderr = sys.stderr, io.StringIO()
        try:
            with self.assertRaises(SystemExit):
                g.main(["--page", "no such page"])
            with self.assertRaises(SystemExit):
                g.main(["--size", "wide"])
        finally:
            sys.stderr = err


class Closing(unittest.TestCase):
    """These tests own their root: what is left at the moment the window goes is what they read."""

    def setUp(self):
        self.root = h.make_root((1280, 800))
        self.callback_errors = errors.record(self.root)

    def tearDown(self):
        raised = list(self.callback_errors.errors)
        h.close(self.root)
        self.assertEqual(h.WATCH.violations(), [])
        self.assertEqual(raised, [])

    def test_close_while_busy_leaves_no_timer_and_no_job(self):
        root = self.root
        gallery = g.build(root, state="busy")
        for page in ("controls", "bars", "runtime"):       # bars that run to and fro, notes that fade
            gallery.show(page)
            self.assertTrue(gallery.shell.wait_idle(20.0))
        job = gallery.page("runtime").test_action("thread", steps=500, pause_s=0.01)
        h.pump(root, 50)
        self.assertGreater(len(root.tk.splitlist(root.tk.call("after", "info"))), 3)
        at_destroy = []
        destroy = root.destroy

        def spy():
            at_destroy.append(root.tk.splitlist(root.tk.call("after", "info")))
            destroy()

        root.destroy = spy
        jobs = gallery.shell.jobs
        gallery.close()
        self.assertEqual(at_destroy, [()], "timers were still scheduled when the window went")
        self.assertTrue(jobs.closed)
        self.assertFalse(job.active, "the sample job outlived the window")
        self.assertTrue(gallery.test_state()["page"] == "runtime")

    def test_the_gallery_builds_without_the_charts(self):
        saved = dict((name, sys.modules[name]) for name in list(sys.modules) if name.startswith("tkkit.plot"))
        for name in saved:
            del sys.modules[name]
        sys.modules["tkkit.plot"] = None                    # importing it raises ImportError
        try:
            gallery = g.build(self.root)
            page = gallery.show("chart")
            self.assertTrue(gallery.shell.wait_idle(20.0))
            self.assertFalse(page.has_plot)
            self.assertEqual(page.made_chart.chart.winfo_class(), "Canvas")
            first = None
            for state in g.STATES:
                gallery.set_state(state)
                self.assertTrue(gallery.shell.wait_idle(20.0))
                h.settle(self.root, 2)
                boxes = h.snapshot(gallery.probe_widgets("chart"))
                first = first or boxes
                self.assertEqual(h.moved(first, boxes), [], state)
            self.assertEqual(page.made_chart.test_state()["message_kind"], "error")
            gallery.close()
        finally:
            del sys.modules["tkkit.plot"]
            sys.modules.update(saved)


if __name__ == "__main__":
    unittest.main()
