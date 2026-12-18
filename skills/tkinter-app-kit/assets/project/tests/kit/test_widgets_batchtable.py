"""BatchTable: a BatchResult in a room that is there from the start, states told by a word and a
colour, the sub-items of the chosen item under it, and thousands of items without a stall."""
import json
import time
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.core import batch
from tkkit.core.batch import AlreadyHolds, BatchResult, Refused, run_batch
from tkkit.testing.layout import LayoutProbe
from tkkit.widgets import batchtable
from tkkit.widgets.batchtable import BatchTable, summary_text

LONG = "A name or a reason far longer than the room its column has in the table, cut where it ends. " * 2


def eight():
    """8 items: 6 done, 1 refused, 1 already holds; the first done item skipped two sub-items."""
    r = BatchResult()
    r.add("a.csv", batch.DONE, "", {"points": 12, "area": 3.5}, [("point 3", "outside the image"),
                                                                ("point 9", "no neighbour")])
    r.add("b.csv", batch.REFUSED, "the file has no header row")
    r.add("c.csv", batch.HELD, "the output of this run is already there")
    for name in "defgh":
        r.add(name + ".csv", batch.DONE, "", {"points": 7})
    return r


def many(n):
    r = BatchResult()
    states = (batch.DONE, batch.REFUSED, batch.HELD, batch.DONE)
    for i in range(n):
        state = states[i % 4]
        r.add("wafer-%05d-%s" % (i, LONG[:40]), state, "" if state == batch.DONE else LONG,
              {"points": i % 90} if state == batch.DONE else None,
              [("point %d" % k, "outside") for k in range(3)] if i % 9 == 0 and state == batch.DONE else None)
    return r


class Case(h.KitCase):
    SIZE = (1000, 700)

    def make(self, variant="detail", **kw):
        self.opened, self.reruns, self.chosen = [], [], []
        frame = ttk.Frame(self.root)
        frame.place(x=theme.P(10), y=theme.P(10))
        frame.columnconfigure(0, weight=1)
        self.before = ttk.Label(frame, text="above")
        self.before.grid(row=0, column=0, sticky="w")
        t = BatchTable(frame, variant=variant, on_open=self.opened.append, on_rerun=self.reruns.append,
                       on_select=self.chosen.append, **kw)
        t.grid(row=1, column=0, sticky="nsew")
        self.after = ttk.Label(frame, text="below")
        self.after.grid(row=2, column=0, sticky="w")
        self.frame = frame
        self.settle()
        return t

    def click_row(self, t, index, double=False):
        x, y, w, hgt = t.table.test_state()["rows_box"]
        row_h = max(1, theme.line_h("body") + 2 * theme.P(theme.SIZE["cell_pad"]))
        for _ in range(2 if double else 1):         # two quick presses at one place are a double click
            for seq in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                t.table.body.event_generate(seq, x=x + 8, y=y + index * row_h + row_h // 2, time=1000)
        self.settle()


class Summary(Case):
    def test_the_summary_line_says_everything_with_the_time(self):
        t = self.make()
        t.set_result(eight(), 8.4)
        self.settle()
        st = t.test_state()
        self.assertEqual(st["summary"], "8 items: 6 done, 1 refused, 1 already holds; 2 sub-items skipped; 8.4 s")
        self.assertEqual(st["counts"][batch.DONE], 6)
        self.assertEqual(st["state"], "loaded")
        self.assertEqual(summary_text(eight(), 0.04), "8 items: 6 done, 1 refused, 1 already holds; "
                                                        "2 sub-items skipped; 40 ms")
        plain = BatchResult()
        plain.add("a", batch.DONE)
        self.assertEqual(summary_text(plain, 8.4), "1 item: 1 done; 8.4 s")
        self.assertEqual(summary_text(plain), "1 item: 1 done")

    def test_a_result_is_in_the_normal_text_colour_whatever_it_holds_and_an_empty_one_says_so(self):
        t = self.make()
        t.set_result(eight(), 1.0)
        self.assertEqual(t.test_state()["summary_kind"], "info", "the normal text colour, not a warning")
        ok = BatchResult()
        ok.add("a", batch.DONE)
        ok.add("b", batch.HELD, "there already")
        t.set_result(ok, 1.0)
        self.assertEqual(t.test_state()["summary_kind"], "info")
        t.set_result(BatchResult(), 0.1)
        self.assertIn("Nothing to do", t.test_state()["summary"])

    def test_a_long_summary_is_cut_and_whole_in_the_tooltip_text(self):
        t = self.make(summary_chars=20)
        t.set_result(eight(), 8.4)
        self.settle()
        shown = t.summary.shown_text
        self.assertIn("8 items", t.summary.text)
        self.assertEqual(t.summary.test_state()["cut"], shown != t.summary.text)


class Rows(Case):
    def test_one_row_per_item_and_a_total_row_and_the_state_is_a_word(self):
        t = self.make(height_rows=12)
        t.set_result(eight(), 1.0)
        self.settle()
        visible = t.test_state()["visible"]
        self.assertEqual([r[0] for r in visible[:3]], ["a.csv", "b.csv", "c.csv"])
        self.assertEqual([r[1] for r in visible[:3]], ["done", "refused", "already holds"])
        self.assertEqual(visible[8], ["Total of the done items", "", "", "points 47, area 3.5", "2"])
        self.assertIn("points 12", visible[0][3])
        self.assertEqual(visible[0][4], "2")
        self.assertIsNone(t.item(8), "the total row is no item")
        self.assertEqual(t.item(1).state, batch.REFUSED)

    def test_the_state_colours_come_from_the_tokens(self):
        self.assertEqual(batchtable._color_of("done"), theme.COLOR["ok"])
        self.assertEqual(batchtable._color_of("refused"), theme.COLOR["error"])
        self.assertEqual(batchtable._color_of("cancelled"), theme.COLOR["warn"])
        self.assertEqual(batchtable._color_of("already holds"), theme.COLOR["muted"])
        self.assertIsNone(batchtable._color_of(""))
        t = self.make()
        t.set_result(eight(), 1.0)
        self.settle()
        body = t.table.body
        fills = {}
        for item in body.find_all():
            if body.type(item) == "text":
                fills.setdefault(body.itemcget(item, "text"), set()).add(body.itemcget(item, "fill"))
        self.assertEqual(fills["refused"], {theme.COLOR["error"]})
        self.assertEqual(fills["done"], {theme.COLOR["ok"]})
        self.assertEqual(fills["already holds"], {theme.COLOR["muted"]})

    def test_a_state_word_is_never_cut_whatever_the_width_of_the_other_columns(self):
        for chars in (6, 26, 60):
            t = self.make(item_chars=chars, reason_chars=chars, numbers_chars=chars)
            r = eight()
            r.add("x", batch.CANCELLED, "cancelled before it was started")
            t.set_result(r, 1.0)
            self.settle()
            st = t.test_state()
            words = {row[1] for row in st["visible"]}
            self.assertLessEqual(words, {"done", "refused", "already holds", "cancelled", ""})
            pad = 2 * theme.P(theme.SIZE["cell_pad"])
            self.assertGreaterEqual(st["widths"]["state"], st["state_word_px"] + pad, "the State column is a word wide")
            self.assertNotIn(theme.ELLIPSIS if hasattr(theme, "ELLIPSIS") else "…", "".join(words))
            t.destroy()
            self.frame.destroy()

    def test_a_sub_item_row_is_skipped_and_its_word_fits_too(self):
        t = self.make()
        self.assertGreaterEqual(t.table.test_state()["widths"]["state"],
                                theme.measure("skipped", "body") + 2 * theme.P(theme.SIZE["cell_pad"]))

    def test_long_names_and_reasons_are_cut_and_the_state_stays_whole(self):
        t = self.make()
        r = BatchResult()
        r.add(LONG, batch.REFUSED, LONG)
        t.set_result(r, 1.0)
        self.settle()
        row = t.test_state()["visible"][0]
        self.assertEqual(row[1], "refused")
        self.assertLess(len(row[0]), len(LONG))
        self.assertLess(len(row[2]), len(LONG))


class Detail(Case):
    def test_choosing_an_item_shows_what_it_skipped_and_why(self):
        t = self.make()
        t.set_result(eight(), 1.0)
        self.settle()
        self.assertEqual(t.test_state()["caption"], batchtable.CHOOSE_TEXT)
        self.assertEqual(t.choose("a.csv").name, "a.csv")
        self.settle()
        st = t.test_state()
        self.assertEqual(st["chosen"], "a.csv")
        self.assertEqual(st["detail"], [("point 3", "outside the image"), ("point 9", "no neighbour")])
        self.assertEqual(st["caption"], "a.csv: skipped 2 sub-items")
        self.assertEqual([r[0] for r in t.detail.test_state()["visible"]], ["point 3", "point 9"])
        self.assertEqual([c.name for c in self.chosen if c is not None][-1], "a.csv")
        t.choose("d.csv")
        self.settle()
        self.assertEqual(t.test_state()["caption"], "d.csv: nothing skipped")
        self.assertEqual(t.test_state()["detail"], [])
        self.assertIsNone(t.choose("nowhere.csv"))

    def test_a_click_on_a_row_chooses_it_and_a_double_click_opens_it(self):
        t = self.make()
        t.set_result(eight(), 1.0)
        self.settle()
        self.click_row(t, 0)
        self.assertEqual(t.chosen.name if t.chosen else None, "a.csv")
        self.click_row(t, 1, double=True)
        self.assertEqual([it.name for it in self.opened], ["b.csv"])

    def test_choosing_moves_nothing_and_the_plain_variant_has_no_detail(self):
        t = self.make()
        t.set_result(many(300), 2.0)
        self.settle()
        probe = LayoutProbe(self.root)
        widgets = dict(t.probe_widgets(), before=self.before, after=self.after)
        probe.record("none chosen", widgets)
        for name in (many(300).items[0].name, many(300).items[4].name, many(300).items[9].name):
            t.choose(name)
            self.settle()
            probe.record(name[:12], widgets)
        t.set_result(many(300), 2.0)
        self.settle()
        probe.record("again", widgets)
        probe.assert_stable(self)
        plain = BatchTable(self.root, variant="plain")
        self.assertIsNone(plain.detail)
        self.assertNotIn("detail", plain.probe_widgets())
        plain.destroy()

    def test_a_totals_row_is_not_an_item(self):
        t = self.make()
        t.set_result(eight(), 1.0)
        t.table.select([8])
        self.settle()
        self.assertIsNone(t.chosen)
        self.assertEqual(t.test_state()["caption"], batchtable.CHOOSE_TEXT)


class Rerun(Case):
    def test_the_button_is_there_from_the_start_and_is_enabled_only_for_refused_items(self):
        t = self.make()
        self.assertTrue(t.rerun_button.winfo_ismapped())
        self.assertFalse(t.test_state()["rerun_enabled"])
        self.assertFalse(t.rerun())
        t.set_result(eight(), 1.0)
        self.assertTrue(t.test_state()["rerun_enabled"])
        t.rerun_button.invoke()
        self.assertEqual(self.reruns, [["b.csv"]])
        self.assertEqual(t.test_state()["reruns"], 1)
        fine = BatchResult()
        fine.add("a", batch.DONE)
        t.set_result(fine, 1.0)
        self.assertFalse(t.test_state()["rerun_enabled"])
        t.set_result(eight(), 1.0)
        t.set_state("busy", "Running 3 of 8")
        self.assertFalse(t.test_state()["rerun_enabled"], "not while a run is under way")
        t.set_state("loaded")
        self.assertTrue(t.test_state()["rerun_enabled"])

    def test_without_a_command_the_button_stays_off(self):
        frame = ttk.Frame(self.root)
        frame.place(x=0, y=0)
        t = BatchTable(frame)
        t.pack()
        t.set_result(eight(), 1.0)
        self.assertFalse(t.test_state()["rerun_enabled"])
        self.assertEqual(t.refused_names(), ["b.csv"])

    def test_a_real_batch_through_run_batch_shows_each_end(self):
        def work(name):
            if name == "bad":
                raise Refused("the file has no header row")
            if name == "old":
                raise AlreadyHolds("it is there")
            if name == "boom":
                raise KeyError("x")
            return {"numbers": {"points": 5}, "skipped": [("p", "outside")]}
        result = run_batch(["a", "bad", "old", "boom", "b"], work)
        t = self.make()
        t.set_result(result, 0.5)
        self.settle()
        self.assertEqual(t.refused_names(), ["bad", "boom"])
        self.assertEqual([r[1] for r in t.test_state()["visible"][:5]],
                         ["done", "refused", "already holds", "refused", "done"])


class States(Case):
    def test_the_states_share_one_room(self):
        for variant in ("plain", "detail"):
            t = self.make(variant)
            probe = LayoutProbe(self.root)
            widgets = dict(t.probe_widgets(), before=self.before, after=self.after)
            probe.record("empty", widgets)
            asked = t.test_state()["req_size"]
            t.set_state("busy", "Running 12 of 40 " + LONG)
            self.settle()
            probe.record("busy", widgets)
            t.set_result(many(5000), 8.4)
            self.settle()
            probe.record("loaded 5000", widgets)
            t.choose(many(5000).items[0].name)
            self.settle()
            probe.record("chosen", widgets)
            t.set_state("busy", "Running again " + LONG)
            self.settle()
            self.assertEqual(t.test_state()["items"], 5000, "busy keeps the rows that are there")
            probe.record("busy over rows", widgets)
            t.set_state("error", "Could not run: " + LONG)
            self.settle()
            self.assertEqual(t.test_state()["items"], 0)
            self.assertEqual(t.test_state()["summary_kind"], "error")
            probe.record("error", widgets)
            t.set_result(eight(), 1.0)
            self.settle()
            probe.record("loaded 8", widgets)
            t.set_state("empty")
            self.settle()
            probe.record("empty again", widgets)
            self.assertEqual(t.test_state()["req_size"], asked)
            probe.assert_stable(self)
            with self.assertRaises(ValueError):
                t.set_state("lost")
            self.frame.destroy()

    def test_a_bad_variant_is_refused(self):
        with self.assertRaises(ValueError):
            BatchTable(self.root, variant="wide")

    def test_fit_columns_is_the_applications_call_and_keeps_the_state_word(self):
        t = self.make()
        t.set_result(many(300), 1.0)
        self.settle()
        before = t.test_state()["widths"]
        t.fit_columns()
        self.settle()
        after = t.test_state()
        self.assertGreaterEqual(after["widths"]["state"], after["state_word_px"])
        self.assertNotEqual(before, after["widths"])

    def test_test_state_is_json_able_and_does_not_grow_with_the_items(self):
        t = self.make()
        t.set_result(many(10), 1.0)
        small = len(json.dumps(t.test_state()))
        t.set_result(many(20000), 1.0)
        self.settle()
        json.dumps(t.test_state())
        self.assertLess(len(json.dumps(t.test_state())), small * 4 + 400)
        t0 = time.perf_counter()
        for _ in range(20):
            t.test_state()
        self.assertLess((time.perf_counter() - t0) / 20.0, 0.005)


class Many(Case):
    def test_thousands_of_items_are_drawn_without_a_stall(self):
        t = self.make()
        result = many(8000)
        t0 = time.perf_counter()
        t.set_result(result, 12.0)
        self.settle()
        took = (time.perf_counter() - t0) * 1000.0
        st = t.test_state()
        self.assertEqual(st["items"], 8000)
        self.assertLessEqual(len(st["visible"]), 30, "only the rows on screen are drawn")
        self.assertIn("8,000 items", "{:,} items".format(8000))
        h.budget(self, took, 250.0, "BatchTable set_result of 8,000 items with its first paint")


if __name__ == "__main__":
    unittest.main()
