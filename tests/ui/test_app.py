"""The App window: startup time, stalls under load while switching tabs, lazy and stale tabs, the job
popover, toasts, settings. Every test destroys its window and shuts its process pool down."""
import json
import os
import subprocess
import sys
import time
import unittest

from semlab.runtime import JobManager, StallMonitor
from semlab.runtime import demo
from tests.ui.helpers import TempHome, check_budget, idle_lateness

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def pump_tk(app, cond, timeout=20.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.root.update()
        if cond():
            return True
        time.sleep(0.005)
    return bool(cond())


class StartupTimeTest(unittest.TestCase):
    def test_window_mapped_under_1_5_s_without_heavy_imports(self):
        with TempHome() as tmp:
            from tests.ui.helpers import background_subprocess_kwargs
            t0 = time.perf_counter()
            r = subprocess.run([sys.executable, "-B", "-m", "semlab", "--workspace", os.path.join(tmp, "ws"),
                                "--exit-when-mapped", "--stall-report"], cwd=ROOT, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, universal_newlines=True, timeout=60,
                               **background_subprocess_kwargs())
            wall = time.perf_counter() - t0
        self.assertEqual(r.returncode, 0, r.stdout)
        line = [l for l in r.stdout.splitlines() if l.startswith("SEMLAB_MAPPED_S=")]
        self.assertTrue(line, r.stdout)
        fields = dict(part.split("=", 1) for part in line[0].split())
        mapped = float(fields["SEMLAB_MAPPED_S"])
        print("\n[startup] main() to window mapped: %.3f s, to first paint: %s s; "
              "process start to exit: %.2f s; heavy modules loaded at map: %s"
              % (mapped, fields["SEMLAB_FIRST_PAINT_S"], wall, fields["HEAVY_AT_MAP"]))
        self.assertEqual(fields["HEAVY_AT_MAP"], "-")      # numpy, pandas, scipy, sklearn come later
        self.assertIn("stall report: n=", r.stdout)           # --stall-report prints on exit
        if mapped >= 1.5:
            from tests.ui.helpers import background_root
            root = background_root()
            try:
                baseline = idle_lateness(root)
            finally:
                root.destroy()
            check_budget(self, False, "startup budget (mapped under 1.5 s, was %.2f s)" % mapped, [baseline],
                         readings=[("ui.startup.mapped_s", mapped, 1.5)])


class AppTestBase(unittest.TestCase):
    preload = False
    warm_pool = False

    def setUp(self):
        from semlab.ui.app import App
        self.home = TempHome()
        self.tmp = self.home.__enter__()
        self.ws = os.path.join(self.tmp, "ws")
        self.app = App(workspace=self.ws, test_mode=True, preload=self.preload, warm_pool=self.warm_pool)
        self.app.root.update()

    def tearDown(self):
        app = self.app
        if not app.closed:
            app.close()
        app.jobs.shutdown(wait=True)
        self.home.__exit__(None, None, None)


class StallUnderLoadTest(AppTestBase):
    preload = True
    warm_pool = True

    def test_switching_tabs_while_jobs_run_keeps_the_tk_thread_free(self):
        app = self.app
        root = app.root
        startup = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        startup.start()
        self.assertTrue(pump_tk(app, lambda: bool(app.libraries), timeout=60))   # preload done
        pump_tk(app, lambda: False, timeout=1.0)                                   # warm-up under way
        startup.stop()
        rep0 = startup.report()
        print("\n[stall, startup: preload of numpy/pandas/scipy/sklearn + pool warm-up] "
              + StallMonitor.format_report(rep0))
        before = idle_lateness(root)

        starts = {}
        cancels = []

        def listener(h):
            if h.state == "running":
                starts.setdefault(h.id, set()).add(h.started_at)
        app.jobs.subscribe(listener)
        jobs = app.jobs
        handles = [jobs.submit(demo.thread_work, 3.0, name="thread %d" % i, key="test.thread%d" % i,
                               on_cancel=lambda: cancels.append(1)) for i in range(3)]
        handles.append(jobs.submit_process(demo.busy_cpu, 3.0, name="process", key="test.process",
                                           on_cancel=lambda: cancels.append(1)))
        handles.append(jobs.submit_map(demo.map_item, [(i, 0.35, False) for i in range(20)], name="map",
                                       key="test.map", on_cancel=lambda: cancels.append(1)))

        mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        n_tabs = len(app.tab_frames)
        plan = {"switches": 0, "total": 30 * n_tabs}
        t_start = time.perf_counter()

        def switch():
            if plan["switches"] < plan["total"]:
                app.select_tab((plan["switches"] + 1) % n_tabs)
                plan["switches"] += 1
                root.after(25, switch)
            else:
                check_done()

        def check_done():
            if all(not h.active for h in handles) or time.perf_counter() - t_start > 90:
                root.quit()
            else:
                root.after(50, check_done)

        mon.start()
        root.after(10, switch)
        root.mainloop()
        mon.stop()
        took = time.perf_counter() - t_start
        rep = mon.report()
        print("[stall, 3 thread jobs + 1 process job + map of 20 while switching tabs %d times, %.1f s] %s"
              % (plan["switches"], took, StallMonitor.format_report(rep)))
        print("[tab build ms] " + ", ".join("%s %.1f" % kv for kv in app.tab_build_ms.items()))
        after = idle_lateness(root)
        print("[idle Tk loop before / after, machine load] p95 %.1f / %.1f ms"
              % (before["p95_ms"], after["p95_ms"]))
        self.assertEqual(plan["switches"], 30 * n_tabs)
        self.assertEqual([h.state for h in handles], ["done"] * 5, [h.message for h in handles])
        self.assertEqual(cancels, [])
        for h in handles:
            self.assertEqual(len(starts.get(h.id, ())), 1, "job %s started %r" % (h.name, starts.get(h.id)))
        self.assertGreater(rep["n"], 100)
        check_budget(self, rep["p99_ms"] < 50.0 and rep["max_ms"] < 100.0,
                     "stall budget (p99 < 50 ms, max < 100 ms)", [before, after],
                     readings=[("ui.stall_demo_jobs.p99", rep["p99_ms"], 50.0),
                               ("ui.stall_demo_jobs.max", rep["max_ms"], 100.0)])


class TabsTest(AppTestBase):
    def test_tabs_are_lazy_and_hidden_tabs_go_stale(self):
        app = self.app
        built = [t is not None for t in app.tabs]
        self.assertEqual(built, [True] + [False] * 7)          # eight tabs since W11-ui-split
        # the placeholders of W3-ui-tabs-b count their refreshes: images hidden, experiments shown
        app.select_tab("images")
        app.select_tab("experiments")
        self.assertIsNotNone(app.tabs[4])
        registry, alignment = app.tabs[4], app.tabs[6]
        self.assertTrue(alignment.visible)
        self.assertFalse(registry.visible)
        r0, a0 = registry.refreshes, alignment.refreshes
        app.state.set(sem_dataset=1, wafer=("LOT01", "W03"))
        self.assertEqual(alignment.refreshes, a0 + 1)           # visible: refreshed at once
        self.assertEqual(registry.refreshes, r0)                # hidden: only marked stale
        self.assertTrue(registry.tracker.stale)
        app.state.set(feature="GLR_FSW_L0")
        app.select_tab(4)
        self.assertEqual(registry.refreshes, r0 + 1)            # one refresh for both changes
        self.assertFalse(registry.tracker.stale)
        app.select_tab(4)
        self.assertEqual(registry.refreshes, r0 + 1)
        # changing the SEM dataset resets what depends on it
        changed = app.state.set(sem_dataset=2)
        self.assertEqual(set(changed), {"sem_dataset", "wafer", "feature"})
        self.assertIsNone(app.state.wafer)

    def test_shortcuts_are_bound(self):
        root = self.app.root
        for key in ["<Control-Key-%d>" % i for i in range(1, 9)] + ["<Control-j>", "<Control-o>", "<F1>"]:
            self.assertTrue(root.bind_all(key), key)
        self.app.select_tab(5)
        self.assertEqual(self.app.notebook.index("current"), 5)

    def test_idle_slots_build_every_tab(self):
        app = self.app
        app._idle_build()
        self.assertTrue(pump_tk(app, lambda: all(t is not None for t in app.tabs), timeout=5))
        print("\n[tab build ms] " + ", ".join("%s %.1f" % kv for kv in app.tab_build_ms.items()))

    def test_context_bar_publishes_one_event(self):
        app = self.app
        self.assertTrue(app.wait_idle(30))      # the empty project's own choices have arrived
        events = []
        app.bus.subscribe("context", lambda changed, state: events.append(changed))
        bar = app.context_bar
        self.assertTrue(bar.empty.winfo_ismapped())
        bar.set_options("sem_dataset", [(1, "LOT01"), (2, "LOT02")])
        app.root.update()
        self.assertFalse(bar.empty.winfo_ismapped())
        bar.pick("sem_dataset", "LOT02")
        self.assertEqual(events, [frozenset({"sem_dataset"})])
        self.assertEqual(app.state.sem_dataset, 2)
        app.state.set(sem_dataset=1)
        self.assertEqual(bar.value_label("sem_dataset"), "LOT01")


class JobsUiTest(AppTestBase):
    def test_failed_job_toast_status_and_popover_cancel(self):
        app = self.app
        h = app.jobs.submit(lambda ctx: 1 / 0, name="Broken job")
        self.assertTrue(pump_tk(app, lambda: h.state == "error"))
        pump_tk(app, lambda: bool(app.toasts.live), timeout=2)
        self.assertTrue(app.toasts.live)
        self.assertIn("Broken job failed", app.status_bar.text)
        self.assertIn("ZeroDivisionError", h.error)

        slow = app.jobs.submit(demo.thread_work, 20.0, name="Slow job")
        self.assertTrue(pump_tk(app, lambda: slow.state == "running"))
        app.toggle_jobs()
        app.root.update()
        self.assertTrue(app.popover.visible)
        row = app.popover._rows[slow.id]
        self.assertEqual(row.button.cget("text"), "Cancel")
        row.button.invoke()
        self.assertEqual(slow.state, "cancelled")
        pump_tk(app, lambda: False, timeout=0.3)
        app.popover.refresh()
        self.assertEqual(app.popover._rows[h.id].button.cget("text"), "Details")
        self.assertIn("job", app.status_bar.indicator.label.cget("text").lower())
        app.toggle_jobs()
        self.assertFalse(app.popover.visible)

    def test_an_exception_in_a_tk_callback_is_recorded(self):
        """E-215 (R-94): a Tk callback that raises lands in App.errors with the callback's name."""
        app = self.app
        before = len(app.errors)

        def broken_binding(e=None):
            raise ValueError("raised in a binding")
        app.status_bar.bind("<<SemlabProbe>>", broken_binding)
        app.status_bar.event_generate("<<SemlabProbe>>")
        app.root.after(1, lambda: 1 / 0)
        pump_tk(app, lambda: len(app.errors) >= before + 2, timeout=3)
        new = app.errors[before:]
        self.assertEqual(len(new), 2, new)
        self.assertIn("broken_binding", new[0])
        self.assertIn("ValueError: raised in a binding", new[0])
        self.assertIn("ZeroDivisionError", new[1])
        self.assertIn("Internal error", app.status_bar.text)
        del app.errors[before:]

    def test_demo_jobs_start_and_cancel(self):
        app = self.app
        handles = app.start_demo_jobs()
        self.assertEqual(len(handles), 5)
        self.assertTrue(pump_tk(app, lambda: all(h.state == "running" for h in handles[:2]), timeout=10))
        label = app.status_bar.indicator.label
        self.assertTrue(pump_tk(app, lambda: label.cget("text") == "5 jobs", timeout=3), label.cget("text"))
        for h in handles:
            h.cancel()
        pump_tk(app, lambda: False, timeout=0.3)
        self.assertTrue(all(h.state == "cancelled" for h in handles))

    def test_close_while_an_indeterminate_bar_animates(self):
        import threading
        import tkinter as tk
        app = self.app
        gate = threading.Event()
        h = app.jobs.submit(lambda ctx: gate.wait(10), name="No progress")
        self.assertTrue(pump_tk(app, lambda: h.state == "running"))
        app.status_bar.indicator.refresh()
        self.assertEqual(str(app.status_bar.indicator.bar.cget("mode")), "indeterminate")
        app.root.update()
        app.close()                       # Tk's own progressbar timer is pending here
        gate.set()
        with self.assertRaises(tk.TclError):
            app.root.winfo_exists()


class SettingsPersistTest(unittest.TestCase):
    def test_tab_geometry_and_workspace_are_remembered(self):
        from semlab.ui.app import App
        with TempHome() as tmp:
            ws = os.path.join(tmp, "ws")
            app = App(workspace=ws, test_mode=True, preload=False, warm_pool=False)
            try:
                app.root.update()
                app.select_tab("model")
                app.settings.set("splitters.demo", [0.4])
            finally:
                app.close()
                app.jobs.shutdown(wait=True)
            with open(os.path.join(ws, "settings.json"), encoding="utf-8") as fh:
                saved = json.load(fh)
            self.assertEqual(saved["ui"]["tab"], "model")
            self.assertEqual(saved["splitters"]["demo"], [0.4])
            with open(os.path.join(os.environ["SEMLAB_HOME"], "app.json"), encoding="utf-8") as fh:
                app_json = json.load(fh)
            self.assertEqual(app_json["last_workspace"], os.path.abspath(ws))
            self.assertTrue(app_json["geometry"])
            app2 = App(test_mode=True, preload=False, warm_pool=False)          # no --workspace: the last one
            try:
                app2.root.update()
                self.assertEqual(app2.workspace, os.path.abspath(ws))
                self.assertIsNotNone(app2.tabs[3])
                self.assertIs(app2.current_tab, app2.tabs[3])
            finally:
                app2.close()
                app2.jobs.shutdown(wait=True)


class FirstSizeTest(unittest.TestCase):
    """A first start opens at 85 % of the primary work area, centred; a remembered geometry wins;
    under test the window keeps the size the test asks (it never applies either)."""

    def test_first_geometry_is_85_percent_of_the_work_area_centred(self):
        from semlab.ui.app import MIN_SIZE, first_geometry
        # the owner's 2048x1152 at 125 %, taskbar 48 px: work area 2048x1104
        self.assertEqual(first_geometry((0, 0, 2048, 1104)), "1740x938+154+83")
        # a small screen never goes under the minimum size, nor over the area
        self.assertEqual(first_geometry((0, 0, 1200, 760)), "%dx%d+%d+%d" % (MIN_SIZE[0], MIN_SIZE[1], 50, 30))
        self.assertEqual(first_geometry((0, 0, 1000, 600)), "1000x600+0+0")
        # a work area that does not start at 0 (taskbar on the left)
        self.assertEqual(first_geometry((60, 0, 2048, 1152)), "1689x979+209+86")

    def test_initial_geometry_without_and_with_a_remembered_one(self):
        from semlab.ui.app import App, first_geometry, work_area
        with TempHome() as tmp:
            app = App(workspace=os.path.join(tmp, "ws"), test_mode=True, preload=False, warm_pool=False)
            try:
                app.root.update()
                area = work_area() or (0, 0, app.root.winfo_screenwidth(), app.root.winfo_screenheight())
                self.assertEqual(app._initial_geometry(), first_geometry(area))
                app.app_settings.set("geometry", "1500x900+10+20")
                self.assertEqual(app._initial_geometry(), "1500x900+10+20")
                # the client height is 800 less the menu bar
                self.assertEqual(app.root.winfo_width(), 1280, "under test the window keeps DEFAULT_GEOMETRY")
            finally:
                app.close()
                app.jobs.shutdown(wait=True)


if __name__ == "__main__":
    unittest.main()
