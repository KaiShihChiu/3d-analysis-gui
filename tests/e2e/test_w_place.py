"""Acceptance F (W8-qa-image-acceptance; D-50 part D, D-51, D-52, D-53, D-54) in the application window: a folder's
csv, the positions on the image, the placement by profiles, the refinement, the proof and sumExternal, against the
truth of the `placed` and `placed_approx` fixtures (truth.json keys `placed`, `placed_approx`).

One App serves the module (cloaked, D-18). The two fixtures are copied into a temporary folder and registered whole
(Registry, Add folder); each csv is summarised as opening it does. In the copy of `placed`, the folder of LOT06_W02
loses its Topography2 image of site 2 and every image of site 4, and gains an Internal image of site 9 (a site the
csv lacks): the coverage line and sumExternal must name them. Placements are stored only by the window, except in
B (the viewer's markers under the truth's placement, typed in as the store holds it) and cleared after it.

The user's gestures are real Tk events where a widget takes them: a click on a profile (`<ButtonRelease-1>` at the
canvas coordinate of the image pixel), a click on a position of the csv's plot (press and release on its point), the
ROI as a drag on the image, a hover over a marker or a point of the die map (`<Motion>`), and the buttons by
`invoke()` (a disabled button does nothing: what the window refuses). Turn and flip by hand are the page's actions.

E is the budget of ui.md 9 for the screen (D-54): a site of 600 positions on a 2048 px image, written by the test
(`write_big_site`), walked as a user does it; the Tk thread's longest hold is the longest single pump of the event
loop while a step or a job runs.

F (W8-qa-posfeat-accept, F8) is the Position features page on LOT07_W01 LE500 of `placed_approx` (placement accepted by
D1, else walked): refused without a proof, ROIs drawn by drag on the mean structure and kept, Compute as a job with
progress and Cancel, the Correlations and Jumps tables, the Model tab's list, the stale words. G is three additions to
the Place page (a typed pixel size, no flip proposed by a blind feature or an untold turn, an ROI back to Whole). H is
the layout at 1280 x 775 (D-55): its five lines, expected failures naming builder-ui until W10, now hold.

Numbers are printed ("[place] ..."). What the product cannot meet yet is an expectedFailure naming its role."""
import gc
import json
import os
import shutil
import sys
import tempfile
import time
import unittest

from tests.e2e import _support as S

_APP = {}
BIG = "LOT09_W01"
BIG_N = (30, 20)                 # columns x rows of the big site (600 positions)
BIG_PITCH = (64.0, 96.0)         # px (1 nm/px, csv in um: 0.064 x 0.096 um)
BIG_SIZE = 2048
BIG_SHIFT = {2: (5.0, -3.0)}     # site 2's own offset (px)
TOL_PLACED = 0.5                 # px: markers, pins and refined points on `placed` (exact csv)
TOL_APPROX = 1.0                 # px: the placement's csv pixels against csv_px on `placed_approx`
TOL_REFINED = 0.5                # px: refined points against the true centres


# ------------------------------------------------------------------------------------------------ the module's App

def setUpModule():
    S.need("semlab.ui.app", "App")
    S.need("semlab.ui.background", "mode_of", "is_background")
    S.need("semlab.ui.tabs.placing", "PlacePage")
    S.need("semlab.data.placement", "place", "site_centre", "Placement")
    proot, ptruth = S.fixture("placed")
    aroot, atruth = S.fixture("placed_approx")
    tmp = tempfile.mkdtemp(prefix="semlab-e2e-place-")
    old_home = os.environ.get("SEMLAB_HOME")
    os.environ["SEMLAB_HOME"] = os.path.join(tmp, "home")
    data = os.path.join(tmp, "data")
    placed = os.path.join(data, "placed")
    approx = os.path.join(data, "placed_approx")
    shutil.copytree(os.path.join(proot, "placed"), placed)
    shutil.copytree(os.path.join(aroot, "placed_approx"), approx)
    _mutilate(placed)
    big = os.path.join(data, "big")
    big_truth = write_big_site(big)
    from semlab.ui import background as bg
    from semlab.ui.app import App
    app = App(workspace=os.path.join(tmp, "ws"), test_mode=True)
    _APP.update(app=app, tmp=tmp, old_home=old_home, P=ptruth["placed"], A=atruth["placed_approx"], placed=placed,
                approx=approx, big=big, B=big_truth, times={}, bg=bg)
    wait(90, "open")
    _APP["mode"], _APP["in_background"] = bg.mode_of(app.root), bg.is_background(app.root)
    app.root.geometry("1600x900")              # the size only (D-18)
    reg = app.tab("registry")
    app.select_tab("registry")
    for path in (placed, approx, big):
        reg.test_action("add_folder", path=path)
        wait(300, "scan " + os.path.basename(path))
    ids = {}
    for r in app.ws.sem_datasets().itertuples():
        ids[str(r.name)] = int(r.id)
        app.ws.summarise_sem(int(r.id))        # what opening the csv does once (the folders' guess reads its lot)
    _APP["ids"] = ids
    tab = app.tab("images")
    _APP["tab"] = tab
    _APP["feat"] = app.tab("imgfeat")        # D-59: the placing workflow is on the Image features tab
    app.select_tab("images")
    wait(120, "images tab")
    tab.test_action("reload")
    wait(120, "reload")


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
    print("\n  [place window %s, background %s] the csv's plot on a side page of its own at image sizes %s; an ROI "
          "kept from before on opening %s; steps (s): %s" % (
              _APP.get("mode"), _APP.get("in_background"), sorted(_APP.get("short_pages", ())),
              _APP.get("roi_carried", []), json.dumps(_APP.get("times", {}))))
    _APP.clear()


def _mutilate(placed):
    """LOT06_W02's folder: no Topography2 of site 2, no image of site 4, an Internal image of site 9."""
    folder = os.path.join(placed, "images", "LOT06", "W02")
    os.remove(os.path.join(folder, "Topography2_Site_2.tiff"))
    for f in os.listdir(folder):
        if f.endswith("_Site_4.tiff") or f.endswith("_Site_4_.tiff"):
            os.remove(os.path.join(folder, f))
    shutil.copy2(os.path.join(folder, "Internal_Site_1_.tiff"), os.path.join(folder, "Internal_Site_9_.tiff"))


def write_big_site(out):
    """A csv of 2 sites x 600 positions (30 x 20, one care area) and their Internal images of 2048 x 2048 px, 8-bit,
    a bright disc at each position under turn 0, no flip, 1000 px per um, the site's centre on the image's centre
    (site 2 shifted by BIG_SHIFT). Returns {site: n x 2 true pixels}."""
    import numpy as np
    import pandas as pd
    from PIL import Image
    rng = np.random.RandomState(9)
    cols, rows = BIG_N
    k = 1000.0
    os.makedirs(os.path.join(out, "csv"))
    folder = os.path.join(out, "images", "LOT09", "W01")
    os.makedirs(folder)
    frames, truth = [], {}
    c, r = np.meshgrid(np.arange(cols), np.arange(rows))
    c, r = c.ravel(), r.ravel()
    for site, (xi, yi) in ((1, (0, 0)), (2, (1, 0))):
        x = 3.1 + 2000.0 * xi + BIG_PITCH[0] / k * c
        y = 4.2 + BIG_PITCH[1] / k * r
        mid = np.array([(x.min() + x.max()) / 2.0, (y.min() + y.max()) / 2.0])
        sh = np.array(BIG_SHIFT.get(site, (0.0, 0.0)))
        px = np.column_stack([k * (x - mid[0]), -k * (y - mid[1])]) + (BIG_SIZE - 1) / 2.0 + sh
        truth[site] = px
        img = np.full((BIG_SIZE, BIG_SIZE), 60.0)
        rad = 14.0
        for u, v in px:
            c0, c1 = int(u - rad - 2), int(u + rad + 3)
            r0, r1 = int(v - rad - 2), int(v + rad + 3)
            cc, rr = np.meshgrid(np.arange(c0, c1), np.arange(r0, r1))
            d = np.hypot(cc - u, rr - v)
            img[r0:r1, c0:c1] = np.maximum(img[r0:r1, c0:c1], 60.0 + 140.0 * np.clip(rad + 0.5 - d, 0.0, 1.0))
        img = np.clip(img + rng.normal(0.0, 6.0, img.shape), 0, 255).astype(np.uint8)
        Image.fromarray(img, "L").save(os.path.join(folder, "Internal_Site_%d_.tiff" % site))
        n = len(c)
        frames.append(pd.DataFrame({
            "LOTID": "LOT09", "WAFERID": "W01", "SITE": site, "XINDEX": xi, "YINDEX": yi, "RELATIVEID": np.arange(n) + 1,
            "CAREAREA": "LE500", "WAFERXREL": np.round(x, 6), "WAFERYREL": np.round(y, 6),
            "WAFERRADIUS": np.round(np.hypot(x, y), 6), "GLR_FSW_L0": np.round(40 + 2 * rng.normal(size=n), 4),
            "GLR_HGT_L0": np.round(60 + rng.normal(size=n), 4)}))
    pd.concat(frames, ignore_index=True).to_csv(os.path.join(out, "csv", BIG + ".csv"), index=False)
    return truth


# ------------------------------------------------------------------------------------------------------- helpers

def wait(timeout, what):
    t0 = time.perf_counter()
    ok = _APP["app"].wait_idle(timeout)
    _APP["times"][what] = round(time.perf_counter() - t0, 2)
    assert ok, "the application did not become idle after %s (%d s)" % (what, timeout)


def say(text):
    print("\n  [place] " + text, end="")


def st():
    return _APP["tab"].test_state()


def fst():
    """The Image features tab's state (D-59: Place, Refine, Proof, Position features moved there from the Images tab)."""
    return _APP["feat"].test_state()


def ps():
    return fst()["place"]


def page():
    return _APP["feat"].place


def folder_of(kind, name):
    """The registered folder of a csv's images (`placed/images/LOT05/W01`)."""
    base = {"placed": _APP["placed"], "approx": _APP["approx"], "big": _APP["big"]}[kind]
    want = os.path.normcase(os.path.normpath(os.path.join(base, "images", name[:5], name[6:])))
    f = _APP["app"].ws.image_folders()
    hit = [str(x) for x in f["folder"] if os.path.normcase(os.path.normpath(str(x))) == want]
    assert hit, (want, list(f["folder"]))
    return hit[0]


def truth_of(kind):
    return {"placed": _APP["P"], "approx": _APP["A"]}[kind]


def site_truth(kind, name, site, key="positions_px"):
    import numpy as np
    return np.array([q[1:] for q in truth_of(kind)["csv"][name]["sites"][str(site)][key]], dtype=float)


def placed_now():
    import numpy as np
    return np.asarray(page()._placed, dtype=float)


def open_place(kind, name, ca, site=None):
    tab = _APP["feat"]
    _APP["app"].select_tab("imgfeat")
    tab.test_action("select_folders", folders=[folder_of(kind, name)])
    wait(120, "select %s" % name)
    tab.test_action("set_page", page="place")
    wait(120, "place page")
    tab.act_place("set_carearea", ca=ca)
    wait(120, "care area")
    pairs = dict(page()._ch_pairs)             # the channel stays from csv to csv (E's big site has only Internal)
    if "sumExternal" in pairs and ps()["channel"] != "sumExternal":
        tab.act_place("set_channel", label=pairs["sumExternal"])
        wait(120, "channel")
    if site is not None:
        tab.act_place("set_site", site=site)
        wait(120, "site")
    s = ps()
    assert s["loaded"], s["words"]
    return s


_CLOCK = [0]


def ev(widget, kind, x, y):
    """`widget.event_generate(kind)` at (x, y) with its own time stamp, a second after the last one: Tk takes two
    presses within its double-click time for a <Double-Button-1> (which resets a chart's view) whatever lies
    between them, and a test's gestures follow each other faster than a hand's."""
    if not _CLOCK[0]:
        _CLOCK[0] = int(time.monotonic() * 1000) % 1000000000
    _CLOCK[0] += 1000
    widget.event_generate(kind, x=int(x), y=int(y), time=_CLOCK[0])


def click_profile(prof, px):
    """A click on a profile at image pixel `px` along its axis (the canvas coordinate the widget maps it to)."""
    m = prof._map()
    assert m is not None, "the profile is not drawn"
    c = int(round(m[0] * float(px) + m[1]))
    if prof.axis == "y":
        ev(prof, "<ButtonRelease-1>", max(1, prof.winfo_width() // 2), c)
    else:
        ev(prof, "<ButtonRelease-1>", c, max(1, prof.winfo_height() // 2))


def point_xy(chart, i):
    d = chart._pts.data_of(int(i))
    tr = chart._tr
    return int(round(tr.px(d[0]))), int(round(tr.py(d[1])))


def click_point(chart, i):
    """Press and release on point `i` of a die map (the csv's plot)."""
    x, y = point_xy(chart, i)
    ev(chart, "<Motion>", x, y)
    ev(chart, "<ButtonPress-1>", x, y)
    ev(chart, "<ButtonRelease-1>", x, y)


def drag_roi(box):
    """Draw ROI, then a drag on the image from the box's top-left pixel to its bottom-right."""
    p = page()
    p.act_draw_roi()
    img = p.img
    a = img.to_canvas([box[0], box[1]])[0]
    b = img.to_canvas([box[2], box[3]])[0]
    ev(img, "<ButtonPress-1>", a[0], a[1])
    for f in (0.3, 0.7, 1.0):
        ev(img, "<B1-Motion>", a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))
    ev(img, "<ButtonRelease-1>", b[0], b[1])


def user_pin(kind, name, site, index=0, roi=True):
    """The owner's walk on the site on screen: (an ROI), a click on the y profile at the structure of csv position
    `index`, a click on that position in the csv's plot, a click on the x profile at its structure."""
    p = page()
    tp = site_truth(kind, name, site)
    if roi:
        w, h = ps()["size"]
        drag_roi((6, 6, w - 7, h - 7 - 8))
        wait(120, "roi")
        r = ps()["roi"]
        assert r is not None and abs(r[0] - 6) <= 2 and abs(r[2] - (w - 7)) <= 2, r
    else:
        whole_roi()
    click_profile(p.yprof, tp[index, 1])
    wait(60, "y pick")
    show_csv_plot()
    click_point(p.pos_plot, index)
    wait(60, "csv pick")
    click_profile(p.xprof, tp[index, 0])
    wait(120, "x pick")
    s = ps()
    assert s["picks"]["index"] == index, ("the click on the csv's plot picked", s["picks"])
    return s


def show_csv_plot():
    """The csv's positions plot: beside the views, or (a short page, ui.md 7.1) a side page the user opens."""
    p = page()
    if ps()["short"]:
        _APP.setdefault("short_pages", set()).add(tuple(ps()["size"] or ()))
        p.act_side("csv")
        wait(30, "csv page")
    _APP["app"].root.update()
    assert p.pos_plot.winfo_ismapped() and p.pos_plot._tr is not None, "the csv's plot is not on screen"


def whole_roi():
    """"Whole": the ROI back to the whole image (the page keeps a drawn ROI from site to site and csv to csv)."""
    if ps()["roi"] is not None:
        _APP.setdefault("roi_carried", []).append((ps()["csv"], ps()["size"], ps()["roi"]))
        page().act_set_roi(None)
        wait(60, "whole")


def press(button):
    """A button as the user presses it: True when it was enabled (and so did something)."""
    b = getattr(page(), button)
    on = not b.instate(["disabled"])
    b.invoke()
    return on


def stored_total(did, ca, site):
    """The stored placement's offset plus the site's own (the whole offset the contract adds)."""
    ws = _APP["app"].ws
    p = ws.placement(did, ca)
    offs = ws.site_offsets(did, ca)
    own = {int(s): (float(x), float(y)) for s, x, y in zip(offs["site"], offs["offset_x"], offs["offset_y"])}
    o = own.get(int(site), (0.0, 0.0))
    return p, (float(p.offset_x) + o[0], float(p.offset_y) + o[1])


def worst_over_sites(kind, name, ca, key):
    """Each site of the care area stepped to (Left / Right): the worst distance of its markers from the truth's
    `key` pixels."""
    worst, per = 0.0, {}
    import numpy as np
    for s in truth_of(kind)["csv"][name]["careareas"][ca]["sites"]:
        page().act_set_site(s)
        wait(120, "site %s" % s)
        got = placed_now()
        want = site_truth(kind, name, s, key)
        e = float(np.abs(got - want).max())
        per[s] = round(e, 3)
        worst = max(worst, e)
    return worst, per


# ============================================================================================== A: the link

class A_LinkTest(unittest.TestCase):

    def test_A1_csv_by_guess_by_hand_and_none(self):
        """F1: every folder of both fixtures is proposed its csv by the path, said as a guess; "none" by hand
        unlinks it ("Not linked"); a csv by hand links it with no guess, kept as the user's."""
        tab = _APP["tab"]
        ids = _APP["ids"]
        ws = _APP["app"].ws
        n = 0
        for kind in ("placed", "approx"):
            for name in sorted(truth_of(kind)["csv"]):
                tab.test_action("select_folders", folders=[folder_of(kind, name)])
                wait(60, "folder")
                s = st()
                self.assertEqual(s["csv"]["linked"], ids[name], name)
                self.assertEqual(s["csv"]["shown"], "%s (guess from the path)" % name)
                self.assertIn("none", s["csv"]["choices"])
                n += 1
        name = "LOT05_W02"
        fo = folder_of("placed", name)
        tab.test_action("select_folders", folders=[fo])
        wait(60, "folder")
        self.assertTrue(tab.test_action("set_csv", choice="none"))
        wait(60, "none")
        s = st()
        self.assertIsNone(s["csv"]["linked"])
        self.assertEqual(s["csv"]["shown"], "none")
        self.assertIn("Not linked", s["coverage_line"])
        row = ws.image_folders().set_index("folder").loc[fo]
        self.assertEqual((row["dataset_id"], row["dataset_source"]), (None, "user"))
        # another csv by hand: its coverage (LOT05_W01 has the same site numbers: covered, as the user chose)
        self.assertTrue(tab.test_action("set_csv", choice="LOT05_W01"))
        wait(60, "other")
        s = st()
        self.assertEqual(s["csv"]["linked"], ids["LOT05_W01"])
        self.assertEqual(s["csv"]["shown"], "LOT05_W01")
        other_line = s["coverage_line"]
        self.assertTrue(tab.test_action("set_csv", choice=name))
        wait(60, "own")
        s = st()
        self.assertEqual((s["csv"]["linked"], s["csv"]["shown"]), (ids[name], name))
        row = ws.image_folders().set_index("folder").loc[fo]
        self.assertEqual((int(row["dataset_id"]), row["dataset_source"]), (ids[name], "user"))
        # a rescan keeps the user's choice
        _APP["app"].tab("registry").test_action("add_folder", path=_APP["placed"])
        wait(300, "rescan")
        row = _APP["app"].ws.image_folders().set_index("folder").loc[fo]
        self.assertEqual((int(row["dataset_id"]), row["dataset_source"]), (ids[name], "user"))
        say("F1: %d folders guessed by the path; none, LOT05_W01 (%s) and back by hand, kept over a rescan"
            % (n, other_line.split("  (")[0]))

    def test_A2_coverage_names_what_is_missing(self):
        """F1: an intact folder reads "5 channels x N sites, none lacking; every csv site has an image"; LOT06_W02's
        (site 9 the csv lacks, site 4 without images, Topography2 of site 2 gone) says each, per channel."""
        tab = _APP["tab"]
        for kind in ("placed", "approx"):
            for name, e in sorted(truth_of(kind)["csv"].items()):
                if name == "LOT06_W02":
                    continue
                tab.test_action("select_folders", folders=[folder_of(kind, name)])
                wait(60, "folder")
                line = st()["coverage_line"]
                self.assertTrue(line.startswith("5 channels x %d sites, none lacking; every csv site has an image"
                                                % len(e["sites"])), (name, line))
        tab.test_action("select_folders", folders=[folder_of("placed", "LOT06_W02")])
        wait(60, "folder")
        s = st()
        cov = s["coverage"]
        line = s["coverage_line"]
        notes = "\n".join(cov["notes"])
        say("F1 LOT06_W02: %s | %s" % (line, notes.replace("\n", " | ")))
        self.assertIn("1 lacking in the csv", line)
        self.assertIn("1 csv site without an image", line)
        self.assertIn("sites the csv lacks: 9", notes)
        topo2 = [x for x in cov["notes"] if x.startswith("channel topo2")]
        self.assertTrue(topo2 and "csv sites with no image: 2, 4" in topo2[0], cov["notes"])
        internal = [x for x in cov["notes"] if x.startswith("channel internal")]
        self.assertTrue(internal and "csv sites with no image: 4" in internal[0] and "lacks: 9" in internal[0],
                        cov["notes"])
        w = _APP["tab"].act_coverage_notes()      # the click on the line: the notes in a window of their own
        self.assertIsNotNone(w)
        try:
            w.destroy()
        except Exception:      # noqa: BLE001 - a notes window the app closes itself
            pass


# ============================================================================================ B: the viewer

class B_ViewerTest(unittest.TestCase):
    STORED = (("LOT05_W02", "LE500"), ("LOT05_W02", "LE1000"), ("LOT06_W01", "LE500"), ("LOT06_W01", "LE1000"))

    @classmethod
    def setUpClass(cls):
        from semlab.data.placement import Placement
        ws = _APP["app"].ws
        P = _APP["P"]
        for name, ca in cls.STORED:
            t = P["csv"][name]["careareas"][ca]["placement"]
            k = float(t["px_per_unit"])
            did = _APP["ids"][name]
            ws.set_placement(did, ca, Placement(k, k, float(t["turn_deg"]), str(t["flip"]), float(t["offset_px"][0]),
                                                float(t["offset_px"][1])), set_by="test (the truth typed in)")
            for s, off in P["csv"][name]["site_shift_px"].items():
                if int(s) in P["csv"][name]["careareas"][ca]["sites"]:
                    ws.set_site_offset(did, int(s), off, carearea=ca)
        _APP["feat"].placement_changed()

    @classmethod
    def tearDownClass(cls):
        ws = _APP["app"].ws
        for name, ca in cls.STORED:
            ws.clear_placement(_APP["ids"][name], ca)
        tab = _APP["tab"]
        tab.test_action("positions", on=False)
        _APP["app"].state.set(feature=None)
        _APP["feat"].placement_changed()
        wait(60, "cleared")

    def show(self, name, site, channel="internal"):
        tab = _APP["tab"]
        it = tab.items
        i = next(k for k in range(it["n"]) if it["site"][k] == site and it["channel"][k] == channel)
        tab.test_action("pick", index=i)
        wait(60, "pick")

    def test_B1_markers_on_the_truth(self):
        """F2: with the truth's placement stored, every site's markers sit on the pad centres (positions_px) of
        LOT05_W02 (mm, 0.5 nm/px) and LOT06_W01 (turned 90, flipped x), one marker drawn per position."""
        import numpy as np
        tab = _APP["tab"]
        tab.test_action("set_page", page="images")
        tab.test_action("set_channel", channel="internal")
        _APP["app"].state.set(feature=None)
        tab.test_action("positions", on=True)
        wait(60, "positions on")
        worst, n = 0.0, 0
        for name in ("LOT05_W02", "LOT06_W01"):
            tab.test_action("select_folders", folders=[folder_of("placed", name)])
            wait(60, "folder")
            for site in sorted(int(s) for s in _APP["P"]["csv"][name]["sites"]):
                self.show(name, site)
                pos = st()["positions"]
                self.assertIsNotNone(pos)
                got = np.asarray(pos["px"], dtype=float)
                err = float(np.abs(got - site_truth("placed", name, site)).max())
                worst = max(worst, err)
                n += len(got)
                self.assertLess(err, TOL_PLACED, (name, site, pos["words"]))
                self.assertEqual(pos["marks"], pos["n"], (name, site))
        say("F2 markers: %d positions on 16 sites, worst %.4f px from the truth's pad centres" % (n, worst))

    def test_B2_die_map_and_image_mark_each_other(self):
        """F2: a hover on a marker rings the same position on the site's die map; a hover on a point of the die map
        rings its marker; with a feature picked the markers take its colour and the bar outside the image names
        it."""
        tab = _APP["tab"]
        tab.test_action("select_folders", folders=[folder_of("placed", "LOT06_W01")])
        wait(60, "folder")
        tab.test_action("positions", on=True)
        self.show("LOT06_W01", 3)
        view, dmap = tab.view, tab.pos_map
        for i in (0, 5, 17):
            c = view.to_canvas(st()["positions"]["px"][i])[0]
            ev(view, "<Motion>", round(c[0]), round(c[1]))
            _APP["app"].root.update()
            self.assertEqual(st()["positions"]["map_marked"], i)
        for j in (2, 11):
            x, y = point_xy(dmap, j)
            ev(dmap, "<Motion>", x, y)
            _APP["app"].root.update()
            self.assertEqual(st()["positions"]["view_marked"], (0, j))
        feat = _APP["P"]["check_feature"]
        _APP["app"].state.set(feature=feat)
        wait(60, "feature")
        pos = st()["positions"]
        self.assertEqual(pos["feature"], feat)
        self.assertEqual(pos["bar"]["title"], feat)
        say("F2 marking: image hover -> die map point and back on LOT06_W01 site 3; bar %r" % (pos["bar"],))

    def test_B3_sum_external_is_the_mean_of_the_four(self):
        """F2: sumExternal is a channel of the viewer for a site with its four Topography images, and what it shows
        is their mean pixel for pixel; LOT06_W02 site 2 (Topography2 gone) has none, and the data layer names the
        missing image."""
        import numpy as np
        from PIL import Image
        tab = _APP["tab"]
        name, site = "LOT05_W01", 2
        tab.test_action("select_folders", folders=[folder_of("placed", name)])
        wait(60, "folder")
        tab.test_action("positions", on=False)
        self.show(name, site)
        chans = st()["viewer"]["channels"]
        self.assertIn("sumExternal", chans)
        self.assertEqual(chans[-1], "sumExternal")
        tab.test_action("view_channel", channel="sumExternal")
        wait(120, "sumExternal")
        got = np.asarray(tab.loaded["arr"], dtype=np.float64)
        files = [f for f in _APP["P"]["files"] if f["csv"] == name and f["SITE"] == site and f["channel"].startswith("topo")]
        self.assertEqual(len(files), 4)
        arrs = []
        for f in sorted(files, key=lambda f: f["channel"]):
            with Image.open(os.path.join(_APP["placed"], *f["path"].split("/")[1:])) as im:
                arrs.append(np.asarray(im).astype(np.float64))
        want = np.mean(arrs, axis=0)
        self.assertEqual(got.shape, want.shape)
        d = float(np.abs(got - want).max())
        spread = float(np.abs(arrs[0] - arrs[1]).max())
        self.assertLess(d, 1e-3 * max(1.0, float(want.max())), d)
        self.assertGreater(spread, 0.0)          # the four differ: a mean, not a copy
        sc = _APP["app"].ws.site_channels(2, folder=folder_of("placed", "LOT06_W02"))
        row = sc.loc[sc["channel"] == "sumExternal"].iloc[0]
        self.assertFalse(bool(row["available"]))
        self.assertIn("topo2", [str(x).lower() for x in row["missing"]], row.to_dict())
        tab.test_action("select_folders", folders=[folder_of("placed", "LOT06_W02")])
        wait(60, "folder")
        self.show("LOT06_W02", 2)
        self.assertNotIn("sumExternal", st()["viewer"]["channels"])
        say("F2 sumExternal: %s site %d equals the mean of its 4 Topography files within %.2g (they differ by up to "
            "%.0f); LOT06_W02 site 2: %r" % (name, site, d, spread, row["note"]))


# ================================================================== C: place by profiles on `placed` (exact csv)

class C_PlaceTest(unittest.TestCase):

    def test_C1_walk_by_profiles_stores_the_truth(self):
        """F3: on LOT05_W01, both care areas: ROI, a click on a y peak, on the csv position, on an x peak; the rows
        and columns sit on their peaks; Use stores it; "Fit the other sites" lists them (each site's shift found);
        Use stores their offsets; every site's markers then sit on the truth's pads."""
        import numpy as np
        name = "LOT05_W01"
        did = _APP["ids"][name]
        P = _APP["P"]["csv"][name]
        lines = []
        for ca in ("LE500", "LE1000"):
            site = P["careareas"][ca]["sites"][0]
            open_place("placed", name, ca, site)
            self.assertIsNone(ps()["stored"])
            s = user_pin("placed", name, site)
            self.assertTrue(s["pinned"], s["words"])
            self.assertEqual((s["yprof"]["off"], s["xprof"]["off"]), (0, 0), s["pin_words"])
            self.assertGreater(s["yprof"]["ticks"], 0)
            e_pin = float(np.abs(placed_now() - site_truth("placed", name, site)).max())
            self.assertLess(e_pin, TOL_PLACED, s["pin_words"])
            self.assertTrue(press("use_btn"))
            wait(60, "use")
            self.assertTrue(press("fit_btn"))
            wait(240, "fit")
            s = ps()
            self.assertIsNotNone(s["fit"], s["fit_words"])
            fitted = {int(x): (off, ok) for x, off, ok in s["fit"]["sites"]}
            self.assertEqual(sorted(fitted), sorted(P["careareas"][ca]["sites"]))
            self.assertTrue(all(ok for _o, ok in fitted.values()), s["fit_words"])
            self.assertTrue(press("use_btn"))
            wait(60, "use offsets")
            pl = _APP["app"].ws.placement(did, ca)
            t = P["careareas"][ca]["placement"]
            self.assertLess(abs(pl.scale_x / t["px_per_unit"] - 1.0), 0.005)
            self.assertEqual((float(pl.rotation) % 360, pl.flip), (float(t["turn_deg"]), t["flip"]))
            worst_off = 0.0
            for x in P["careareas"][ca]["sites"]:
                want = np.array(t["offset_px"], dtype=float) + np.array(P["site_shift_px"].get(str(x), [0, 0]))
                worst_off = max(worst_off, float(np.abs(np.array(stored_total(did, ca, x)[1]) - want).max()))
            self.assertLess(worst_off, TOL_PLACED)
            worst, per = worst_over_sites("placed", name, ca, "positions_px")
            self.assertLess(worst, TOL_PLACED, per)
            lines.append("%s %s: pin %.3f px; stored scale %.6g (truth %g), turn %g, flip %s, whole offset within "
                         "%.3f px of offset_px + shift on every site; markers of %d sites within %.3f px" % (
                             name, ca, e_pin, pl.scale_x, t["px_per_unit"], pl.rotation, pl.flip, worst_off,
                             len(per), worst))
        say("F3 placed: " + "\n  [place]   ".join(lines))

    def test_C2_turned_and_flipped_even_grid_is_undecided(self):
        """F5 (placed): LOT06_W01 is turned 90 and flipped x on an even grid; a pick says "Undecided" and leaves the
        flip it started with (none); the turn where the profiles told it (else Turn 90 by hand) and Flip x by hand
        pin it again at the same pick and the markers sit on the pads."""
        import numpy as np
        name = "LOT06_W01"
        lines = []
        for ca in ("LE500", "LE1000"):
            site = _APP["P"]["csv"][name]["careareas"][ca]["sites"][0]
            open_place("placed", name, ca, site)
            self.assertIsNone(ps()["stored"])
            s = user_pin("placed", name, site, roi=False)
            pin = page().pin
            self.assertIsNotNone(pin, s["words"])
            self.assertFalse(pin.flip_decided, s["flip_words"])
            self.assertTrue(s["flip_words"].startswith("Undecided"), s["flip_words"])
            self.assertEqual(s["work"]["flip"], "none")
            # the words never claim a decision (builder-ui may add a proposal "pick it in Flip": the user picks)
            self.assertNotIn("Decided by the fit", s["words"])
            _APP.setdefault("c2_words", []).append(s["words"].split("\n")[0][:160])
            proposed = (s["turn"], s["orientation_words"][:1], s["work"]["rotation"])
            e0 = float(np.abs(placed_now() - site_truth("placed", name, site)).max())
            page().act_adjust(True)
            turned = float(s["work"]["rotation"]) % 360 != 90.0
            if turned:
                page().act_turn()
                wait(60, "turn 90")
            page().act_flip("x")
            wait(60, "flip x")
            s = ps()
            e1 = float(np.abs(placed_now() - site_truth("placed", name, site)).max())
            self.assertEqual((s["work"]["flip"], float(s["work"]["rotation"]) % 360), ("x", 90.0), s["words"])
            self.assertLess(e1, TOL_PLACED)
            lines.append("%s %s: turn proposed %s (rotation on screen %s), %s; pin alone %.1f px off, %r; after%s "
                         "Flip x %.3f px" % (name, ca, proposed[0], proposed[2], proposed[1], e0,
                                             pin.flip_words[:70], " Turn 90 and" if turned else "", e1))
            page().act_leave()
            page().act_adjust(False)
            wait(30, "leave")
        say("F5 placed: " + "\n  [place]   ".join(lines) + "\n  [place]   first line of the words after the pick: "
            + " | ".join(_APP.get("c2_words", [])))


    def test_C3_proof_on_the_exact_csv(self):
        """F4 on LOT05_W01 LE500 (stored by C1, the csv exact): Accept is refused before a score; Refine puts every
        point on its pad; Score gives r above its chance near the truth's planted r (sumExternal, GLR_FSW_L0); the
        offset map has one clear peak at the stored placement's own way and offset (within 1 px); Accept keeps the
        proof and the store says it is accepted."""
        import numpy as np
        name, ca = "LOT05_W01", "LE500"
        did = _APP["ids"][name]
        site = _APP["P"]["csv"][name]["careareas"][ca]["sites"][0]
        s = open_place("placed", name, ca, site)
        self.assertIsNotNone(s["stored"], "C1 stores this placement")
        self.assertFalse(s["buttons"]["accept_btn"])
        self.assertFalse(page().act_accept())
        self.assertTrue(press("refine_btn"))
        wait(300, "refine")
        s = ps()
        self.assertIsNotNone(s["refined"], s["refine_words"])
        worst = 0.0
        for r in page().refined.sites:
            ok = np.asarray(r.found, dtype=bool)
            self.assertTrue(ok.all(), (r.site, s["refine_words"]))
            worst = max(worst, float(np.abs(np.asarray(r.refined_px) - site_truth("placed", name, r.site)).max()))
        self.assertLess(worst, TOL_REFINED)
        self.assertTrue(press("score_btn"))
        wait(600, "score")
        s = ps()
        self.assertIsNotNone(s["map"], s["map_words"])
        sc, om = s["score"], page().omap
        self.assertTrue(sc["above"], s["score_words"])
        self.assertTrue(s["map"]["clear"], s["map_words"])
        self.assertFalse(s["map"]["cannot_tell"], s["map_words"])
        self.assertEqual(tuple(om.ways[om.peak_way]), (0.0, "none"), s["map_words"])
        step = float(min(np.min(np.diff(np.asarray(om.dx, dtype=float))), np.min(np.diff(np.asarray(om.dy, dtype=float)))))
        self.assertLessEqual(max(abs(om.peak_dx), abs(om.peak_dy)), step + 1e-6, (step, s["map_words"]))
        self.assertGreater(om.peak_r, om.map_chance)
        self.assertTrue(press("accept_btn"))
        wait(60, "accept")
        s = ps()
        self.assertTrue(s["accepted"], s["proof_words"])
        self.assertTrue(_APP["app"].ws.placement_accepted(did, ca).accepted)
        planted = _APP["P"]["scores"][name][ca]["right"]["sum_external_raw"].get(sc["check"])
        say("F4 placed %s %s: refined within %.3f px of the pads; score %s (planted r at the truth, sumExternal: %s) | "
            "map: %s (peak |r| %.2f at %s %+.2f, %+.2f px, the map's step %.2f px; chance %.2f) | %s" % (
                name, ca, worst, s["score_words"], planted, s["map_words"], om.peak_r, om.ways[om.peak_way],
                om.peak_dx, om.peak_dy, step, om.map_chance, s["proof_words"]))


# ================================================================ D: placed_approx (the csv only approximate)

class D_ApproxTest(unittest.TestCase):
    NAME, CA = "LOT07_W01", "LE500"

    def test_D1_order_places_refines_and_proves(self):
        """F3, F4 on LOT07_W01 LE500 (its row 5 off by 0.59 to 0.67 pitch; structure (3, 6) of site 2 wiped):
        before a placement is stored Refine, Score and Accept are refused; the pick by order puts the far row on its
        own peaks (the nearest peak of its csv y is the next row's); stored, its whole offset is the truth's in the
        contract's reference; the refined points sit on the true centres, the wiped one is not found and on no
        neighbour; the score beats its chance, the offset map peaks at the placement; Accept keeps the proof, not
        while the placement on screen differs from the stored one."""
        import numpy as np
        name, ca = self.NAME, self.CA
        A = _APP["A"]["csv"][name]
        did = _APP["ids"][name]
        sites = A["careareas"][ca]["sites"]
        site = sites[0]
        open_place("approx", name, ca, site)
        # refused before anything is stored
        p = page()
        s = ps()
        self.assertFalse(any(s["buttons"][b] for b in ("refine_btn", "score_btn", "accept_btn")), s["buttons"])
        self.assertFalse(p.act_refine())
        self.assertFalse(p.act_score())
        self.assertFalse(p.act_accept())
        s = ps()
        pl_ = page().proof_label
        proof_text = getattr(pl_, "whole_text", None) or str(pl_.cget("text"))
        refused = (s["refine_words"], s["score_words"], s["proof_words"], proof_text)
        self.assertIn("Store the placement first", s["refine_words"])
        self.assertIn("Store a placement first", s["score_words"])
        self.assertIn("Score the stored placement first", proof_text)
        # the pick by order
        s = user_pin("approx", name, site)
        self.assertTrue(s["pinned"], s["words"])
        far = A["careareas"][ca]["csv_error"]["far_row"]
        design = np.array(A["sites"][str(site)]["design_row_col"])
        on_far = design[:, 0] == far["design_row"]
        tp = site_truth("approx", name, site)
        cp = site_truth("approx", name, site, "csv_px")
        grid = np.asarray(page().pin.grid_px, dtype=float)
        e_grid_far = float(np.abs(grid[on_far] - tp[on_far]).max())
        peaks = np.asarray(page().data["peaks_y"].centres, dtype=float)
        by_distance = np.array([int(np.argmin(np.abs(peaks - y))) for y in cp[on_far, 1]])
        own = np.array([int(np.argmin(np.abs(peaks - y))) for y in tp[on_far, 1]])
        self.assertTrue((by_distance != own).all(), "the far row's csv y is nearest its own peak: no case")
        self.assertLess(e_grid_far, TOL_APPROX, "the far row is not on its own peaks")
        dif = placed_now() - cp
        e_csv = float(np.abs(dif).max())
        w = s["work"]
        diag = ("placed - csv_px: mean (%+.2f, %+.2f), max %.2f at %d (far row max %.2f); pin offset (%.2f, %.2f) "
                "scale %.6g turn %s flip %s; offset_px_contract %s, offset_px %s; placed - true centres mean (%+.2f, "
                "%+.2f)" % (dif[:, 0].mean(), dif[:, 1].mean(), e_csv, int(np.abs(dif).max(axis=1).argmax()),
                            float(np.abs(dif[on_far]).max()), w["offset_x"], w["offset_y"], w["scale_x"],
                            w["rotation"], w["flip"], A["sites"][str(site)]["offset_px_contract"],
                            A["careareas"][ca]["placement"]["offset_px"], (placed_now() - tp)[:, 0].mean(),
                            (placed_now() - tp)[:, 1].mean()))
        e_grid = float(np.nanmax(np.abs(grid - tp)))
        self.assertLess(e_grid, TOL_APPROX, "level 2 (the peaks' crossings by order) off the true centres")
        _APP["d1_pin"] = diag      # the csv's markers against csv_px: the pin's scale (D4)
        # store, fit the others, store their offsets
        self.assertTrue(press("use_btn"))
        wait(60, "use")
        self.assertTrue(press("fit_btn"))
        wait(240, "fit")
        self.assertTrue(all(ok for _x, _o, ok in ps()["fit"]["sites"]), ps()["fit_words"])
        self.assertTrue(press("use_btn"))
        wait(60, "use offsets")
        pl = _APP["app"].ws.placement(did, ca)
        t = A["careareas"][ca]["placement"]
        worst_off = 0.0
        for x in sites:
            worst_off = max(worst_off, float(np.abs(np.array(stored_total(did, ca, x)[1])
                                                    - np.array(A["sites"][str(x)]["offset_px_contract"])).max()))
        self.assertLess(worst_off, TOL_APPROX)
        worst_csv, per = worst_over_sites("approx", name, ca, "csv_px")      # the scale's share: D4
        page().act_set_site(site)
        wait(60, "site back")
        # refine (process job): every found point on its true centre; the wiped one not found, on no neighbour
        self.assertTrue(press("refine_btn"))
        wait(300, "refine")
        s = ps()
        self.assertIsNotNone(s["refined"], s["refine_words"])
        wiped = {(w["site"], w["srcrow"]) for w in A["wiped"] if w["carearea"] == ca}
        worst_ref, worst_far, n_found, wiped_seen = 0.0, 0.0, 0, []
        for r in page().refined.sites:
            tr = site_truth("approx", name, r.site)
            src = [q[0] for q in A["sites"][str(r.site)]["positions_px"]]
            found = np.asarray(r.found, dtype=bool)
            ref = np.asarray(r.refined_px, dtype=float)
            is_wiped = np.array([(int(r.site), sr) in wiped for sr in src])
            self.assertFalse((found & is_wiped).any(), "a wiped structure was found")
            ok = found & ~is_wiped
            worst_ref = max(worst_ref, float(np.abs(ref[ok] - tr[ok]).max()))
            dr = np.array(A["sites"][str(r.site)]["design_row_col"])
            f = ok & (dr[:, 0] == far["design_row"])
            if f.any():
                worst_far = max(worst_far, float(np.abs(ref[f] - tr[f]).max()))
            n_found += int(ok.sum())
            for i in np.flatnonzero(is_wiped):
                others = np.delete(tr, i, axis=0)
                d = float(np.hypot(*(others - ref[i]).T).min()) if np.isfinite(ref[i]).all() else float("inf")
                wiped_seen.append((int(r.site), int(src[i]), bool(found[i]), round(d, 2)))
                self.assertGreater(d, A["careareas"][ca]["pad_radius_px"], "the wiped structure sits on a neighbour")
        self.assertEqual(len(wiped_seen), len(wiped))
        self.assertLess(worst_ref, TOL_REFINED, s["refined"]["summary"])
        # the proof
        self.assertTrue(press("score_btn"))
        wait(600, "score")
        s = ps()
        self.assertIsNotNone(s["score"], s["score_words"])
        self.assertIsNotNone(s["map"], s["map_words"])
        sc, om = s["score"], page().omap
        self.assertTrue(sc["above"], s["score_words"])
        self.assertGreater(sc["r"], sc["chance"])
        self.assertEqual(tuple(om.ways[om.peak_way]), (float(t["turn_deg"]), t["flip"]), s["map_words"])
        pitch = min(A["careareas"][ca]["pitch_units"]) * t["px_per_unit"]
        self.assertLess(max(abs(om.peak_dx), abs(om.peak_dy)), pitch / 2.0, s["map_words"])
        if not s["map"]["clear"]:
            # the map asks about the placement with the refinement off (D-53): at the csv's own positions the planted
            # r is the truth's scores[...]["csv"] (0.15 here), under the map's chance; it must say so, not choose
            self.assertIn("Undecided", s["map_words"])
            self.assertFalse(s["map"]["flip_decided"])
        # Accept refused while the screen differs from the store; then kept
        page().act_adjust(True)
        page().act_drag_by(6.0, 0.0)
        wait(60, "drag")
        self.assertTrue(ps()["unsaved"])
        self.assertFalse(press("accept_btn"))
        self.assertFalse(page().act_accept())
        page().act_leave()
        page().act_adjust(False)
        wait(60, "leave")
        self.assertFalse(_APP["app"].ws.placement_accepted(did, ca).accepted)
        self.assertTrue(press("accept_btn"))
        wait(60, "accept")
        s = ps()
        self.assertTrue(s["accepted"], s["proof_words"])
        self.assertTrue(_APP["app"].ws.placement_accepted(did, ca).accepted)
        say("F3/F4 %s %s: refused before Use: %r | %r | %r\n  [place]   by order: level-2 grid %.3f px from the "
            "true centres, far row %.3f (by distance every one of its csv y's nearest peak is the next row's)\n"
            "  [place]   %s\n  [place]   stored scale %.6g (truth %g), whole offsets within %.3f px of "
            "offset_px_contract; csv markers of 3 sites up to %.3f px from csv_px\n  [place]   refine: %s; %d found "
            "within %.3f px of the true centres (far row %.3f); wiped %s (site, srcrow, found, px to the nearest other "
            "centre)\n  [place]   score: %s | map: %s (peak way %s, dx %+.2f, dy %+.2f px; pitch %.1f px)\n"
            "  [place]   accepted: %s" % (
                name, ca, refused[0], refused[1], refused[3] or refused[2], e_grid, e_grid_far, _APP.get("d1_pin"),
                pl.scale_x, t["px_per_unit"], worst_off, worst_csv, s["refined"]["summary"], n_found, worst_ref,
                worst_far, wiped_seen, s["score_words"], s["map_words"], om.ways[om.peak_way], om.peak_dx, om.peak_dy,
                pitch, s["proof_words"]))

    def test_D2_a_gap_decides_the_flip(self):
        """F5 (the other side): LOT08_W01 LE500, flipped x with a missing row and column: the pick decides flip x by
        the fit and says so; every position's level-2 point (its row's and column's peaks, by order) is on its true
        centre."""
        import numpy as np
        name, ca = "LOT08_W01", "LE500"
        site = _APP["A"]["csv"][name]["careareas"][ca]["sites"][0]
        open_place("approx", name, ca, site)
        s = user_pin("approx", name, site, roi=False)
        pin = page().pin
        self.assertTrue(pin.flip_decided, s["flip_words"])
        self.assertEqual(s["work"]["flip"], "x", s["flip_words"])
        self.assertTrue(s["flip_words"].startswith("Decided by the fit"), s["flip_words"])
        e = float(np.nanmax(np.abs(np.asarray(pin.grid_px, dtype=float) - site_truth("approx", name, site))))
        self.assertLess(e, TOL_APPROX)
        page().act_leave()
        wait(30, "leave")
        say("F5 gap: %s %s: %r; level 2 %.3f px from the true centres" % (name, ca, s["flip_words"], e))

    def test_D3_even_flipped_grid_is_undecided(self):
        """F5: LOT08_W01 LE1000, an even 6 x 8 grid flipped x in a lattice that fills the image: the pick says
        "Undecided" and keeps flip none (it does not choose: the mirrored comb is a whole pitch or more off the true
        centres); Flip x by hand pins it at the same pick onto them."""
        import numpy as np
        name, ca = "LOT08_W01", "LE1000"
        site = _APP["A"]["csv"][name]["careareas"][ca]["sites"][0]
        open_place("approx", name, ca, site)
        s = user_pin("approx", name, site, roi=False)
        self.assertFalse(page().pin.flip_decided, s["flip_words"])
        self.assertTrue(s["flip_words"].startswith("Undecided"), s["flip_words"])
        self.assertEqual(s["work"]["flip"], "none")
        tp = site_truth("approx", name, site)
        pitch = min(_APP["A"]["csv"][name]["careareas"][ca]["pitch_units"]) * \
            _APP["A"]["csv"][name]["careareas"][ca]["placement"]["px_per_unit"]
        e0 = float(np.nanmax(np.abs(np.asarray(page().pin.grid_px, dtype=float) - tp)))
        self.assertGreater(e0, pitch / 2.0)
        page().act_adjust(True)
        page().act_flip("x")
        wait(60, "flip")
        e1 = float(np.nanmax(np.abs(np.asarray(page().pin.grid_px, dtype=float) - tp)))
        self.assertEqual(ps()["work"]["flip"], "x")
        self.assertLess(e1, TOL_APPROX)
        page().act_leave()
        page().act_adjust(False)
        wait(30, "leave")
        say("F5 even: %s %s site %d: %r; flip none stands (level 2 up to %.1f px off the true centres, pitch %.0f); "
            "Flip x by hand: %.3f px" % (name, ca, site, s["flip_words"], e0, pitch, e1))

    def test_D4_the_pins_scale_on_an_approximate_csv(self):
        """F3 (met since W8-ml-pin-scale, D-56, E-528): on `placed_approx` the placing scale is the csv fitted on the
        peaks, snapped to a known pixel size (the old fit of pixels on the csv's own wrong coordinates read 0.45 to
        6.84 % low): with the truth's turn and flip, every csv and care area gives px_per_unit within 0.5 % and puts
        the csv's positions on csv_px within 1 px."""
        import numpy as np
        rows, bad = [], []
        for name, e in sorted(_APP["A"]["csv"].items()):
            for ca, ce in sorted(e["careareas"].items()):
                site = next(x for x in ce["sites"] if not e["sites"][str(x)]["blank"])
                open_place("approx", name, ca, site)
                user_pin("approx", name, site, roi=False)
                t = ce["placement"]
                page().act_orient(float(t["turn_deg"]), str(t["flip"]))
                wait(60, "orient")
                s = ps()
                k = float(s["work"]["scale_x"])
                rel = k / t["px_per_unit"] - 1.0
                e_csv = float(np.abs(placed_now() - site_truth("approx", name, site, "csv_px")).max())
                e_grid = float(np.nanmax(np.abs(np.asarray(page().pin.grid_px, dtype=float)
                                                - site_truth("approx", name, site))))
                rows.append("%s %s site %d: scale %.6g (truth %g, %+.2f %%), csv markers up to %.2f px from csv_px, "
                            "level 2 %.2f px from the true centres" % (name, ca, site, k, t["px_per_unit"], 100 * rel,
                                                                       e_csv, e_grid))
                if abs(rel) > 0.005 or e_csv > TOL_APPROX:
                    bad.append("%s %s" % (name, ca))
                page().act_leave()
                wait(30, "leave")
        say("F3 the pin's scale on placed_approx:\n  [place]   " + "\n  [place]   ".join(rows))
        self.assertEqual(bad, [])


# ============================================================ E: the budgets of ui.md 9 for the screen (D-54)

def pump_held(timeout=120.0, sample=None):
    """Pump the event loop as the main loop does until the application is idle; returns (the longest single pump in
    s, the pumps, the elapsed s). One pump = root.update() + JobManager.poll(8 ms), the Tk thread's work between two
    returns to the loop. `sample()`, when given, is called after each pump (outside its timing)."""
    app = _APP["app"]
    end = time.monotonic() + timeout
    held, quiet, n, t_start = 0.0, 0, 0, time.perf_counter()
    while time.monotonic() < end:
        t0 = time.perf_counter()
        app.root.update()
        app.jobs.poll(8)
        app.root.update_idletasks()
        held = max(held, time.perf_counter() - t0)
        n += 1
        if sample is not None:
            sample()
        busy = bool(app.jobs.active_jobs()) or app.jobs.pending_events() > 0 or bool(app._pending) or not app.ready
        quiet = 0 if busy else quiet + 1
        if quiet >= 3:
            break
        time.sleep(0.001)
    return held, n, time.perf_counter() - t_start


class E_BudgetTest(unittest.TestCase):
    """F7: 600 markers on a 2048 px image (LOT09_W01, written by the test): a site's draw, a pick, a drag step and
    a site step each hold the Tk thread under 50 ms; the profiles and the fit run as jobs while the thread stays
    free."""

    def test_E1_600_markers_on_2048_px(self):
        import numpy as np
        open_place("big", BIG, "LE500", 1)
        whole_roi()
        s = ps()
        self.assertEqual(tuple(s["size"]), (BIG_SIZE, BIG_SIZE))
        tp = _APP["B"][1]
        p = page()
        click_profile(p.yprof, tp[0, 1])
        show_csv_plot()
        click_point(p.pos_plot, 0)
        click_profile(p.xprof, tp[0, 0])
        wait(120, "big pin")
        s = ps()
        self.assertTrue(s["pinned"], s["words"])
        e = float(np.abs(placed_now() - tp).max())
        self.assertLess(e, TOL_PLACED)
        self.assertTrue(press("use_btn"))
        wait(60, "big use")
        readings = {}
        base0 = S.quiet_baseline()
        # a site step (Right): the new image read in a job, then its image and 600 markers drawn
        for k in range(4):                        # Right, Left, Right, Left: back on site 1
            gc.collect()
            page().act_step(1 if k % 2 == 0 else -1)
            held, n, el = pump_held()
            readings.setdefault("site_step", []).append(held)
            self.assertEqual(ps()["marks"], 600)
        # the draw alone: the page's image and its 600 markers drawn again
        for _ in range(3):
            gc.collect()
            t0 = time.perf_counter()
            p.img.redraw()
            p.img.update_idletasks()
            readings.setdefault("draw", []).append(time.perf_counter() - t0)
        self.assertEqual(p.img.drawn_marks, 600)
        # a pick: a click on a marker rings it and its point on the csv's plot
        c = p.img.to_canvas(placed_now()[123])[0]
        for _ in range(3):
            gc.collect()
            t0 = time.perf_counter()
            ev(p.img, "<Motion>", round(c[0]), round(c[1]))
            ev(p.img, "<ButtonPress-1>", round(c[0]), round(c[1]))
            ev(p.img, "<ButtonRelease-1>", round(c[0]), round(c[1]))
            readings.setdefault("pick", []).append(time.perf_counter() - t0)
        self.assertEqual(p.pos_plot.marked(), 123)
        # a drag step: Adjust by hand, Drag, one pointer move (the preview moves the 600 markers)
        p.act_adjust(True)
        p.act_drag(True)
        a = p.img.to_canvas([BIG_SIZE / 2.0, BIG_SIZE / 2.0])[0]
        ev(p.img, "<ButtonPress-1>", a[0], a[1])
        for k in range(1, 4):
            gc.collect()
            t0 = time.perf_counter()
            ev(p.img, "<B1-Motion>", int(a[0]) + 6 * k, int(a[1]) + 3 * k)
            p.img.update_idletasks()
            readings.setdefault("drag", []).append(time.perf_counter() - t0)
        ev(p.img, "<ButtonRelease-1>", int(a[0]) + 18, int(a[1]) + 9)
        held_drop, _n, _el = pump_held()
        readings["drag"].append(held_drop)
        p.act_leave()
        p.act_drag(False)
        p.act_adjust(False)
        wait(60, "leave")
        # the profiles (a thread job) after an ROI: the call returns at once, the Tk thread stays free
        t0 = time.perf_counter()
        p.act_set_roi((20, 20, BIG_SIZE - 21, BIG_SIZE - 21))
        call_roi = time.perf_counter() - t0
        running_roi = dict(ps()["running"])
        held_roi, n_roi, el_roi = pump_held()
        # the fit of the other site (a process job)
        tp = _APP["B"][1]
        click_profile(p.yprof, tp[0, 1])
        show_csv_plot()
        click_point(p.pos_plot, 0)
        click_profile(p.xprof, tp[0, 0])
        wait(120, "pin again")
        t0 = time.perf_counter()
        self.assertTrue(p.act_fit_sites())
        call_fit = time.perf_counter() - t0
        running_fit = dict(ps()["running"])
        held_fit, n_fit, el_fit = pump_held(240)
        fit = ps()["fit"]
        self.assertIsNotNone(fit, ps()["fit_words"])
        got = {int(x): off for x, off, ok in fit["sites"]}
        self.assertLess(max(abs(got[2][0] - BIG_SHIFT[2][0]), abs(got[2][1] - BIG_SHIFT[2][1])), 1.0, got)
        p.act_leave()
        wait(60, "leave")
        base1 = S.quiet_baseline()
        self.assertTrue(running_roi, "the profiles did not run as a job")
        self.assertTrue(running_fit, "the fit did not run as a job")
        med = {k: float(np.median(v)) for k, v in readings.items()}
        what = ("600 markers on 2048 px in the window: draw %s, pick %s, drag %s, site step %s ms (median of 3: %s); "
                "profiles job: call %.1f ms, longest hold %.1f ms over %d pumps in %.2f s; fit job: call %.1f ms, "
                "longest hold %.1f ms over %d pumps in %.2f s; machine %s / %s" % (
                    [round(1000 * x, 1) for x in readings["draw"]], [round(1000 * x, 1) for x in readings["pick"]],
                    [round(1000 * x, 1) for x in readings["drag"]], [round(1000 * x, 1) for x in readings["site_step"]],
                    {k: round(1000 * v, 1) for k, v in med.items()}, 1000 * call_roi, 1000 * held_roi, n_roi, el_roi,
                    1000 * call_fit, 1000 * held_fit, n_fit, el_fit, base0, base1))
        say("F7 " + what)
        for k in ("draw", "pick", "drag", "site_step"):
            with self.subTest(step=k):
                S.check_budget(self, med[k], 0.05, "%s: %.1f ms" % (k, 1000 * med[k]), [base0, base1],
                               key="e2e.place_2048.%s" % k)
        for k, v in (("profiles_held", held_roi), ("fit_held", held_fit)):
            with self.subTest(step=k):
                S.check_budget(self, v, 0.05, "%s: %.1f ms" % (k, 1000 * v), [base0, base1],
                               key="e2e.place_2048.%s" % k)


# ============================================ F: the Position features page (F8, W8-ui-position-features; D-56)

def posfeat():
    return _APP["feat"].posfeat


def pf_state():
    return fst()["posfeat"]


def open_posfeat(kind, name, ca):
    """The Position features page on a folder, its care area picked (what the user does: folder, page, care area)."""
    tab = _APP["feat"]
    _APP["app"].select_tab("imgfeat")
    tab.test_action("select_folders", folders=[folder_of(kind, name)])
    wait(120, "select %s" % name)
    tab.test_action("set_page", page="posfeat")
    wait(120, "posfeat page")
    tab.act_posfeat("set_carearea", ca=ca)
    wait(120, "posfeat care area")
    return pf_state()


def drag_box(view, box):
    """The ROI as a drag on a mean structure view, Draw mode on: from the top-left pixel edge to the bottom-right one
    (`box` in the picture's pixel edges, as the page keeps it); the drag's own rounding lands on `box`."""
    a = view.to_canvas([box[0] - 0.45, box[1] - 0.45])[0]
    b = view.to_canvas([box[2] - 0.55, box[3] - 0.55])[0]
    ev(view, "<ButtonPress-1>", a[0], a[1])
    for f in (0.3, 0.7, 1.0):
        ev(view, "<B1-Motion>", a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))
    ev(view, "<ButtonRelease-1>", b[0], b[1])


def ensure_accepted(kind, name, ca):
    """The placement of csv `name` in care area `ca` stored, refined and accepted as the owner does it (the Place
    page's walk); nothing is done when D1 left it so."""
    did = _APP["ids"][name]
    if _APP["app"].ws.placement_accepted(did, ca).accepted:
        return False
    site = truth_of(kind)["csv"][name]["careareas"][ca]["sites"][0]
    open_place(kind, name, ca, site)
    user_pin(kind, name, site)
    for b, w in (("use_btn", "use"), ("fit_btn", "fit"), ("use_btn", "use offsets"), ("refine_btn", "refine"),
                 ("score_btn", "score"), ("accept_btn", "accept")):
        assert press(b), b
        wait(600, w)
    assert _APP["app"].ws.placement_accepted(did, ca).accepted, ps()["proof_words"]
    return True


def ensure_features(kind, name, ca):
    """Image features kept and their tables on the Position features page of csv `name` and care area `ca` (what F8
    leaves; walked here when a test runs alone): the placement accepted, an ROI set kept, Compute features."""
    ensure_accepted(kind, name, ca)
    pf = open_posfeat(kind, name, ca)
    p = posfeat()
    if p.corr is not None and p.corr_table._rows:
        return
    if not pf["roiset_kept"]:
        m = pf["mean"]
        ox, oy = (int(round(v)) for v in m["origin"])
        w, h = m["size"]
        p.act_add_roi("core", (ox - 2, oy - 2, ox + 3, oy + 3))
        p.act_add_roi("bg", (w - 4, h - 4, w - 1, h - 1))
        p.act_reference(name="bg")
        p.keep_btn.invoke()
        wait(60, "keep rois")
    p.act_set_channels(list(p._ch_vars))
    assert p.act_compute(), pf_state()["why_not"]
    pump_held(300)
    assert p.corr is not None and p.corr_table._rows, pf_state()["kept_words"]


class F_PosFeatTest(unittest.TestCase):
    """F8 on LOT07_W01 LE500 of `placed_approx` (the csv only near the structures; accepted by D1, else walked here):
    refused without a proof (LOT07_W02 LE500, nothing stored), the ROIs drawn on the mean structure and kept, the
    feature job with progress and Cancel and a free window, the Correlations and Jumps tables, the Model tab's list,
    and the stale words. The tests run in name order and each leaves what the next reads."""
    NAME, CA = "LOT07_W01", "LE500"
    NO_PROOF = "LOT07_W02"
    state = {}

    @classmethod
    def setUpClass(cls):
        cls.state["walked"] = ensure_accepted("approx", cls.NAME, cls.CA)
        _APP["tab"].test_action("set_page", page="images")

    def test_F8_1_refused_without_a_proof(self):
        """Computing is refused with the proof's words while the care area has no accepted placement; nothing is
        offered on the mean structure (nothing refined), nothing is kept."""
        name, ca = self.NO_PROOF, "LE500"
        did = _APP["ids"][name]
        ws = _APP["app"].ws
        self.assertFalse(ws.placement_accepted(did, ca).accepted)
        pf = open_posfeat("approx", name, ca)
        self.assertEqual((pf["csv"], pf["carearea"]), (name, ca))
        self.assertFalse(pf["accepted"])
        self.assertTrue(pf["why_not"], pf)
        self.assertFalse(pf["buttons"]["compute_btn"])
        self.assertFalse(pf["buttons"]["draw_btn"], "a ROI can be drawn on no mean structure")
        self.assertIsNone(pf["mean"])
        self.assertFalse(posfeat().act_compute())
        pf = pf_state()
        self.assertTrue(pf["kept_words"].startswith("Not computed"), pf["kept_words"])
        self.assertIsNone(pf["computed"])
        self.assertFalse(pf["running"], pf["running"])
        self.assertFalse(ws.position_features(did, ca))
        say("F8 refused: %s %s: %r; why: %r" % (name, ca, pf["kept_words"][:150], pf["why_not"][:150]))

    def test_F8_2_rois_drawn_on_the_mean_structure_and_kept(self):
        """An ROI drawn on the mean structure (Draw, a drag) is named and listed in nm; Keep ROI set keeps the set for
        the care area; the page holds it for this csv and care area and not for another care area of the csv or
        another csv."""
        name, ca = self.NAME, self.CA
        ws = _APP["app"].ws
        pf = open_posfeat("approx", name, ca)
        self.assertTrue(pf["accepted"], pf["proof_words"])
        m = pf["mean"]
        self.assertIsNotNone(m, pf["mean_error"])
        self.assertEqual(m["unit_nm"], 1000.0)
        p = posfeat()
        ox, oy = (int(round(v)) for v in m["origin"])
        w, h = m["size"]
        want = {"core": (ox - 2, oy - 2, ox + 3, oy + 3), "bg": (w - 4, h - 4, w - 1, h - 1)}
        for nm, box in want.items():
            p.name_var.set(nm)
            p.act_draw()
            self.assertEqual(p.mean_view.mode(), "roi")
            drag_box(p.mean_view, box)
            _APP["app"].root.update()
        pf = pf_state()
        got = dict(pf["rois"])
        self.assertEqual(sorted(got), ["bg", "core"], pf["roi_words"])
        for nm, box in want.items():
            self.assertLessEqual(max(abs(a - b) for a, b in zip(got[nm], box)), 1.0, (nm, got[nm], box))
        self.assertEqual(len(p.roi_tree.get_children()), 2)
        p.roi_tree.selection_set("bg")
        p.act_reference()
        self.assertEqual(pf_state()["reference"], "bg")
        p.roi_tree.selection_set(())
        self.assertTrue(pf_state()["buttons"]["keep_btn"])
        p.keep_btn.invoke()
        wait(60, "keep rois")
        kept = ws.roi_set(ca)
        self.assertIsNotNone(kept)
        by = {r["name"]: r for r in kept["rois"]}
        self.assertEqual(sorted(by), ["bg", "core"])
        self.assertEqual(kept["reference"], "bg")
        px_nm = m["px_per_nm"][0]
        core = by["core"]
        self.assertAlmostEqual((core["x1"] - core["x0"]) * px_nm, got["core"][2] - got["core"][0], places=3)
        self.assertLess(abs((core["x0"] + core["x1"]) / 2.0) * px_nm, 1.0)
        self.assertIn("kept", pf_state()["roi_words"])
        # per csv and care area: another care area of the csv, another csv: no ROI drawn there
        pf2 = open_posfeat("approx", name, "LE1000")
        self.assertEqual((pf2["carearea"], pf2["rois"]), ("LE1000", []))
        self.assertIsNone(pf2["roiset_kept"])
        pf3 = open_posfeat("approx", self.NO_PROOF, "LE500")
        self.assertEqual((pf3["csv"], pf3["rois"]), (self.NO_PROOF, []))
        pf4 = open_posfeat("approx", name, ca)
        self.assertEqual(sorted(n for n, _b in pf4["rois"]), ["bg", "core"])
        self.assertEqual(pf4["reference"], "bg")
        say("F8 ROIs: core %s, bg %s drawn by drag on the mean structure (%s, %d patches, %.4g px/nm); kept as nm: core "
            "x %+.1f..%+.1f; back on LOT07_W01 LE500 the page lists %s, reference %s; LE1000 and %s: none"
            % (got["core"], got["bg"], m["channel"], m["n_used"], px_nm, core["x0"], core["x1"],
               [n for n, _b in pf4["rois"]], pf4["reference"], self.NO_PROOF))

    def test_F8_3_cancel_stops_the_job_and_keeps_nothing(self):
        """Compute features starts a job (running, progress, Cancel enabled); Cancel stops it: nothing is kept and the
        words say so."""
        name, ca = self.NAME, self.CA
        did = _APP["ids"][name]
        ws = _APP["app"].ws
        open_posfeat("approx", name, ca)
        p = posfeat()
        self.assertFalse(ws.position_features(did, ca), "a table is kept already")
        p.act_set_channels(["internal"])
        self.assertTrue(pf_state()["buttons"]["compute_btn"], pf_state()["why_not"])
        self.assertFalse(pf_state()["buttons"]["cancel_btn"])
        p.compute_btn.invoke()
        s = pf_state()
        self.assertTrue(s["running"], "no job started")
        self.assertTrue(s["buttons"]["cancel_btn"])
        self.assertFalse(s["buttons"]["compute_btn"])
        p.cancel_btn.invoke()
        s = pf_state()
        self.assertFalse(s["running"])
        self.assertFalse(s["buttons"]["cancel_btn"])
        self.assertTrue(s["kept_words"].startswith("Cancelled"), s["kept_words"])
        held, n, el = pump_held(120)
        s = pf_state()
        self.assertIsNone(s["computed"], "the cancelled job delivered a table")
        self.assertFalse(ws.position_features(did, ca))
        self.assertTrue(s["kept_words"].startswith("Cancelled"), s["kept_words"])
        self.assertFalse(s["running"])
        say("F8 cancel: the job ran, Cancel stopped it; nothing kept ('%s'); %d pumps in %.2f s, longest %.1f ms"
            % (s["kept_words"], n, el, 1000 * held))

    def test_F8_4_compute_as_a_job_with_progress_the_window_stays_free(self):
        """Compute features: a thread job reads the images (progress), a process job makes the features, the table is
        kept; meanwhile the Tk thread is never held long and a click on the table switch is answered."""
        import numpy as np
        name, ca = self.NAME, self.CA
        did = _APP["ids"][name]
        ws = _APP["app"].ws
        open_posfeat("approx", name, ca)
        p = posfeat()
        p.act_set_channels(list(p._ch_vars))          # every channel the folder has: the job has work to do
        seen = {"running": set(), "value": [], "mode": set(), "switch": 0}

        def sample():
            seen["running"].update(p.running)
            seen["mode"].add(str(p.bar_busy.cget("mode")))
            seen["value"].append(float(p.bar_busy.cget("value")))
            if len(seen["value"]) in (5, 10):          # the user clicks the tables' switch while it works
                p.table_seg.set("jump")
                p.act_table("jump")
                p.act_table("corr")
                seen["switch"] += 1
        base0 = S.quiet_baseline()
        t0 = time.perf_counter()
        call = time.perf_counter()
        p.compute_btn.invoke()
        call = time.perf_counter() - call
        self.assertTrue(pf_state()["running"])
        held, n, el = pump_held(300, sample)
        base1 = S.quiet_baseline()
        s = pf_state()
        self.assertIsNotNone(s["computed"], s["kept_words"])
        self.assertTrue(ws.position_features(did, ca), "no table kept")
        self.assertTrue(seen["running"] >= {"features"}, seen["running"])
        self.assertGreater(max(seen["value"]), 0.0, "the progress bar never moved")
        self.assertIn("indeterminate", seen["mode"])        # the process job's phase has no fraction
        self.assertEqual(s["running"], {})
        self.assertFalse(s["buttons"]["cancel_btn"])
        self.assertTrue(s["buttons"]["compute_btn"])
        self.assertEqual(s["table_page"], "corr")
        self.assertGreater(s["corr_rows"], 0)
        self.assertEqual(s["jump_rows"], s["computed"]["columns"])
        self.assertTrue(s["kept_words"], "nothing says what was kept")
        _APP["pf_compute"] = dict(call=call, held=held, pumps=n, elapsed=el, base=(base0, base1),
                                  progress=max(seen["value"]), phases=sorted(seen["running"]))
        say("F8 compute: %s; %s; job phases %s, bar max %.2f modes %s; call %.1f ms, %d pumps in %.2f s, the Tk thread's "
            "longest hold %.1f ms, %d clicks on the switch answered; machine %s / %s" % (
                s["computed"]["words"][:1], s["kept_words"][:100], sorted(seen["running"]), max(seen["value"]),
                sorted(seen["mode"]), 1000 * call, n, el, 1000 * held, seen["switch"], base0, base1))
        self.assertEqual(seen["switch"], 2)
        S.check_budget(self, held, 0.05, "posfeat job, the Tk thread's longest hold: %.1f ms" % (1000 * held),
                       [base0, base1], key="e2e.posfeat_job.held")

    def test_F8_5_correlations_core_above_chance_background_not(self):
        """The Correlations table: the core ROI's mean against GLR_FSW_L0 is above chance with r near the truth's
        (scores[...]["true"]); the background ROI's mean is not above chance; the csv's null feature is not either; no
        image feature stands against itself; the Jumps table has a row per feature."""
        name, ca = self.NAME, self.CA
        truth_r = _APP["A"]["scores"][name][ca]["true"]
        open_posfeat("approx", name, ca)
        p = posfeat()
        self.assertIsNotNone(p.corr, "F8_4 left no table")
        ct = p.corr.table
        ch = "internal"
        fsw, null = _APP["A"]["check_feature"], _APP["A"]["null_feature"]
        self.assertFalse(ct["feature"].astype(str).str.startswith("IMG_").any())
        row = ct.loc[(ct["image_feature"] == "IMG_%s_core_mean" % ch) & (ct["feature"] == fsw)].iloc[0]
        bg = ct.loc[(ct["image_feature"] == "IMG_%s_bg_mean" % ch) & (ct["feature"] == fsw)].iloc[0]
        nul = ct.loc[(ct["image_feature"] == "IMG_%s_core_mean" % ch) & (ct["feature"] == null)].iloc[0]
        self.assertTrue(bool(row["above"]), row.to_dict())
        self.assertLess(abs(float(row["r"]) - truth_r), 0.08, (row.to_dict(), truth_r))
        self.assertFalse(bool(bg["above"]), bg.to_dict())
        self.assertFalse(bool(nul["above"]), nul.to_dict())
        self.assertGreater(float(row["r"]), float(row["chance"]))
        s = pf_state()
        self.assertEqual(s["jump_rows"], s["computed"]["columns"])
        self.assertGreater(s["jump_rows"], 0)
        p.act_table("jump")
        self.assertEqual(pf_state()["table_page"], "jump")
        _APP["app"].root.update()
        self.assertTrue(p.jump_table.winfo_ismapped() and not p.corr_table.winfo_ismapped())
        jt = p.jump_table._rows
        p.act_table("corr")
        _APP["app"].root.update()
        self.assertTrue(p.corr_table.winfo_ismapped() and not p.jump_table.winfo_ismapped())
        say("F8 correlations (%d rows, chance %.3f): core mean ~ %s r %+.3f n %d above %s (truth %+.4f); bg mean r %+.3f "
            "above %s; core mean ~ %s r %+.3f above %s | jumps: %d rows, first %r | words: %s" % (
                len(ct), p.corr.chance_csv, fsw, row["r"], row["n"], row["above"], truth_r, bg["r"], bg["above"], null,
                nul["r"], nul["above"], len(jt), jt[0][:3] if jt else None, s["table_words"].replace("\n", " | ")[:200]))

    def test_F8_6_the_model_tab_lists_the_image_features(self):
        """The Model tab lists the image features at the positions as position features, in the csv feature's own
        location group (not "Image set"); IMG_DX / IMG_DY as moves."""
        name, ca = self.NAME, self.CA
        app = _APP["app"]
        want = "IMG_internal_core_mean"
        app.set_context(sem_dataset=name, carearea=ca)
        app.select_tab("model")
        wait(240, "model tab")
        try:
            ms = app.tab("model").test_state()
            groups, kinds = dict(ms["candidates"]), ms["img_kinds"]
            fsw = _APP["A"]["check_feature"]
            self.assertEqual(kinds.get(want), "position", sorted(kinds)[:12])
            self.assertEqual(kinds.get("IMG_DX"), "move")
            self.assertFalse(str(groups.get(want)).startswith("Image set"), groups.get(want))
            self.assertEqual(groups.get(want), groups.get(fsw))
            say("F8 Model tab: %s listed as %r in group %r (as %s: %r); IMG_DX %r; %d image candidates" % (
                want, kinds.get(want), groups.get(want), fsw, groups.get(fsw), kinds.get("IMG_DX"), len(kinds)))
        finally:
            app.select_tab("images")
            wait(60, "images again")

    def test_F8_7_stale_words_when_the_roi_set_changes(self):
        """Keeping another ROI set after a compute makes the table stale and the page says what changed (ROI); keeping
        the first set again makes it hold again."""
        name, ca = self.NAME, self.CA
        did = _APP["ids"][name]
        ws = _APP["app"].ws
        pf = open_posfeat("approx", name, ca)
        p = posfeat()
        self.assertTrue(ws.position_features(did, ca), "F8_4 kept no table")
        self.assertNotIn("no longer hold", pf["kept_words"])
        first = ws.roi_set(ca)
        p.act_remove(name="bg")
        p.keep_btn.invoke()
        wait(60, "keep another set")
        s = pf_state()
        say("F8 stale: after the set without bg: %r" % s["kept_words"])
        self.assertIn("no longer hold", s["kept_words"])
        self.assertIn("ROI", s["kept_words"])
        self.assertFalse(ws.position_features(did, ca))
        # the first set again: the table holds again
        p.act_add_roi("bg", dict(pf["rois"])["bg"])
        p.act_reference(name="bg")
        self.assertEqual(pf_state()["reference"], "bg")
        p.keep_btn.invoke()
        wait(60, "keep the first set")
        self.assertEqual(ws.roi_set(ca), first)
        s = pf_state()
        self.assertNotIn("no longer hold", s["kept_words"], s["kept_words"])
        self.assertTrue(ws.position_features(did, ca), s["kept_words"])


# ======================================= G: three additions to the Place page (W8-ui-position-features; D-56, E-522/3/7)

class G_PlaceAdditionsTest(unittest.TestCase):

    def test_G1_a_typed_pixel_size_wins_and_clearing_brings_the_automatic_back(self):
        """F3 (D-56): the pixel size field shows the size in force and where it comes from; a typed size wins over the
        tiff's and the fit (the scale follows it: unit nm / typed nm per px) and the pin stays on its pick; clearing
        the field (and Return) brings the automatic size and its scale back."""
        name, ca = "LOT08_W01", "LE500"
        site = _APP["A"]["csv"][name]["careareas"][ca]["sites"][0]
        open_place("approx", name, ca, site)
        user_pin("approx", name, site, roi=False)
        p = page()
        s = ps()
        self.assertTrue(s["pinned"], (s["words"], s["message"], s["picks"], s["roi"], s["polarity"], s["guess"],
                                      s["crop"], s["channel"], s["size"], s["peaks"], s["pitch"]))
        k_auto = float(s["work"]["scale_x"])
        num, src, whole = s["pixel"]
        self.assertTrue(num and src.startswith("nm/px") and "typed" not in src, s["pixel"])
        auto_nm = float(num)
        self.assertIsNone(s["pixel_typed"])
        self.assertEqual(s["pixel_field"], num)
        unit_nm = k_auto * auto_nm                  # nm per csv unit
        typed = 2.0 * auto_nm
        p.pixel_var.set(("%g" % typed))
        self.assertTrue(p.act_set_pixel(p.pixel_var.get()))       # what Return in the field does
        wait(120, "typed pixel size")
        s = ps()
        self.assertEqual(s["pixel_typed"], typed)
        self.assertEqual(s["pixel"][1], "nm/px typed")
        self.assertEqual(float(s["pixel"][0]), typed)
        self.assertIn("typed", s["pixel"][2])
        k_typed = float(s["work"]["scale_x"])
        self.assertAlmostEqual(k_typed * typed / unit_nm, 1.0, places=3, msg=(k_typed, typed, unit_nm))
        self.assertAlmostEqual(k_typed / k_auto, 0.5, places=3)
        self.assertTrue(s["pinned"])
        # a bad size is refused and changes nothing
        self.assertFalse(p.act_set_pixel("abc"))
        self.assertEqual(ps()["pixel_typed"], typed)
        # cleared: the automatic one
        p.pixel_var.set("")
        self.assertTrue(p.act_set_pixel(p.pixel_var.get()))
        wait(120, "pixel size cleared")
        s = ps()
        self.assertIsNone(s["pixel_typed"])
        self.assertNotIn("typed", s["pixel"][1])
        self.assertEqual(s["pixel_field"], s["pixel"][0])
        k_back = float(s["work"]["scale_x"])
        self.assertAlmostEqual(k_back / k_auto, 1.0, places=4)
        self.assertEqual(float(s["pixel"][0]), auto_nm)
        page().act_leave()
        wait(30, "leave")
        say("F3 pixel size on %s %s: automatic %s nm/px (%s), scale %.6g; typed %g: %s, scale %.6g; cleared: %s nm/px (%s), "
            "scale %.6g" % (name, ca, num, src, k_auto, typed, "wins", k_typed, s["pixel"][0], s["pixel"][1], k_back))

    def test_G2_no_flip_is_proposed_by_a_feature_that_cannot_tell_neighbours_apart(self):
        """F5 (E-523): on LOT08_W01 LE1000 (an even grid, flipped x) the four flips are scored at the comb; the check
        is never a feature that cannot tell neighbours apart, and when the check is one (the fixture's smooth
        GLR_TCD_L0, chosen by hand) the words say it cannot tell and nothing is proposed ("pick it" absent, told
        False). On LOT06_W01 LE1000 of `placed` (turn 90, flip x) no flip is proposed while the turn is untold, and
        Turn 90 scores the flips again about it."""
        smooth = _APP["A"]["smooth_feature"]
        name, ca = "LOT08_W01", "LE1000"
        site = _APP["A"]["csv"][name]["careareas"][ca]["sites"][0]
        open_place("approx", name, ca, site)
        p = page()
        s = user_pin("approx", name, site, roi=False)
        wait(120, "flips")
        fs = ps()["flip_scores"]
        self.assertIsNotNone(fs, ps()["words"])
        self.assertNotIn(fs["check"], fs["blind"], fs["words"])
        self.assertNotEqual(fs["check"], smooth, fs["words"])
        first = fs["words"]
        # the user picks the smooth feature as the check, then picks again
        p.check_var.set(smooth)
        try:
            user_pin("approx", name, site, roi=False)
            wait(120, "flips again")
            fs2 = ps()["flip_scores"]
            self.assertIsNotNone(fs2)
            self.assertEqual(fs2["check"], smooth, fs2["words"])
            self.assertIn(smooth, fs2["blind"], fs2["words"])
            self.assertFalse(fs2["told"], fs2["words"])
            self.assertIn("cannot tell neighbours apart", fs2["words"])
            self.assertNotIn("pick it", fs2["words"])
            self.assertNotIn("pick it", ps()["flip_sentence"])
        finally:
            p.check_var.set("(proposed)")
        page().act_leave()
        wait(30, "leave")
        # an untold turn proposes nothing
        name2, ca2 = "LOT06_W01", "LE1000"
        t = _APP["P"]["csv"][name2]["careareas"][ca2]["placement"]
        site2 = _APP["P"]["csv"][name2]["careareas"][ca2]["sites"][0]
        open_place("placed", name2, ca2, site2)
        user_pin("placed", name2, site2, roi=False)
        wait(120, "flips of the turn")
        s3 = ps()
        fs3 = s3["flip_scores"]
        self.assertIsNotNone(fs3, s3["words"])
        self.assertNotEqual(fs3["check"], smooth)
        untold = not fs3["turn_told"]
        if untold:
            self.assertFalse(fs3["told"], fs3["words"])
            self.assertIn("the turn is not told", fs3["words"])
            self.assertNotIn("pick it", fs3["words"])
        page().act_adjust(True)
        page().act_turn()
        wait(120, "turn 90")
        fs4 = ps()["flip_scores"]
        self.assertIsNotNone(fs4, ps()["words"])
        self.assertTrue(fs4["turn_told"])
        self.assertEqual(float(fs4["turn"]) % 180.0, float(t["turn_deg"]) % 180.0)
        if fs4["told"]:
            from semlab.ui.placing_jobs import way_of
            self.assertEqual(fs4["best"], way_of(float(t["turn_deg"]), str(t["flip"])), fs4["words"])
        page().act_leave()
        page().act_adjust(False)
        wait(30, "leave")
        say("F5 flips: %s %s default check %s (blind %s): %s\n  [place]   check %s by hand: %s\n  [place]   %s %s turn "
            "untold %s: %s\n  [place]   after Turn 90: %s" % (name, ca, fs["check"], fs["blind"], first[:200], smooth,
                                                              fs2["words"][:200], name2, ca2, untold, fs3["words"][:200],
                                                              fs4["words"][:200]))

    def test_G3_an_roi_goes_back_to_whole_when_the_csv_the_care_area_or_the_folder_changes(self):
        """F3 (E-522): an ROI drawn on the Place page stays from site to site and says "ROI w x h px of W x H"; it
        goes back to Whole (no ROI in force, the words without it) when the care area changes, when the csv changes
        and when the folder changes while the csv stays."""
        name, ca = "LOT07_W01", "LE500"
        site = _APP["A"]["csv"][name]["careareas"][ca]["sites"][0]
        s = open_place("approx", name, ca, site)
        whole_roi()
        p = page()
        w, h = ps()["size"]
        steps = []

        def draw():
            drag_roi((8, 8, w - 9, h - 9))
            wait(120, "roi")
            r = ps()["roi"]
            self.assertIsNotNone(r)
            self.assertTrue(ps()["roi_words"].startswith("ROI "), ps()["roi_words"])
            self.assertIn("of %d x %d" % (w, h), ps()["roi_words"])
        draw()
        words = ps()["roi_words"]
        # across sites: stays
        p.act_step(1)
        wait(120, "site")
        self.assertIsNotNone(ps()["roi"], "the ROI went at a site step")
        steps.append("site step: kept")
        p.act_set_site(site)
        wait(120, "site back")
        # the care area changes
        tab = _APP["feat"]
        tab.act_place("set_carearea", ca="LE1000")
        wait(120, "care area")
        s = ps()
        self.assertEqual(s["carearea"], "LE1000")
        self.assertIsNone(s["roi"], "the ROI stayed over a care area change")
        self.assertEqual(s["roi_words"], "")
        steps.append("care area: Whole")
        tab.act_place("set_carearea", ca=ca)
        wait(120, "care area back")
        self.assertIsNone(ps()["roi"])
        # the csv changes
        draw()
        tab.test_action("select_folders", folders=[folder_of("approx", "LOT07_W02")])
        wait(120, "other csv")
        s = ps()
        self.assertEqual(s["csv"], "LOT07_W02")
        self.assertIsNone(s["roi"], "the ROI stayed over a csv change")
        self.assertEqual(s["roi_words"], "")
        steps.append("csv: Whole")
        # the folder changes, the csv does not: LOT07_W02's folder linked to LOT07_W01 by hand
        open_place("approx", name, ca, site)
        whole_roi()
        draw()
        fo = folder_of("approx", "LOT07_W02")
        try:
            tab.test_action("select_folders", folders=[fo])
            wait(120, "folder")
            self.assertTrue(tab.test_action("set_csv", choice=name))
            wait(120, "linked by hand")
            s = ps()
            self.assertEqual(s["csv"], name)
            tab.act_place("set_carearea", ca=ca)
            wait(120, "care area same")
            s = ps()
            self.assertEqual((s["csv"], s["carearea"]), (name, ca))
            self.assertIsNone(s["roi"], "the ROI stayed over a folder change")
            steps.append("folder (same csv and care area): Whole")
        finally:
            tab.test_action("set_csv", choice="LOT07_W02")
            wait(120, "link back")
        say("F3 ROI on the Place page: %r; %s" % (words, "; ".join(steps)))


# ================================================ H: the layout at 1280 x 775 (D-55: nothing cut, nothing crowded)

def seen(name):
    """The window's pixels for main to read (SEMLAB_E2E_CAPTURES=<dir>): the size only, never a position (D-18)."""
    d = os.environ.get("SEMLAB_E2E_CAPTURES", "")
    if not d:
        return
    os.makedirs(d, exist_ok=True)
    try:
        _APP["bg"].capture(_APP["app"].root).save(os.path.join(d, "place_%s_1280x775.png" % name))
    except Exception as e:  # noqa: BLE001 - a capture is for reading, no line depends on it
        sys.stderr.write("capture %s: %s\n" % (name, e))


class H_LayoutTest(unittest.TestCase):
    """D-55 at 1280 x 775 at this machine's 125 % (its 2048 x 1152): what builder-ui's captures showed cut. Each test was
    an expected failure naming builder-ui; builder-ui's fix showed as unexpected successes and the marks are gone
    (W10-qa-fsw-fixture, point 6).

    The scale is the process's, not the machine's: the application asks Windows for real pixels (DPI awareness) when
    it is made, and a process that made a Tk root before (a module of the whole suite) stays at 100 %. So the window
    is sized as the owner's 1280 x 775 at 125 % is in the layout's own pixels: `theme.px(1024)` x `theme.px(620)`
    (1280 x 775 at 125 %, 1024 x 620 at 100 %); the test says which it ran at."""

    @classmethod
    def setUpClass(cls):
        from semlab.ui import theme
        ensure_features("approx", "LOT07_W01", "LE500")
        _APP["tab"].test_action("set_page", page="images")
        app = _APP["app"]
        w, h = theme.px(1024), theme.px(620)
        _APP["h_scale"] = (round(float(app.root.winfo_fpixels("1i")) / 96.0, 3), (w, h))
        app.root.geometry("%dx%d" % (w, h))
        wait(120, "resize %dx%d" % (w, h))
        say("D-55 layout: this process runs at %s of 96 dpi; the window is %d x %d px (the owner's 1280 x 775 at 125 %%)"
            % (_APP["h_scale"][0], w, h))

    @classmethod
    def tearDownClass(cls):
        _APP["app"].root.geometry("1600x900")
        wait(120, "resize back")

    def test_H1_the_status_bar_names_the_care_area_of_the_stored_placement(self):
        """D-55 (met since builder-ui's layout fix, W10; the status bar's message): "Placement stored for csv LOT07_W02, care area LE500." is shown
        whole, its care area's name included (it showed "..., care ." at this size)."""
        name, ca = "LOT07_W02", "LE500"
        did = _APP["ids"][name]
        site = _APP["A"]["csv"][name]["careareas"][ca]["sites"][0]
        open_place("approx", name, ca, site)
        user_pin("approx", name, site, roi=False)
        try:
            self.assertTrue(press("use_btn"))
            wait(60, "use")
            self.assertIsNotNone(_APP["app"].ws.placement(did, ca))
            bar = _APP["app"].status_bar
            whole, shown = bar.message.whole_text, bar.message.shown_text()
            seen("status")
            say("D-55 status bar at 1280x775 (the layout's own pixels): whole %r, shown %r, width %d px" % (whole, shown, bar.message.winfo_width()))
            self.assertIn(ca, whole)
            self.assertIn(ca, shown, "the status message is cut before the care area's name: %r" % shown)
            self.assertFalse(bar.message.is_cut(), shown)
        finally:
            _APP["app"].ws.clear_placement(did, ca)
            page().act_leave()
            _APP["feat"].placement_changed()
            wait(60, "cleared")

    def test_H2_the_correlations_first_column_is_whole(self):
        """D-55 (met since builder-ui's layout fix, W10; the Correlations table): every image feature's name is shown whole in the first column
        (it showed "int...e_mean")."""
        name, ca = "LOT07_W01", "LE500"
        ensure_features("approx", name, ca)
        p = posfeat()
        p.act_table("corr")
        _APP["app"].root.update()
        t = p.corr_table
        self.assertTrue(t._rows, "no rows")
        cut = {}
        for col in t.columns:
            bad = [(i, t.cell_text(i, col.key), col.fmt(t._rows[i][[c.key for c in t.columns].index(col.key)]))
                   for i in range(len(t._rows)) if t.cell_text(i, col.key) != col.fmt(
                       t._rows[i][[c.key for c in t.columns].index(col.key)])]
            cut[col.key] = bad
        seen("correlations")
        say("D-55 Correlations at 1280x775 (the layout's own pixels): widths %s; cut cells per column %s; first rows %s" % (
            {c.key: c.width for c in t.columns}, {k: len(v) for k, v in cut.items()},
            [t.cell_text(i, "image_feature") for i in range(min(3, len(t._rows)))]))
        self.assertEqual(cut["image_feature"], [], cut["image_feature"][:3])

    def test_H2b_the_correlations_and_jumps_headings_are_whole(self):
        """D-55 (met since builder-ui's layout fix, W10; the two tables' header rows): every heading is shown whole (the Correlations table showed
        "Image fe..." over its first column)."""
        ensure_features("approx", "LOT07_W01", "LE500")
        p = posfeat()
        cut = []
        for page_name, t in (("corr", p.corr_table), ("jump", p.jump_table)):
            p.act_table(page_name)
            _APP["app"].root.update()
            for col in t.columns:
                shown = t._fit(col.title, col.width, t._hfont_char())
                if shown != col.title:
                    cut.append((page_name, col.title, shown, col.width))
        p.act_table("corr")
        _APP["app"].root.update()
        seen("table_headings")
        say("D-55 table headings at 1280x775 (the layout's own pixels), cut (table, heading, shown, column px): %s" % cut)
        self.assertEqual(cut, [])

    def test_H3_the_roi_tables_headings_are_whole(self):
        """D-55 (met since builder-ui's layout fix, W10; the ROI table): every heading is whole in its column (the last, "Ref", was cut)."""
        from tkinter import font as tkfont
        from tkinter import ttk
        name, ca = "LOT07_W01", "LE500"
        open_posfeat("approx", name, ca)
        p = posfeat()
        _APP["app"].root.update()
        t = p.roi_tree
        f = tkfont.Font(font=ttk.Style().lookup("Treeview.Heading", "font") or "TkHeadingFont")
        short = []
        out = []
        for cid in ("#0",) + tuple(t.cget("columns")):
            text = str(t.heading(cid, "text"))
            need = f.measure(text)
            have = int(t.column(cid, "width"))
            out.append((cid, text, need, have))
            if have < need + 12:
                short.append((cid, text, need, have))
        seen("roi_table")
        say("D-55 ROI table headings at 1280x775 (the layout's own pixels) (id, text, text px, column px): %s; tree widget %d px" % (
            out, t.winfo_width()))
        self.assertEqual(short, [])

    def test_H4_best_point_is_whole_on_the_place_page(self):
        """D-55 (met since builder-ui's layout fix, W10; the Refine page): "Best point: the centre (11.0, ...); N patches. Click the picture to name
        another." is shown whole (it was cut after "(11.0 ..."). Walked on LOT07_W02 LE1000 (placed, fitted and
        refined here, cleared after)."""
        name, ca = "LOT07_W02", "LE1000"
        did = _APP["ids"][name]
        site = _APP["A"]["csv"][name]["careareas"][ca]["sites"][0]
        open_place("approx", name, ca, site)
        try:
            user_pin("approx", name, site, roi=False)
            for b, w in (("use_btn", "use"), ("fit_btn", "fit"), ("use_btn", "use offsets"), ("refine_btn", "refine")):
                self.assertTrue(press(b), b)
                wait(600, w)
            p = page()
            self.assertIsNotNone(ps()["refined"], ps()["refine_words"])
            if ps()["short"]:
                p.act_side("refine")
                wait(30, "refine page")
            _APP["app"].root.update()
            w = p.best_label
            seen("best_point")
            say("D-55 Best point at 1280x775 (the layout's own pixels): whole %r, shown %r, label %d px" % (w.whole_text, w.shown_text(),
                                                                                   w.winfo_width()))
            self.assertTrue(w.whole_text.startswith("Best point"), w.whole_text)
            self.assertFalse(w.is_cut(), "cut: %r" % w.shown_text())
        finally:
            _APP["app"].ws.clear_placement(did, ca)
            page().act_leave()
            _APP["feat"].placement_changed()
            wait(60, "cleared")


if __name__ == "__main__":
    unittest.main()
