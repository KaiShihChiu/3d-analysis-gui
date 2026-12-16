"""VirtualTable: compute_view without a display, then the widget over a million rows."""
import math
import random
import sys
import time
import tkinter as tk
import unittest

from semlab.runtime import JobManager, StallMonitor
from semlab.ui.widgets.virtualtable import Column, ColumnSource, VirtualTable, compute_view, rows_as_tsv
from tests.ui.helpers import check_budget, idle_lateness, pump

N = 1000000


def big_source(n=N):
    rnd = random.Random(1)
    ids = list(range(n))
    lots = ["LOT%02d" % (i % 17) for i in range(n)]
    xs = [rnd.uniform(-150, 150) for _ in range(n)]
    die = [i % 23 - 11 for i in range(n)]
    vals = [rnd.gauss(40, 3) if i % 50 else float("nan") for i in range(n)]
    names = ["site_%d" % (i % 997) for i in range(n)]
    return ColumnSource([ids, lots, xs, die, vals, names])


COLUMNS = [Column("id", "Row", 80, "e"), Column("lot", "Lot", 90), Column("x", "WAFERXREL", 110, "e"),
           Column("die", "XINDEX", 80, "e"), Column("v", "GLR_FSW_L0", 110, "e"), Column("name", "Name", 140)]


class ComputeViewTest(unittest.TestCase):
    def test_sort_puts_missing_last_both_ways(self):
        rows = [(3.0,), (None,), (1.0,), (float("nan"),), (2.0,)]
        fmts = [COLUMNS[0].fmt]
        asc, _ = compute_view(rows, "", (0, True), fmts)
        desc, _ = compute_view(rows, "", (0, False), fmts)
        self.assertEqual(list(asc)[:3], [2, 4, 0])
        self.assertEqual(list(desc)[:3], [0, 4, 2])
        self.assertEqual(set(list(asc)[3:]), {1, 3})
        self.assertEqual(set(list(desc)[3:]), {1, 3})

    def test_filter_matches_displayed_text_and_tracks_a_row(self):
        rows = [("LOT01", 1), ("lot02", 2), ("X", 3)]
        view, pos = compute_view(rows, "lot", None, [str, str], track=1)
        self.assertEqual(list(view), [0, 1])
        self.assertEqual(pos, 1)
        view, pos = compute_view(rows, "x", None, [str, str], track=1)
        self.assertEqual(list(view), [2])
        self.assertIsNone(pos)

    def test_numpy_path_matches_python_path(self):
        src = big_source(30000)
        fmts = [c.fmt for c in COLUMNS]
        for j in (1, 2, 4):
            for asc in (True, False):
                big, _ = compute_view(src, "", (j, asc), fmts)        # > SYNC_ROWS: numpy
                col = src.column(j)
                keyed = [col[int(i)] for i in big]
                present = [v for v in keyed if not (isinstance(v, float) and math.isnan(v))]
                expect = sorted(present, key=lambda v: v.lower() if isinstance(v, str) else v, reverse=not asc)
                self.assertEqual(present, expect)

    def test_tsv(self):
        text = rows_as_tsv([("a", 1.5), ("b", None)], [1, 0], None, [Column("n"), Column("v")])
        self.assertEqual(text, "n\tv\nb\t\na\t1.5\n")


class VirtualTableTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from semlab.ui.app import GIL_SWITCH_INTERVAL_S
        cls.src = big_source()
        cls._old_switch = sys.getswitchinterval()
        sys.setswitchinterval(GIL_SWITCH_INTERVAL_S)       # what the App runs with

    @classmethod
    def tearDownClass(cls):
        sys.setswitchinterval(cls._old_switch)

    def setUp(self):
        from tests.ui.helpers import background_root
        self.root = background_root("1000x700")
        self.jobs = JobManager(io_threads=2, cpu_processes=1)
        self.table = VirtualTable(self.root, COLUMNS, self.src, jobs=self.jobs)
        self.table.pack(fill="both", expand=True)
        self.root.update()

    def tearDown(self):
        self.jobs.shutdown(wait=True)
        self.root.destroy()

    def test_scrolling_a_million_rows(self):
        t = self.table
        self.assertEqual(t.view_len(), N)
        before = idle_lateness(self.root)
        rnd = random.Random(7)
        times = []
        for k in range(300):
            if k % 3 == 0:
                t.yview("moveto", rnd.random())
            elif k % 3 == 1:
                t.scroll_rows(rnd.choice((-3, 3, 30, -30)))
            else:
                t.yview("scroll", 1, "pages")
            times.append(t.repaint())
            self.root.update_idletasks()
        times.sort()
        p50, p95, mx = times[len(times) // 2], times[int(len(times) * 0.95)], times[-1]
        print("\n[VirtualTable 1,000,000 rows x 6 columns, %d visible rows] repaint p50=%.2f ms  "
              "p95=%.2f ms  max=%.2f ms" % (len(t._items), p50, p95, mx))
        t.set_top(N)
        t.repaint()
        self.assertEqual(t.top, N - t._full_rows())
        after = idle_lateness(self.root)
        check_budget(self, p95 < 16.0 and mx < 32.0, "repaint budget (p95 < 16 ms, max < 32 ms)", [before, after],
                     readings=[("ui.virtualtable_1m.repaint_p95", p95, 16.0),
                               ("ui.virtualtable_1m.repaint_max", mx, 32.0)])

    def test_sort_and_filter_a_million_rows_run_as_jobs_without_stalling(self):
        t = self.table
        before = idle_lateness(self.root)
        mon = StallMonitor(self.root.after, interval_ms=10, cancel=self.root.after_cancel)
        mon.start()

        def run_until(cond, timeout=60):
            end = time.monotonic() + timeout
            while time.monotonic() < end and not cond():
                self.jobs.poll(8)
                self.root.update()
                time.sleep(0.003)
            return cond()

        t0 = time.perf_counter()
        t.sort_by("v", ascending=False)
        self.assertEqual(t._busy_text, "Sorting...")          # old rows stay on screen meanwhile
        self.assertTrue(run_until(lambda: t._busy_text == ""))
        sort_s = time.perf_counter() - t0
        first = [self.src[t.view_row(i)][4] for i in range(5)]
        self.assertEqual(first, sorted(first, reverse=True))
        self.assertTrue(math.isnan(self.src[t.view_row(N - 1)][4]))
        t0 = time.perf_counter()
        t.set_filter("site_99")      # site_99, site_990..996
        self.assertTrue(run_until(lambda: t._busy_text == ""))
        filter_s = time.perf_counter() - t0
        mon.stop()
        rep = mon.report()
        print("\n[VirtualTable 1,000,000 rows] sort %.2f s, filter %.2f s (thread jobs); Tk thread meanwhile: %s"
              % (sort_s, filter_s, StallMonitor.format_report(rep)))
        self.assertTrue(all(self.src[t.view_row(i)][5].startswith("site_99") for i in range(t.view_len())))
        self.assertEqual(t.view_len(), sum(1 for i in range(N) if (i % 997) in (99, 990, 991, 992, 993, 994, 995, 996)))
        after = idle_lateness(self.root)
        check_budget(self, rep["p99_ms"] < 50.0 and rep["max_ms"] < 100.0,
                     "stall budget during sort and filter (p99 < 50 ms, max < 100 ms)", [before, after],
                     readings=[("ui.virtualtable_sort_filter.p99", rep["p99_ms"], 50.0),
                               ("ui.virtualtable_sort_filter.max", rep["max_ms"], 100.0)])

    def test_selection_keyboard_and_copy(self):
        t = self.table
        picked = []
        t.on_select = lambda: picked.append(t.selection())
        t._set_cursor(5, extend=False)
        self.assertEqual(t.selection(), [5])
        t._key_move(1, extend=True)
        t._key_move(1, extend=True)
        self.assertEqual(sorted(t.selection()), [5, 6, 7])
        t._set_cursor(10, extend=False, toggle=True)
        self.assertEqual(sorted(t.selection()), [5, 6, 7, 10])
        t._key_move("end", extend=False)
        self.assertEqual(t.current(), N - 1)
        self.assertGreaterEqual(N - 1, t.top)
        t._key_move("home", extend=False)
        self.assertEqual(t.top, 0)
        t.select([2, 3])
        copied = []
        t._to_clipboard = copied.append        # never touch the user's clipboard from a test
        t.copy_selection()                     # a 1,000,000-row view: copied in a thread job
        self.assertTrue(pump(self.jobs, lambda: copied, timeout=30))
        lines = copied[0].splitlines()
        self.assertEqual(lines[0].split("\t"), [c.title for c in COLUMNS])
        self.assertEqual([l.split("\t")[0] for l in lines[1:]], ["2", "3"])
        t.select_all()
        self.assertTrue(t.is_selected(123456))
        self.assertTrue(picked)

    def test_small_table_sorts_at_once_and_shows_empty_text(self):
        t = VirtualTable(self.root, [Column("a"), Column("b", anchor="e")], [("x", 2), ("y", 1)],
                         empty_text="Nothing here")
        t.pack()
        self.root.update()
        t.sort_by("b")
        self.assertEqual([t.view_row(i) for i in range(2)], [1, 0])
        t.set_filter("zzz")
        self.assertEqual(t.view_len(), 0)
        self.assertEqual(t.body.itemcget(t._msg_id, "text"), "No row matches the filter")
        t.set_rows([])
        t.set_filter("")
        self.assertEqual(t.body.itemcget(t._msg_id, "text"), "Nothing here")


if __name__ == "__main__":
    unittest.main()
