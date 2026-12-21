"""The Images tab (W3-ui-tabs-d; ui.md 7; acceptance F1 to F4, B11, B11a).

The project is tests/ui/fixtures.make_project plus images: sample_data/images/LOT01/W01 copied (25 sites
by 5 channels, read only from sample_data), a corrupt `Internal_Site_99_.tiff` (the bytes of
sample_data/awkward/broken.tiff: a thumbnail that fails), `broken.tiff` and `Internal_Site_x_.tiff`
(unmatched), and renamed copies `S<nnn>_INT.tif` / `S<nnn>_TOPO<k>.tif` in renamed/images (B11).

Every window is App(test_mode=True), cloaked (D-18).
"""
import gc
import os
import shutil
import sys
import tempfile
import time
import unittest

from tests.ui.fixtures import ROOT, make_project

SAMPLE = os.path.join(ROOT, "sample_data")
W01 = os.path.join(SAMPLE, "images", "LOT01", "W01")
MAIN = "GLR_FSW_L0"


def make_image_project(folder):
    make_project(folder, line=False)
    img = os.path.join(folder, "images", "LOT01", "W01")
    os.makedirs(img)
    for n in os.listdir(W01):
        shutil.copyfile(os.path.join(W01, n), os.path.join(img, n))
    broken = os.path.join(SAMPLE, "awkward", "broken.tiff")
    shutil.copyfile(broken, os.path.join(img, "Internal_Site_99_.tiff"))
    shutil.copyfile(broken, os.path.join(img, "broken.tiff"))
    shutil.copyfile(os.path.join(SAMPLE, "awkward", "Internal_Site_x_.tiff"), os.path.join(img, "Internal_Site_x_.tiff"))
    return folder


def make_renamed(folder, sites=range(1, 26)):
    """B11: the sample's W01 images renamed S<nnn>_INT.tif and S<nnn>_TOPO<k>.tif (no built-in rule reads them)."""
    out = os.path.join(folder, "renamed", "images")
    os.makedirs(out)
    for s in sites:
        shutil.copyfile(os.path.join(W01, "Internal_Site_%d_.tiff" % s), os.path.join(out, "S%03d_INT.tif" % s))
        for k in (1, 2):
            shutil.copyfile(os.path.join(W01, "Topography%d_Site_%d.tiff" % (k, s)),
                            os.path.join(out, "S%03d_TOPO%d.tif" % (s, k)))
    return out


class ImagesApp(unittest.TestCase):
    app = None

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="semlab-images-")
        cls._old_home = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(cls.tmp, "home")
        cls.data = make_image_project(os.path.join(cls.tmp, "data"))
        from semlab.ui.app import App
        cls.app = App(workspace=os.path.join(cls.tmp, "ws"), test_mode=True)
        app = cls.app
        assert app.wait_idle(60), "the project did not open"
        reg = app.tab("registry")
        reg.test_action("add_folder", path=cls.data)
        assert app.wait_idle(180), "the scan did not finish"
        assert reg.test_action("create_tem_dataset", name="tem_row7.csv", dataset_name="tem_row7")
        assert app.wait_idle(60)
        app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset="tem_row7")
        assert app.wait_idle(60)
        app.ws.set_main_feature(app.state.tem_dataset, MAIN, carearea="LE500")
        a = app.tab("alignment")
        app.select_tab("alignment")
        assert app.wait_idle(60)
        assert a.test_action("use_alignment", scope="Project", confirm=True)
        assert app.wait_idle(60)
        cls.tab = app.tab("images")
        app.select_tab("images")
        assert app.wait_idle(120)

    @classmethod
    def tearDownClass(cls):
        if cls.app is not None:
            cls.app.close()
            cls.app.jobs.shutdown(wait=True)
            cls.app = cls.tab = None    # W6-ui-after-scope: a closed App held by its class kept its whole graph
        gc.collect()
        if cls._old_home is None:
            os.environ.pop("SEMLAB_HOME", None)
        else:
            os.environ["SEMLAB_HOME"] = cls._old_home
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def idle(self, timeout=120):
        self.assertTrue(self.app.wait_idle(timeout), "the application did not become idle")

    def st(self):
        return self.tab.test_state()


class ImagesTabTest(ImagesApp):
    def test_1_folders(self):
        st = self.st()
        self.assertEqual(st["empty"], "")
        self.assertEqual(len(st["folders"]), 1, st["folders"])
        label, n, lot, wafer, guessed = st["folders"][0]
        self.assertEqual((label, n, lot, wafer, guessed), ("LOT01 / W01", 126, "LOT01", "W01", True))
        self.assertEqual(len(st["selected_folders"]), 1)
        # D-15: the channels the images have, as the owner names them
        self.assertEqual(st["channels"], [("internal", "BSE"), ("topo1", "SE 1"), ("topo2", "SE 2"),
                                          ("topo3", "SE 3"), ("topo4", "SE 4")])
        # Set for the selected folder: the wafer is the user's now (no italics)
        self.assertTrue(self.tab.test_action("set_wafer", lot="LOT01", wafer="W01"))
        self.idle()
        self.assertEqual(self.st()["folders"][0][4], False)

    def test_2_thumbnails_cached_and_failed(self):
        tab = self.tab
        tab.test_action("set_channel", channel="internal")
        self.idle()
        st = self.st()
        self.assertEqual(st["n_cells"], 26)            # 25 sites and the corrupt site 99
        self.assertGreater(st["photos"], 0)
        for i in range(0, 26, 2):                         # every cell once; the corrupt one (site 99) is last
            tab.test_action("scroll_to", index=i)
            self.idle()
        st = self.st()
        bad = [p for p in st["failed"] if p.endswith("Internal_Site_99_.tiff")]
        self.assertEqual(len(bad), 1, (st["failed"], st["visible"]))   # failed, with its reason; nothing stopped
        self.assertTrue(st["failed"][bad[0]])
        self.assertGreater(st["photos"], 0)
        thumbs = self.app.ws.thumbs_dir
        before = sorted(os.listdir(thumbs))
        self.assertGreaterEqual(len(before), 25)
        # F1 in the window: a second pass over every thumbnail creates no file
        tab.png.clear()
        tab.photos.clear()
        tab.failed.clear()
        tab.test_action("set_channel", channel=None)
        self.idle()
        tab.test_action("set_channel", channel="internal")
        self.idle()
        for i in range(0, 26, 2):
            tab.test_action("scroll_to", index=i)
            self.idle()
        self.assertEqual(sorted(os.listdir(thumbs)), before)
        good = [p for p in tab.items["path"] if not p.endswith("_99_.tiff")]
        self.assertEqual(len(good), 25)
        self.assertTrue(all((p, tab.size) in tab.png for p in good))   # every good image passed the pool again
        # the Size slider re-lays the grid; the remembered settings
        tab.test_action("set_size", px=64)
        self.idle()
        st = self.st()
        self.assertEqual(st["size"], 64)
        self.assertGreater(st["photos"], 0)
        self.assertEqual(self.app.settings.get("images.size"), 64)
        self.assertEqual(self.app.settings.get("images.channel"), "internal")
        tab.test_action("set_size", px=128)
        self.idle()

    def test_3_viewer(self):
        tab = self.tab
        tab.test_action("set_channel", channel="internal")
        self.idle()
        tab.test_action("pick", index=0)
        self.idle()
        v = self.st()["viewer"]
        self.assertTrue(v["loaded"])
        sys.stderr.write("[images] viewer: %s loaded in %.3f s (%s)\n" % (
            os.path.basename(v["path"]), self.st()["timing"]["view_load_s"], v["contrast_words"]))
        # W8 (D-50 answer 4): sumExternal, the mean of the four Topography images, is a channel button too
        self.assertEqual(v["channels"], ["internal", "topo1", "topo2", "topo3", "topo4", "sumExternal"])
        self.assertIn("Site %d" % v["site"], v["info"])
        # W15 (brief O): the hover reads the file's own value, with the display value after it
        vals = tab.view.values()
        self.assertIsNotNone(vals)
        self.assertIn("value", tab.view._tip_text((0, 0)))
        self.assertIn("outside", tab.view._tip_text((10 ** 6, 0)))
        self.assertTrue(("die (" in v["info"]) or ("No SEM row" in v["info"]), v["info"])
        tab.test_action("set_contrast", lo=5.0, hi=90.0)
        self.idle()
        self.assertEqual(self.st()["viewer"]["contrast"], (5.0, 90.0))
        tab.test_action("actual_size")
        self.assertAlmostEqual(self.st()["viewer"]["zoom"], 1.0, places=2)
        tab.test_action("fit")
        site0 = v["site"]
        tab.test_action("step", step=1)
        self.idle()
        self.assertNotEqual(self.st()["viewer"]["site"], site0)
        tab.test_action("view_channel", channel="topo2")
        self.idle()
        self.assertEqual(self.st()["viewer"]["channel"], "topo2")
        tab.test_action("view_channel", channel="sumExternal")
        self.idle()
        v = self.st()["viewer"]
        self.assertEqual(v["channel"], "sumExternal")
        self.assertTrue(v["loaded"], v)
        # W11 (E-568): the scan wrote SumEx_Site_<N>.tiff, so the viewer reads that file; a site without it is the
        # derived '<folder>|site <n>|sumExternal' key
        self.assertTrue("|sumExternal" in v["path"] or os.path.basename(v["path"]).startswith("SumEx_Site_"), v["path"])

    def test_4_extract_sets_and_pc(self):
        tab = self.tab
        from semlab.runtime import StallMonitor
        tab.test_action("set_extract", stats=True, pca=True, components=4, channels=["internal"], crop=0, name="bse-01")
        root = self.app.root
        mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
        mon.start()
        self.assertTrue(tab.test_action("extract"))
        self.idle(240)
        rep = mon.report()
        mon.stop()
        st = self.st()
        sys.stderr.write("[images] Extract of 26 BSE images in %.2f s: %s\n" % (
            st["timing"].get("extract_s", float("nan")), StallMonitor.format_report(rep)))
        r = st["extract"]["result"]
        self.assertIsNotNone(r, st["extract"])
        self.assertEqual((r["n_images"], r["n_columns"], len(r["failed"])), (25, 23 + 4, 1))
        s = [x for x in st["sets"] if x["name"] == "bse-01"]
        self.assertEqual(len(s), 1)
        self.assertIn("1 failed", st["result_line"])
        self.assertEqual(st["pc"]["n"], 25)
        self.assertIn("Hover a point", st["pc_hint"])           # a caption, not the title (cut at 1280)
        tab.test_action("pc_hover", index=0)
        self.idle()
        self.assertIn("Site", self.st()["preview"])
        tab.test_action("pc_click", index=3)
        self.idle()
        self.assertEqual(self.st()["page"], "images")
        self.assertTrue(self.st()["viewer"]["loaded"])
        # a name in use asks: keep both (no)
        tab.test_action("set_extract", name="bse-01")
        self.assertTrue(tab.test_action("extract", answer=False))
        self.idle(240)
        self.assertIn("bse-01 (2)", [x["name"] for x in self.st()["sets"]])
        self.assertIn("Replace it", self.st()["question"])
        # Delete asks once and names who used the set
        sid = [x["id"] for x in self.st()["sets"] if x["name"] == "bse-01 (2)"][0]
        self.assertTrue(tab.test_action("delete_set", set_id=sid, confirm=True))
        self.idle()
        self.assertNotIn("bse-01 (2)", [x["name"] for x in self.st()["sets"]])
        self.assertIn("No experiment used it", self.st()["question"])

    def test_5_cancel_leaves_nothing(self):
        tab = self.tab
        n_sets = len(self.st()["sets"])
        tab.test_action("set_extract", channels=["internal", "topo1", "topo2", "topo3", "topo4"], name="cancelled")
        self.assertTrue(tab.test_action("extract"))
        end = time.monotonic() + 60
        while time.monotonic() < end and self.st()["extract"]["progress"] <= 0.0:
            self.app.root.update()
            time.sleep(0.005)
        tab.test_action("cancel_extract")
        self.assertFalse(self.st()["extract"]["running"])
        self.idle()
        self.assertEqual(len(self.st()["sets"]), n_sets)
        left = os.listdir(self.app.store.imgfeat_dir)
        self.assertFalse([n for n in left if n.endswith(".tmp")], left)
        self.assertEqual(len([n for n in left if n.endswith(".csv")]), n_sets)


    def test_6_model_with_the_image_set(self):
        """F3: the set's columns join the pool by lot, wafer and site, the run finishes, its record names
        the set, Load settings ticks it again, and Predict on a csv without images refuses the rows."""
        app = self.app
        self.assertIn("bse-01", [x["name"] for x in self.st()["sets"]])
        m = app.tab("model")
        app.select_tab("model")
        self.idle()
        m.test_action("set_level", level="STR")
        m.test_action("set_alphas", kind="Default")
        m.test_action("set_selection", method="none")
        m.test_action("set_schemes", names=["LODO"])
        self.assertTrue(m.test_action("set_image_set", name="bse-01"))
        self.idle()
        st = m.test_state()
        img = st["image_set"]
        self.assertIsNotNone(img)
        self.assertEqual(len(img["columns"]), 27)
        self.assertTrue(all(c.startswith("IMG_internal_") for c in img["columns"]), img["columns"])
        self.assertIn("IMG_internal_pc1", st["pool"])
        self.assertEqual(st["enters"]["IMG_internal_mean"], "one value per site")
        self.assertGreater(img["dies_with"], 0, img)
        sys.stderr.write("[images] model: %d of %d training dies have images of bse-01\n" % (
            img["dies_with"], img["dies_tem"]))
        line = [x["text"] for x in m.test_state()["readiness"] if x["text"].startswith("Image set bse-01")]
        self.assertTrue(line and "would drop them" in line[0], line)      # W02 has no images
        # W5-data-single-csv: the csv's wafer W02 is named by its csv, as in "All SEM csv"
        m.test_action("set_wafer_use", wafer=("LOT01", "LOT01_grid:W02"), use=False)
        self.idle()
        line = [x["text"] for x in m.test_state()["readiness"] if x["text"].startswith("Image set bse-01")]
        sys.stderr.write("[images] readiness with W02 unticked: %s\n" % line)
        self.assertTrue(m.test_action("run"), [x for x in m.test_state()["readiness"] if not x["ok"]])
        self.idle(300)
        st = m.test_state()
        exp_id = int(st["runs"][0]["exp_id"])
        rec = app.store.get(exp_id)
        im = rec.data["image_feature_set"]
        self.assertEqual(im["name"], "bse-01")
        self.assertEqual(len(im["columns"]), 27)
        self.assertEqual(im["config"]["pca_components"], 4)
        in_model = [f for f in rec.model["features"] if f.startswith("IMG_")]
        ex = app.store.extras(exp_id)
        sys.stderr.write("[images] run #%d: %d rows, R2 %.3f, %d model features of which %d image; dropped %s\n" % (
            exp_id, int(rec.metrics.get("n_rows", 0)), float(rec.metrics.get("r2", float("nan"))),
            len(rec.model["features"]), len(in_model), dict(list((ex.get("dropped_features") or {}).items())[:3])))
        self.assertTrue(in_model, ex.get("dropped_features"))
        # small thing 4: a legend of many dies folds to one line in the title when it would leave the
        # parity plot under 200 px; a wide chart keeps the legend
        from semlab.ui import theme
        from semlab.ui.tabs.model import PARITY_LEGEND_PX, PARITY_PLOT_MIN
        m.test_action("set_page", page="result")
        m.test_action("set_result_chart", which="parity")
        self.idle()
        par = m.test_state()["parity"]
        w = par["px"][0]
        narrow = w - theme.px(PARITY_LEGEND_PX) - theme.px(60) < theme.px(PARITY_PLOT_MIN)
        self.assertEqual(par["legend_folded"], narrow, par)
        self.assertEqual("one colour each" in par["title"], narrow, par)
        sys.stderr.write("[images] parity %d px wide, %d dies: legend folded %s, title %r\n" % (
            w, par["groups"], par["legend_folded"], par["title"]))        # F3: reopened from the record, the set is named on its Data page
        e = app.tab("experiments")
        app.select_tab("experiments")
        e.test_action("reload")
        self.idle()
        e.test_action("select", exp_id=exp_id)
        e.test_action("set_page", page="data")
        self.idle()
        lines = e.test_state()["detail_data"]["data"]
        self.assertTrue(any("Image features: the set bse-01" in x for x in lines), lines)
        # Load settings ticks the set again
        m.test_action("set_image_set", name=None)
        self.idle()
        self.assertIsNone(m.test_state()["image_set"])
        self.assertTrue(e.test_action("load_settings", exp_id=exp_id))
        self.idle()
        self.assertEqual((m.test_state()["image_set"] or {}).get("name"), "bse-01")
        self.assertIn("IMG_internal_pc1", m.test_state()["pool"])
        # Predict on a csv whose sites have no images of the set: refused, with the reason
        app.select_tab("experiments")
        e.test_action("predict", exp_id=exp_id)
        self.idle()
        e.test_action("set_target", value="LOT02_grid")
        self.idle(300)
        p = e.test_state()["predict"]
        self.assertIn("No site of LOT02_grid has images of the set bse-01", p["message"], p)
        e.test_action("set_target", value="LOT01_grid")
        self.idle(300)
        p = e.test_state()["predict"]
        self.assertTrue(any("refused" in w and "bse-01" in w for w in p["warnings"]), (p["message"], p["warnings"]))
        app.select_tab("images")
        self.idle()

    def test_7_image_names_on_renamed_files(self):
        """B11 and F4: the renamed files are unmatched; Add from an example proposes a template that
        matches every S<n>_TOPO<k>; Save reads the names again with no folder walked; extraction names its
        columns from the project's channel."""
        app = self.app
        out = make_renamed(os.path.join(self.tmp, "data2"))
        reg = app.tab("registry")
        reg.test_action("add_folder", path=os.path.dirname(os.path.dirname(out)))
        self.idle(180)
        d = self.tab.test_action("image_names")
        self.idle()
        ps = d.page_state()
        names = [os.path.basename(p) for p in ps["unmatched"]]
        self.assertTrue(all(("S%03d_TOPO1.tif" % s) in names for s in range(1, 26)), names[:5])
        n_before = ps["n_unmatched"]
        self.assertGreaterEqual(n_before, 75)
        d.act_set_template("S_TOPO{k}", "topo{k}")       # no {site}: refused with the reason
        self.assertFalse(d.act_add())
        self.assertIn("{site}", d.page_state()["why"])
        d.act_set_template("S{site}_INT", "sem_int")     # a channel the project names itself
        self.idle()
        self.assertEqual(d.page_state()["preview"]["n_new"], 25)
        self.assertTrue(d.act_add())
        d.act_example("S012_TOPO2.tif", "012", "TOPO2")
        self.idle()
        ps = d.page_state()
        self.assertIn("{site}", ps["template"])
        self.assertEqual(ps["preview"]["n_new"], 50, ps["preview_text"])      # every S<n>_TOPO<k>
        self.assertFalse([u for u in ps["preview"]["unmatched"] if "_TOPO" in os.path.basename(u)])
        preview_channels = list(ps["preview"]["per_channel"])
        sys.stderr.write("[images] Image names preview: %s\n" % ps["preview_text"].replace("\n", " | "))
        self.assertTrue(d.act_add())
        self.idle()
        self.assertIn("matches", d.page_state()["preview_text"])
        d.act_save()
        self.idle()
        ps = d.page_state()
        self.assertTrue(ps["saved"], ps["message"])
        self.assertEqual(ps["n_unmatched"], n_before - 75)
        d.close()
        self.idle()
        st = self.st()
        chans = [c for c, _l in st["channels"]]
        self.assertIn("sem_int", chans)
        # D-37 (E-205): one spelling, the built-in's, in the store and in the preview before it
        self.assertIn("topo2", chans)
        self.assertNotIn("TOPO2", chans)
        self.assertIn("topo2", [c for c, _lab, _n in preview_channels])
        self.tab.channel = "TOPO2"           # a setting stored before D-37 is folded to the stored spelling
        self.tab._build_channel_filter([(c, lab, 0) for c, lab in st["channels"]])
        self.assertEqual((self.tab.channel, app.settings.get("images.channel")), ("topo2", "topo2"))
        self.tab.act_set_channel(None)
        self.idle()
        # F4: extraction names its columns from the project's channel
        folder = [f for f in app.ws.image_folders()["folder"] if "renamed" in f][0]
        self.tab.test_action("select_folders", folders=[folder])
        self.idle()
        self.assertTrue(self.tab.test_action("set_wafer", lot="LOT01", wafer="W01"))   # its folder names no wafer
        self.idle()
        self.tab.test_action("set_extract", stats=True, pca=False, channels=["sem_int"], name="renamed-int")
        self.assertTrue(self.tab.test_action("extract"))
        self.idle(240)
        r = self.st()["extract"]["result"]
        self.assertEqual((r["name"], r["n_images"], len(r["failed"])), ("renamed-int", 25, 0))
        from semlab.ui.images_jobs import site_table_of_set
        site = site_table_of_set(app.store, app.ws, r["set_id"])
        self.assertIn("IMG_sem_int_mean", site.columns)
        self.assertEqual(len(site), 25)
        self.assertEqual(set(site["LOTID"]), {"LOT01"})     # the join of F3 works on the renamed images


N_LARGE = 20000


def make_large_workspace(tmp):
    """A workspace whose image table holds N_LARGE names written straight into its database (no scan):
    hard links to the 25 internal images of sample_data W01 (800 each, under NTFS's 1023), all in one
    folder of LOT01 / W01."""
    import sqlite3
    from semlab.data import Workspace
    folder = os.path.join(tmp, "many", "LOT01", "W01")
    os.makedirs(folder)
    from concurrent.futures import ThreadPoolExecutor
    src = [os.path.join(W01, "Internal_Site_%d_.tiff" % s) for s in range(1, 26)]
    rows = [os.path.join(folder, "Internal_Site_%d_.tiff" % (i + 1)) for i in range(N_LARGE)]

    def link(i):
        try:
            os.link(src[i % 25], rows[i])
        except OSError:
            shutil.copyfile(src[i % 25], rows[i])
    # E-503: the same 20,000 links made on 8 threads (the file system call holds no GIL): 8.4 s one by one
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(link, range(N_LARGE), chunksize=500))
    ws_root = os.path.join(tmp, "ws_large")
    ws = Workspace(ws_root)
    db = ws.db_path
    ws.close()
    con = sqlite3.connect(db)
    with con:
        con.execute("INSERT INTO source(id, path, recursive, added_at) VALUES (1, ?, 1, '2026-12-15T00:00:00')",
                    (os.path.join(tmp, "many"),))
        con.execute("INSERT OR IGNORE INTO wafer(lot, wafer) VALUES ('LOT01', 'W01')")
        wid = con.execute("SELECT id FROM wafer WHERE lot = 'LOT01' AND wafer = 'W01'").fetchone()[0]
        con.execute("INSERT INTO image_folder(folder, wafer_id, wafer_source) VALUES (?, ?, 'path')", (folder, wid))
        con.executemany("INSERT INTO file(id, source_id, path, folder, name, kind, size, mtime) "
                        "VALUES (?, 1, ?, ?, ?, 'image', 1, 0)",
                        [(k + 1, p, folder, os.path.basename(p)) for k, p in enumerate(rows)])
        con.executemany("INSERT INTO image(file_id, channel, site, detector) VALUES (?, 'internal', ?, 'BSE')",
                        [(k + 1, k + 1) for k in range(len(rows))])
    con.close()
    return ws_root


class LargeGridTest(unittest.TestCase):
    """20,000 registered names: scrolling never waits (no Tk gap over 50 ms) and the PhotoImages held
    stay bounded (the cells on screen plus PHOTO_RECENT)."""

    def test_scroll_20000(self):
        from semlab.runtime import StallMonitor
        from semlab.ui.app import App
        from semlab.ui.tabs.images import PHOTO_RECENT
        from tests.ui.helpers import check_budget, idle_lateness
        tmp = tempfile.mkdtemp(prefix="semlab-images-large-")
        old = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(tmp, "home")
        app = None
        try:
            t0 = time.perf_counter()
            ws_root = make_large_workspace(tmp)
            sys.stderr.write("[images] %d names written in %.1f s\n" % (N_LARGE, time.perf_counter() - t0))
            from semlab.ui import theme
            from semlab.ui.settings import WorkspaceSettings
            ws_set = WorkspaceSettings(ws_root).load()      # item 7: a size and channel remembered from before
            ws_set.set("images.size", 96)
            ws_set.set("images.channel", "internal")
            ws_set.save()
            app = App(workspace=ws_root, test_mode=True)
            self.assertTrue(app.wait_idle(120))
            tab = app.tab("images")
            shown = time.perf_counter()
            app.select_tab("images")
            self.assertTrue(app.wait_idle(120))
            first = tab.test_state()["timing"].get("first_thumbs_s")
            st = tab.test_state()
            self.assertEqual(st["n_cells"], N_LARGE)
            self.assertEqual((st["size"], st["cell_px"], st["channel"]), (96, theme.px(96), "internal"))
            tab.test_action("set_size", px=64)
            self.assertTrue(app.wait_idle(120))
            base0 = idle_lateness(app.root)
            root = app.root
            mon = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
            mon.start()
            max_photos, max_items, steps = 0, 0, 0
            g = tab.grid_w
            end = time.perf_counter() + 8.0
            k = 0
            while time.perf_counter() < end:
                k += 1
                if k % 25 == 0:
                    g.canvas.yview_moveto((k * 0.0137) % 1.0)      # a jump of the scroll bar
                    g._sync_rows()
                else:
                    g.scroll_rows(2)                               # a wheel notch
                steps += 1
                t1 = time.perf_counter() + 0.016
                while time.perf_counter() < t1:
                    root.update()
                s = tab.test_state()
                max_photos = max(max_photos, s["photos"])
                max_items = max(max_items, s["canvas_items"])
            rep = mon.report()
            mon.stop()
            self.assertTrue(app.wait_idle(120))
            base1 = idle_lateness(app.root)
            vis = tab.grid_w.visible_range()
            n_vis = vis[1] - vis[0] + 1
            sys.stderr.write("[images] scroll over %d cells, %d steps: %s; photos held max %d (on screen %d + "
                             "recent %d), canvas items max %d; first thumbnails %.2f s after the tab was shown; "
                             "idle p95 %.1f / %.1f ms, cpu %.0f / %.0f %%\n" % (
                                 N_LARGE, steps, StallMonitor.format_report(rep), max_photos, n_vis, PHOTO_RECENT,
                                 max_items, first if first is not None else float("nan"),
                                 base0["p95_ms"], base1["p95_ms"], base0.get("cpu_pct", float("nan")),
                                 base1.get("cpu_pct", float("nan"))))
            made_scroll = len(tab.png)
            # 250 thumbnails made in a region never seen, a screen at a time: the longest Tk gap meanwhile
            g.canvas.yview_moveto(0.6)
            g._sync_rows()
            start = tab.grid_w.visible_range()[0]
            n0 = len(tab.png)
            mon2 = StallMonitor(root.after, interval_ms=10, cancel=root.after_cancel)
            mon2.start()
            t250 = time.perf_counter()
            while len(tab.png) - n0 < 250 and time.perf_counter() - t250 < 60:
                first_v, last_v = tab.grid_w.visible_range()
                if all((tab.items["path"][i], tab.size) in tab.png for i in range(first_v, last_v + 1)):
                    g.scroll_rows(max(1, (last_v - first_v + 1) // g.ncols))
                t1 = time.perf_counter() + 0.02
                while time.perf_counter() < t1:
                    root.update()
            rep2 = mon2.report()
            mon2.stop()
            sys.stderr.write("[images] %d thumbnails made from cell %d in %.2f s: %s; during the fast scroll %d were "
                             "made\n" % (len(tab.png) - n0, start, time.perf_counter() - t250,
                                         StallMonitor.format_report(rep2), made_scroll))
            self.assertGreaterEqual(len(tab.png) - n0, 250)
            self.assertLessEqual(max_photos, 3 * n_vis + PHOTO_RECENT)     # bounded, never 20,000
            self.assertLessEqual(len(tab.photos), 3 * n_vis + PHOTO_RECENT)
            self.assertLess(max_items, 4 * 4 * n_vis + 50)
            check_budget(self, rep2["max_ms"] < 50.0, "making 250 thumbnails: Tk gap %.1f ms (budget 50)"
                         % rep2["max_ms"], [base0, base1],
                         readings=[("ui.images_thumbs_250.gap_max", rep2["max_ms"], 50.0)])
            check_budget(self, rep["max_ms"] < 50.0, "scrolling 20,000 thumbnails: Tk gap %.1f ms (budget 50)"
                         % rep["max_ms"], [base0, base1],
                         readings=[("ui.images_scroll_20000.gap_max", rep["max_ms"], 50.0)])
            del shown
        finally:
            if app is not None:
                app.close()
                app.jobs.shutdown(wait=True)
            gc.collect()
            if old is None:
                os.environ.pop("SEMLAB_HOME", None)
            else:
                os.environ["SEMLAB_HOME"] = old
            shutil.rmtree(tmp, ignore_errors=True)


class ThumbGridCentredTest(unittest.TestCase):
    """W3-ui-tabs-e small thing 2: at a wide window the free width is split on both sides of the cells
    (walk 2048: a dead band right of the last column); a click still finds its cell."""

    def test_centred_and_clicks_find_cells(self):
        from semlab.ui.widgets.thumbgrid import ThumbGrid
        from tests.ui.helpers import background_root
        from semlab.ui import tkthread
        root = background_root("1000x500")
        try:
            g = ThumbGrid(root, photo_of=lambda i: None, failed_of=lambda i: None, label_of=str,
                          tip_of=str, cell_px=128)
            g.pack(fill="both", expand=True)
            g.set_count(40)
            for w in (1000, 1210, 777):
                root.geometry("%dx500" % w)
                root.update()
                g.relayout()
                left, right = g.margins()
                self.assertLessEqual(abs(left - right), 2, (w, left, right, g.ncols))
                x0, y0 = g._origin(0)
                hit = g.index_at(int(x0 - g.canvas.canvasx(0)) + 5, int(y0) + 5)
                self.assertEqual(hit, 0, (w, x0, g.canvas.canvasx(0)))
                self.assertIsNone(g.index_at(1, int(y0) + 5) if left > 6 else None)
        finally:
            root.destroy()
            tkthread.release()


class CoefWordsTest(unittest.TestCase):
    def test_both_coefficients_in_the_hover(self):
        from semlab.ui.coefwords import COEF_BARS_TITLE, coef_tip_lines
        self.assertIn("per 1 SD", COEF_BARS_TITLE)
        t = coef_tip_lines("GLR_FSW_L0", 3.37, 2.478, 1.0)
        self.assertIn("per 1 SD of the feature: 3.37", t)
        self.assertIn("per unit (the formula): 2.478", t)
        self.assertIn("share of folds: 100%", t)

    def test_channel_labels_told_apart(self):
        from semlab.ui.images_jobs import channel_labels
        self.assertEqual(channel_labels(["Internal", "topo1", "TOPO1", "sem_int"]),
                         ["BSE", "SE 1 (topo1)", "SE 1 (TOPO1)", "sem_int"])
        self.assertEqual(channel_labels(["Internal", "topo2"]), ["BSE", "SE 2"])


if __name__ == "__main__":
    unittest.main()
