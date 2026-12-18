"""TabBase: build once; no draw and no context call while hidden; one draw per Tk pass; job keys
prefixed with the tab's name; a fold decided by the window's size class alone; nothing left behind."""
import time
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.blocks.shell import AppShell
from tkkit.blocks.tab import DRAW_GAP_S, TabBase


class _Counting(TabBase):
    """A tab that records every hook, in order."""

    def __init__(self, shell, name=None, title=None):
        super(_Counting, self).__init__(shell, name, title)
        self.calls = []
        self.classes = []

    def build(self):
        self.calls.append("build")
        self.body = ttk.Frame(self.frame, width=theme.P(200), height=theme.P(100))
        self.body.pack(fill="both", expand=True)

    def redraw(self):
        self.calls.append("redraw")

    def on_show(self):
        self.calls.append("show")

    def on_hide(self):
        self.calls.append("hide")

    def on_size_class(self, size_class):
        self.classes.append(size_class)

    def act_press(self, times=1):
        self.calls.extend(["press"] * times)
        return times

    def probe_widgets(self):
        return {"frame": self.frame, "body": self.body}


class _One(_Counting):
    name, title = "one", "One"


class _Two(_Counting):
    name, title = "two", "Two"


class _Folding(_Counting):
    name, title = "folding", "Folding"
    fold_height_px = 500


class TabCase(h.KitCase):
    SIZE = (1000, 700)

    def make(self, tabs=(_One, _Two), **kw):
        kw.setdefault("build_idle", False)
        shell = AppShell(self.root, "Tab test", tabs=list(tabs), **kw)
        self.addCleanup(shell.close)
        self.root.minsize(1, 1)                  # the fold tests go below the shell's smallest window
        self.settle(4)
        return shell


class Lifecycle(TabCase):
    def test_build_runs_once_and_hooks_come_in_order(self):
        shell = self.make()
        one = shell.tab("one")
        self.assertEqual(one.calls, ["build", "redraw", "show"], "the first show draws")
        shell.select("two")
        shell.select("one")
        shell.select("two")
        self.assertEqual(one.calls, ["build", "redraw", "show", "hide", "show", "hide"])
        self.assertEqual(shell.tab("two").calls, ["build", "redraw", "show", "hide", "show"])
        one.do_build()
        self.assertEqual(one.calls.count("build"), 1)

    def test_name_and_title_come_from_the_class_or_the_spec(self):
        shell = self.make(tabs=[_One, ("other", "Another", _Counting)])
        self.assertEqual((shell.tab("one").name, shell.tab("one").title), ("one", "One"))
        other = shell.tab("other")
        self.assertEqual((other.name, other.title, other.key("load")), ("other", "Another", "other.load"))
        self.assertIs(other.frame, shell.tab_frame("other"))

    def test_mark_stale_draws_when_shown_and_waits_when_hidden(self):
        shell = self.make()
        one, two = shell.tab("one"), shell.tab("two")
        self.assertEqual((one.draw_count, one.stale), (1, False), "the first show draws once")
        one.mark_stale()
        self.pump(30)
        self.assertEqual((one.draw_count, one.stale), (2, False))
        for _ in range(5):
            two.mark_stale()
        self.pump(30)
        self.assertEqual((two.draw_count, two.stale), (0, True), "a hidden tab drew")
        shell.select("two")
        self.pump(30)
        self.assertEqual((two.draw_count, two.stale), (1, False), "five marks while hidden are one draw")
        shell.select("one")
        shell.select("two")
        self.pump(30)
        self.assertEqual(two.draw_count, 1, "a tab with nothing new drew when shown again")

    def test_context_missed_while_hidden_arrives_once_with_every_name(self):
        shell = self.make()
        two = shell.tab("two")
        got = []
        two.on_context = lambda ctx, changed: got.append((dict(ctx), set(changed)))
        shell.set_context(a=1)
        shell.set_context(b=2)
        shell.set_context(a=3)
        self.assertEqual(got, [])
        shell.select("two")
        self.assertEqual(got, [({"a": 3, "b": 2}, {"a", "b"})])
        shell.set_context(b=5)
        self.assertEqual(got[-1], ({"a": 3, "b": 5}, {"b"}))
        self.assertEqual(two.context_count, 2)

    def test_at_most_one_draw_per_tk_pass(self):
        shell = self.make()
        one = shell.tab("one")
        order = []
        self.assertTrue(one.draw_turn("first", lambda: order.append("first")))
        ran_now = one.draw_turn("second", lambda: order.append("second"))
        self.assertFalse(ran_now, "two draws ran back to back in one Tk pass")
        one.draw_turn("second", lambda: order.append("second, latest"))
        self.assertEqual(order, ["first"])
        self.assertIn("one.second", shell._pending, "wait_idle does not know of the waiting draw")
        self.assertTrue(self.wait_for(lambda: len(order) == 2, 5.0))
        self.assertEqual(order, ["first", "second, latest"], "the latest draw of a name wins")
        time.sleep(DRAW_GAP_S * 2)
        self.assertTrue(one.draw_turn("third", lambda: order.append("third")))

    def test_a_draw_that_raises_still_ends_its_turn(self):
        shell = self.make()
        one = shell.tab("one")
        before = shell.drawn_at
        with self.assertRaises(ZeroDivisionError):
            one.draw_turn("bad", lambda: 1 / 0)
        self.assertGreater(shell.drawn_at, before)


class Helpers(TabCase):
    def test_submit_keys_a_view_so_the_latest_request_wins(self):
        shell = self.make()
        one = shell.tab("one")
        got = []

        def work(ctx, n):
            for _ in range(20):
                ctx.check()
                time.sleep(0.005)
            return n

        first = one.submit(work, 1, view="load", on_done=got.append)
        second = one.submit(work, 2, view="load", on_done=got.append)
        other = one.submit(work, 3, view="other", on_done=got.append)
        self.assertEqual((first.key, second.key, other.key), ("one.load", "one.load", "one.other"))
        self.assertTrue(shell.wait_idle(20.0))
        self.assertEqual(sorted(got), [2, 3], "the superseded request was answered")
        self.assertTrue(first.superseded)

    def test_a_hidden_tabs_job_still_answers(self):
        shell = self.make()
        one = shell.tab("one")
        got = []
        one.submit(lambda ctx: "result", view="load", on_done=got.append)
        shell.select("two")
        self.assertTrue(shell.wait_idle(20.0))
        self.assertEqual(got, ["result"], "hiding a tab cancelled its job")

    def test_debounce_runs_once_and_wait_idle_waits_for_it(self):
        shell = self.make()
        one = shell.tab("one")
        got = []
        for i in range(5):
            one.debounce("filter", 40, lambda i=i: got.append(i))
        self.assertTrue(shell.busy())
        self.assertTrue(shell.wait_idle(10.0))
        self.assertEqual(got, [4])

    def test_destroy_leaves_no_timer_and_no_subscription(self):
        shell = self.make()
        one = shell.tab("one")
        got = []
        one.subscribe("thing", lambda: got.append("thing"))
        one.debounce("later", 30, lambda: got.append("timer"))
        self.assertEqual(shell.bus.publish("thing"), 1)
        one.destroy()
        self.assertEqual(one.timers.pending(), [])
        self.assertEqual(shell.bus.publish("thing"), 0)
        self.pump(80)
        self.assertEqual(got, ["thing"])
        self.assertNotIn("one.later", shell._pending)

    def test_status_and_test_action(self):
        shell = self.make()
        one = shell.tab("one")
        one.status("Loaded 3 files", "ok")
        self.assertEqual(shell.status_bar.test_state()["message"], "Loaded 3 files")
        self.assertEqual(one.test_action("press", times=2), 2)
        self.assertEqual(one.calls[-2:], ["press", "press"])
        with self.assertRaises(KeyError) as raised:
            one.test_action("no_such")
        self.assertIn("press", str(raised.exception))

    def test_test_state_and_probe_widgets(self):
        shell = self.make()
        one, two = shell.tab("one"), shell.tab("two")
        self.settle(3)
        self.assertEqual(one.test_state(), {
            "name": "one", "built": True, "visible": True, "stale": False, "draw_count": 1,
            "context_count": 0, "size_class": one.size_class(), "parked": False, "mapped": True})
        self.assertEqual((two.test_state()["visible"], two.test_state()["mapped"]), (False, False))
        self.assertEqual(sorted(one.probe_widgets()), ["body", "frame"])
        before = h.snapshot(one.probe_widgets())
        one.mark_stale()
        one.status("x" * 500)
        shell.set_context(a=1)
        self.settle(3)
        self.assert_no_move(before, h.snapshot(one.probe_widgets()))


class _Chart(ttk.Frame):
    """What a walk takes for a chart: a widget with `layout()`."""

    def layout(self):
        return {}


class _Charts(TabBase):
    """A tab that names the parts of its chart panels as probes, as a tab of panels does: the
    panel, the chart it holds and the chart's area; and one chart that stands alone."""

    name, title = "charts", "Charts"

    def build(self):
        from tkkit.blocks.panels import ChartPanel
        self.trend = ChartPanel(self.frame, title="Trend", chart=_Chart)
        self.spread = ChartPanel(self.frame, title="Spread", chart=_Chart)
        self.plain = ChartPanel(self.frame, title="A canvas of the tab's own")       # no chart with layout()
        self.alone = _Chart(self.frame)
        for i, widget in enumerate((self.trend, self.spread, self.plain, self.alone)):
            widget.grid(row=i, column=0, sticky="nsew")

    def probe_widgets(self):
        out = {"frame": self.frame, "alone": self.alone, "plain": self.plain}
        for name, panel in (("trend", self.trend), ("spread", self.spread)):
            for part, widget in panel.probe_widgets().items():
                out["%s.%s" % (name, part)] = widget
        return out


class _PanelOnly(_Charts):
    name, title = "panel_only", "Panel only"

    def probe_widgets(self):
        return {"frame": self.frame, "trend": self.trend, "spread": self.spread}


class Charts(TabCase):
    def test_each_chart_is_given_once_under_its_own_probe_name(self):
        shell = self.make(tabs=(_Charts, _One))
        tab = shell.tab("charts")
        self.assertIn("trend.panel", tab.probe_widgets())
        self.assertIs(tab.probe_widgets()["trend.chart"], tab.trend.chart)
        charts = tab.charts()
        self.assertEqual(sorted(charts), ["alone", "spread.chart", "trend.chart"],
                         "a panel's chart was given twice, or a canvas without layout() as a chart")
        self.assertEqual(len(set(id(c) for c in charts.values())), len(charts))
        self.assertIs(charts["trend.chart"], tab.trend.chart)
        self.assertIs(charts["alone"], tab.alone)
        self.assertEqual(sorted(shell.charts()), ["charts.alone", "charts.spread.chart", "charts.trend.chart"])

    def test_a_panel_named_alone_gives_its_chart(self):
        shell = self.make(tabs=(_PanelOnly, _One))
        tab = shell.tab("panel_only")
        self.assertEqual(sorted(tab.charts()), ["spread.chart", "trend.chart"])
        self.assertIs(tab.charts()["spread.chart"], tab.spread.chart)


class Folds(TabCase):
    """A part of a tab folds by the window's size class, never by the data."""

    SIZE = (1000, 760)

    def test_size_class_follows_real_pixels_and_changes_only_at_the_threshold(self):
        shell = self.make(tabs=[_Folding, _Two])
        tab = shell.tab("folding")
        self.settle(4)
        height = tab.frame.winfo_height()
        self.assertGreater(height, 500, "the test window is too low: %d" % height)
        self.assertEqual((tab.size_class(), tab.classes), ("tall", ["tall"]))
        tab.mark_stale()
        shell.set_context(a=1)
        shell.set_status("x" * 400)
        self.pump(30)
        self.assertEqual(tab.classes, ["tall"], "the data changed the size class")
        self.root.geometry("1000x%d" % (760 - (height - 500) - 40))
        self.settle(5)
        self.assertLess(tab.frame.winfo_height(), 500)
        self.assertEqual(tab.classes, ["tall", "short"])
        self.root.geometry("1000x%d" % (760 - (height - 500) - 60))
        self.settle(5)
        self.assertEqual(tab.classes, ["tall", "short"], "told again without a change of class")
        self.root.geometry("1000x760")
        self.settle(5)
        self.assertEqual(tab.classes, ["tall", "short", "tall"])

    def test_hidden_tab_is_told_its_class_when_shown(self):
        shell = self.make(tabs=[_Two, _Folding])
        tab = shell.tab("folding")
        self.root.geometry("1000x400")
        self.settle(5)
        self.assertEqual(tab.classes, [], "a hidden tab was told a size class")
        shell.select("folding")
        self.settle(5)
        self.assertEqual(tab.classes, ["short"])

    def test_default_threshold_is_the_themes_real_pixel_token(self):
        shell = self.make()
        one = shell.tab("one")
        self.settle(3)
        expected = "short" if one.frame.winfo_height() < theme.SIZE["fold_h"] else "tall"
        self.assertEqual(one.size_class(), expected)


class FoldsAt125(Folds):
    """The threshold is in real pixels: the same window folds at the same height at 125 %."""

    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
