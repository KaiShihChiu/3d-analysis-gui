"""D-55 (W7-ui-layout-stable): a layout does not move when data comes in, and it is not crowded.

One App(test_mode=True) on qa's `by_dataset` fixture (six csv W01_LE ... W06_LE, a RECIPE and a TOOL column, a TEM
file of six wafers and one, W07_LE, that no csv holds) walks the states in order and records every tab at
1280x775 and 2048x1152 (the client, without the menu bar) at 120 dpi (the owner's 125 %; LayoutStable96 at 96):

    empty       no SEM data yet (the project open, nothing scanned)
    loaded      one csv, W01_LE (short wafer names)
    loading     right after the change to the collection, before its jobs end (each tab shown)
    collection  "All SEM csv": six csv, wafer names "LOT01 / W01_LE" (the longer names)
    rows        RECIPE = A with an alignment in use found on every row (the amber notice)
    no_row      TOOL = NOPE: no row kept (the tabs' error state: NoRowKept)
    run         after a model run (Model's results, the Experiments run)
    predict     Experiments' Predict page on the collection
    renamed     D-49: W01_LE given a short display name and W02_LE a very long one in the Registry's cell; every
                tab again (the names reach them without a reload; nothing widens with the long one)

layout_geometry.record gives each tab's boxes (root x, y, width, height) of the widgets it keeps; FIXED names the
panels, cards, rows of controls and tables of the brief's list. Asserted per tab and size: every FIXED box equal in
every state to the collection's; a table's column widths equal between empty, loaded and collection; no widget ends
outside its parent or the tab; no label without wraplength narrower than its text. A fold decided by the window's
size alone is the same in every state of a size and shows as a difference between sizes only.
"""
import gc
import os
import shutil
import sys
import tempfile
import time
import unittest

from tests.ui.layout_geometry import all_fixed_keys, diff, record

# what moves for another reason than the data, by (tab, state): the reason stands beside it
FOLD = ("cards.list", "cards.detail", "filter_row", "list_host", "table", "page_host", "pagebar", "notes_row")
EXCEPT = {
    # the run list folds on the Predict page, the user's page choice (experiments.py PREDICT_FOLD_HEIGHT)
    ("experiments", "predict_one"): FOLD,
    ("experiments", "predict"): FOLD,
    ("experiments", "renamed"): FOLD,          # still on the Predict page when the names are given
}
# D-49: the display names of the renamed state, a short one and one far longer than any room it is shown in
SHORT = "Line A"
LONG = ("Line wafer of the March split lot, second recipe trial with the new etch chemistry and the slower "
        "rework recipe")

CA = "500"
MAIN = "GLR_FSW_L0"
A = {"RECIPE": ["A"]}
NONE = {"TOOL": ["NOPE"]}
SIZES = ("1280x775", "2048x1152")
BASE = "collection"


class LayoutStable(unittest.TestCase):
    DPI = 120
    app = None
    rec = None

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        from tests.ui.fixtures import by_dataset
        cls._orig = tk.Misc.winfo_fpixels
        dpi, orig = float(cls.DPI), cls._orig
        tk.Misc.winfo_fpixels = lambda w, n: dpi if str(n) == "1i" else orig(w, n)
        cls.tmp = tempfile.mkdtemp(prefix="semlab-layout-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        data = os.path.join(cls.tmp, "data")
        by_dataset(data)              # generated once per process (E-503)
        from semlab.ui.app import App
        from semlab.ui.tabs import TAB_SPECS
        cls.tabs = ["app"] + [s.name for s in TAB_SPECS]
        cls.rec = {}
        cls.more = {}
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        assert app.wait_idle(60), "the project did not open"
        t0 = time.perf_counter()
        cls.walk("empty")
        reg = app.tab("registry")
        app.select_tab("registry")
        reg.test_action("add_folder", path=os.path.join(data, "sem"))
        assert app.wait_idle(180), "the scan did not finish"
        reg.test_action("add_folder", path=os.path.join(data, "tem"))
        assert app.wait_idle(180), "the scan did not finish"
        assert reg.test_action("create_tem_dataset", name="with_dataset.csv", dataset_name="tem_ds")
        assert app.wait_idle(120)
        app.set_context(sem_dataset="W01_LE", tem_dataset="tem_ds", carearea=CA)
        assert app.wait_idle(240)
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea=CA)
        cls.walk("loaded")
        cls.walk_loading()
        app.select_tab("alignment")
        cls.settle()
        a = app.tab("alignment")
        a.test_action("set_feature", name=MAIN)
        cls.settle()
        assert a.test_action("use_alignment", scope="Project", confirm=True), a.test_state()["message"]
        cls.settle()
        # test_9 (SmallWindow's of tests/ui/test_scope_rows until E-503): the head and W07_LE's row, in use for all
        cls.more["in_use"] = {"head": a.test_state()["status_head"],
                              "alone": [a._status_row_text(r) for r in a.status_rows
                                        if r["n_matched"] is None and r["n_tem"]]}
        app.scope.test_action("apply", where=A)
        cls.settle()
        cls.walk("rows")
        app.scope.test_action("apply", where=NONE)
        cls.settle()
        cls.walk("no_row")
        app.scope.test_action("apply", where={})
        cls.settle()
        m = app.tab("model")
        app.select_tab("model")
        cls.settle()
        m.test_action("set_level", level="STR")
        m.test_action("set_selection", method="none")
        m.test_action("pool_all")
        m.test_action("set_schemes", names=["LOWO"])
        cls.settle()
        assert m.test_action("run"), m.test_state()["message"]
        assert app.wait_idle(300), "the run did not finish"
        assert m.test_state()["runs"], m.test_state()["message"]
        cls.walk("run")
        e = app.tab("experiments")
        app.select_tab("experiments")
        cls.settle()
        assert e.test_action("predict")
        cls.settle()
        one = next(lab for v, lab in app.context_bar.options("sem_dataset") if str(lab) == "W01_LE")
        e.test_action("set_target", value=one)
        cls.settle()
        cls.walk("predict_one", tabs=["app", "experiments"])
        label = next(lab for v, lab in app.context_bar.options("sem_dataset") if str(lab).startswith("All SEM"))
        e.test_action("set_target", value=label)
        cls.settle()
        cls.walk("predict", tabs=["app", "experiments"])
        # D-49 (W7-ui-csv-label): one short and one very long display name, given through the Registry's cell; the
        # Experiments tab stays on its Predict page (all SEM csv), every tab is walked again
        app.select_tab("registry")
        cls.settle()
        for name, text in (("W01_LE", SHORT), ("W02_LE", LONG)):
            reg.test_action("set_kind", kind="all")
            assert reg.test_action("edit_label", name=name), name
            reg.test_action("type_label", text=text)
            reg.test_action("store_label")
            cls.settle()
            assert reg.display_names()[name] == text, (name, reg.test_state()["label_said"])
        cls.walk("renamed")
        sys.stderr.write("\n[layout %d dpi] states walked in %.0f s\n" % (cls.DPI, time.perf_counter() - t0))

    @classmethod
    def tearDownClass(cls):
        import tkinter as tk
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = None
        cls.rec = None
        tk.Misc.winfo_fpixels = cls._orig
        gc.collect()
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    # ------------------------------------------------------------------ walking
    @classmethod
    def settle(cls, wait=True):
        """helpers.settle: the charts' resize debounces run, then the App idle (no job, no event, no debounce).
        E-503: three fixed 0.12 s sleeps per settle were 55 s of this class. wait=False: the charts only."""
        from tests.ui.helpers import settle, wait_charts
        app = cls.app
        if wait:
            assert settle(app, rounds=1, timeout=300), "the application did not become idle"
            return
        wait_charts(app)
        wait_charts(app)

    @classmethod
    def size(cls, size):
        app = cls.app
        if app.root.winfo_geometry().split("+")[0] != size:
            app.root.geometry(size)
            cls.settle()
        assert "%dx%d" % (app.root.winfo_width(), app.root.winfo_height()) == size, app.root.winfo_geometry()

    @classmethod
    def walk(cls, state, tabs=None):
        app = cls.app
        # E-503: the size the window has first (one resize per state, not two: a resize lays all seven tabs out)
        now = app.root.winfo_geometry().split("+")[0]
        for size in (SIZES[::-1] if now == SIZES[1] else SIZES):
            cls.size(size)
            for name in tabs or cls.tabs:
                if name != "app":
                    app.select_tab(name)
                    cls.settle()
                cls.rec[(state, size, name)] = record(app, name)
                if size == SIZES[0]:
                    cls.read_small_window(state, name)

    @classmethod
    def read_small_window(cls, state, name):
        """W6-ui-after-scope points 1 and 2 at 1280x775 (qa's E-430), read on this tour (E-503): under RECIPE = A, with
        the amber notice, the Alignment charts and the notice; with no row kept, the note of Alignment and Features
        and the cards around it."""
        app, root = cls.app, cls.app.root
        if state == "rows" and name == "alignment":
            a = app.tab(name)

            def shown(k):
                s = getattr(a, k).shown
                return (s.what, tuple(s.size), s.title, "/".join(s.left_out) or "-")
            t = a.table
            r = cls.more[("rows", name)] = {
                "choices": (a.test_state()["notice"] or {}).get("choices"),
                "notice_shown": bool(a.notice_frame.winfo_ismapped()),
                "window": (root.winfo_width(), root.winfo_height()),
                "page": a.test_state()["chart_page"],
                "table_rows": round(t.body.winfo_height() / float(max(1, t.row_h)), 2),
                "plot": _plot_wh(a.diagram),
                "boxes": dict((k, _box(getattr(a, k), root)) for k in ("notice_frame", "table", "use_btn")),
                "shown": dict((k, shown(k)) for k in ("wmap", "diagram"))}
            # W7-ui-layout-rest: on the short tab "5 Fit" is the other page of the place it shares with "3 Positions"
            a.test_action("show_chart", page="fit")
            cls.settle()
            r["shown"]["fit"] = shown("fit")
            a.test_action("show_chart", page="positions")
            cls.settle()
        elif state == "no_row" and name in ("alignment", "features"):
            t = app.tab(name)
            host = "positions" if name == "alignment" else "chart"
            note = t._no_rows
            cls.more[("no_row", name)] = {
                "host": host, "note_shown": bool(note.winfo_ismapped()), "note": _box(note, root),
                "host_body": _box(t.cards[host].body, root),
                "cards": dict((k, _box(c, root)) for k, c in t.cards.items() if c.winfo_ismapped())}

    @classmethod
    def walk_loading(cls):
        """Each tab shown while the collection loads (recorded at the first update after the change), then
        loaded: the collection's state."""
        app = cls.app
        for size in SIZES:
            cls.size(size)
            for name in cls.tabs[1:]:
                app.select_tab(name)
                app.set_context(sem_dataset="W01_LE")
                cls.settle()
                app.set_context(sem_dataset="All SEM csv")
                app.root.update()
                busy = len(app.jobs.active_jobs())
                r = record(app, name)
                r["extra"]["jobs_running"] = busy
                cls.rec[("loading", size, name)] = r
                cls.rec[("loading", size, "app")] = record(app, "app")
                cls.settle()
                cls.rec[(BASE, size, name)] = record(app, name)
            cls.rec[(BASE, size, "app")] = record(app, "app")

    # ------------------------------------------------------------------ the assertions
    def states(self):
        order = ["empty", "loaded", "loading", BASE, "rows", "no_row", "run", "predict_one", "predict", "renamed"]
        return sorted(set(s for s, _z, _n in self.rec), key=order.index)

    def test_1_panels_cards_controls_and_tables_hold_still(self):
        """Each FIXED box against the collection's (or, for a widget the collection does not show, the first
        state's that shows it: the Predict page's). EXCEPT names what moves for another reason than the data."""
        bad = []
        for size in SIZES:
            for name in self.tabs:
                recs = [(s, self.rec[(s, size, name)]) for s in self.states() if (s, size, name) in self.rec]
                base = self.rec[(BASE, size, name)]
                for key in all_fixed_keys(name, [r for _s, r in recs]):
                    ref_state, ref = (BASE, base) if key in base["boxes"] else \
                        next((s, r) for s, r in recs if key in r["boxes"])
                    for state, r in recs:
                        if state == ref_state or key in EXCEPT.get((name, state), ()):
                            continue
                        if key not in base["boxes"] and key not in r["boxes"]:
                            continue            # shown only in some states (the Predict page's widgets)
                        d = diff(ref, r, [key])
                        if d:
                            bad.append("%s %s %s (against %s): %s" % (size, name, state, ref_state, d[0]))
        sys.stderr.write("\n[layout %d dpi] moved:\n  %s\n" % (self.DPI, "\n  ".join(bad) or "none"))
        self.assertEqual(bad, [], "%d tab states move (D-55):\n  %s" % (len(bad), "\n  ".join(bad)))

    def test_2_table_columns_keep_their_widths(self):
        bad = []
        for size in SIZES:
            for name in self.tabs:
                base = self.rec[(BASE, size, name)]["columns"]
                for state in ("empty", "loaded", "rows", "run", "renamed"):
                    r = self.rec.get((state, size, name))
                    if r is None:
                        continue
                    for k, w in r["columns"].items():
                        if k in base and base[k] != w:
                            bad.append("%s %s.%s %s: %s, %s: %s" % (size, name, k, state, w, BASE, base[k]))
        sys.stderr.write("\n[layout %d dpi] columns:\n  %s\n" % (self.DPI, "\n  ".join(bad) or "none"))
        self.assertEqual(bad, [], "\n  ".join(bad))

    def test_3_nothing_ends_outside_its_parent(self):
        bad = []
        for (state, size, name), r in sorted(self.rec.items()):
            for line in r["outside"]:
                bad.append("%s %s %s: %s" % (size, name, state, line))
        sys.stderr.write("\n[layout %d dpi] outside:\n  %s\n" % (self.DPI, "\n  ".join(bad) or "none"))
        self.assertEqual(bad, [], "\n  ".join(bad))

    def test_4_no_label_is_narrower_than_its_text(self):
        bad = []
        for (state, size, name), r in sorted(self.rec.items()):
            for line in r["cut"]:
                bad.append("%s %s %s: %s" % (size, name, state, line))
        sys.stderr.write("\n[layout %d dpi] cut:\n  %s\n" % (self.DPI, "\n  ".join(bad) or "none"))
        self.assertEqual(bad, [], "\n  ".join(bad))

    def test_5_reports_the_charts_and_rows(self):
        """Not an assertion of D-55: the chart sizes, the button rows and the scrolled widgets per state, for the
        reading of a failure (and "Too small" anywhere fails, R-74)."""
        lines, small = [], []
        for (state, size, name), r in sorted(self.rec.items()):
            ex = dict((k, v) for k, v in r["extra"].items() if not k.startswith("scrolled."))
            if ex:
                lines.append("%s %s %s: %s" % (size, name, state, ex))
            for k, v in ex.items():
                if k.startswith("plot.") and v[1] == "too small":
                    small.append("%s %s %s: %s %s" % (size, name, state, k, v))
        sys.stderr.write("\n[layout %d dpi] extras:\n  %s\n" % (self.DPI, "\n  ".join(lines)))
        self.assertEqual(small, [], "\n  ".join(small))


    def test_6_the_tem_line_moves_no_tab(self):
        """Item 13: the TEM line (what of the TEM found no SEM wafer, with Assign to csv... and Lot + Wafer id...)
        came as a row above the tabs and moved every tab one or two lines. Shown with a long text at both sizes:
        the bars and the tabs keep their boxes, the line stands whole in its room (cut, the whole in the tooltip)."""
        app = self.app
        words = {"text": "TEM tem_lw names lot LOT01, wafer W01, which is in 4 csv (W01_LE, W02_LE, W03_LE, W04_LE): "
                         "assign it to a csv, or set the collection to Lot + Wafer id", "several": True, "n_dies": 4}
        bad = []
        try:
            for size in SIZES:
                self.size(size)
                before = record(app, "app")
                app.tem_line.show(words, True)
                self.settle(wait=False)
                after = record(app, "app")
                keys = ["context_bar", "notebook", "tab_stack", "status_bar", "status_bar.indicator"]
                bad += ["%s %s" % (size, d) for d in diff(before, after, keys)]
                sys.stderr.write("\n[layout %d dpi] %s the TEM line shown moves: %s\n" % (
                    self.DPI, size, diff(before, after, keys) or "nothing"))
                line = after["boxes"].get("tem_line")
                slot = app.status_bar.slot
                sb = (slot.winfo_rootx() - app.root.winfo_rootx(), slot.winfo_rooty() - app.root.winfo_rooty(),
                      slot.winfo_width(), slot.winfo_height())
                sys.stderr.write("\n[layout %d dpi] %s TEM line %s in the slot %s, shown %r\n" % (
                    self.DPI, size, line, sb, app.tem_line.label.shown_text()))
                self.assertTrue(app.tem_line.page_state()["shown"])
                self.assertIsNotNone(line)
                self.assertTrue(line[0] >= sb[0] and line[0] + line[2] <= sb[0] + sb[2] + 1, (line, sb))
                for b in (app.tem_line.assign_btn, app.tem_line.wafer_by_btn):
                    self.assertGreaterEqual(b.winfo_width(), b.winfo_reqwidth() - 1, "a button is cut")
                self.assertEqual(app.tem_line.label.whole_text, words["text"])
                app.tem_line.clear()
                self.settle(wait=False)
        finally:
            app.tem_line.clear()
        self.assertEqual(bad, [], "\n".join(bad))

    def test_7_predict_wafers_table_shows_its_columns(self):
        """Blocker 4: the Predict page's wafer table had a minsize of 450 px for columns of 664, the last column cut
        while the map beside it had room; its columns fit its width at both sizes, on one csv and on six."""
        bad, seen = [], []
        for state in ("predict_one", "predict", "renamed"):
            for size in SIZES:
                fit = self.rec[(state, size, "experiments")]["extra"].get("fit.page.wafer_table")
                seen.append("%s %s %s" % (state, size, fit))
                if fit is None or fit[0] > fit[1]:
                    bad.append("%s %s: columns %s px in %s px" % (state, size, fit and fit[0], fit and fit[1]))
        sys.stderr.write("\n[layout %d dpi] predict wafer table (columns, width): %s\n" % (self.DPI, "; ".join(seen)))
        self.assertEqual(bad, [], "\n".join(bad))


    def test_8_the_display_names_are_shown_and_a_long_one_is_cut(self):
        """D-49: in the renamed state the top bar's wafers and the Predict page's wafers read the display names (no
        reload), and the long one is cut in its cell with the whole in the tooltip."""
        app = self.app
        wafers = [lab for v, lab in app.context_bar.options("wafer") if v is not None]
        self.assertIn(SHORT, wafers)
        self.assertIn(LONG, wafers)
        page = app.tab("experiments").page
        names = [row[0] for row in page.wafer_table.rows]
        self.assertIn(SHORT, names)
        self.assertIn(LONG, names)
        k = names.index(LONG)
        shown = page.wafer_table.cell_text(k, "wafer")
        self.assertTrue(shown.endswith("…") and len(shown) < len(LONG), shown)
        self.assertEqual(app.errors, [])


    def test_9_positions_draws_data_beside_the_notice(self):
        """W6-ui-after-scope point 1 (qa's E-430; SmallWindow of test_scope_rows until E-503): at 1280x775 under
        RECIPE = A with the amber "found on every row" notice in the Candidates card, "3 Positions" draws data (it read
        "Too small" at 120 dpi), as the die map and the fit do. Point 6: the six csv are counted; the TEM file's
        W07_LE, which no csv is, is named apart, and its row names it as the TEM file does."""
        iu = self.more["in_use"]
        self.assertIn("6 of 6 wafers with TEM ready at DIE level   1 TEM wafer in no csv here: W07_LE", iu["head"])
        self.assertEqual([(c[0], c[1]) for c in iu["alone"]], [("W07_LE", "(no csv)")], iu["alone"])
        r = self.more[("rows", "alignment")]
        sys.stderr.write("\n[small window] %d dpi, window %s, RECIPE = A with the notice: %s; page %s, candidates %.2f "
                         "rows, positions plot %s\n" % (self.DPI, r["window"], r["shown"], r["page"], r["table_rows"],
                                                         r["plot"]))
        self.assertEqual(r["choices"], ["Search again", "Keep it"])
        self.assertTrue(r["notice_shown"])
        self.assertEqual(r["window"], (1280, 775))
        for k, s in r["shown"].items():
            self.assertEqual(s[0], "data", "%s at 1280x775, %d dpi: %s at %s" % (k, self.DPI, s[0], s[1]))
        # W7-ui-layout-rest: the short size class folds "3 Positions" and "5 Fit" into pages of one place; the
        # positions' plot was about 80 x 60 px and the Candidates showed 2 rows; now 5 rows (the notice stands over
        # the card's foot) and a plot of at least 100 x 200 px
        self.assertEqual(r["page"], "positions")
        self.assertGreaterEqual(r["table_rows"], 5.0, r["table_rows"])
        self.assertTrue(r["plot"] and r["plot"][0] >= 100 and r["plot"][1] >= 200, r["plot"])
        b = r["boxes"]
        for k in ("table", "use_btn"):
            self.assertFalse(_cross(b["notice_frame"], b[k]), "the notice %s covers %s %s" % (b["notice_frame"], k, b[k]))

    def test_10_the_no_row_note_stays_in_one_card(self):
        """W6-ui-after-scope point 2: at 1280x775 the "no row" note of Alignment and Features stands inside one card
        and covers no other (it covered the Candidates card's left 82 px and its empty text)."""
        for name in ("alignment", "features"):
            r = self.more[("no_row", name)]
            sys.stderr.write("[small window] %d dpi, %s: note %s in %s %s\n" % (
                self.DPI, name, r["note"], r["host"], r["cards"].get(r["host"])))
            self.assertTrue(r["note_shown"], name)
            self.assertTrue(_inside(r["note"], r["host_body"]), "%s: note %s outside %s %s" % (
                name, r["note"], r["host"], r["host_body"]))
            for k, b in r["cards"].items():
                if k != r["host"]:
                    self.assertFalse(_cross(r["note"], b), "%s: the note %s covers the %s card %s" % (
                        name, r["note"], k, b))


def _plot_wh(chart):
    """The width and height of a chart's plot rectangle at its last render (its transform's), None without one."""
    tr = getattr(chart, "_tr", None)
    if tr is None:
        return None
    return (int(round(tr.x1 - tr.x0)), int(round(tr.y1 - tr.y0)))


def _box(w, root):
    x, y = w.winfo_rootx() - root.winfo_rootx(), w.winfo_rooty() - root.winfo_rooty()
    return (x, y, x + w.winfo_width(), y + w.winfo_height())


def _inside(a, b):
    return a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] <= b[3]


def _cross(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class LayoutStable96(LayoutStable):
    DPI = 96


PLACE_STATES = ("empty", "loading", "loaded", "pinned", "error", "proved", "long")
VIEW_STATES = ("pos_empty", "pos_loaded", "pos_feature", "pos_long")
PF_STATES = ("pf_empty", "pf_loading", "pf_loaded", "pf_proved", "pf_long")


class PlaceLayout(unittest.TestCase):
    """W8-ui-image-positions (D-55 on the new screen): the Images tab's Place page and its viewer with Positions on,
    on the `placed` fixture, at 1280x775 and 2048x1152, at 120 dpi (PlaceLayout96: 96). The Place page's states:
    empty (no csv), loading (the site's job running), loaded, pinned (ticks and the pin's words), error (a site that
    cannot be read), proved (stored, fitted, refined, scored and accepted), long (the csv's display name far longer
    than its room). The viewer's: Positions on with no image, with an image and its markers, coloured by a feature,
    and with the long name. Asserted per size: every FIXED images box the same in every state of its page; nothing
    outside its parent; no label narrower than its text; the image keeps a plot of a useful size at 1280x775 (not
    crowded); the csv plot folds into the side's pages by the window's size alone (FOLD_HEIGHT)."""
    DPI = 120
    app = None
    settle = classmethod(LayoutStable.settle.__func__)
    size = classmethod(LayoutStable.size.__func__)

    @classmethod
    def setUpClass(cls):
        import json
        import tkinter as tk
        from tests.ui.fixtures import ROOT
        cls._orig = tk.Misc.winfo_fpixels
        dpi, orig = float(cls.DPI), cls._orig
        tk.Misc.winfo_fpixels = lambda w, n: dpi if str(n) == "1i" else orig(w, n)
        cls.tmp = tempfile.mkdtemp(prefix="semlab-placelayout-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        data = os.path.join(cls.tmp, "placed")
        shutil.copytree(os.path.join(ROOT, "sample_data", "placed"), data)
        with open(os.path.join(ROOT, "sample_data", "truth.json")) as fh:
            truth = json.load(fh)["placed"]
        from semlab.ui.app import App
        cls.rec, cls.more = {}, {}
        cls.app = app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        assert app.wait_idle(60), "the project did not open"
        tab = cls.tab = app.tab("imgfeat")           # W11-ui-split: Place and Position features
        itab = cls.itab = app.tab("images")          # the viewer
        app.select_tab("imgfeat")
        cls.settle()
        tab.test_action("set_page", page="place")
        cls.walk_place("empty")
        cls.walk_posfeat("pf_empty")
        itab.test_action("positions", on=True)
        cls.walk_view("pos_empty")
        reg = app.tab("registry")
        reg.test_action("add_folder", path=data)
        assert app.wait_idle(240), "the scan did not finish"
        ds = app.ws.sem_datasets()
        ids = dict(zip(ds["name"], (int(x) for x in ds["id"])))
        for did in ds["id"]:
            app.ws.summarise_sem(int(did))
        app.select_tab("images")
        itab.test_action("reload")
        tab.test_action("reload")
        cls.settle()
        name = "LOT05_W02"
        f = app.ws.image_folders()
        folder = next(str(x) for x, d in zip(f["folder"], f["dataset_id"]) if d == d and d is not None
                      and int(d) == ids[name])
        itab.test_action("select_folders", folders=[folder])
        itab.test_action("set_channel", channel="internal")
        cls.settle()
        # the viewer with Positions on: a placement stored (the truth's), the image and its markers
        from semlab.data.placement import Placement
        t = truth["csv"][name]["careareas"]["LE500"]["placement"]
        k = float(t["px_per_unit"])
        app.ws.set_placement(ids[name], "LE500", Placement(k, k, float(t["turn_deg"]), t["flip"],
                                                            float(t["offset_px"][0]), float(t["offset_px"][1])))
        it = itab.items
        cls.pick = next(i for i in range(it["n"]) if it["site"][i] == 1 and it["channel"][i] == "internal")
        itab.test_action("pick", index=cls.pick)
        cls.walk_view("pos_loaded")
        app.state.set(feature="GLR_FSW_L0")
        cls.walk_view("pos_feature")
        app.ws.clear_placement(ids[name], "LE500")
        # the Place page: loading (right after it is shown), loaded, pinned, error, proved
        tp = [q[1:] for q in truth["csv"][name]["sites"]["1"]["positions_px"]]
        for size in SIZES:
            cls.size(size)
            app.select_tab("images")
            cls.settle()
            app.select_tab("imgfeat")
            tab.test_action("set_page", page="place")
            app.root.update()
            cls.rec[("loading", size)] = record(app, "imgfeat")
            cls.rec[("loading", size)]["extra"]["jobs_running"] = len(app.jobs.active_jobs())
            cls.settle()
        tab.act_place("set_carearea", ca="LE500")
        tab.act_place("set_site", site=1)
        cls.walk_place("loaded")
        tab.act_place("pick", row_px=float(tp[0][1]), col_px=float(tp[0][0]), index=0)
        cls.walk_place("pinned")
        tab.act_place("set_crop", value=5000)
        cls.walk_place("error")
        cls.more["error_words"] = tab.place.page_state()["words"]
        tab.act_place("set_crop", value=0)
        cls.settle()
        # the Position features page: loading (right after it is shown), loaded with no proof (refused, said)
        for size in SIZES:
            cls.size(size)
            app.select_tab("images")
            cls.settle()
            app.select_tab("imgfeat")
            tab.test_action("set_page", page="posfeat")
            app.root.update()
            cls.rec[("pf_loading", size)] = record(app, "imgfeat")
            cls.settle()
        cls.walk_posfeat("pf_loaded")
        tab.test_action("set_page", page="place")
        cls.settle()
        tab.act_place("pick", row_px=float(tp[0][1]), col_px=float(tp[0][0]), index=0)
        cls.settle()
        assert tab.act_place("use")
        cls.settle()
        assert tab.act_place("fit_sites")
        cls.settle()
        assert tab.act_place("use")
        cls.settle()
        assert tab.act_place("refine")
        cls.settle()
        assert tab.act_place("score")
        cls.settle()
        assert tab.act_place("accept")
        cls.walk_place("proved")
        cls.more["proved"] = dict((k, tab.place.page_state()[k]) for k in ("accepted", "proof_words", "score_words"))
        # the Position features page with ROIs kept, the features computed, both tables
        tab.test_action("set_page", page="posfeat")
        cls.settle()
        m = tab.posfeat.page_state()["mean"]
        assert m is not None, tab.posfeat.page_state()["mean_error"]
        ox, oy = m["origin"]
        w, h = m["size"]
        assert tab.act_posfeat("add_roi", name="core", box=(ox - 2, oy - 2, ox + 3, oy + 3))
        assert tab.act_posfeat("add_roi", name="background", box=(w - 4, h - 4, w - 1, h - 1))
        assert tab.act_posfeat("keep_rois")
        cls.settle()
        assert tab.act_posfeat("compute")
        cls.settle()
        cls.more["pf_proved"] = dict((k, tab.posfeat.page_state()[k]) for k in ("computed", "corr_rows", "kept_words"))
        cls.walk_posfeat("pf_proved")
        # D-49 / D-55: a display name far longer than its room, cut with the whole in a tip
        app.select_tab("registry")
        cls.settle()
        reg.test_action("set_kind", kind="all")
        assert reg.test_action("edit_label", name=name), name
        reg.test_action("type_label", text=LONG)
        reg.test_action("store_label")
        cls.settle()
        assert reg.display_names()[name] == LONG, reg.test_state()["label_said"]
        app.select_tab("imgfeat")
        cls.settle()
        cls.walk_place("long")
        cls.size(SIZES[0])           # the cut is read at 1280x775 (the walks end at either size)
        cls.settle()
        cls.more["long"] = (tab.place.csv_label.whole_text, tab.place.csv_label.shown_text())
        cls.walk_posfeat("pf_long")
        cls.size(SIZES[0])
        cls.settle()
        cls.more["pf_long"] = (tab.posfeat.csv_label.whole_text, tab.posfeat.csv_label.shown_text())
        cls.walk_view("pos_long")

    @classmethod
    def tearDownClass(cls):
        LayoutStable.tearDownClass.__func__(cls)

    @classmethod
    def walk_place(cls, state):
        app, tab = cls.app, cls.tab
        for size in (SIZES[::-1] if app.root.winfo_geometry().split("+")[0] == SIZES[1] else SIZES):
            cls.size(size)
            app.select_tab("imgfeat")
            tab.test_action("set_page", page="place")
            cls.settle()
            for pane in ("sites", "refine", "proof"):
                tab.act_place("side", page=pane)
                cls.settle(wait=False)
                cls.rec[(state + "." + pane, size)] = record(app, "imgfeat")
            tab.act_place("side", page="sites")
            cls.settle(wait=False)
            r = cls.rec[(state, size)] = record(app, "imgfeat")
            ps = tab.place.page_state()
            r["extra"]["place"] = {"short": ps["short"], "img_plot": _plot_wh(tab.place.img),
                                   "img": _box(tab.place.img, app.root), "words": ps["words"][:80]}

    @classmethod
    def walk_posfeat(cls, state):
        app, tab = cls.app, cls.tab
        for size in (SIZES[::-1] if app.root.winfo_geometry().split("+")[0] == SIZES[1] else SIZES):
            cls.size(size)
            app.select_tab("imgfeat")
            tab.test_action("set_page", page="posfeat")
            cls.settle()
            tab.act_posfeat("table", page="jump")
            cls.settle(wait=False)
            cls.rec[(state + ".jump", size)] = record(app, "imgfeat")
            tab.act_posfeat("table", page="corr")
            cls.settle(wait=False)
            r = cls.rec[(state, size)] = record(app, "imgfeat")
            r["extra"]["posfeat"] = {"mean_plot": _plot_wh(tab.posfeat.mean_view),
                                     "words": tab.posfeat.page_state()["kept_words"][:80]}

    @classmethod
    def walk_view(cls, state):
        app, tab = cls.app, cls.itab
        for size in (SIZES[::-1] if app.root.winfo_geometry().split("+")[0] == SIZES[1] else SIZES):
            cls.size(size)
            app.select_tab("images")
            tab.test_action("set_page", page="images")
            cls.settle()
            r = cls.rec[(state, size)] = record(app, "images")
            r["extra"]["view_plot"] = _plot_wh(tab.view)

    def _hold_still(self, states, prefix_ok, name="imgfeat"):
        bad = []
        for size in SIZES:
            recs = [(s, self.rec[(s, size)]) for s in states if (s, size) in self.rec]
            base_state, base = next((s, r) for s, r in recs if s.split(".")[0] in ("loaded", "pos_loaded",
                                                                                   "pf_loaded"))
            keys = [k for k in all_fixed_keys(name, [r for _s, r in recs]) if prefix_ok(k)]
            for state, r in recs:
                for key in keys:
                    if key not in base["boxes"] and key not in r["boxes"]:
                        continue
                    d = diff(base, r, [key])
                    if d:
                        bad.append("%s %s (against %s): %s" % (size, state, base_state, d[0]))
        return bad

    def test_1_the_place_page_holds_still(self):
        """Each of the side's pages (Sites, Refine, Proof: the user's choice) against itself in every state."""
        bad = []
        for pane in ("", ".refine", ".proof"):
            bad += self._hold_still([s + pane for s in PLACE_STATES],
                                    lambda k: k.startswith("place.") or k in ("main", "steps", "left"))
        sys.stderr.write("\n[place layout %d dpi] moved:\n  %s\n" % (self.DPI, "\n  ".join(bad) or "none"))
        self.assertEqual(bad, [], "\n  ".join(bad))

    def test_5_the_position_features_page_holds_still(self):
        """W8-ui-position-features part C: the page's regions in every state (empty, loading, refused, computed,
        long), with either table shown; the mean structure keeps a plot of a useful size at 1280x775."""
        bad = []
        for pane in ("", ".jump"):
            bad += self._hold_still([s + pane for s in PF_STATES if (s + pane, SIZES[0]) in self.rec],
                                    lambda k: k.startswith("posfeat.") or k in ("main", "steps"))
        sys.stderr.write("\n[place layout %d dpi] position features moved:\n  %s\n" % (
            self.DPI, "\n  ".join(bad) or "none"))
        self.assertEqual(bad, [], "\n  ".join(bad))
        k = self.DPI / 96.0
        for size in SIZES:
            mp = self.rec[("pf_proved", size)]["extra"]["posfeat"]["mean_plot"]
            self.assertIsNotNone(mp)
            self.assertGreaterEqual(mp[1], 120 * k * 0.9, (size, mp))
        self.assertIsNotNone(self.more["pf_proved"]["computed"], self.more["pf_proved"])
        self.assertGreater(self.more["pf_proved"]["corr_rows"], 0)
        whole, shown = self.more["pf_long"]
        self.assertIn(LONG, whole)
        self.assertNotEqual(whole, shown)       # cut, the whole in its tip
        sys.stderr.write("[place layout %d dpi] position features: %s\n" % (self.DPI, self.more["pf_proved"]))

    def test_2_the_viewer_with_positions_holds_still(self):
        bad = self._hold_still(VIEW_STATES, lambda k: not k.startswith("place.") and k != "grid_w", "images")
        sys.stderr.write("\n[place layout %d dpi] viewer moved:\n  %s\n" % (self.DPI, "\n  ".join(bad) or "none"))
        self.assertEqual(bad, [], "\n  ".join(bad))

    def test_3_nothing_outside_and_no_label_cut(self):
        bad = []
        for (state, size), r in sorted(self.rec.items()):
            bad += ["%s %s outside: %s" % (size, state, x) for x in r["outside"]]
            bad += ["%s %s cut: %s" % (size, state, x) for x in r["cut"]]
            bad += ["%s %s: %s reads Too small (R-74)" % (size, state, k) for k, v in r["extra"].items()
                    if k.startswith("plot.") and v[1] == "too small"]
        sys.stderr.write("\n[place layout %d dpi] outside or cut:\n  %s\n" % (self.DPI, "\n  ".join(bad) or "none"))
        self.assertEqual(bad, [], "\n  ".join(bad))

    def test_4_not_crowded_and_the_fold_is_the_windows(self):
        lines = []
        for size in SIZES:
            shorts = set()
            for state in PLACE_STATES:
                p = self.rec[(state, size)]["extra"].get("place")
                if p is None:
                    continue            # loading: recorded at the first update, no page state read
                shorts.add(p["short"])
                lines.append("%s %s: %s" % (size, state, p))
            self.assertEqual(len(shorts), 1, "the fold follows the data at %s: %s" % (size, shorts))
            img = self.rec[("loaded", size)]["extra"]["place"]["img_plot"]
            self.assertIsNotNone(img)
            # the image keeps a plot of 260 x 180 px at 100 % or more (not crowded at 1280x775)
            k = self.DPI / 96.0
            self.assertGreaterEqual(img[0], 260 * k * 0.9, (size, img))
            self.assertGreaterEqual(img[1], 180 * k * 0.9, (size, img))
        self.assertTrue(self.rec[("loaded", SIZES[0])]["extra"]["place"]["short"])
        self.assertFalse(self.rec[("loaded", SIZES[1])]["extra"]["place"]["short"])
        self.assertTrue(self.more["proved"]["accepted"], self.more["proved"])
        self.assertTrue(self.more["error_words"], "the error state says nothing")
        whole, shown = self.more["long"]
        self.assertIn(LONG, whole)
        self.assertNotEqual(whole, shown)       # cut, the whole in its tip
        sys.stderr.write("\n[place layout %d dpi]\n  %s\n  error: %s\n" % (
            self.DPI, "\n  ".join(lines), self.more["error_words"]))


class PlaceLayout96(PlaceLayout):
    DPI = 96


if __name__ == "__main__":
    unittest.main()
