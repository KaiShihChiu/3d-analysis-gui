"""State, event bus, settings (no display) and the small shared widgets (with a window)."""
import json
import os
import tkinter as tk
import unittest

from semlab.runtime import JobManager
from semlab.ui.settings import AppSettings, JsonSettings, WorkspaceSettings
from semlab.ui.state import AppState, EventBus, StaleTracker
from tests.ui.helpers import TempHome, pump


class BusStateTest(unittest.TestCase):
    def test_bus_isolates_failing_subscribers(self):
        errors = []
        bus = EventBus(on_error=lambda topic, exc, tb: errors.append(topic))
        got = []
        bus.subscribe("x", lambda **p: 1 / 0)
        unsub = bus.subscribe("x", lambda **p: got.append(p))
        bus.subscribe("*", lambda topic, **p: got.append(topic))
        self.assertEqual(bus.publish("x", a=1), 2)
        self.assertEqual(got, [{"a": 1}, "x"])
        self.assertEqual(errors, ["x"])
        unsub()
        bus.publish("x")
        self.assertEqual(len(got), 3)

    def test_state_publishes_once_with_dependents(self):
        bus = EventBus()
        st = AppState(bus)
        events = []
        bus.subscribe("context", lambda changed, state: events.append(changed))
        st.set(sem_dataset=1, wafer=("L", "W"), die=(1, 2))
        self.assertEqual(events, [frozenset({"sem_dataset", "wafer", "die"})])
        st.set(wafer=("L", "W"))
        self.assertEqual(len(events), 1)                     # nothing changed, nothing published
        st.set(wafer=None)
        self.assertEqual(events[-1], frozenset({"wafer", "die"}))
        with self.assertRaises(KeyError):
            st.set(colour="red")

    def test_stale_tracker(self):
        calls = []
        tr = StaleTracker(calls.append)
        tr.changed({"wafer"})
        tr.changed({"feature"})
        self.assertEqual(calls, [])
        tr.show()
        self.assertEqual(calls, [frozenset({"wafer", "feature"})])
        tr.changed({"die"})
        self.assertEqual(calls[-1], frozenset({"die"}))
        tr.hide()
        tr.show()
        self.assertEqual(len(calls), 2)


class SettingsTest(unittest.TestCase):
    def test_roundtrip_dotted_keys_and_bad_file(self):
        with TempHome() as tmp:
            s = WorkspaceSettings(os.path.join(tmp, "ws"))
            self.assertEqual(s.get("ui.tab"), "registry")
            s.set("features.view", "scatter")
            s.set("features.options.stat", "mean")
            self.assertTrue(s.dirty)
            s.save()
            self.assertFalse(s.dirty)
            s2 = WorkspaceSettings(os.path.join(tmp, "ws")).load()
            self.assertEqual(s2.get("features.options.stat"), "mean")
            self.assertEqual(s2.get("missing.key", 5), 5)
            path = os.path.join(tmp, "bad.json")
            with open(path, "w") as fh:
                fh.write("{not json")
            bad = JsonSettings(path, {"a": 1}).load()
            self.assertEqual(bad.get("a"), 1)
            self.assertIn("could not read", bad.warning)

    def test_app_settings_recent_and_async_save(self):
        with TempHome():
            a = AppSettings()
            for i in range(10):
                a.remember_workspace("/w%d" % i)
            recent = a.get("recent_workspaces")
            self.assertEqual(len(recent), 8)
            self.assertEqual(recent[0], os.path.abspath("/w9"))
            m = JobManager(io_threads=1, cpu_processes=1)
            try:
                h = a.save_async(m)
                self.assertTrue(pump(m, lambda: not h.active))
                self.assertFalse(a.dirty)
                with open(a.path, encoding="utf-8") as fh:
                    self.assertEqual(json.load(fh)["last_workspace"], os.path.abspath("/w9"))
                self.assertIsNone(a.save_async(m))
            finally:
                m.shutdown(wait=True)


class SmallWidgetsTest(unittest.TestCase):
    def setUp(self):
        from tests.ui.helpers import background_root
        self.root = background_root("800x500")
        from semlab.ui import theme
        theme.apply(self.root)

    def tearDown(self):
        self.root.destroy()

    def test_searchlist_filters_and_checks(self):
        from semlab.ui.widgets import SearchList
        current, checked = [], []
        sl = SearchList(self.root, checkable=True, on_current=current.append, on_checked=checked.append)
        sl.pack(fill="both", expand=True)
        sl.set_items([("GLR_FSW_L0", "GLR_FSW_L0", "G1"), ("GLR_BSW_L0", "GLR_BSW_L0", "G1"),
                      ("EDGE_RGH_L1", "EDGE_RGH_L1", "G2")])
        self.root.update()
        sl.set_filter("glr")
        self.assertEqual(sl.visible_keys(), ["GLR_FSW_L0", "GLR_BSW_L0"])
        sl.set_filter("g2")
        self.assertEqual(sl.visible_keys(), ["EDGE_RGH_L1"])
        sl.set_filter("")
        sl._toggle("EDGE_RGH_L1")
        self.assertEqual(checked[-1], ["EDGE_RGH_L1"])
        sl.set_current("GLR_BSW_L0", notify=True)
        self.assertEqual(current[-1], "GLR_BSW_L0")
        sl._move(1)
        self.assertEqual(sl.current, "EDGE_RGH_L1")
        # typing is debounced: nothing changes until 120 ms of quiet
        sl._var.set("edge")
        self.assertEqual(len(sl.visible_keys()), 3)
        self.root.after(200, self.root.quit)
        self.root.mainloop()
        self.assertEqual(sl.visible_keys(), ["EDGE_RGH_L1"])

    def test_segmented_splitter_collapsible_toasts(self):
        from semlab.ui.widgets import Collapsible, Segmented, Splitter, Toasts
        from tkinter import ttk
        picks = []
        seg = Segmented(self.root, [("map", "Wafer map"), ("lines", "Across structures")], on_change=picks.append)
        seg.pack()
        seg._pick("lines")
        seg._pick("lines")
        self.assertEqual(picks, ["lines"])
        self.assertEqual(seg._buttons["lines"].cget("style"), "SegOn.TButton")
        settings = JsonSettings(os.devnull)
        settings.set("splitters.main", [0.25])
        sp = Splitter(self.root, "main", settings)
        sp.add(ttk.Frame(sp, width=100, height=100))
        sp.add(ttk.Frame(sp, width=100, height=100))
        sp.pack(fill="both", expand=True)
        self.root.update()
        width = sp.winfo_width()
        self.assertAlmostEqual(sp.sashpos(0) / float(width), 0.25, delta=0.03)
        sp.sashpos(0, int(width * 0.6))
        sp.remember()
        self.assertAlmostEqual(settings.get("splitters.main")[0], 0.6, delta=0.03)
        col = Collapsible(self.root, "Options")
        col.pack()
        self.root.update()
        col.toggle()
        self.root.update()
        self.assertFalse(col.body.winfo_ismapped())
        toasts = Toasts(self.root)
        clicked = []
        f = toasts.show("Experiment #12 saved", "Show", lambda: clicked.append(1), ms=50)
        self.assertEqual(toasts.live, [f])
        self.root.after(150, self.root.quit)
        self.root.mainloop()
        self.assertEqual(toasts.live, [])
        # a toast of the same kind replaces the one before it; at most two show (main's walk8)
        a = toasts.show("one", kind="ok")
        b = toasts.show("two", kind="ok")
        self.assertEqual(toasts.live, [b])
        c = toasts.show("three", kind="info")
        d = toasts.show("four", kind="warn")
        self.assertEqual(toasts.live, [c, d])
        for t in toasts.live:
            toasts.dismiss(t)
        del a


if __name__ == "__main__":
    unittest.main()
