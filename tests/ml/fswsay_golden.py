"""The values of the lines kind on qa's fsw preset with equal counts, as a flat dict of arrays (`snapshot`), and the file
of today's (W15-ml-free-counts, made before the change with the code of 2026-12-21): `golden/fsw_equal_counts.npz`.
`tests/ml/test_fswsay.GoldenTest` compares a new snapshot with the file, bit for bit.
Rewrite the file only on purpose: `.venv/Scripts/python.exe -B -m tests.ml.fswsay_golden` (BLAS threads 1)."""
import os
import sys

import numpy as np

GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden", "fsw_equal_counts.npz")


def snapshot():
    from tests.ml import test_fswlines as T
    out = {}
    for name, w in T.wafers().items():
        f = w.fit
        pl = f.placement
        out["%s/placement" % name] = np.array([pl.scale_x, pl.scale_y, pl.rotation, pl.offset_x, pl.offset_y])
        out["%s/flip" % name] = np.array([f.flip, str(f.rotation)])
        out["%s/dir" % name] = np.array([f.direction.sign_y, f.direction.sign_x])
        out["%s/counts_ok" % name] = np.array([f.counts_ok])
        out["%s/words" % name] = np.array(f.words)
        for i, (sf, cb) in enumerate(zip(f.sites, f.combs)):
            p = "%s/s%d" % (name, i)
            out[p + "/offset"] = np.array(sf.offset)
            out[p + "/grid"] = np.asarray(sf.grid_px)
            out[p + "/stats"] = np.array([sf.rows_on, sf.n_rows, sf.cols_on, sf.n_cols, sf.rms_px, sf.worst_px, sf.ok],
                                         dtype=np.float64)
            out[p + "/words"] = np.array([sf.words])
            for nm, c in zip(("cy", "cx"), cb):
                out["%s/%s" % (p, nm)] = np.concatenate([[c.offset, c.cost, c.on_peaks, c.n_rows, c.n_peaks, c.extra],
                                                         c.peak_of_row, c.distance_px, c.tick_px])
            out[p + "/counts"] = np.array(f.counts[i])
            out[p + "/rows"] = np.asarray(f.rows[i])
        for i, rs in enumerate(w.result.sites):
            out["%s/r%d/refined" % (name, i)] = np.asarray(rs.refined_px)
            out["%s/r%d/found" % (name, i)] = np.asarray(rs.found)
    return out


if __name__ == "__main__":
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    snap = snapshot()
    os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
    np.savez_compressed(GOLDEN, **snap)
    print("wrote %d arrays to %s" % (len(snap), GOLDEN))
    from tests.ml import test_fswlines as T
    T.tearDownModule()
