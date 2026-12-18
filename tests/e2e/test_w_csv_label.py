"""Acceptance in the application window of B15 (a csv added to a collection is seen everywhere) and B16 (a csv's
display name, decision D-49) on the `by_dataset` fixture (W7-qa-csv-label), driven through the App test hook
(contracts.md section 4), cloaked (D-18).

What a tab shows is read from its widgets, not from its test_state: `words(widget)` walks every mapped widget under a
tab (canvas text items, which is what charts, legends, titles and the VirtualTables draw; Treeview rows; labels;
drop-downs with their lists; entries), so a name is "shown" when the window draws it. Structured fields are read
beside it where a cell's own column matters (R-218).

One App serves the module: `sem/` and `tem/` of the fixture registered, a collection "five" of W01_LE ... W05_LE
(W06_LE is left out for B15's Edit members), TEM dataset "tem_ds" from `tem/with_dataset.csv`, the project's
alignment by Align all on GLR_FSW_L0, one LOWO run (STR, every feature, no selection) and its Predict page on "five".
Under "Each csv" (D-45) a csv's wafer is named "LOT01 / W02_LE" by default.

A_DisplayNameTest (B16) runs before B_MembersTest (B15); each test sets back what it changed (display names cleared,
the collection's members as before) except the last, which adds a folder.
"""
import gc
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest

from tests.e2e import _support as S

CA = "500"
MAIN = "GLR_FSW_L0"
FIVE = "five"
NAMED = "W02_LE"                  # the csv B16 names
LABEL = "Etch split B"
ADDED = "W06_LE"                  # the csv B15 adds to "five" by Edit members
NEW = "W08_LE"                    # the csv B15 adds by Add folder (W06_LE's rows, WAFERID W08, in a folder of its own)
LONG = ("Etch split B of the March lot, second recipe trial with the slower rework and the new chemistry on the "
        "left half")
_APP = {}


def default_name(csv):
    """A csv's wafer as the window names it without a display name (Each csv: lot / csv name)."""
    return "LOT01 / %s" % csv


def setUpModule():
    S.need("semlab.ui.app", "App")
    S.need("semlab.ui.background", "capture", "mode_of", "is_background")
    S.need("semlab.ui.project", "wafer_label", "csv_label", "label_book_job")
    S.need("semlab.ui.widgets.titletip", "whole_title_at")
    root, truth = S.fixture("by_dataset")
    tmp = tempfile.mkdtemp(prefix="semlab-e2e-label-")
    old_home = os.environ.get("SEMLAB_HOME")
    os.environ["SEMLAB_HOME"] = os.path.join(tmp, "home")
    from semlab.ui import background as bg
    from semlab.ui.app import App
    app = App(workspace=os.path.join(tmp, "ws"), test_mode=True)
    _APP.update(app=app, root=root, truth=truth, tmp=tmp, old_home=old_home, bg=bg, times={},
                caps=os.environ.get("SEMLAB_E2E_CAPTURES", ""))
    wait(90, "open")
    _APP["mode"], _APP["in_background"] = bg.mode_of(app.root), bg.is_background(app.root)
    app.root.geometry("1280x775")             # the size only (D-18)
    reg = app.tab("registry")
    app.select_tab("registry")
    for sub in ("sem", "tem"):
        reg.test_action("add_folder", path=os.path.join(root, sub))
        wait(300, "scan " + sub)
    ids = {}
    for r in app.ws.sem_datasets().itertuples():
        ids[str(r.name)] = int(r.id)
    _APP["ids"] = ids
    five = [ids[n] for n in truth["csv_names"] if n != ADDED]
    assert len(five) == 5, ids
    assert reg.test_action("group_collection", name=FIVE, ids=five)
    wait(120, "group five")
    # TEM by the Dataset column, the guessed mapping
    d = reg.test_action("open_tem_dialog", name="with_dataset.csv")
    wait(60, "tem dialog")
    d.name_var.set("tem_ds")
    wait(30, "tem name")
    assert d.state()["ok"], d.state()
    reg.test_action("dialog_create")
    wait(120, "create tem_ds")
    app.set_context(sem_dataset=FIVE, carearea=CA, tem_dataset="tem_ds")
    wait(240, "context five")
    # the project's alignment
    app.select_tab("alignment")
    wait(240, "alignment tab")
    a = app.tab("alignment")
    if a.test_state().get("main_feature") != MAIN:
        a.test_action("set_main_feature", feature=MAIN)
        wait(240, "main feature")
    a.test_action("align_all")
    wait(300, "align all")
    a.test_action("use_pooled")
    wait(120, "use pooled")
    # one LOWO run
    app.select_tab("model")
    wait(240, "model tab")
    m = app.tab("model")
    m.test_action("set_level", level="STR")
    m.test_action("set_selection", method="none")
    m.test_action("pool_all")
    m.test_action("set_schemes", names=["LOWO"])
    wait(120, "model setup")
    st = m.test_state()
    assert m.test_action("run"), [x for x in st["readiness"] if not x["ok"]]
    wait(600, "run")
    runs = m.test_state()["runs"]
    assert runs, "no run was saved"
    _APP["exp"] = int(runs[0]["exp_id"])
    # its Predict page on "five"
    predict_on(app, FIVE)


def tearDownModule():
    app = _APP.get("app")
    if app is not None:
        app.close()
        app.jobs.shutdown(wait=True)
    gc.collect()
    old = _APP.get("old_home")
    if old is None:
        os.environ.pop("SEMLAB_HOME", None)
    else:
        os.environ["SEMLAB_HOME"] = old
    if _APP.get("tmp"):
        shutil.rmtree(_APP["tmp"], ignore_errors=True)
    print("\n  [csv label window %s, background %s] steps (s): %s" % (
        _APP.get("mode"), _APP.get("in_background"), json.dumps(_APP.get("times", {}))))
    _APP.clear()


def wait(timeout, what):
    t0 = time.perf_counter()
    ok = _APP["app"].wait_idle(timeout)
    _APP["times"][what] = round(time.perf_counter() - t0, 2)
    assert ok, "the application did not become idle after %s (%d s)" % (what, timeout)
    _APP["app"].root.update()


def say(text):
    print("\n  " + text, end="")


def shot(name):
    if not _APP.get("caps"):
        return
    os.makedirs(_APP["caps"], exist_ok=True)
    try:
        _APP["bg"].capture(_APP["app"].root).save(os.path.join(_APP["caps"], "csv_label_%s.png" % name))
    except Exception as e:  # noqa: BLE001 - a capture is for reading, no line depends on it
        sys.stderr.write("capture %s: %s\n" % (name, e))


def predict_on(app, target):
    """The LOWO run's Predict page in Experiments, predicting `target` (a collection's name or a context value)."""
    app.select_tab("experiments")
    wait(120, "experiments tab")
    e = app.tab("experiments")
    assert e.test_action("predict", exp_id=_APP["exp"])
    wait(600, "predict")
    p = e.test_state()["predict"]
    if not str(p["target_label"]).startswith(str(target)):
        e.test_action("set_target", value=next(lab for v, lab in app.context_bar.options("sem_dataset")
                                               if str(lab).startswith(str(target) + " (")))
        wait(600, "predict on %s" % target)
    return e


def words(widget):
    """Every text the window draws under `widget` that is mapped: canvas text items (charts, legends, titles,
    VirtualTable cells), Treeview rows (text and values), labels and buttons, drop-downs (the box and its list),
    entries and text boxes."""
    out, todo = [], [widget]
    while todo:
        w = todo.pop()
        try:
            if not (w.winfo_ismapped() and w.winfo_viewable()):
                continue
            todo.extend(w.winfo_children())
            cls = w.winfo_class()
        except Exception:  # noqa: BLE001 - a widget destroyed while walking
            continue
        try:
            if cls == "Canvas":
                for i in w.find_all():
                    if w.type(i) == "text" and w.itemcget(i, "state") != "hidden":
                        out.append(str(w.itemcget(i, "text")))
            elif cls == "Treeview":
                stack = list(w.get_children(""))
                while stack:
                    it = stack.pop()
                    out.append(str(w.item(it, "text")))
                    out.extend(str(v) for v in (w.item(it, "values") or ()))
                    stack.extend(w.get_children(it))
            elif cls == "TCombobox":
                out.append(str(w.get()))
                out.extend(str(v) for v in w.tk.splitlist(w.cget("values")))
            elif cls in ("Entry", "TEntry"):
                out.append(str(w.get()))
            elif cls == "Text":
                out.append(str(w.get("1.0", "end")))
            elif cls in ("Label", "TLabel", "Button", "TButton", "Checkbutton", "TCheckbutton", "Radiobutton",
                         "TRadiobutton"):
                out.append(str(w.cget("text")))
        except Exception:  # noqa: BLE001 - a widget with no such option
            continue
    return [s for s in out if s and s.strip()]


def as_text(obj):
    """A test hook's state as words to search: json with every key as text (the Experiments detail's data has tuple
    keys) and any other value by str (R-218)."""
    def keys(o):
        if isinstance(o, dict):
            return {str(k): keys(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [keys(v) for v in o]
        return o
    return json.dumps(keys(obj), default=str)


def having(ws, text):
    return [w for w in ws if text in w]


def charts_shown(widget):
    """Every semlab.plot chart under `widget` that is on screen in the window (mapped and viewable)."""
    from semlab.plot.core import Chart
    out, todo = [], [widget]
    while todo:
        w = todo.pop()
        try:
            kids = w.winfo_children()
        except Exception:  # noqa: BLE001
            continue
        todo.extend(kids)
        if isinstance(w, Chart):
            try:
                if w.winfo_ismapped() and w.winfo_viewable() and w.winfo_width() > 1:
                    out.append(w)
            except Exception:  # noqa: BLE001
                pass
    return out


class _Reads(object):
    """Counts the SEM row reads of the workspace (the calls D-48's E28 counts) while entered, from any thread."""
    NAMES = ("load_sem_collection", "load_sem_dataset", "load_sem_member", "collection_facts", "collection_plan",
             "collection_die_rows")

    def __init__(self, ws):
        self.ws, self.n = ws, {}

    def __enter__(self):
        for name in self.NAMES:
            fn = getattr(self.ws, name, None)
            if fn is None:
                continue

            def counted(*a, _fn=fn, _name=name, **kw):
                self.n[_name] = self.n.get(_name, 0) + 1
                return _fn(*a, **kw)
            setattr(self.ws, name, counted)
        return self

    def __exit__(self, *exc):
        for name in self.NAMES:
            self.ws.__dict__.pop(name, None)
        return False


class _Base(unittest.TestCase):
    maxDiff = 4000

    @property
    def app(self):
        return _APP["app"]

    def reg(self):
        return self.app.tab("registry")

    def context(self, **kw):
        self.app.set_context(**kw)
        wait(240, "context %s" % sorted(kw))

    def label(self, csv, text):
        """The Registry's path: the Display name cell of `csv` opened, `text` typed, Enter. The tab is left shown."""
        app = self.app
        app.select_tab("registry")
        wait(60, "registry")
        reg = self.reg()
        reg.test_action("set_kind", kind="all")
        reg.test_action("set_filter", text="")
        wait(30, "files")
        self.assertTrue(reg.test_action("edit_label", name=csv), "the Display name cell of %s did not open" % csv)
        self.assertEqual(reg.test_state()["label_edit"], csv)
        reg.test_action("type_label", text=text)
        reg.test_action("store_label")
        wait(60, "store label %s" % csv)
        return reg

    def stored_label(self, csv):
        t = self.app.ws.sem_datasets().set_index("name")
        return str(t.loc[csv, "label"] or "")

    def visit(self, model_pages=("result", "residuals")):
        """Each tab that names csv or wafers, shown in turn: {place: [words]}; the Model tab once per results page
        and the Experiments tab on its Predict page (with its Files page too)."""
        app, out = self.app, {}
        out["top bar"] = words(app.context_bar)
        app.select_tab("registry")
        wait(60, "registry")
        out["registry"] = words(self.reg().frame)
        app.select_tab("features")
        wait(240, "features")
        f = app.tab("features")
        if f.test_state()["current"] != MAIN:
            f.test_action("set_feature", name=MAIN)
        if f.test_state()["view"] != "map":
            f.test_action("set_view", view="map")
        wait(240, "features map")
        out["features"] = words(f.frame)
        out["features multiples"] = list(f.test_state()["multiples"])
        app.select_tab("alignment")
        wait(240, "alignment")
        a = app.tab("alignment")
        out["alignment"] = words(a.frame)
        out["alignment status"] = [list(a.status_table.rows[i][:2]) for i in range(len(a.status_table.rows))]
        app.select_tab("model")
        wait(240, "model")
        m = app.tab("model")
        st = m.test_state()
        out["model training dies"] = [(d["wafer"], d["values"][0] if d["values"] else "") for d in st["training_dies"]]
        out["model"] = words(m.frame)
        # the parity plot's groups (its legend; at 1280x775 the legend folds to "one colour each wafer" and the
        # hover names the group, walk5): the runs the tab holds
        out["model parity groups"] = sorted(set(g for run in m.runs for g in run["view"]["parity"]["groups"]))
        for page in model_pages:
            if st["runs"]:
                m.test_action("set_page", page=page)
                wait(120, "model %s" % page)
            out["model " + page] = words(m.frame)
        app.select_tab("experiments")
        wait(240, "experiments")
        e = app.tab("experiments")
        p = e.test_state()["predict"]
        out["predict"] = words(e.frame)
        out["predict state"] = {"target_label": p["target_label"], "files": [x["name"] for x in p["files"]],
                                "files_rows": [r[0] for r in p["files_rows"]], "map_title": p["map_title"],
                                "wafers": [tuple(w["wafer"]) for w in p["wafers"]]}
        if e.page is not None:
            out["predict wafer rows"] = [e.page.wafer_table.rows[i][0] for i in range(len(e.page.wafer_table.rows))]
            out["predict csv list"] = list(e.page.csv_cb.tk.splitlist(e.page.csv_cb.cget("values")))
        return out


class A_DisplayNameTest(_Base):
    """B16 (D-49): a display name given in the Registry names the csv in every chart, legend, table and drop-down,
    without a restart; two csv may not share one; a long one is cut with the whole in a tip and moves no layout;
    clearing it brings the own name back."""

    def test_B16_1_a_name_is_what_every_place_shows(self):
        app = self.app
        self.context(sem_dataset=FIVE, carearea=CA, tem_dataset="tem_ds", wafer="All wafers")
        before = self.visit()
        shown_before = {k: having(v, default_name(NAMED)) for k, v in before.items() if isinstance(v, list)}
        say("B16 before: %s" % {k: len(v) for k, v in shown_before.items()})
        # the places a wafer is named name it by default before
        for place in ("top bar", "features", "alignment", "model parity groups", "model residuals", "predict"):
            self.assertTrue(shown_before[place], "%s does not name %s before: %s" % (
                place, default_name(NAMED), before[place][:40]))
        with _Reads(app.ws) as reads:
            reg = self.label(NAMED, "  %s  " % LABEL)
            st = reg.test_state()
            self.assertIsNone(st["label_edit"], st["label_said"])
            self.assertEqual(reg.display_names()[NAMED], LABEL)
            self.assertEqual(self.stored_label(NAMED), LABEL)
            after = self.visit()
        shot("b16_named")
        say("B16 row reads while naming and showing every tab: %s" % reads.n)
        self.assertEqual(reads.n, {}, "a display name read SEM rows again")
        # nowhere the default name of the wafer any more; the display name in every place that named it
        stale = {k: having(v, default_name(NAMED)) for k, v in after.items() if isinstance(v, list)}
        stale = {k: v for k, v in stale.items() if v}
        named = {k: len(having(v, LABEL)) for k, v in after.items() if isinstance(v, list)}
        say("B16 after: display name shown %s" % named)
        self.assertEqual(stale, {}, "the default name is still shown")
        for place in ("top bar", "registry", "features", "alignment", "model parity groups", "model residuals",
                      "predict"):
            self.assertTrue(named[place], "%s does not show %r: %s" % (place, LABEL, after[place][:60]))
        # the structured places: top bar list, maps, status (wafer and csv columns), training dies (wafer and csv),
        # Predict's wafers, Files and csv list (the csv column of each shows the display name, not the own name)
        wl = dict((v, lab) for v, lab in app.context_bar.options("wafer") if v is not None)
        self.assertEqual(wl[("LOT01", NAMED)], LABEL)
        self.assertTrue(any(t.startswith(LABEL) for t in after["features multiples"]), after["features multiples"])
        row = [r for r in after["alignment status"] if r[0] == LABEL]
        self.assertEqual(row, [[LABEL, LABEL]], after["alignment status"])
        self.assertIn((LABEL, LABEL), after["model training dies"])
        self.assertIn(LABEL, after["predict wafer rows"])
        self.assertIn(LABEL, after["predict state"]["files_rows"])
        self.assertIn(LABEL, after["predict csv list"])
        self.assertNotIn(NAMED, after["predict state"]["files_rows"] + after["predict csv list"])
        # the files and the output keep the own name (display only)
        self.assertIn(NAMED, after["predict state"]["files"])
        # the run's record: its details say the own name with the display name beside it
        e = app.tab("experiments")
        e.test_action("set_page", page="data")
        wait(120, "data page")
        data = as_text(e.test_state()["detail_data"])
        e.test_action("set_page", page="predict")
        wait(120, "predict page")
        say("B16 record: %s" % re.findall(r"[^\"]*shown as[^\"]*", data)[:2])
        self.assertIn("%s (shown as %s)" % (NAMED, LABEL), data)
        self.assertEqual(app.errors, [])

    def test_B16_2_two_csv_may_not_share_a_display_name(self):
        if self.stored_label(NAMED) != LABEL:
            self.label(NAMED, LABEL)
        other = "W03_LE"
        for typed, names in (("etch  SPLIT b", NAMED), ("w01_le", "W01_LE")):
            reg = self.label(other, typed)
            st = reg.test_state()
            say("B16 %r on %s: said %r" % (typed, other, st["label_said"]))
            self.assertEqual(st["label_edit"], other, "the cell closed on a refused name")
            self.assertIn(names, st["label_said"])
            self.assertTrue(reg.label_note.winfo_ismapped())
            # said in the window beside the cell (one line, cut with "…" when longer: its start is drawn)
            self.assertTrue(having(words(reg.frame), st["label_said"][:60]), st["label_said"])
            reg.test_action("cancel_label")
            wait(30, "cancel")
            self.assertIsNone(reg.test_state()["label_edit"])
            self.assertFalse(reg.label_note.winfo_ismapped())
            self.assertEqual(self.stored_label(other), "")
            self.assertEqual(reg.display_names()[other], "")
        self.assertEqual(self.stored_label(NAMED), LABEL)
        self.assertEqual(self.app.errors, [])

    def test_B16_3_a_long_name_is_cut_with_the_whole_in_a_tip_and_moves_no_layout(self):
        from semlab.ui.widgets.titletip import whole_title_at
        app = self.app
        self.context(sem_dataset=FIVE, carearea=CA, tem_dataset="tem_ds", wafer="All wafers")
        if self.stored_label(NAMED) != LABEL:
            self.label(NAMED, LABEL)
        try:
            for size in ((1280, 775), (2048, 1152)):
                app.root.geometry("%dx%d" % size)            # the size only (D-18)
                wait(120, "resize %dx%d" % size)
                self.label(NAMED, LABEL)                     # a short name, then the long one at this size
                lay0 = self.layout()
                self.label(NAMED, LONG)
                self.assertEqual(self.stored_label(NAMED), LONG)
                lay1 = self.layout()
                shot("b16_long_%dx%d" % size)
                moved = dict((k, (lay0[k], lay1[k])) for k in lay0 if lay0[k] != lay1[k])
                say("B16 long name at %dx%d: %d sizes compared, moved %s" % (size[0], size[1], len(lay0), moved))
                self.assertEqual(moved, {}, "the long display name moved the layout")
                # cut where it is drawn, the whole in a tip
                reg = self.reg()
                app.select_tab("registry")
                wait(60, "registry")
                self.assertEqual(reg.display_names()[NAMED], LONG)
                drawn = words(reg.frame)
                self.assertNotIn(LONG, drawn)                      # the Files cell is cut ...
                self.assertTrue(having(drawn, LONG[:12]), drawn[:40])
                app.select_tab("features")
                wait(240, "features")
                f = app.tab("features")
                maps = [c for c in f.multi_pool.get("map", [])[:f.multi_n["map"]] if whole_title_at(c)]
                self.assertTrue(maps, f.test_state()["multiples"])
                tip = whole_title_at(maps[0])
                self.assertEqual(maps[0].shown.title, "cut")
                self.assertTrue(tip.startswith(LONG) and "csv %s" % NAMED in tip, tip)
                app.select_tab("model")
                wait(240, "model")
                td = [d for d in app.tab("model").test_state()["training_dies"] if d["wafer"] == LONG]
                self.assertEqual(len(td), 1)
                self.assertTrue(td[0]["shown"] != LONG and td[0]["shown"].endswith("…"), td[0]["shown"])
                app.select_tab("alignment")
                wait(240, "alignment")
                drawn = words(app.tab("alignment").frame)
                self.assertNotIn(LONG, drawn)
                self.assertTrue(having(drawn, LONG[:12]), drawn[:40])
                # the top bar: the wafer picked by its long name is shown cut, the whole and the csv in the tip
                bar = app.context_bar
                w0 = (bar.winfo_reqwidth(), bar.two_rows())
                self.context(wafer=LONG)
                shown = bar.combobox("wafer").get()
                tip = bar.value_tip("wafer")
                say("B16 top bar at %dx%d: box %r, tip %r" % (size[0], size[1], shown, tip))
                self.assertTrue(shown.endswith("…") and len(shown) < len(LONG), shown)
                self.assertEqual(bar.value_label("wafer"), LONG)
                self.assertTrue(tip and tip.startswith(LONG) and NAMED in tip, tip)
                self.assertEqual((bar.winfo_reqwidth(), bar.two_rows()), w0)
                self.context(wafer="All wafers")
        finally:
            self.label(NAMED, LABEL)
            app.root.geometry("1280x775")
            wait(120, "resize back")
        self.assertEqual(app.errors, [])

    def layout(self):
        """{what: size}: the top bar, each chart shown and each table's columns of Features, Alignment, Model and
        Experiments (Predict), and the Registry's Files columns."""
        app, out = self.app, {}
        bar = app.context_bar
        out["top bar"] = (bar.winfo_reqwidth(), bar.winfo_height(), bar.two_rows())
        reg = self.reg()
        app.select_tab("registry")
        wait(60, "registry")
        out["registry files columns"] = tuple(c.width for c in reg.table.columns)
        for tab in ("features", "alignment", "model", "experiments"):
            app.select_tab(tab)
            wait(240, tab)
            t = app.tab(tab)
            for k, c in enumerate(sorted(charts_shown(t.frame), key=lambda c: (c.winfo_rooty(), c.winfo_rootx()))):
                out["%s chart %d" % (tab, k)] = (c.winfo_width(), c.winfo_height())
            if tab == "alignment":
                out["alignment status columns"] = tuple(c.width for c in t.status_table.columns)
            if tab == "model":
                tr = t.train_tree
                out["model training columns"] = tuple(tr.column(c, "width") for c in ("#0",) + tuple(tr["columns"]))
            if tab == "experiments" and t.page is not None:
                out["predict wafer columns"] = tuple(c.width for c in t.page.wafer_table.columns)
                out["predict files columns"] = tuple(c.width for c in t.page.files_table.columns)
        return out

    def test_B16_4_clearing_brings_the_own_name_back(self):
        app = self.app
        self.context(sem_dataset=FIVE, carearea=CA, tem_dataset="tem_ds", wafer="All wafers")
        if self.stored_label(NAMED) != LABEL:
            self.label(NAMED, LABEL)
        reg = self.label(NAMED, "   ")
        self.assertEqual(reg.display_names()[NAMED], "")
        self.assertEqual(self.stored_label(NAMED), "")
        after = self.visit()
        left = {k: having(v, LABEL) for k, v in after.items() if isinstance(v, list)}
        left = {k: v for k, v in left.items() if v}
        back = {k: len(having(v, default_name(NAMED))) for k, v in after.items() if isinstance(v, list)}
        say("B16 cleared: default name shown %s" % back)
        self.assertEqual(left, {}, "the display name is still shown after it was cleared")
        for place in ("top bar", "features", "alignment", "model parity groups", "model residuals", "predict"):
            self.assertTrue(back[place], "%s does not name %s again" % (place, default_name(NAMED)))
        row = [r for r in after["alignment status"] if r[0] == default_name(NAMED)]
        self.assertEqual(row, [[default_name(NAMED), NAMED]], after["alignment status"])
        self.assertIn(NAMED, after["predict state"]["files_rows"])
        self.assertEqual(app.errors, [])


class B_MembersTest(_Base):
    """B15: a csv added to a collection by Edit members (or to All SEM csv by Add folder) is seen in every tab without
    a restart; a tab built before the add is brought up to date when it is shown; removing it brings every tab
    back."""

    def names_in(self, seen, csv):
        """{place: how many words name `csv`'s wafer} over the places of `visit`."""
        return dict((k, len(having(v, default_name(csv)))) for k, v in seen.items() if isinstance(v, list))

    def test_B15_1_edit_members_adds_a_csv_every_tab_shows(self):
        app, reg, ids = self.app, self.reg(), _APP["ids"]
        truth = _APP["truth"]
        five = [ids[n] for n in truth["csv_names"] if n != ADDED]
        six = [ids[n] for n in truth["csv_names"]]
        self.context(sem_dataset=FIVE, carearea=CA, tem_dataset="tem_ds", wafer="All wafers")
        before = self.visit(model_pages=("result",))           # every tab built and showing "five"
        self.assertEqual({k: v for k, v in self.names_in(before, ADDED).items() if v}, {})
        try:
            app.select_tab("registry")
            wait(60, "registry")
            self.assertTrue(reg.test_action("set_collection_members", name=FIVE, ids=six))
            wait(240, "edit members")
            c = next(c for c in reg.test_state()["collections"] if c["name"] == FIVE)
            say("B15 Edit members: %s, %s wafers; said %r" % (c["members"], c["n_wafers"], reg.test_state()["message"]))
            self.assertIn(ADDED, c["members"])
            self.assertEqual(c["n_wafers"], 6)
            # the top bar, while the Registry is shown
            bar = app.context_bar
            wl = [v for v, _l in bar.options("wafer") if v is not None]
            self.assertIn(("LOT01", ADDED), wl)
            self.assertTrue(bar.value_label("sem_dataset").startswith("%s (6 wafers)" % FIVE),
                            bar.value_label("sem_dataset"))
            # every other tab was built before the add: each brought up to date when shown
            after = self.visit(model_pages=("result",))
            shot("b15_added")
            seen = self.names_in(after, ADDED)
            say("B15 after Edit members, %s named in: %s" % (ADDED, seen))
            self.assertIn(", ".join(c["members"]), after["registry"])      # the Collections card's Members cell
            for place in ("top bar", "features", "alignment"):
                self.assertTrue(seen[place], "%s does not show %s: %s" % (place, ADDED, after[place][:60]))
            self.assertTrue(any(t.startswith(default_name(ADDED)) for t in after["features multiples"]),
                            after["features multiples"])
            self.assertIn([default_name(ADDED), ADDED], after["alignment status"])
            self.assertIn((default_name(ADDED), ADDED), after["model training dies"])
            m = app.tab("model").test_state()
            say("B15 Model readiness: %s; training: %r" % ([(x["text"], x["ok"]) for x in m["readiness"]],
                                                            m["training_text"]))
            self.assertTrue(m["ready"], m["readiness"])
            # Predict: predicting again holds the added csv (the target's words: test_B15_4)
            p = after["predict state"]
            say("B15 Predict held: target %r, files %s" % (p["target_label"], p["files"]))
            e = predict_on(app, FIVE)
            p = e.test_state()["predict"]
            say("B15 Predict again: files %s" % [x["name"] for x in p["files"]])
            self.assertIn(ADDED, [x["name"] for x in p["files"]])
            self.assertIn(("LOT01", ADDED), [tuple(w["wafer"]) for w in p["wafers"]])
            self.assertTrue(having(words(e.frame), default_name(ADDED)))
            # Compare (Model, level Compare), where it applies: the same training wafers
            mt = app.tab("model")
            app.select_tab("model")
            refused = mt.test_state()["level_refusals"].get("Compare", "")
            if not refused:
                mt.test_action("set_level", level="Compare")
                wait(240, "level compare")
                tw = [d["wafer"] for d in mt.test_state()["training_dies"]]
                say("B15 Model Compare training wafers: %s" % tw)
                self.assertIn(default_name(ADDED), tw)
                mt.test_action("set_level", level="STR")
                wait(240, "level str")
            else:
                say("B15 Model Compare refused here: %r" % refused)
        finally:
            app.select_tab("registry")
            wait(60, "registry")
            reg.test_action("set_collection_members", name=FIVE, ids=five)
            wait(240, "members back")
        # removed again: every tab back
        back = self.visit(model_pages=("result",))
        left = {k: v for k, v in self.names_in(back, ADDED).items() if v}
        say("B15 removed again, %s still named in: %s" % (ADDED, left))
        # the Predict page keeps the result of its last Predict (made on six csv) until Predict is pressed again
        self.assertEqual(dict((k, v) for k, v in left.items() if not k.startswith("predict")), {})
        e = predict_on(app, FIVE)
        files = [x["name"] for x in e.test_state()["predict"]["files"]]
        say("B15 Predict again after the removal: files %s" % files)
        self.assertNotIn(ADDED, files)
        self.assertFalse(having(words(e.frame), default_name(ADDED)))
        self.assertEqual(next(c for c in reg.test_state()["collections"] if c["name"] == FIVE)["n_wafers"], 5)
        self.assertNotIn(("LOT01", ADDED), [v for v, _l in app.context_bar.options("wafer")])
        self.assertEqual(app.errors, [])

    def add_folder(self):
        """Add folder on a folder holding W08_LE.csv (W06_LE's rows as wafer W08), with "All SEM csv" open in
        the top bar and every tab built before. Returns the number of wafers of All SEM csv before; once only."""
        app, reg = self.app, self.reg()
        if NEW in self.app.ws.sem_datasets()["name"].astype(str).tolist():
            return _APP["n_all_before"]
        folder = os.path.join(_APP["tmp"], "added")
        os.makedirs(folder, exist_ok=True)
        # W06_LE's rows as another wafer: its WAFERID cell W08 (the bytes differ; under Each csv the wafer is the csv)
        with open(os.path.join(_APP["root"], "sem", ADDED + ".csv"), encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(folder, NEW + ".csv"), "w", encoding="utf-8", newline="") as f:
            f.write(text.replace("\nLOT01,W01,", "\nLOT01,W08,"))
        self.context(sem_dataset="All SEM csv", carearea=CA, tem_dataset="tem_ds", wafer="All wafers")
        n0 = len([v for v, _l in app.context_bar.options("wafer") if v is not None])
        before = self.visit(model_pages=("result",))
        self.assertEqual({k: v for k, v in self.names_in(before, NEW).items() if v}, {})
        app.select_tab("registry")
        wait(60, "registry")
        reg.test_action("add_folder", path=folder)
        wait(300, "scan added")
        _APP["n_all_before"] = n0
        return n0

    def test_B15_2_add_folder_puts_a_csv_in_all_sem_csv(self):
        """The Registry, the top bar and the Alignment status take the csv of a folder added (Features and Model:
        test_B15_3)."""
        app, reg = self.app, self.reg()
        n0 = self.add_folder()
        allc = next(c for c in reg.test_state()["collections"] if c["builtin"])
        say("B15 Add folder: All SEM csv holds %d csv, %s wafers" % (len(allc["members"]), allc["n_wafers"]))
        self.assertIn(NEW, allc["members"])
        self.assertEqual(allc["n_wafers"], n0 + 1)
        bar = app.context_bar
        wl = [v for v, _l in bar.options("wafer") if v is not None]
        self.assertIn(("LOT01", NEW), wl)
        self.assertEqual(len(wl), n0 + 1)
        self.assertTrue(bar.value_label("sem_dataset").startswith("All SEM csv (%d wafers)" % (n0 + 1)),
                        bar.value_label("sem_dataset"))
        after = self.visit(model_pages=())
        shot("b15_folder")
        seen = self.names_in(after, NEW)
        say("B15 after Add folder, %s named in: %s" % (NEW, seen))
        self.assertIn(NEW + ".csv", after["registry"])                  # the Files table
        self.assertTrue(having(after["registry"], "every SEM csv (%d)" % (n0 + 1)), after["registry"][:40])
        self.assertTrue(seen["top bar"])
        self.assertIn([default_name(NEW), NEW], after["alignment status"])
        self.assertEqual(app.errors, [])

    def test_B15_3_add_folder_the_features_maps_and_training_dies_take_the_csv(self):
        """After Add folder the Features maps and the Model's Training dies of "All SEM csv" list the added csv
        without a restart: when the tabs built before are shown, and again after another SEM data and All SEM csv
        are picked (the window's table cache drops every collection's table on the data-changed announcement,
        E-516)."""
        app = self.app
        n0 = self.add_folder()
        self.context(sem_dataset="All SEM csv", carearea=CA, tem_dataset="tem_ds", wafer="All wafers")
        after = self.visit(model_pages=())
        maps = list(after["features multiples"])
        dies = [w for w, _c in after["model training dies"]]
        say("B15 Add folder: features maps %s; training dies %s" % (maps, dies))
        self.context(sem_dataset=FIVE)                    # the SEM data picked again
        self.context(sem_dataset="All SEM csv", wafer="All wafers")
        again = self.visit(model_pages=())
        maps2, dies2 = list(again["features multiples"]), [w for w, _c in again["model training dies"]]
        say("B15 Add folder, All SEM csv picked again: features maps %s; training dies %s" % (maps2, dies2))
        for seen_maps, seen_dies in ((maps, dies), (maps2, dies2)):
            self.assertTrue(any(t.startswith(default_name(NEW)) for t in seen_maps), seen_maps)
            self.assertIn(default_name(NEW), seen_dies)
            # every csv of All SEM csv, the added one with them (n0 + 1 wafers, one csv each)
            self.assertEqual(len(set(seen_dies)), n0 + 1, seen_dies)
        self.assertTrue(having(after["features"], default_name(NEW)), after["features"][:60])
        self.assertEqual(app.errors, [])

    def predict_page_walk(self, tab):
        """Edit members adds W06_LE to "five" while `tab`'s Predict page holds a result of "five" (5 csv); the tab
        is then shown. Returns {when: what the page showed} for "before", "added" and "back" and the number of
        predictions the page started by itself (the members are set back in any case)."""
        app, reg, ids = self.app, self.reg(), _APP["ids"]
        truth = _APP["truth"]
        five = [ids[n] for n in truth["csv_names"] if n != ADDED]
        six = [ids[n] for n in truth["csv_names"]]
        t = app.tab(tab)
        page = t.page if tab == "experiments" else t.predict_page
        out, started = {}, []
        own = page.act_predict

        def counted(*a, **kw):
            started.append(1)
            return own(*a, **kw)

        def seen(when):
            app.select_tab(tab)
            wait(240, tab)
            p = page.page_state()
            out[when] = {"target_label": p["target_label"], "note": p["members_note"],
                         "list": list(page.target_cb.tk.splitlist(page.target_cb.cget("values"))),
                         "files": [x["name"] for x in p["files"]], "result": id(page.result),
                         "drawn": words(t.frame), "bar": app.context_bar.value_label("sem_dataset")}
            say("B15 %s Predict page %s: target %r, note %r, files %s" % (tab, when, p["target_label"],
                                                                        p["members_note"], out[when]["files"]))
        seen("before")
        page.act_predict = counted
        try:
            app.select_tab("registry")
            wait(60, "registry")
            self.assertTrue(reg.test_action("set_collection_members", name=FIVE, ids=six))
            wait(240, "edit members")
            seen("added")
        finally:
            app.select_tab("registry")
            wait(60, "registry")
            reg.test_action("set_collection_members", name=FIVE, ids=five)
            wait(240, "members back")
        seen("back")
        page.__dict__.pop("act_predict", None)
        return out, len(started)

    def assert_page_follows(self, out, started):
        b, a, k = out["before"], out["added"], out["back"]
        self.assertTrue(b["target_label"].startswith("%s (5 wafers)" % FIVE), b["target_label"])
        self.assertEqual(b["note"], "")
        self.assertNotIn(ADDED, b["files"])
        # the target's words follow the members when the page is shown, as the top bar says
        self.assertTrue(a["bar"].startswith("%s (6 wafers)" % FIVE), a["bar"])
        self.assertTrue(a["target_label"].startswith("%s (6 wafers)" % FIVE), a["target_label"])
        self.assertTrue(having(a["list"], "%s (6 wafers)" % FIVE), a["list"])
        # the held result is of the 5 csv of before and says so, in the window; nothing predicted by itself
        self.assertTrue(a["note"].startswith("This result is of the 5 csv"), a["note"])
        self.assertIn("6 csv now", a["note"])
        self.assertTrue(having(a["drawn"], a["note"][:40]), a["drawn"][:60])
        self.assertEqual((a["files"], a["result"]), (b["files"], b["result"]))
        # members back: the words of before, the note gone, the same result still held
        self.assertTrue(k["target_label"].startswith("%s (5 wafers)" % FIVE), k["target_label"])
        self.assertEqual(k["note"], "")
        self.assertFalse(having(k["drawn"], "This result is of the"))
        self.assertEqual((k["files"], k["result"]), (b["files"], b["result"]))
        self.assertEqual(started, 0, "the Predict page predicted by itself")

    def test_B15_4_edit_members_the_predict_target_names_the_collection_as_it_is_now(self):
        """A Predict page (Experiments) built before Edit members names its target as the collection is now
        ("five (6 wafers)") when shown; its held result of the 5 csv says so in its message area until the members
        are back, and nothing is predicted until Predict is pressed (E-516)."""
        self.context(sem_dataset=FIVE, carearea=CA, tem_dataset="tem_ds", wafer="All wafers")
        predict_on(self.app, FIVE)
        out, started = self.predict_page_walk("experiments")
        self.assert_page_follows(out, started)
        self.assertEqual(self.app.errors, [])

    def test_B15_5_models_tab_after_an_add(self):
        """The Models tab after an add (the fixture has no images, so the Images tab names no csv here): a model
        registered from the LOWO run keeps what it was trained on (its version's wafers and summary), and its
        Predict page follows the members as in test_B15_4; its target list holds All SEM csv with the csv of Add
        folder."""
        app = self.app
        n0 = self.add_folder()
        self.context(sem_dataset=FIVE, carearea=CA, tem_dataset="tem_ds", wafer="All wafers")
        e = app.tab("experiments")
        app.select_tab("experiments")
        wait(120, "experiments")
        self.assertTrue(e.test_action("register_model", exp_id=_APP["exp"],
                                      answer={"name": "five_lowo", "note": "B15", "in_use": False}))
        wait(120, "register")
        app.select_tab("models")
        wait(120, "models")
        mt = app.tab("models")
        mt.test_action("reload")
        wait(120, "models reload")
        mt.test_action("select", name="five_lowo")
        wait(120, "models select")
        st0 = mt.test_state()
        mt.test_action("set_page", page="predict")
        wait(600, "models predict")
        st0p = mt.test_state()["predict"]
        say("B15 Models: %s; versions wafers %s; predict target %r" % (
            st0["summary"], [v["n_wafers"] for v in st0["versions"]], st0p["target_label"]))
        self.assertTrue(having(st0p["files"] and [x["name"] for x in st0p["files"]] or [], "W01_LE"), st0p)
        out, started = self.predict_page_walk("models")
        self.assert_page_follows(out, started)
        self.assertTrue(having(out["added"]["list"], "All SEM csv (%d wafers)" % (n0 + 1)), out["added"]["list"])
        st1 = mt.test_state()
        # what the model was trained on is its record: no add changes it
        self.assertEqual((st1["summary"], [v["n_wafers"] for v in st1["versions"]]),
                         (st0["summary"], [v["n_wafers"] for v in st0["versions"]]))
        self.assertEqual([v["n_wafers"] for v in st1["versions"]], [5])
        self.assertEqual(app.errors, [])


if __name__ == "__main__":
    unittest.main()
