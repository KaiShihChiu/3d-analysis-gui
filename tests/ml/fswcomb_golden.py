"""The lines kind's fits with the user's say untouched and the counts UNEQUAL (the csv cut to 28 rows, cut to 18 columns, and
29 lines found for 30 rows) on qa's fsw preset, as a flat dict of arrays (`snapshot`), and the file of what the code of
2026-12-21 (W15-ml-free-counts, before the comb by hand) gave: `golden/fsw_unequal_counts.npz`. `tests/ml/test_fswcomb.
UntouchedTest` compares a new snapshot with the file (the counts, combs, readings, offsets and placement bit for bit; the
only differences that W15-ml-comb-by-hand makes are the words' grid sentence, the points of the row without a line, which
the grid places, and the gate's count of it).
The file is not to be remade with newer code: it is the proof of what did not change. (Made by running `snapshot()` on a copy
of the tree at commit bd0cb82 with BLAS threads at 1.)"""
import os

import numpy as np

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden", "fsw_unequal_counts.npz")


def fit_arrays(prefix, fit, d):
    pl = fit.placement
    d[prefix + "/placement"] = np.array([pl.scale_x, pl.scale_y, pl.rotation, pl.offset_x, pl.offset_y])
    d[prefix + "/dir"] = np.array([fit.direction.sign_y, fit.direction.sign_x])
    d[prefix + "/counts_ok"] = np.array([fit.counts_ok, fit.placed_all])
    d[prefix + "/counts"] = np.array([c for c in fit.counts])
    d[prefix + "/words"] = np.array(fit.words)
    for i, (sf, cb) in enumerate(zip(fit.sites, fit.combs)):
        p = "%s/s%d" % (prefix, i)
        d[p + "/offset"] = np.array(sf.offset)
        d[p + "/grid"] = np.asarray(sf.grid_px)
        d[p + "/stats"] = np.array([sf.rows_on, sf.n_rows, sf.cols_on, sf.n_cols, sf.rms_px, sf.worst_px, sf.ok], dtype=float)
        for nm, c in zip(("cy", "cx"), cb):
            d["%s/%s" % (p, nm)] = np.concatenate([[c.offset, c.cost, c.on_peaks, c.n_rows, c.n_peaks, c.extra], c.peak_of_row,
                                                   c.distance_px, c.tick_px])
        for nm, rd in zip(("ry", "rx"), fit.readings[i]):
            d["%s/%s" % (p, nm)] = np.concatenate([rd.peaks_px, rd.q_px, rd.status, rd.row_of_peak,
                                                   [rd.n_found, rd.n_asked, rd.n_used, rd.n_left_out, rd.n_not_used, rd.runs]])
        d[p + "/rows"] = np.asarray(fit.rows[i])
    d[prefix + "/used"] = np.array([u for u in fit.used_counts])


def snapshot():
    from semlab.ml import fswlines as fl
    from tests.ml import test_fswlines as T
    from tests.ml.test_fswsay import cut_site, run
    ws = T.wafers()
    d = {}
    for name in ("LOT10_W01", "LOT10_W03"):
        w = ws[name]
        fit_arrays(name + "/cut_rows", run(w, [cut_site(s, rows=range(1, 29))[0] for s in w.sites]), d)
        fit_arrays(name + "/cut_cols", run(w, [cut_site(s, cols=range(2, 20))[0] for s in w.sites]), d)
        s = w.sites[0]
        last = float(np.max(s.peak[~s.wiped]))
        x0, y0, x1, y1 = s.roi_y
        cut = (x0, y0, x1, int(last - 12))
        sites = [fl.LinesSite(q.site, q.image, q.frame, q.feature, q.roi_x, cut if q.site == s.site else q.roi_y) for q in w.sites]
        fit_arrays(name + "/fewer", run(w, sites), d)
    return d
