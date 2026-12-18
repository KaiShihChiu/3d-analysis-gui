"""The csv job at the owner's scale (decision D-60; plan item W12-ml-depth, inbox E-608 and E-609).

The owner's images are 2000 x 2000 px, 30 gaps x 76 lines = 2280 lines a site, 90 sites a wafer. Two things only show there:

- E-608: the comb that lays the csv's rows on the image's lines tried offsets in steps of 2 px and moved only the best one
  onto its lines. With 76 teeth a candidate 1 px off costs 76 * (1/tau)^2 = 3.3 (tau 4.8 px), more than a comb a pair
  period (49 px) off that lost its two end teeth (cost 2), so a site shifted 11.6 px in y was laid one pair too far and
  the per-site gate skipped it. The sweep below shifts sites in x and y up to half a pitch and past it.
- E-609: the csv job held every site's image; `CsvSite.image` may be a function that reads the image, and a site's image
  is let go once its features and gate are made, so the peak does not grow with the number of sites.

The sites are drawn here from qa's generator (the probe `tools.bench.probe_16bit_site` writes the same ones as files).
"""
import gc
import os
import unittest
import weakref

import numpy as np
import pandas as pd

import semlab.ml as ml
from semlab.data import placement as PL
from semlab.ml import csvjob as cj
from semlab.ml import fswlines as fl
from semlab.ml import posfeat as pf_posfeat
from semlab.ml import profiles as pf
from semlab.ml.posfeat import RoiBox, RoiSet

CHECK = "GLR_FSW_L0"
COLS, ROWS = 30, 76
_CACHE = {}
# bytes a site, from `GrowthPerSiteTest` (6 x 6 lines, 10 against 80 sites, tracemalloc): kept result 40 kB measured (its own
# arrays 8 kB; the fit, refinement and proof records hold the rest), traced peak 31 kB, alive after a refinement round 26 kB
# (79 kB when every site's strips were held: the bound sits between). At 2000 x 2000 px, 90 sites: kept 0.71 MB a site.
PER_SITE_KEPT_MAX = 60e3
PER_SITE_PEAK_MAX = 45e3
PER_SITE_ROUNDS_MAX = 45e3


def _params():
    from tools.synth import fsw_recipe as R
    p = R.params_of("LOT11_W01")
    p.update(cols=COLS, pairs=ROWS // 2, margin_x=52.5, margin_y=69.0)
    return p


def draw(seed, site, shift, bits=16, image_of=None):
    """(csv frame, float32 image, truth lines) of one site shifted by `shift` px (x, y); the image is the Internal channel at
    the file's bit depth, 2000 x 1960 (data bar cut off). `image_of`: another site's (seed, site, shift): that image under
    this csv (a field of view that is not this csv's)."""
    from tools.synth import fsw as F
    from tools.synth import fsw_recipe as R
    from tools.synth import images
    from tools.synth import placed as P
    p = _params()
    w0, h, _ = F.image_size(p)
    w = w0 + F.ANCHOR_PAD
    a_clean, _ = F.draw_anchor(h, p)
    k = P.NM_PER_UNIT["um"]
    ysign = float(np.sign(P.placement_matrix(k, 0, "none")[1][1]))
    rng = np.random.RandomState([seed, 2001, site])
    crng = np.random.RandomState([seed, 2002, site])
    clean, bare, lines = F.draw_site(rng, shift, False, None, p)
    keys = sorted(lines)
    S = np.array([(lines[key]["factor"] - 1.0) / p["amp_sd"] for key in keys])
    xi, yi = R.DIES[(site - 1) % 4]
    centre = np.array([(P.DIE_PITCH_NM[0] * xi + F.FIRST_NM[0]) / k, (P.DIE_PITCH_NM[1] * yi + F.FIRST_NM[1]) / k])
    df, keys, nom, err, xy = R._csv_site(crng, {"wafer": "W01"}, (site - 1) % len(R.DIES) + 1, lines, shift, k, centre, ysign,
                                         S, p)           # (qa's csv generator knows 4 dies only)
    src = clean if image_of is None else F.draw_site(np.random.RandomState([image_of[0], 2001, image_of[1]]), image_of[2],
                                                      False, None, p)[0]
    ch = P._channels(np.hstack([src, a_clean]))["internal"]
    rng_img = rng if image_of is None else np.random.RandomState([seed, 2005, site])
    noisy = F.noise(rng_img, ch, p)
    raw = float(rng_img.uniform(*F.GAIN)) * noisy + float(rng_img.uniform(*F.OFFSET))
    arr, _ = F.quantise(raw, bits, [seed, 2003, site, 0])
    rows_ok = h - images.DATA_BAR_ROWS
    return df, np.asarray(arr[:rows_ok], dtype=np.float32), (w, h, rows_ok)


def csv_site(df, site, image):
    rel = df["RELATIVEID"].to_numpy() - 1
    frame = pd.DataFrame({"WAFERXREL": df["WAFERXREL"].to_numpy(float), "WAFERYREL": df["WAFERYREL"].to_numpy(float),
                          "ROW": rel // COLS, "COL": rel % COLS})
    return ml.CsvSite(site, frame, df.index.to_numpy(), df[CHECK].to_numpy(float), image, {"Internal": image})


def roiset():
    return RoiSet("LE500", (60.0, 60.0), (RoiBox("strip3", -4.5, -1.5, 4.5, 1.5), RoiBox("dn", -4.5, -11.5, 4.5, -8.5)), "",
                  (("strip3", "dn"),))


def job_of(sites, size, rows_ok, **kw):
    w, h = size
    return ml.CsvJob("owner", "LE500", sites, (w, h), pf.arithmetic_of(PL), 1000.0, CHECK, roiset(), ["Internal"], "Internal",
                     roi_x=(0, 0, w - 130, rows_ok), roi_y=(0, 0, w - 130, rows_ok), pixel_sizes=[1.0], **kw)


def run_shifts(seed, shifts, bits=16, wrong=None):
    """apply_to_csv on sites with the given csv shifts (px, x and y), the first site always unshifted (it is the reference
    the others are placed against). Returns the result and the verdict per shift."""
    sites, size, rows_ok = [], None, None
    allshifts = [(0.0, 0.0)] + [tuple(float(v) for v in s) for s in shifts]
    for i, sh in enumerate(allshifts):
        df, img, (w, h, rows_ok) = draw(seed, i + 1, sh, bits, None if wrong != i else (seed + 100, 99, (0.0, 0.0)))
        df = df.copy()
        df["SITE"] = i + 1
        sites.append(csv_site(df, i + 1, img))
        size = (w, h)
    r = cj.apply_to_csv(job_of(sites, size, rows_ok))
    return r, {int(g.site): g for g in r.gates}


# the first is the probe's own case (E-608: 1.93, 11.61 px skipped before); up to half a pitch (y: 24.5 px between lines,
# x: 59 px between gaps; half = 12 and 29), both signs, and a corner
SWEEP = [(11.0, 13.0), (-11.0, -13.0), (12.0, -12.0), (-12.0, 12.0), (0.0, 12.0), (0.0, -12.0), (12.0, 0.0), (-12.0, 0.0),
         (3.0, -26.0), (-40.0, 3.0)]      # the last two: past a line pitch in y and past half a gap in x (kept to 28 and 45 px)


class OwnerScaleTest(unittest.TestCase):
    def test_a_site_shifted_up_to_half_a_pitch_is_kept_on_two_seeds(self):
        out = []
        for seed, bits in ((7, 16), (8, 8)):
            r, g = run_shifts(seed, SWEEP, bits)
            self.assertEqual(r.state, "done", r.reason)
            for i, sh in enumerate(SWEEP):
                gate = g[i + 2]
                out.append("seed %d %d-bit shift %s: score %.2f chance %.2f" % (seed, bits, sh, gate.score, gate.chance))
                self.assertTrue(gate.passed, "seed %d shift %s: %s" % (seed, sh, gate.reason))
                self.assertGreater(gate.score, 0.2, "seed %d shift %s: a score of a site laid on its own lines" % (seed, sh))
                self.assertEqual((gate.lines_found, gate.lines_asked), (ROWS, ROWS))
        print("[owner scale sweep]\n  " + "\n  ".join(out))

    def test_a_field_of_view_that_is_not_the_csvs_is_still_refused(self):
        for seed in (7, 8):
            r, g = run_shifts(seed, [(3.0, 3.0), (5.0, -4.0)], 16, wrong=1)       # site 2 gets another field of view
            self.assertTrue(g[1].passed and g[3].passed, "%s" % r.reason)
            self.assertFalse(g[2].passed, "seed %d: another field of view was kept (score %.2f, chance %.2f)" % (
                seed, g[2].score, g[2].chance))
            print("[owner scale wrong view] seed %d: %s" % (seed, g[2].reason))

    def test_the_comb_finds_a_pair_off_candidate_only_when_it_is_truly_better(self):
        # a comb of 76 rows on 76 lines of pairs (20 / 29 px): the best of the 2 px candidates is not the one moved last
        rng = np.random.RandomState(5)
        pair = np.tile([20.2, 29.0], ROWS // 2)
        lines = 70.0 + np.concatenate([[0.0], np.cumsum(pair[:-1])])
        for off in (-13.0, -6.5, 0.0, 6.5, 11.6, 13.0):
            u = (lines - lines.mean()) / 1000.0 + rng.normal(0, 0.0004, ROWS)
            peaks = lines + off + rng.normal(0, 0.4, ROWS)
            comb = fl.rigid_comb(u, peaks, 1000.0, 1.0)
            self.assertEqual(comb.on_peaks, ROWS, "offset %.1f" % off)
            self.assertAlmostEqual(comb.offset, float(np.mean(peaks - (u - u.mean()) * 1000.0)), delta=1.0)


class FreedImagesTest(unittest.TestCase):
    """E-609: with `image` and `images` given as functions the job reads a site's image when it needs it and lets it go."""

    def _small_sites(self, n, loaded):
        self.alive_at_read = []
        from tools.synth import fsw as F
        from tools.synth import fsw_recipe as R
        from tools.synth import images
        from tools.synth import placed as P
        p = R.params_of("LOT11_W01")
        p.update(cols=6, pairs=6, margin_x=52.5, margin_y=69.0)
        w0, h, _ = F.image_size(p)
        a_clean, _ = F.draw_anchor(h, p)
        k = P.NM_PER_UNIT["um"]
        ysign = float(np.sign(P.placement_matrix(k, 0, "none")[1][1]))
        sites = []
        for site in range(1, n + 1):
            rng = np.random.RandomState([3, 2001, site])
            crng = np.random.RandomState([3, 2002, site])
            shift = (float(rng.uniform(-4, 4)), float(rng.uniform(-4, 4)))
            clean, bare, lines = F.draw_site(rng, shift, False, None, p)
            keys = sorted(lines)
            S = np.array([(lines[key]["factor"] - 1.0) / p["amp_sd"] for key in keys])
            xi, yi = R.DIES[(site - 1) % 4]
            centre = np.array([(P.DIE_PITCH_NM[0] * xi + F.FIRST_NM[0]) / k, (P.DIE_PITCH_NM[1] * yi + F.FIRST_NM[1]) / k])
            df, keys, nom, err, xy = R._csv_site(crng, {"wafer": "W01"}, (site - 1) % len(R.DIES) + 1, lines, shift, k,
                                                 centre, ysign, S, p)
            ch = P._channels(np.hstack([clean, a_clean]))["internal"]
            raw = F.noise(rng, ch, p) * 1000.0 + 500.0
            rows_ok = h - images.DATA_BAR_ROWS
            arr = np.asarray(raw[:rows_ok], dtype=np.float32)
            rel = df["RELATIVEID"].to_numpy() - 1
            frame = pd.DataFrame({"WAFERXREL": df["WAFERXREL"].to_numpy(float), "WAFERYREL": df["WAFERYREL"].to_numpy(float),
                                  "ROW": rel // 6, "COL": rel % 6})

            def read(a=arr, s=site):
                self.alive_at_read.append(sum(1 for w in loaded if w() is not None))     # before this read: the earlier ones
                c = a.copy()
                loaded.append(weakref.ref(c))
                return c
            sites.append(ml.CsvSite(site, frame, df.index.to_numpy(), df[CHECK].to_numpy(float), read, {"Internal": read}))
        return sites, (w0 + F.ANCHOR_PAD, h), rows_ok

    def test_images_given_as_functions_give_the_same_result_and_are_let_go(self):
        loaded = []
        sites, size, rows_ok = self._small_sites(6, loaded)
        r = cj.apply_to_csv(job_of(sites, size, rows_ok))
        self.assertEqual(r.state, "done", r.reason)
        gc.collect()
        alive = sum(1 for w in loaded if w() is not None)
        print("[owner scale freed] %d image reads, %d still alive after the job" % (len(loaded), alive))
        self.assertEqual(alive, 0, "images the job holds after it has returned")
        self.assertGreaterEqual(len(loaded), 6)
        print("[owner scale freed] images alive when a read begins: max %d over %d reads" % (max(self.alive_at_read),
                                                                                       len(self.alive_at_read)))
        self.assertEqual(max(self.alive_at_read), 0, "an image is still held when the next is read (two alive at once)")
        # the same job on the arrays gives the same verdicts and features
        arrays = [ml.CsvSite(s.site, s.positions, s.keys, s.values, s.image(), {"Internal": s.image()}) for s in sites]
        r2 = cj.apply_to_csv(job_of(arrays, size, rows_ok))
        self.assertEqual(r2.sites_done, r.sites_done)
        self.assertEqual([g.score for g in r2.gates], [g.score for g in r.gates])
        self.assertEqual(r2.features.table.shape, r.features.table.shape)
        a, b = r2.features.table.to_numpy(float), r.features.table.to_numpy(float)
        self.assertEqual(float(np.nanmax(np.abs(a - b))), 0.0)

    def test_the_peak_does_not_grow_with_the_number_of_sites(self):
        import tracemalloc
        peaks = {}
        for n in (3, 9):
            loaded = []
            sites, size, rows_ok = self._small_sites(n, loaded)
            gc.collect()
            tracemalloc.start()
            r = cj.apply_to_csv(job_of(sites, size, rows_ok))
            peaks[n] = tracemalloc.get_traced_memory()[1]       # from the start: the sites were made before it
            tracemalloc.stop()
            self.assertEqual(r.state, "done", r.reason)
        print("[owner scale peak] 3 sites %.1f MB, 9 sites %.1f MB (traced above the caller's own)" % (
            peaks[3] / 1e6, peaks[9] / 1e6))
        self.assertLess(peaks[9], 1.5 * peaks[3], "the peak grows with the sites: %s" % peaks)


class GrowthPerSiteTest(unittest.TestCase):
    """E-626: at 2000 x 2000 px a csv job's working set grew 1.9 MB a site beyond its result. Two things held it: the
    lines refinement kept every site's strips (2280 lines x 105 columns of float64 = 1.9 MB a site) for its rounds, now made
    again from the site's image in each pass; and `jump_table` built a one-hot matrix of positions x sites (8 bytes each:
    150 MB at 90 sites, growing with the square of the sites), now a bincount a feature."""

    def _traced(self, n):
        import tracemalloc
        loaded = []
        sites, size, rows_ok = FreedImagesTest._small_sites(self, n, loaded)
        gc.collect()
        tracemalloc.start()
        base = tracemalloc.get_traced_memory()[0]
        held = []                                                # what is alive after each round of the refinement

        def progress(f, text):
            if ": round " in text:
                held.append(tracemalloc.get_traced_memory()[0] - base)
        r = cj.apply_to_csv(job_of(sites, size, rows_ok), progress=progress)
        cur, peak = tracemalloc.get_traced_memory()
        kept = cur - base
        tracemalloc.stop()
        self.assertEqual(r.state, "done", r.reason)
        self.assertTrue(held)
        return peak - base, kept, r, max(held)

    def test_the_peak_and_the_result_grow_by_less_than_a_bound_a_site(self):
        self._traced(3)                                          # imports and caches are made once
        p10, k10, _, h10 = self._traced(10)
        p80, k80, r, h80 = self._traced(80)
        per_peak, per_kept, per_held = (p80 - p10) / 70.0, (k80 - k10) / 70.0, (h80 - h10) / 70.0
        print("[owner scale growth] 10 sites: peak %.2f MB, kept %.2f MB; 80 sites: peak %.2f MB, kept %.2f MB; per site: peak "
              "%.0f kB, kept %.0f kB, alive in the rounds %.0f kB (the result's own arrays %.0f kB a site)" % (
                  p10 / 1e6, k10 / 1e6, p80 / 1e6, k80 / 1e6, per_peak / 1e3, per_kept / 1e3, per_held / 1e3,
                  r.features.table.memory_usage(deep=True).sum() / len(r.sites_done) / 1e3))
        self.assertLess(per_kept, PER_SITE_KEPT_MAX, "the kept result grows by %.0f kB a site" % (per_kept / 1e3))
        self.assertLess(per_peak, PER_SITE_PEAK_MAX, "the traced peak grows by %.0f kB a site" % (per_peak / 1e3))
        self.assertLess(per_held, PER_SITE_ROUNDS_MAX, "%.0f kB a site is alive in the refinement's rounds (every site's "
                        "strips held?)" % (per_held / 1e3))

    def test_the_jump_table_equals_a_loop_over_sites_and_holds_no_matrix_of_positions_by_sites(self):
        import tracemalloc
        rng = np.random.RandomState(3)
        k, per = 120, 400
        table = pd.DataFrame({"SRCROW": np.arange(k * per), "SITE": np.repeat(np.arange(k), per),
                              "a": rng.normal(10, 1, k * per) + np.repeat(rng.normal(0, 2, k), per),
                              "b": rng.normal(5, 1, k * per)})
        table.loc[rng.uniform(size=len(table)) < 0.1, "b"] = np.nan
        got = pf_posfeat.jump_table(table).set_index("feature")
        for col in ("a", "b"):
            v = table[col].to_numpy(float)
            ok = np.isfinite(v)
            mean = v[ok].mean()
            sst = ((v[ok] - mean) ** 2).sum()
            ssb = sum(float(ok[g].sum()) * (v[g][ok[g]].mean() - mean) ** 2 for g in
                      (table["SITE"].to_numpy() == i for i in range(k)))
            self.assertAlmostEqual(got.loc[col, "share"], ssb / sst, places=12)
            self.assertAlmostEqual(got.loc[col, "expected"], (k - 1) / (ok.sum() - 1.0), places=12)
        onehot_bytes = len(table) * k * 8
        gc.collect()
        tracemalloc.start()
        pf_posfeat.jump_table(table)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        print("[owner scale jump] %d positions x %d sites: peak %.2f MB against the one-hot matrix's %.2f MB" % (
            len(table), k, peak / 1e6, onehot_bytes / 1e6))
        self.assertLess(peak, 0.5 * onehot_bytes, "a matrix of positions by sites is built again")


if __name__ == "__main__":
    unittest.main()
