"""StatusBar: the message, the note slot and the job indicator stand where they stood, for any
message length, any note and any number of jobs."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tests.kit.test_widgets_jobindicator import FakeJobs
from tkkit import theme
from tkkit.widgets import statusbar as mod
from tkkit.widgets.statusbar import StatusBar

LONG = " ".join("word%d" % i for i in range(300))          # about 2,000 characters


def after_ids(root):
    return set(root.tk.splitlist(root.tk.call("after", "info")))


class StatusBarTest(h.KitCase):

    def build(self, jobs=True):
        self.jobs = FakeJobs() if jobs else None
        self.details = []
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        self.content = ttk.Frame(self.root)
        self.content.grid(row=0, column=0, sticky="nsew")
        self.bar = StatusBar(self.root, self.jobs, on_jobs=lambda: None,
                             on_details=lambda title, lines: self.details.append((title, lines)) or "opened")
        self.bar.grid(row=1, column=0, sticky="ew")
        self.settle()
        return {"content": self.content, "bar": self.bar, "message": self.bar.message_slot,
                "note": self.bar.note_slot, "jobs": self.bar.indicator}

    def test_parts_keep_their_place_for_any_message_note_and_jobs(self):
        self.assertGreater(len(LONG), 1900)
        widgets = self.build()
        before = h.snapshot(widgets)
        parts = self.bar.test_state()["parts"]
        self.assertGreater(parts["message"][1], 50)
        self.assertLess(parts["message"][0], parts["note"][0])
        self.assertLess(parts["note"][0] + parts["note"][1], parts["jobs"][0] + 1)
        steps = [
            ("empty message", lambda: self.bar.set_message("")),
            ("10 characters", lambda: self.bar.set_message("0123456789", "ok")),
            ("2,000 characters", lambda: self.bar.set_message(LONG, "warn")),
            ("a note", lambda: self.bar.note("Export finished", "ok")),
            ("a long note with an action", lambda: self.bar.note(LONG, "error", "Details", lambda: None)),
            ("1 job", lambda: (self.jobs.set_count(1), self.bar.indicator.refresh())),
            ("12 jobs", lambda: (self.jobs.set_count(12), self.bar.indicator.refresh())),
            ("no note", self.bar.clear_note),
            ("short message again", lambda: self.bar.set_message("Ready")),
            ("no job", lambda: (self.jobs.set_count(0), self.bar.indicator.refresh())),
        ]
        for name, step in steps:
            step()
            self.settle()
            self.assertEqual(self.bar.test_state()["parts"], parts, name)
            self.assert_no_move(before, h.snapshot(widgets), name)
        self.assert_inside(self.bar.indicator, self.bar, "the job indicator")

    def test_long_message_is_cut_with_an_ellipsis_and_whole_in_the_tooltip(self):
        self.build()
        self.bar.set_message(LONG)
        self.settle()
        st = self.bar.test_state()
        self.assertEqual(st["message"], LONG)
        self.assertTrue(st["message_shown"].endswith("…"), st["message_shown"][-20:])
        self.assertLess(len(st["message_shown"]), len(LONG))
        self.assertLessEqual(theme.measure(st["message_shown"]), st["parts"]["message"][1])
        self.assertEqual(self.bar.message_slot.tooltip.test_state()["text"], LONG)
        self.bar.set_message("short")
        self.settle()
        self.assertEqual(self.bar.test_state()["message_shown"], "short")
        self.assertIsNone(self.bar.message_slot.tooltip.test_state()["text"])

    def test_starts_ready(self):
        self.build(jobs=False)
        st = self.bar.test_state()
        self.assertEqual(st["message"], "Ready")
        self.assertEqual(st["note"], "")
        self.assertEqual(st["jobs"]["text"], "No jobs")

    def drawn_color(self):
        label = self.bar.message_slot.label
        return str(ttk.Style(self.root).lookup(str(label.cget("style")), "foreground"))

    def test_a_neutral_message_is_not_drawn_as_a_warning(self):
        from tkkit.widgets import words
        self.build()
        self.bar.set_message("4 images in wafer_07")
        st = self.bar.test_state()
        self.assertEqual(st["kind"], "info")
        self.assertEqual(self.drawn_color(), theme.kind_color("info"))
        self.assertNotEqual(theme.kind_color("info"), theme.kind_color("warn"))
        self.bar.set_message(words.status("4 images in wafer_07"))
        self.assertEqual(self.bar.test_state()["kind"], "info")
        self.bar.set_message(words.status("4 images in wafer_07", "2 files not read"))
        st = self.bar.test_state()
        self.assertEqual((st["kind"], st["message"]), ("warn", "4 images in wafer_07; 2 files not read"))
        self.assertEqual(self.drawn_color(), theme.kind_color("warn"))
        with self.assertRaises(ValueError):
            self.bar.set_message(words.status("x", "y"), "info")

    def test_details_make_the_message_a_link(self):
        self.build()
        lines = ["a.csv: empty", "b.csv: one row", "c.csv: no header"]
        self.bar.set_message("3 files skipped", "warn", details=lines, title="Skipped files")
        st = self.bar.test_state()
        self.assertEqual(st["details"], 3)
        self.assertEqual(st["kind"], "warn")
        self.assertTrue(st["message"].endswith("(click for all)"))
        self.assertEqual(str(self.bar.message_slot.label.cget("cursor")), "hand2")
        self.assertEqual(self.bar.open_details(), "opened")
        self.assertEqual(self.details, [("Skipped files", lines)])
        # one hint only when the text already says to click; no link without details
        self.bar.set_message("3 notes, click here to read them", details=lines)
        self.assertEqual(self.bar.test_state()["message"], "3 notes, click here to read them")
        self.bar.set_message("plain")
        self.assertEqual(self.bar.test_state()["details"], 0)
        self.assertEqual(str(self.bar.message_slot.label.cget("cursor")), "")
        self.assertIsNone(self.bar.open_details())
        self.assertEqual(len(self.details), 1)

    def test_the_words_that_say_there_is_more_stay_whole_and_the_message_is_cut(self):
        widgets = self.build()
        before = h.snapshot(widgets)
        lines = ["a.csv: empty", "b.csv: one row", "c.csv: no header"]
        said = "3 files were skipped while the folder was read: " + LONG
        self.bar.set_message(said, "warn", details=lines, title="Skipped files")
        self.settle()
        st = self.bar.test_state()
        self.assertEqual(st["message"], said + mod.MORE_HINT)
        shown = st["message_shown"]
        self.assertTrue(shown.endswith("…" + mod.MORE_HINT), "the hint is cut: %r" % shown[-30:])
        self.assertTrue(shown.startswith("3 files were skipped"))
        self.assertLessEqual(theme.measure(shown), st["parts"]["message"][1])
        self.assertEqual(self.bar.message_slot.tooltip.test_state()["text"], said + mod.MORE_HINT)
        self.assert_no_move(before, h.snapshot(widgets), "a long message with details")
        old = mod.FADE_MS
        mod.FADE_MS = 30
        try:
            self.bar.set_message(said, "warn", details=lines)
            self.assertTrue(self.wait_for(lambda: self.bar.test_state()["kind"] == "muted", 3.0))
        finally:
            mod.FADE_MS = old
        self.assertEqual(self.bar.test_state()["message_shown"], shown, "the faded message keeps its hint whole")

    def test_a_click_on_the_message_opens_the_details(self):
        self.build()
        self.bar.set_message("2 notes", details=["one", "two"])
        self.settle()
        self.bar.message_slot.label.event_generate("<Button-1>", x=5, y=5)
        self.settle()
        self.assertEqual(self.details, [("2 notes", ["one", "two"])])

    def test_message_fades_to_muted(self):
        old = mod.FADE_MS
        mod.FADE_MS = 40
        try:
            widgets = self.build()
            before = h.snapshot(widgets)
            self.bar.set_message("Saved", "ok")
            self.assertEqual(self.bar.test_state()["kind"], "ok")
            self.assertTrue(self.wait_for(lambda: self.bar.test_state()["kind"] == "muted", 3.0))
            self.settle()
            self.assertEqual(self.bar.test_state()["message"], "Saved")
            self.assertEqual(self.bar.test_state()["message_shown"], "Saved")
            self.assert_no_move(before, h.snapshot(widgets), "faded")
        finally:
            mod.FADE_MS = old
        self.assertEqual(mod.FADE_MS, 6000)

    def test_note_stands_in_its_slot(self):
        self.build()
        ran = []
        toast = self.bar.note("2 results saved", "ok", "Open", lambda: ran.append(1))
        self.settle()
        self.assertIs(toast, self.bar.toast)
        self.assertIn("2 results saved", self.bar.test_state()["note"])
        self.assert_inside(toast.frame, self.bar.note_slot, "the note")
        self.assert_inside(self.bar.note_slot, self.bar, "the note slot")
        toast.button.invoke()
        self.assertEqual(ran, [1])
        self.assertEqual(self.bar.test_state()["note"], "")

    def test_destroy_leaves_no_timer_and_no_listener(self):
        base = after_ids(self.root)
        self.build()
        self.bar.set_message("something")
        self.bar.note("a note", ms=60000)
        self.jobs.add("running")
        self.bar.indicator.refresh()
        self.jobs.notify()
        self.pump(40)
        self.assertTrue(after_ids(self.root) - base)
        self.bar.destroy()
        self.assertEqual(after_ids(self.root) - base, set())
        self.assertEqual(self.jobs.listeners, [])


class StatusBarAt125Test(StatusBarTest):
    SCALE = 1.25


class StatusBarNarrowTest(StatusBarTest):
    """A window as narrow as the note slot and the indicator allow: the message gives way, the
    other two keep their place."""
    SIZE = (760, 500)

    def test_parts_keep_their_place_for_any_message_note_and_jobs(self):
        widgets = self.build()
        before = h.snapshot(widgets)
        for text in ("", "0123456789", LONG):
            self.bar.set_message(text)
            self.bar.note(LONG)
            self.settle()
            self.assert_no_move(before, h.snapshot(widgets), "%d characters" % len(text))
        self.assert_inside(self.bar.indicator, self.bar, "the job indicator")
        self.assert_inside(self.bar.note_slot, self.bar, "the note slot")


if __name__ == "__main__":
    unittest.main()
