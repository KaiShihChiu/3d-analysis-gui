"""JobIndicator and JobPopover: one size for no job and for a hundred; redraws are throttled; the
list is placed over the window and moves nothing; details open in a background window."""
import threading
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit.runtime import background
from tkkit.widgets import jobindicator as mod
from tkkit.widgets.jobindicator import JobIndicator, JobPopover, combined_fraction, show_details


class FakeJob(object):
    """The members of a job the widgets read."""

    def __init__(self, manager, job_id, name, state="running", fraction=None, message="", error=None):
        self.id = job_id
        self.name = name
        self.state = state
        self.fraction = fraction
        self.message = message
        self.error = error
        self.cancel_calls = 0
        self._manager = manager

    @property
    def active(self):
        return self.state in ("queued", "running")

    def cancel(self):
        self.cancel_calls += 1
        self.state = "cancelled"
        self._manager.notify(self)


class FakeJobs(object):
    """The members of a JobManager the widgets use: subscribe, active_jobs, jobs."""

    def __init__(self):
        self._jobs = []
        self.listeners = []

    def subscribe(self, listener):
        self.listeners.append(listener)

        def unsubscribe():
            if listener in self.listeners:
                self.listeners.remove(listener)
        return unsubscribe

    def active_jobs(self):
        return [j for j in self._jobs if j.active]

    def jobs(self):
        return list(self._jobs)

    def add(self, name, state="running", fraction=None, message="", error=None):
        job = FakeJob(self, len(self._jobs) + 1, name, state, fraction, message, error)
        self._jobs.append(job)
        self.notify(job)
        return job

    def set_count(self, n):
        self._jobs = []
        for i in range(n):
            self.add("job %d" % (i + 1))

    def notify(self, job=None):
        for fn in list(self.listeners):
            fn(job)


def after_ids(root):
    return set(root.tk.splitlist(root.tk.call("after", "info")))


class JobIndicatorTest(h.KitCase):

    def build(self, jobs=None):
        self.jobs = jobs if jobs is not None else FakeJobs()
        bar = ttk.Frame(self.root, style="Bar.TFrame")
        bar.pack(side="bottom", fill="x")
        self.left = ttk.Label(bar, text="a message", style="Bar.TLabel")
        self.left.pack(side="left")
        self.toggles = []
        self.ind = JobIndicator(bar, self.jobs, on_toggle=lambda: self.toggles.append(1))
        self.ind.pack(side="right")
        self.before_it = ttk.Label(bar, text="note", style="Bar.TLabel")
        self.before_it.pack(side="right")
        self.settle()
        return {"left": self.left, "before": self.before_it, "indicator": self.ind,
                "count": self.ind.count, "bar": self.ind.bar, "button": self.ind.button}

    def test_same_width_for_any_number_of_jobs(self):
        widgets = self.build()
        first_req, first_box = None, None
        for n, text in ((0, "No jobs"), (1, "1 job"), (12, "12 jobs"), (120, "120 jobs"), (0, "No jobs")):
            self.jobs.set_count(n)
            self.ind.refresh()
            self.settle()
            st = self.ind.test_state()
            self.assertEqual(st["text"], text)
            self.assertEqual(st["active"], n)
            self.assertFalse(self.ind.count.test_state()["cut"], "%r does not fit its room" % text)
            req = (st["req_width"], self.ind.winfo_reqheight())
            snap = h.snapshot(widgets)
            if first_req is None:
                first_req, first_box = req, snap
            self.assertEqual(req, first_req, "the indicator asks another size for %s" % text)
            self.assert_no_move(first_box, snap, text)

    def test_fraction_is_the_mean_of_the_jobs_that_report(self):
        self.build()
        self.jobs.add("a", fraction=0.2)
        self.jobs.add("b", fraction=0.6)
        self.jobs.add("c", fraction=None)
        self.jobs.add("ended", state="done", fraction=1.0)
        self.ind.refresh()
        st = self.ind.test_state()
        self.assertAlmostEqual(st["fraction"], 0.4)
        self.assertFalse(st["indeterminate"])
        self.assertEqual(st["active"], 3)
        self.assertAlmostEqual(float(self.ind.bar["value"]), 0.4)
        self.assertAlmostEqual(combined_fraction(self.jobs.jobs()), 0.4)
        self.assertIsNone(combined_fraction([]))

    def test_indeterminate_when_no_job_reports(self):
        widgets = self.build()
        before = h.snapshot(widgets)
        self.jobs.add("a")
        self.jobs.add("b", state="queued")
        self.ind.refresh()
        self.settle()
        st = self.ind.test_state()
        self.assertIsNone(st["fraction"])
        self.assertTrue(st["indeterminate"])
        self.assert_no_move(before, h.snapshot(widgets), "indeterminate")
        self.jobs.set_count(0)
        self.ind.refresh()
        self.settle()
        self.assertFalse(self.ind.test_state()["indeterminate"])
        self.assert_no_move(before, h.snapshot(widgets), "idle again")

    def test_a_burst_of_reports_redraws_once(self):
        self.build()
        job = self.jobs.add("busy", fraction=0.0)
        self.pump(150)
        start = self.ind.test_state()["redraws"]
        for i in range(1000):
            job.fraction = i / 1000.0
            self.jobs.notify(job)
        self.assertEqual(self.ind.test_state()["redraws"], start, "a report redrew at once")
        self.assertTrue(self.wait_for(lambda: self.ind.test_state()["redraws"] > start, 3.0))
        self.pump(150)
        self.assertLessEqual(self.ind.test_state()["redraws"] - start, 2)
        self.assertAlmostEqual(self.ind.test_state()["fraction"], 0.999)

    def test_button_calls_on_toggle(self):
        self.build()
        self.ind.button.invoke()
        self.assertEqual(self.toggles, [1])

    def test_without_a_manager_it_says_no_jobs(self):
        ind = JobIndicator(self.root)
        ind.pack()
        self.settle()
        self.assertEqual(ind.test_state()["text"], "No jobs")
        ind.destroy()

    def test_destroy_leaves_no_timer_and_no_listener(self):
        base = after_ids(self.root)
        self.build()
        self.jobs.add("a")                    # indeterminate: the bar animates with its own timer
        self.ind.refresh()
        self.jobs.notify()                    # a redraw is pending
        self.pump(60)
        self.assertTrue(after_ids(self.root) - base)
        self.ind.destroy()
        self.assertEqual(after_ids(self.root) - base, set())
        self.assertEqual(self.jobs.listeners, [])

    def test_with_the_real_job_manager(self):
        try:
            from tkkit.runtime.jobs import JobManager
        except ImportError:
            self.skipTest("tkkit.runtime.jobs is not there yet")
        manager = JobManager(self.root)
        try:
            self.build(manager)
            gate = threading.Event()
            manager.submit(_wait_for_gate, gate)
            ok = self.wait_for(lambda: self.ind.test_state()["active"] == 1, 5.0, jobs=manager)
            self.assertTrue(ok, self.ind.test_state())
            self.assertEqual(self.ind.test_state()["text"], "1 job")
            gate.set()
            ok = self.wait_for(lambda: self.ind.test_state()["active"] == 0, 5.0, jobs=manager)
            self.assertTrue(ok, self.ind.test_state())
            self.assertEqual(self.ind.test_state()["text"], "No jobs")
        finally:
            gate_set = locals().get("gate")
            if gate_set is not None:
                gate_set.set()
            manager.shutdown()


def _wait_for_gate(ctx, gate):
    gate.wait(10.0)
    return True


class JobIndicatorAt125Test(JobIndicatorTest):
    SCALE = 1.25


class JobPopoverTest(h.KitCase):

    def build(self, rows=6):
        self.jobs = FakeJobs()
        self.content = ttk.Frame(self.root)
        self.content.pack(fill="both", expand=True)
        self.label = ttk.Label(self.content, text="content")
        self.label.grid(row=0, column=0, sticky="w")
        self.button = ttk.Button(self.content, text="a control")
        self.button.grid(row=1, column=0, sticky="w")
        self.pop = JobPopover(self.root, self.jobs, bottom_offset=lambda: 30, rows=rows)
        self.settle()
        return {"content": self.content, "label": self.label, "button": self.button}

    def test_same_size_for_no_job_and_ten(self):
        self.build()
        self.pop.show()
        self.settle()
        empty = self.pop.test_state()
        box0 = h.box(self.pop.frame)
        self.assertEqual(empty["rows"], [])
        self.assertEqual(empty["empty_text"], mod.EMPTY_TEXT)
        for i in range(10):
            self.jobs.add("job number %d with a name that is long enough to be cut somewhere" % i,
                          fraction=i / 10.0, message="step %d of a long, long, long, long description" % i)
        self.jobs.add("failed", state="error", message="ValueError: bad", error="Traceback ...")
        self.pop.refresh()
        self.settle()
        full = self.pop.test_state()
        self.assertEqual(len(full["rows"]), 6)
        self.assertEqual(full["size"], empty["size"])
        self.assertEqual(h.box(self.pop.frame), box0)
        self.assertIn("6 of 11", full["title"])

    def test_it_is_placed_and_moves_nothing(self):
        widgets = self.build()
        before = h.snapshot(widgets)
        self.jobs.add("a", fraction=0.5)
        self.pop.show()
        self.settle()
        self.assertTrue(self.pop.test_state()["visible"])
        self.assertEqual(self.pop.frame.winfo_manager(), "place")
        self.assertTrue(self.pop.frame.winfo_ismapped())
        self.assert_no_move(before, h.snapshot(widgets), "the list shown")
        self.assert_inside(self.pop.frame, self.root, "the job list")
        self.pop.toggle()
        self.settle()
        self.assertFalse(self.pop.test_state()["visible"])
        self.assertFalse(self.pop.frame.winfo_ismapped())
        self.assert_no_move(before, h.snapshot(widgets), "the list hidden")

    def test_rows_say_the_state_and_offer_the_right_button(self):
        self.build()
        self.jobs.add("old", state="done", message="12 files")
        self.jobs.add("stopped", state="cancelled")
        self.jobs.add("waiting", state="queued")
        failed = self.jobs.add("broken", state="error", message="ValueError: bad value\nmore",
                               error="Traceback (most recent call last):\nValueError: bad value")
        running = self.jobs.add("reading", fraction=0.25, message="file 3 of 12")
        silent = self.jobs.add("thinking")
        self.pop.show()
        self.settle()
        rows = self.pop.test_state()["rows"]
        self.assertEqual([r["name"] for r in rows],
                         ["thinking", "reading", "broken", "waiting", "stopped", "old"])
        by = dict((r["name"], r) for r in rows)
        self.assertEqual(by["thinking"]["message"], "Running")
        self.assertEqual(by["reading"]["message"], "file 3 of 12")
        self.assertEqual(by["broken"]["message"], "Failed: ValueError: bad value")
        self.assertEqual(by["waiting"]["message"], "Waiting")
        self.assertEqual(by["stopped"]["message"], "Cancelled")
        self.assertEqual(by["old"]["message"], "Done: 12 files")
        self.assertEqual([by[n]["button"] for n in ("thinking", "reading", "broken", "waiting", "stopped", "old")],
                         ["Cancel", "Cancel", "Details", "Cancel", None, None])
        # Cancel calls the job's cancel; the row then offers nothing
        self.assertEqual(self.pop.press(1), "Cancel")
        self.assertEqual(running.cancel_calls, 1)
        self.assertEqual(silent.cancel_calls, 0)
        self.pop.refresh()
        self.assertIsNone(dict((r["name"], r) for r in self.pop.test_state()["rows"])["reading"]["button"])
        self.assertIsNone(self.pop.press(5))
        # Details opens the traceback in a window of the background
        self.assertEqual(self.pop.press(2), "Details")
        top = self.pop.details_window
        self.settle()
        self.assertTrue(background.is_background(top))
        self.assertEqual(top.details_text, failed.error)
        top.destroy()

    def test_hidden_list_draws_nothing(self):
        base = after_ids(self.root)
        self.build()
        for _ in range(50):
            self.jobs.add("a")
        self.assertEqual(after_ids(self.root) - base, set(), "a hidden list asked for a redraw")
        self.assertEqual(self.pop.test_state()["rows"], [])

    def test_shown_list_follows_the_jobs(self):
        self.build()
        self.pop.show()
        job = self.jobs.add("reading", fraction=0.1, message="start")
        self.assertTrue(self.wait_for(lambda: len(self.pop.test_state()["rows"]) == 1, 3.0))
        job.message = "half way"
        self.jobs.notify(job)
        self.assertTrue(self.wait_for(lambda: self.pop.test_state()["rows"][0]["message"] == "half way", 3.0))

    def test_destroy_leaves_no_timer_and_no_listener(self):
        base = after_ids(self.root)
        self.build()
        self.jobs.add("a")
        self.pop.show()
        self.jobs.notify()
        self.pump(40)
        self.assertTrue(after_ids(self.root) - base)
        self.pop.destroy()
        self.assertEqual(after_ids(self.root) - base, set())
        self.assertEqual(self.jobs.listeners, [])


class JobPopoverAt125Test(JobPopoverTest):
    SCALE = 1.25


class DetailsTest(h.KitCase):

    def test_details_window_is_in_the_background_and_holds_the_text(self):
        text = "Traceback (most recent call last):\n  File \"x.py\", line 1\nValueError: bad"
        top = show_details(self.root, text, title="What failed")
        self.settle()
        self.assertTrue(background.is_background(top))
        self.assertFalse(background.foreground_is(top))
        self.assertEqual(top.title(), "What failed")
        self.assertEqual(top.details_text, text)
        self.assertEqual(top.details_box.get("1.0", "end-1c"), text)
        copied = []
        old = mod.to_clipboard
        mod.to_clipboard = lambda widget, value: copied.append(value)
        try:
            top.copy_details()
        finally:
            mod.to_clipboard = old
        self.assertEqual(copied, [text])
        top.destroy()

    def test_details_of_a_job_take_its_error_and_name(self):
        jobs = FakeJobs()
        job = jobs.add("reading", state="error", message="OSError: gone", error="Traceback\nOSError: gone")
        top = show_details(self.root, job)
        self.settle()
        self.assertEqual(top.details_text, "Traceback\nOSError: gone")
        self.assertEqual(top.title(), "Details: reading")
        top.destroy()


if __name__ == "__main__":
    unittest.main()
