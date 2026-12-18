"""AppShell: the rows of the window never move; a switch maps nothing again; a hidden tab neither
draws nor hears the context until shown; close() leaves no after-callback, no Tcl command that holds
an object, no kept interpreter, and puts the GIL switch interval back."""
import gc
import io
import sys
import time
import unittest
import weakref
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.blocks.shell import AppShell, EventBus, TabSpec
from tkkit.blocks.tab import TabBase
from tkkit.runtime import tkthread
from tkkit.widgets.contextbar import Field

WIDGETS_PER_TAB = 80
LONG = "a very long text that no status bar, notice line or context bar could ever hold whole " * 4


class _Tab(TabBase):
    """A tab of some widgets that counts what happens to it."""

    widgets = 16

    def build(self):
        self.maps = 0
        self.builds = getattr(self, "builds", 0) + 1
        self.seen = []                 # the `changed` sets on_context got
        self.labels = []
        for i in range(self.widgets):
            lab = ttk.Label(self.frame, text="%s %d" % (self.name, i))
            lab.grid(row=i // 8, column=i % 8, padx=theme.S("s"), pady=theme.S("xs"))
            self.labels.append(lab)
        self.frame.bind("<Map>", self._mapped, add="+")

    def _mapped(self, event=None):
        if event is not None and event.widget is self.frame:
            self.maps += 1

    def on_context(self, ctx, changed):
        self.seen.append(set(changed))
        self.mark_stale()


class _Alpha(_Tab):
    name, title = "alpha", "Alpha"


class _Beta(_Tab):
    name, title = "beta", "Beta"


class _Parked(_Tab):
    name, title = "parked", "Parked"
    park_when_hidden = True


class _BigAlpha(_Alpha):
    widgets = WIDGETS_PER_TAB


class _BigBeta(_Beta):
    widgets = WIDGETS_PER_TAB


class _PlainNotebook(TabBase):
    """What the stack replaces: the same two bodies of labels as panes of a plain notebook."""

    name, title = "plain", "Plain notebook"

    def build(self):
        self.notebook = ttk.Notebook(self.frame)
        self.notebook.pack(fill="both", expand=True)
        for pane_name in ("alpha", "beta"):
            pane = ttk.Frame(self.notebook)
            for i in range(WIDGETS_PER_TAB):
                ttk.Label(pane, text="%s %d" % (pane_name, i)).grid(
                    row=i // 8, column=i % 8, padx=theme.S("s"), pady=theme.S("xs"))
            self.notebook.add(pane, text=pane_name)


def _fields():
    return [Field("source", "Source", width_chars=18), Field("mode", "Mode", width_chars=10),
            Field("find", "Find", kind="text", width_chars=14)]


class ShellCase(h.KitCase):
    SIZE = (1100, 720)

    def make(self, tabs=(_Alpha, _Beta, _Parked), **kw):
        kw.setdefault("build_idle", False)
        shell = AppShell(self.root, "Shell test", tabs=list(tabs), **kw)
        self.addCleanup(shell.close)
        self.settle(4)
        return shell


class Rows(ShellCase):
    """The window's own rows exist from the start and keep their geometry whatever is said."""

    def test_rows_do_not_move_with_what_they_show(self):
        shell = self.make(context_fields=_fields(), notice_lines=1, hint="Pick a source")
        before = h.snapshot(shell.probe_widgets())
        self.assertEqual(sorted(before), ["alpha.frame", "context_bar", "notebook", "notice_slot",
                                          "status_bar", "tab_stack"])
        steps = [
            lambda: shell.set_status(LONG, "error", details=[LONG] * 30, title="Many"),
            lambda: shell.note(LONG, "warn", "Details", lambda: None),
            lambda: shell.notice(LONG, "warn"),
            lambda: shell.context_bar.set_options("source", [(i, "source %d %s" % (i, LONG)) for i in range(40)]),
            lambda: shell.set_context(source=3, mode="x", find=LONG),
            lambda: shell.context_bar.set_hint(LONG),
            lambda: shell.toggle_jobs(),
            lambda: shell.notice(""),
            lambda: shell.set_status(""),
            lambda: shell.toggle_jobs(),
        ]
        for i, step in enumerate(steps):
            step()
            self.settle(3)
            self.assert_no_move(before, h.snapshot(shell.probe_widgets()), "after step %d" % i)
        for name, w in shell.probe_widgets().items():
            self.assert_inside(w, self.root, name)

    def test_stack_covers_the_pane_and_tabs_fill_it(self):
        shell = self.make()
        pane = shell.tab_panes[0]
        self.assertEqual(h.box(shell.tab_stack)[:4], h.box(pane)[:4])
        self.assertEqual(h.box(shell.tab_frame("alpha"))[2:4], h.box(pane)[2:4])
        self.root.geometry("900x640")
        self.settle(4)
        self.assertEqual(h.box(shell.tab_stack)[:4], h.box(shell.tab_panes[0])[:4])
        self.assertEqual(h.box(shell.tab_frame("alpha"))[2:4], h.box(shell.tab_panes[0])[2:4])

    def test_a_shell_without_tabs_or_bar_builds(self):
        shell = self.make(tabs=())
        self.assertIsNone(shell.current)
        self.assertIsNone(shell.context_bar)
        shell.notice("goes to the status bar")
        self.assertEqual(shell.status_bar.test_state()["message"][:8], "goes to ")

    def test_test_state_is_small_and_constant(self):
        shell = self.make(context_fields=_fields())
        state = shell.test_state()
        self.assertEqual(state["current"], "alpha")
        self.assertEqual(state["tabs"], ["alpha", "beta", "parked"])
        self.assertEqual(state["built"], ["alpha"])
        self.assertEqual(state["stacked"], ["alpha"])
        self.assertTrue(state["ready"] in (True, False))
        self.assertEqual(state["errors"], 0)
        self.assertLess(len(repr(state)), 2000)


class RowsAt125(Rows):
    SCALE = 1.25


class TabStack(ShellCase):
    """Rule: a hidden tab costs nothing and a switch back is a raise."""

    def test_switching_back_maps_nothing_again(self):
        shell = self.make()
        alpha = shell.tab("alpha")
        self.settle(4)
        self.assertEqual(alpha.maps, 1)
        shell.select("beta")
        self.settle(4)
        self.assertTrue(alpha.frame.winfo_ismapped(), "the covered tab stays mapped")
        self.assertTrue(alpha.labels[0].winfo_ismapped())
        for _ in range(5):
            shell.select("alpha")
            self.settle(2)
            shell.select("beta")
            self.settle(2)
        self.assertEqual(alpha.maps, 1, "a switch back mapped the frame again")
        self.assertEqual(shell.tab("beta").maps, 1)
        self.assertEqual(alpha.builds, 1)

    def test_covered_tab_keeps_its_size_on_a_window_resize(self):
        shell = self.make()
        shell.select("beta")
        self.settle(4)
        size = h.box(shell.tab_frame("alpha"))[2:4]
        self.root.geometry("900x600")
        self.settle(4)
        self.assertEqual(h.box(shell.tab_frame("alpha"))[2:4], size, "the covered tab was laid out again")
        self.assertNotEqual(h.box(shell.tab_frame("beta"))[2:4], size)
        shell.select("alpha")
        self.settle(4)
        self.assertEqual(h.box(shell.tab_frame("alpha"))[2:4], h.box(shell.tab_frame("beta"))[2:4])

    def test_tabs_are_not_built_before_they_are_shown(self):
        shell = self.make()
        self.assertEqual(shell.built_tabs(), ["alpha"])
        self.assertEqual(shell.tab_frame("beta").winfo_children(), [])
        shell.select("beta")
        self.assertEqual(shell.built_tabs(), ["alpha", "beta"])
        self.assertIn("beta", shell.tab_build_ms)

    def test_idle_build_builds_the_rest_and_draws_none(self):
        shell = self.make(build_idle=True)
        self.assertTrue(self.wait_for(lambda: len(shell.built_tabs()) == 3, 10.0))
        self.assertEqual(shell.current, "alpha")
        for name in ("beta", "parked"):
            state = shell.tab(name).test_state()
            self.assertEqual((state["draw_count"], state["visible"], state["mapped"]), (0, False, False), name)

    def test_hidden_tab_neither_draws_nor_hears_the_context(self):
        shell = self.make(context_fields=_fields())
        beta = shell.tab("beta")                    # built, never shown
        alpha = shell.tab("alpha")
        for _ in range(3):
            beta.mark_stale()
        shell.set_context(source="s1")
        shell.set_context(mode="m1")
        self.pump(40)
        self.assertEqual(beta.draw_count, 0, "a hidden tab drew")
        self.assertEqual(beta.seen, [], "a hidden tab was told the context")
        self.assertEqual(alpha.seen, [{"source"}, {"mode"}])
        self.assertGreaterEqual(alpha.draw_count, 1)
        shell.select("beta")
        self.pump(40)
        self.assertEqual(beta.seen, [{"source", "mode"}], "one call with everything it missed")
        self.assertEqual(beta.draw_count, 1, "one draw when shown")
        shell.select("alpha")
        self.pump(40)
        draws = alpha.draw_count
        shell.select("beta")
        shell.select("alpha")
        self.pump(40)
        self.assertEqual(alpha.draw_count, draws, "a tab with nothing new drew when shown again")

    def test_parked_tab_is_unmapped_while_hidden(self):
        shell = self.make()
        shell.select("parked")
        self.settle(4)
        parked = shell.tab("parked")
        self.assertTrue(parked.frame.winfo_ismapped())
        shell.select("alpha")
        self.settle(4)
        self.assertFalse(parked.frame.winfo_ismapped(), "park_when_hidden left the frame mapped")
        self.assertNotIn("parked", shell.test_state()["stacked"])
        shell.select("parked")
        self.settle(4)
        self.assertTrue(parked.frame.winfo_ismapped())
        self.assertEqual(parked.maps, 2, "a parked tab pays the mapping on each visit")
        self.assertEqual(h.box(parked.frame)[2:4], h.box(shell.tab_stack)[2:4])

    def test_park_hidden_tabs(self):
        shell = self.make()
        shell.select("beta")
        self.settle(4)
        shell.select("alpha")
        self.settle(4)
        self.assertEqual(shell.test_state()["stacked"], ["alpha", "beta"])
        self.assertEqual(shell.park_hidden_tabs(), 1)
        self.settle(3)
        self.assertFalse(shell.tab_frame("beta").winfo_ismapped())
        self.assertTrue(shell.tab_frame("alpha").winfo_ismapped())
        self.assertEqual(shell.park_hidden_tabs(), 0)
        shell.select("beta")
        self.settle(4)
        self.assertTrue(shell.tab_frame("beta").winfo_ismapped())
        self.assertEqual(h.box(shell.tab_frame("beta"))[2:4], h.box(shell.tab_stack)[2:4])

    def test_shows_tells_the_shown_tab_from_a_covered_one(self):
        shell = self.make()
        alpha, beta = shell.tab("alpha"), None
        shell.select("beta")
        self.settle(4)
        beta = shell.tab("beta")
        self.assertTrue(alpha.labels[0].winfo_viewable(), "Tk calls the covered widget viewable")
        self.assertFalse(shell.shows(alpha.labels[0]))
        self.assertTrue(shell.shows(beta.labels[0]))
        self.assertTrue(shell.shows(shell.status_bar))
        self.assertEqual(shell.tab_index_of(alpha.labels[3]), 0)
        self.assertIsNone(shell.tab_index_of(shell.status_bar))

    def test_focus_does_not_stay_in_a_covered_tab(self):
        shell = self.make()
        alpha = shell.tab("alpha")
        entry = ttk.Entry(alpha.frame)
        entry.grid(row=20, column=0)
        shell.select("beta")
        self.settle(3)

        class Event(object):
            widget = entry
        moved_to = []
        shell.notebook.focus_set = lambda: moved_to.append("notebook")     # no focus call is made
        shell._focus_guard(Event())
        self.assertEqual(moved_to, ["notebook"])
        Event.widget = shell.tab("beta").labels[0]
        shell._focus_guard(Event())
        self.assertEqual(moved_to, ["notebook"], "focus in the shown tab was taken away")

    def test_select_by_index_name_and_key(self):
        shell = self.make()
        shell.select(1)
        self.assertEqual(shell.current, "beta")
        shell.select("alpha")
        self.assertEqual(shell.current, "alpha")
        self.assertTrue(self.root.bind_all("<Control-Key-3>"), "Ctrl+3 is not bound")
        shell.view_menu.invoke(2)                       # what Ctrl+3 calls (a key needs the focus)
        self.assertEqual(shell.current, "parked")
        self.assertEqual(shell.view_menu.entrycget(2, "accelerator"), "Ctrl+3")

    def test_a_tab_never_laid_out_is_not_left_in_the_stack(self):
        shell = self.make()
        shell.select("beta")                            # shown and left within one Tk pass
        shell.select("alpha")
        self.settle(4)
        self.assertEqual(shell.test_state()["stacked"], ["alpha"])
        shell.select("beta")
        self.settle(4)
        self.assertEqual(h.box(shell.tab_frame("beta"))[2:4], h.box(shell.tab_stack)[2:4])

    def test_tab_specs_and_tuples(self):
        shell = self.make(tabs=[TabSpec("one", "One", _Tab), ("two", "Two", _Tab)])
        self.assertEqual(shell.names(), ["one", "two"])
        self.assertEqual(shell.tab("two").name, "two")
        self.assertEqual(shell.tab("two").title, "Two")
        self.assertIs(shell.tab("two").frame, shell.tab_frame("two"))

    def test_switch_back_costs_less_than_a_notebook_pane(self):
        """The same two tabs of labels, as panes of a plain notebook and in the shell's stack, in
        the same window at the same moment: the best of 20 switches each. Measured where the kit
        was built: 45 ms through the notebook, 22 ms raised."""
        shell = self.make(tabs=(_BigAlpha, _BigBeta, _PlainNotebook))
        shell.select("plain")
        self.settle(5)
        plain = shell.tab("plain").notebook
        plain.select(1)
        self.settle(5)

        def best(switch):
            times = []
            for i in range(20):
                t0 = time.perf_counter()
                switch(i)
                self.root.update()
                times.append((time.perf_counter() - t0) * 1000.0)
            return min(times)

        through_notebook = best(lambda i: plain.select(i % 2))
        shell.select("beta")
        self.settle(5)
        shell.select("alpha")
        self.settle(5)
        raised = best(lambda i: shell.select(("beta", "alpha")[i % 2]))
        h.budget(self, raised, through_notebook,
                 "switch between two built tabs of %d labels, raised (the limit is the same switch "
                 "through a plain notebook)" % WIDGETS_PER_TAB)


class Events(ShellCase):
    def test_tab_shown_and_context_changed_are_published(self):
        shell = self.make(context_fields=_fields())
        got = []
        shell.bus.subscribe("tab_shown", lambda name: got.append(("tab", name)))
        shell.bus.subscribe("context_changed", lambda changed, context: got.append((set(changed), context["source"])))
        shell.select("beta")
        self.assertEqual(shell.set_context(source="s2", mode="m"), frozenset(["source", "mode"]))
        self.assertEqual(shell.set_context(source="s2"), frozenset())
        shell.select("beta")
        self.assertEqual(got, [("tab", "beta"), ({"source", "mode"}, "s2")])

    def test_a_pick_in_the_bar_reaches_the_shown_tab(self):
        shell = self.make(context_fields=_fields())
        shell.context_bar.set_options("source", [("a", "First"), ("b", "Second")])
        shell.context_bar.pick("source", "Second")
        self.assertEqual(shell.context["source"], "b")
        self.assertEqual(shell.tab("alpha").seen, [{"source"}])
        shell.set_context(extra=1)
        self.assertEqual(shell.context["extra"], 1, "a name the bar does not have is context too")

    def test_invalidate_tells_every_tab_everything_changed(self):
        shell = self.make()
        beta = shell.tab("beta")
        shell.invalidate()
        self.assertEqual(shell.tab("alpha").seen, [{"*"}])
        self.assertEqual(beta.seen, [])
        shell.select("beta")
        self.assertEqual(beta.seen, [{"*"}])

    def test_bus_survives_a_subscriber_that_raises(self):
        seen, errors = [], []
        bus = EventBus(on_error=lambda topic, exc, text: errors.append((topic, type(exc).__name__)))
        off = bus.subscribe("t", lambda: 1 / 0)
        bus.subscribe("t", lambda: seen.append(1))
        self.assertEqual(bus.publish("t"), 2)
        self.assertEqual((seen, errors), ([1], [("t", "ZeroDivisionError")]))
        off()
        self.assertEqual(bus.publish("t"), 1)
        self.assertEqual(bus.publish("nobody"), 0)

    def test_status_topic_reaches_the_status_bar(self):
        shell = self.make()
        shell.bus.publish("status", text="Saved", kind="ok")
        self.assertEqual(shell.status_bar.test_state()["message"], "Saved")


class Ready(ShellCase):
    def test_when_ready_waits_for_set_ready(self):
        shell = self.make(ready=False)
        got = []
        shell.when_ready(lambda: got.append("first"))
        shell.tab("alpha").when_ready(lambda: got.append("tab"))
        shell.bus.subscribe("ready", lambda: got.append("event"))
        self.pump(40)
        self.assertEqual(got, [])
        self.assertTrue(shell.busy(), "an application that is not ready is not idle")
        shell.set_ready()
        self.assertEqual(got, ["first", "tab", "event"])
        shell.when_ready(lambda: got.append("late"))
        self.assertEqual(got[-1], "late", "after ready the call is immediate")
        shell.set_ready()
        self.assertEqual(got.count("event"), 1)

    def test_wait_idle_waits_for_jobs_and_timers(self):
        shell = self.make()
        self.assertTrue(self.wait_for(lambda: shell.ready, 5.0), "ready=True is set at the first paint")
        got = []

        def work(ctx, n):
            time.sleep(0.05)
            return n * 2

        alpha = shell.tab("alpha")
        alpha.submit(work, 21, view="load", on_done=got.append)
        alpha.debounce("later", 60, lambda: got.append("timer"))
        self.assertTrue(shell.busy())
        self.assertTrue(shell.wait_idle(20.0))
        self.assertEqual(sorted(map(str, got)), ["42", "timer"])
        self.assertFalse(shell.busy())

    def test_the_shell_polls_the_jobs_itself(self):
        shell = self.make()
        got = []
        shell.jobs.submit(lambda ctx: "done", on_done=got.append)
        self.assertTrue(self.wait_for(lambda: got == ["done"], 10.0), "the after loop delivered no result")


class Messages(ShellCase):
    def test_note_once_says_a_thing_once(self):
        shell = self.make()
        lines = ["item %d" % i for i in range(300)]
        self.assertTrue(shell.note_once("scan", "300 items were skipped", details=lines))
        self.assertEqual(shell.status_bar.test_state()["message"][:9], "300 items")
        shell.set_status("something else")
        for _ in range(300):
            self.assertFalse(shell.note_once("scan", "300 items were skipped", details=lines))
        self.assertEqual(shell.status_bar.test_state()["message"], "something else")
        self.assertTrue(shell.note_once("scan", "2 items were skipped"))

    def test_error_in_a_callback_reaches_the_shell(self):
        shell = self.make()
        quiet = io.StringIO()
        shell.error_log.stream = quiet

        def broken():
            raise ValueError("on purpose")

        self.root.after(1, broken)
        self.assertTrue(self.wait_for(lambda: bool(shell.errors), 5.0))
        self.assertEqual(len(shell.errors), 1)
        self.assertIn("broken", shell.errors[0])
        self.assertIn("on purpose", shell.status_bar.test_state()["message"])
        self.assertEqual(shell.test_state()["errors"], 1)
        self.callback_errors.clear()               # raised on purpose

    def test_unhandled_job_error_is_noted_with_details(self):
        shell = self.make()
        shell.error_log.stream = io.StringIO()
        err, sys.stderr = sys.stderr, io.StringIO()
        try:
            def fails(ctx):
                raise RuntimeError("no such thing")

            job = shell.jobs.submit(fails, name="Load")
            self.assertTrue(self.wait_for(lambda: not job.active and bool(shell.errors), 10.0))
        finally:
            sys.stderr = err
        self.assertIn("no such thing", shell.errors[0])
        self.assertIn("Load failed", shell.status_bar.toast.text)
        self.callback_errors.clear()

    def test_menu_holds_the_tabs_and_added_cascades(self):
        shell = self.make(menu=[("File", [("Open", lambda: None, "Ctrl+O"), None, ("Quit", lambda: None)])])
        self.assertEqual([shell.menu.entrycget(i, "label") for i in range(2)], ["File", "View"])
        shell.add_menu("Tools", [("Check", lambda: None)])
        self.assertEqual([shell.menu.entrycget(i, "label") for i in range(3)], ["File", "Tools", "View"])


class _Rows(TabBase):
    """A tab with a count line and a chart-like canvas, driven by a named action."""

    name, title = "rows", "Rows"

    def build(self):
        from tkkit.widgets.fixedlabel import FixedLabel
        self.rows = []
        self.count = FixedLabel(self.frame, 24, kind="muted")
        self.count.grid(row=0, column=0, sticky="w", padx=theme.S("m"), pady=theme.S("m"))
        self.chart = _FakeChart(self.frame)
        self.chart.grid(row=1, column=0, sticky="nsew", padx=theme.S("m"))
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(1, weight=1)

    def act_load(self, n=3):
        self.rows = ["row %d with a long text that never fits its line " % i * 4 for i in range(n)]
        self.mark_stale()

    def redraw(self):
        self.count.set("%d rows" % len(self.rows) if self.rows else "")

    def probe_widgets(self):
        return {"frame": self.frame, "count": self.count, "chart": self.chart}

    def test_state(self):
        state = super(_Rows, self).test_state()
        state["rows"] = len(self.rows)
        return state


class _FakeChart(ttk.Frame):
    """Stands for a chart: it has `layout()`, which is how a walk knows one."""

    def layout(self):
        return None


class DialogService(ShellCase):
    """Every dialog goes through `shell.dialogs`: a test answers it and no window is made."""

    def test_a_tab_asks_through_the_shell_and_no_window_is_made(self):
        from tkinter import filedialog, messagebox
        shell = self.make()
        tab = shell.tab("alpha")
        self.assertIs(tab.dialogs, shell.dialogs)
        self.assertTrue(shell.dialogs.test_mode, "under a background root the service answers itself")

        def never(*args, **kw):
            raise AssertionError("a native dialog was opened")

        saved = (messagebox.askyesno, filedialog.askdirectory)
        messagebox.askyesno, filedialog.askdirectory = never, never
        windows = [str(w) for w in self.root.winfo_children() if w.winfo_class() == "Toplevel"]
        try:
            shell.dialogs.answer_next("confirm", False)            # what the user will answer
            shell.dialogs.answer_next("ask_directory", "data/in")
            self.assertFalse(tab.dialogs.confirm("Delete", "Delete 3 files?"))
            self.assertTrue(tab.dialogs.confirm("Delete", "Delete 3 files?"), "nothing queued: yes")
            self.assertEqual(tab.dialogs.ask_directory("Choose the folder"), "data/in")
            self.assertIsNone(tab.dialogs.ask_directory("Choose the folder"))
        finally:
            messagebox.askyesno, filedialog.askdirectory = saved
        self.settle(2)
        self.assertEqual([str(w) for w in self.root.winfo_children() if w.winfo_class() == "Toplevel"], windows)
        state = shell.test_state()["dialogs"]
        self.assertEqual((state["calls"], state["open"]), (4, []))
        self.assertEqual(shell.dialogs.calls[0], ("confirm", "Delete", False))

    def test_closing_the_shell_leaves_no_dialog_open(self):
        from tkkit.runtime import background
        shell = self.make()
        closed = []
        dialog = shell.dialogs.open("Settings", modal=False, on_close=closed.append)
        other = shell.tab("alpha").dialogs.open("Another", modal=False)
        self.settle(3)
        self.assertTrue(background.is_background(dialog.top), "a dialog of a background window is one")
        self.assertEqual(shell.test_state()["dialogs"]["open"], ["Settings", "Another"])
        shell.close()
        self.assertTrue(dialog.closed and other.closed)
        self.assertEqual(closed, [None], "closed without a result, on_close told once")
        self.assertEqual(shell.dialogs.open_dialogs, [])
        self.assertEqual(shell.test_state()["dialogs"]["open"], [])


class Walkable(ShellCase):
    """What a walk (tools/walk/walk.py) and a test ask of an application, answered by the shell."""

    def test_the_shell_answers_what_a_walk_asks(self):
        shell = self.make(tabs=(_Alpha, _Rows), context_fields=_fields())
        self.assertEqual(shell.current_tab(), "alpha")
        self.assertEqual(shell.set_context("source", "s1"), frozenset(["source"]), "the (key, value) form")
        self.assertEqual(shell.set_context(source="s1", mode="m"), frozenset(["mode"]))
        with self.assertRaises(TypeError):
            shell.set_context("source")
        self.assertTrue(self.wait_for(shell.is_idle, 10.0))
        self.assertIn("alpha.frame", shell.probe_widgets())
        self.assertEqual(shell.charts(), {})
        shell.select("rows")
        probes = shell.probe_widgets()
        self.assertEqual(sorted(n for n in probes if "." in n), ["rows.chart", "rows.count", "rows.frame"])
        self.assertEqual(list(shell.charts()), ["rows.chart"])
        self.assertIs(shell.charts()["rows.chart"], shell.tab("rows").chart)
        state = shell.test_state()
        self.assertEqual((state["rows"]["rows"], state["tab"]["rows"]["rows"]), (0, 0))
        self.assertEqual(state["alpha"]["visible"], False)
        shell.tab("rows").test_action("load", n=5)
        self.assertTrue(self.wait_for(shell.is_idle, 10.0))
        state = shell.test_state()
        self.assertEqual((state["rows"]["rows"], state["idle"], state["current"]), (5, True, "rows"))

    def test_is_idle_is_false_while_anything_is_on_its_way(self):
        shell = self.make(tabs=(_Alpha, _Rows))
        self.assertTrue(self.wait_for(shell.is_idle, 10.0))
        job = shell.jobs.submit(lambda ctx: time.sleep(0.05))
        self.assertFalse(shell.is_idle(), "a job is active")
        self.assertTrue(self.wait_for(lambda: not job.active and shell.is_idle(), 10.0))
        shell.tab("alpha").debounce("later", 30, lambda: None)
        self.assertFalse(shell.is_idle(), "a debounce timer is pending")
        self.assertTrue(self.wait_for(shell.is_idle, 10.0))
        shell.tab("alpha").stale = True
        self.assertFalse(shell.is_idle(), "the shown tab has not drawn what it holds")
        shell.tab("alpha").stale = False
        shell.tab("rows").mark_stale()                  # hidden: it draws when shown, the window is idle
        self.assertTrue(shell.is_idle())

    def test_a_tab_named_like_a_key_of_the_shell_is_under_tab(self):
        shell = self.make(tabs=[("status", "Status", _Tab), _Alpha])
        state = shell.test_state()
        self.assertIn("message", state["status"], "the shell's own key wins")
        self.assertEqual(state["tab"]["status"]["name"], "status")

    def test_monitor_reports_the_lateness_of_a_step_as_plain_data(self):
        shell = self.make()
        monitor = shell.monitor
        self.assertIs(shell.monitor, monitor)
        monitor.start()
        self.pump(120)
        report = monitor.stop()
        self.assertIsInstance(report, dict)
        self.assertGreater(report["n"], 3)
        for key in ("p50", "p95", "p99", "max", "over_50", "over_100", "source"):
            self.assertIn(key, report)
        monitor.start()
        self.pump(30)
        self.assertLess(monitor.stop()["n"], report["n"], "a start forgets the samples before it")


class Walk(unittest.TestCase):
    """The kit's own walk drives an AppShell as it is: no adapter between them."""

    def test_the_walk_drives_the_shell_and_nothing_moves(self):
        import shutil
        import tempfile
        from tools.walk import walk
        h.WATCH.start()

        def make_app(root):
            return AppShell(root, "Walked", tabs=[_Rows, _Alpha], context_fields=_fields(), build_idle=False)

        steps = [
            {"tab": "rows", "state": "empty", "expect": {"rows.rows": 0, "current": "rows"}},
            {"tab": "rows", "call": lambda app: app.tab("rows").test_action("load", n=3), "state": "loaded",
             "expect": {"rows.rows": 3, "idle": True}},
            {"tab": "alpha", "state": "empty", "expect": {"alpha.visible": True, "rows.visible": False}},
            {"tab": "alpha", "set": {"source": "second", "find": "x" * 300}, "state": "loaded",
             "expect": {"context.source": "second", "errors": 0}},
        ]
        out = tempfile.mkdtemp(prefix="tkkit-walk-")
        said = []
        try:
            result = walk.walk_once(make_app, steps, (1000, 700), 96, out, captures=False, settle_ms=20,
                                    say=said.append)
        finally:
            shutil.rmtree(out, ignore_errors=True)
        self.assertEqual(result["errors"], [], "\n".join(said))
        self.assertEqual([(s["tab"], s["state"]) for s in result["steps"]],
                         [("rows", "empty"), ("rows", "loaded"), ("alpha", "empty"), ("alpha", "loaded")])
        for step in result["steps"]:
            where = "%s/%s\n%s" % (step["tab"], step["state"], "\n".join(said))
            self.assertEqual(step["errors"], [], where)
            self.assertEqual([r for r in step["layout"] if r.get("status") == "moved"], [], where)
            self.assertEqual(step["overflow"], [], where)
            self.assertTrue(all(row["ok"] for row in step["expected"]), where)
            self.assertGreater(len(step["layout"]), 4, "the shell's rows and the tab's probes are measured")
            self.assertIn("StallMonitor", step["stall"]["source"], "the shell's own monitor read the lateness")
        self.assertEqual([c["name"] for c in result["steps"][0]["charts"]], ["rows.chart"])
        self.assertEqual(h.WATCH.violations(), [])


class Closing(unittest.TestCase):
    """close() leaves nothing behind. These tests own their root: the count of kept interpreters
    is part of what they assert."""

    def setUp(self):
        self.before_switch = sys.getswitchinterval()
        tkthread.release()
        self.kept = tkthread.kept_count()
        self.root = h.make_root((900, 600))

    def tearDown(self):
        if self.root is not None:
            h.close(self.root)
        self.assertEqual(h.WATCH.violations(), [])

    def test_close_leaves_no_after_no_command_no_interpreter(self):
        root = self.root
        shell = AppShell(root, "Closing", tabs=[_Alpha, _Beta], context_fields=_fields(), build_idle=False)
        h.settle(root, 4)
        self.assertEqual(sys.getswitchinterval(), 0.0005, "the shell sets the GIL switch interval")
        shell.select("beta")
        alpha = shell.tab("alpha")
        alpha.debounce("later", 5000, lambda: None)
        shell.timers.call("own", 5000, lambda: None)
        root.after(5000, lambda: None)
        shell.set_status("fades later", "ok")
        shell.note("a note", "info")
        shell.jobs.submit(lambda ctx: time.sleep(0.01))
        h.pump(root, 30)
        self.assertGreater(len(root.tk.splitlist(root.tk.call("after", "info"))), 3)

        at_destroy = []
        destroy = root.destroy

        def spy():
            at_destroy.append(root.tk.splitlist(root.tk.call("after", "info")))
            destroy()

        root.destroy = spy
        tab_ref, frame_ref, shell_ref = weakref.ref(alpha), weakref.ref(alpha.frame), weakref.ref(shell)
        jobs = shell.jobs
        shell.close()
        shell.close()                                   # twice is safe
        self.assertEqual(at_destroy, [()], "after callbacks were still scheduled when the window went")
        self.assertTrue(jobs.closed)
        self.assertEqual(sys.getswitchinterval(), self.before_switch, "the switch interval was not restored")
        self.assertTrue(shell.test_state()["closed"])
        # nothing but these names holds the window's objects: Tcl's commands were dropped
        del alpha, shell, jobs, root, destroy, spy
        self.root = None
        gc.collect()
        self.assertIsNone(tab_ref(), "a tab is still alive after close: a Tcl command holds it")
        self.assertIsNone(frame_ref())
        self.assertIsNone(shell_ref())
        tkthread.release()
        self.assertEqual(tkthread.kept_count(), self.kept, "the interpreter of a closed window is still kept")

    def test_close_finishes_when_a_tab_fails_to_close(self):
        root = self.root
        shell = AppShell(root, "Closing", tabs=[_Alpha], build_idle=False)
        h.settle(root, 3)
        shell.tab("alpha").destroy = lambda: 1 / 0
        err, sys.stderr = sys.stderr, io.StringIO()
        try:
            shell.close()
            said = sys.stderr.getvalue()
        finally:
            sys.stderr = err
        self.assertIn("while closing tab alpha", said)
        self.assertTrue(shell.jobs.closed)
        self.assertEqual(sys.getswitchinterval(), self.before_switch)
        with self.assertRaises(Exception):
            root.winfo_exists()

    def test_stall_report_is_printed_at_close(self):
        root = self.root
        shell = AppShell(root, "Stalls", tabs=[_Alpha], build_idle=False, stall_report=True)
        h.pump(root, 150)
        self.assertTrue(shell.stall.running, "the monitor starts at the first paint")
        out, sys.stdout = sys.stdout, io.StringIO()
        try:
            shell.close()
            said = sys.stdout.getvalue()
        finally:
            sys.stdout = out
        self.assertIn("p99", said)
        self.assertEqual(said.strip(), shell.stall_text.strip())

    def test_a_given_job_manager_is_left_running(self):
        from tkkit.runtime.jobs import JobManager
        root = self.root
        jobs = JobManager(root)
        try:
            shell = AppShell(root, "Shared jobs", tabs=[_Alpha], build_idle=False, jobs=jobs)
            h.settle(root, 3)
            shell.close()
            self.assertFalse(jobs.closed, "the shell shut down a JobManager it was given")
            self.assertIsNone(jobs.on_unhandled_error)
        finally:
            jobs.shutdown(wait=False)


if __name__ == "__main__":
    unittest.main()
