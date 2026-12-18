"""One probe, no window: the lines pipeline at the owner's image scale (decision D-60, plan item W12-qa-16bit): 2000 x 2000
pixels, 16-bit, five images a site (Internal and Topography1..4), 90 sites a wafer.

    python -m tools.bench.probe_16bit_site --out <scratch folder> [--sites 2]

Writes `--sites` sites of simulated lines between bars (the fsw generator with a bigger pattern: 30 gaps x 76 lines = 2280 lines
a site, the same noise as `fsw_recipe`) as 16-bit tiff (uncompressed, as an instrument writes them) with their csv, then runs
the product's steps in a CHILD process of its own per count of sites (1 .. N), so its peak working set is its own:
`scan_source` (the files registered), `scan_source(sum_external=True)` (SumEx written: its file size and time), the read of
one Internal image and of one SumEx file, and `csvjob.apply_to_csv` of the sites (the per-step seconds it reports).
One measurement of simulated noise on this machine, not a benchmark; the machine's CPU % at the start is printed.
"""
import argparse
import ctypes
import json
import math
import os
import subprocess
import sys
import time

import numpy as np
import pandas as pd

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

CHECK = "GLR_FSW_L0"
SHIFT = (5.0, 5.0)   # the csv's shift per site, px per axis, at most (--shift-x 11 --shift-y 13: site 2 shifted 11.6 px in y is skipped by the gate)
PY = sys.executable


def peak_working_set_mb():
    """This process's peak working set (Windows psapi), MB."""
    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]
    c = Counters()
    c.cb = ctypes.sizeof(c)
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
    ctypes.windll.psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.PeakWorkingSetSize / 1e6


def make(out, n_sites, seed=7, bits=16, shift_max=SHIFT):
    from tools.synth import fsw as F
    from tools.synth import fsw_recipe as R
    from tools.synth import images
    from tools.synth import placed as P
    p = R.params_of("LOT11_W01")
    p.update(cols=30, pairs=38, margin_x=52.5, margin_y=69.0)
    w0, h, period = F.image_size(p)
    w = w0 + F.ANCHOR_PAD
    assert (w, h) == (2000, 2000), (w, h)
    folder = os.path.join(out, "images")
    os.makedirs(folder, exist_ok=True)
    abox = F.anchor_box(p)
    a_clean, _ = F.draw_anchor(h, p)
    rows_ok = h - images.DATA_BAR_ROWS
    k = P.NM_PER_UNIT["um"]
    matrix = P.placement_matrix(k, 0, "none")
    ysign = float(np.sign(matrix[1][1]))
    frames, meta_sites = [], {}
    t_make = time.perf_counter()
    for site in range(1, n_sites + 1):
        rng = np.random.RandomState([seed, 2001, site])
        crng = np.random.RandomState([seed, 2002, site])
        shift = (float(rng.uniform(-shift_max[0], shift_max[0])), float(rng.uniform(-shift_max[1], shift_max[1])))
        clean, bare, lines = F.draw_site(rng, shift, False, None, p)
        keys = sorted(lines)
        S = np.array([(lines[key]["factor"] - 1.0) / p["amp_sd"] for key in keys])
        xi, yi = R.DIES[(site - 1) % 4]
        centre = np.array([(P.DIE_PITCH_NM[0] * xi + F.FIRST_NM[0]) / k, (P.DIE_PITCH_NM[1] * yi + F.FIRST_NM[1]) / k])
        df, keys, nom, err, xy = R._csv_site(crng, {"wafer": "W01"}, site, lines, shift, k, centre, ysign, S, p)
        df["SITE"] = site
        frames.append(df)
        mids = np.array([lines[key]["mid_x"] for key in keys])
        cols = np.array([key[1] for key in keys])
        colmid = [float(np.median(mids[cols == g])) for g in range(p["cols"])]
        gaps = [[int(math.floor(m - F.GAP_HALF_ROI)), int(math.ceil(m + F.GAP_HALF_ROI)) + 1] for m in colmid]
        meta_sites[str(site)] = {"roi_y": [gaps[0][0], 0, gaps[-1][1], rows_ok]}
        ch_signal = P._channels(np.hstack([clean, a_clean]))
        for chi, ch in enumerate(images.CHANNELS):
            noisy = F.noise(rng, ch_signal[ch], p)
            raw = float(rng.uniform(*F.GAIN)) * noisy + float(rng.uniform(*F.OFFSET))
            if ch == "internal":
                bar = np.ones((images.DATA_BAR_ROWS, w))
                bar[1:-1, 2:w // 3] = 0.0
                bar[1:-1, w // 2:w // 2 + 4] = 0.0
                raw[-images.DATA_BAR_ROWS:, :] = bar
            arr, _ = F.quantise(raw, bits, [seed, 2003, site, chi])
            P._save(os.path.join(folder, images.image_name(ch, site)), arr, "fei", 1.0)
        print("site %d written: %.1f s so far" % (site, time.perf_counter() - t_make), flush=True)
    pd.concat(frames, ignore_index=True).to_csv(os.path.join(out, "lot.csv"), index=False, float_format=P.FLOAT_FORMAT)
    meta = {"size": [w, h], "roi_x": [0, 0, abox[0] - F.ANCHOR_CLEAR, rows_ok], "sites": meta_sites, "lines_per_site": 30 * 76,
            "rows": 76, "cols": 30, "data_bar_rows": images.DATA_BAR_ROWS}
    with open(os.path.join(out, "meta.json"), "w") as fh:
        json.dump(meta, fh)
    return meta


def cpu_percent(seconds=1.0):
    from tests._timing import quiet_baseline
    return quiet_baseline(seconds)


def run(out, n_sites):
    """The child: the steps on the first `n_sites` sites of the folder."""
    import tempfile
    from PIL import Image
    import semlab.ml as ml
    from semlab.data import SUM_EXTERNAL, Workspace, load_image_array
    from semlab.data import placement as PL
    from semlab.ml import csvjob as cj
    from semlab.ml import profiles as pf
    from semlab.ml.posfeat import RoiBox, RoiSet
    with open(os.path.join(out, "meta.json")) as fh:
        meta = json.load(fh)
    folder = os.path.join(out, "images")
    res = {"n_sites": n_sites}
    # only the first n sites are given to the workspace: a folder of just those files
    work = tempfile.mkdtemp(prefix="probe16-")
    sub = os.path.join(work, "images")
    os.makedirs(sub)
    for f in os.listdir(folder):
        s = int(f.split("_Site_")[1].split("_")[0].split(".")[0])
        if s <= n_sites:
            os.link(os.path.join(folder, f), os.path.join(sub, f))
    ws = Workspace(os.path.join(work, "ws"))
    sid = ws.add_source(sub)
    t0 = time.perf_counter()
    ws.scan_source(sid)
    res["scan_s"] = time.perf_counter() - t0
    t0 = time.perf_counter()
    rep = ws.scan_source(sid, sum_external=True).sum_external
    res["scan_with_sumex_s"] = time.perf_counter() - t0
    res["sumex"] = {"computed": rep["computed"]}
    sizes = []
    for d, _, fs in os.walk(ws.cache_dir):
        sizes += [os.path.getsize(os.path.join(d, f)) for f in fs if f.startswith("SumEx_Site_")]
    res["sumex_files"] = len(sizes)
    res["sumex_mb_per_site"] = float(np.mean(sizes)) / 1e6 if sizes else None
    internal = os.path.join(sub, "Internal_Site_1_.tiff")
    ts = []
    for _ in range(3):
        t0 = time.perf_counter()
        a = load_image_array(internal)
        ts.append(time.perf_counter() - t0)
    res["read_internal_s"] = ts
    res["internal_mb"] = os.path.getsize(internal) / 1e6
    ts = []
    for _ in range(3):
        t0 = time.perf_counter()
        b = ws.read_channel(1, SUM_EXTERNAL, folder=sub)
        ts.append(time.perf_counter() - t0)
    res["read_sumex_s"] = ts
    res["gray"] = [float(a.min()), float(a.max()), float(b.max())]
    del a, b
    df = pd.read_csv(os.path.join(out, "lot.csv"))
    cs = []
    t_read = time.perf_counter()
    for s in range(1, n_sites + 1):
        d = df[df["SITE"] == s]
        srcrow = d.index.to_numpy()
        # ROW / COL: the generator wrote RELATIVEID in (row, col) order, 30 columns per line row
        rel = d["RELATIVEID"].to_numpy() - 1
        frame = pd.DataFrame({"WAFERXREL": d["WAFERXREL"].to_numpy(float), "WAFERYREL": d["WAFERYREL"].to_numpy(float),
                              "ROW": rel // meta["cols"], "COL": rel % meta["cols"]})
        img = load_image_array(os.path.join(sub, "Internal_Site_%d_.tiff" % s), crop_bottom=meta["data_bar_rows"])
        cs.append(ml.CsvSite(s, frame, srcrow, d[CHECK].to_numpy(float), img, {"Internal": img},
                             roi_y=tuple(meta["sites"][str(s)]["roi_y"])))
    res["read_sites_s"] = time.perf_counter() - t_read
    roiset = RoiSet("LE500", (60.0, 60.0), (RoiBox("strip3", -4.5, -1.5, 4.5, 1.5), RoiBox("dn", -4.5, -11.5, 4.5, -8.5)), "",
                    (("strip3", "dn"),))
    job = ml.CsvJob("probe", "LE500", cs, tuple(meta["size"]), pf.arithmetic_of(PL), 1000.0, CHECK, roiset, ["Internal"],
                    "Internal", roi_x=tuple(meta["roi_x"]), roi_y=tuple(meta["sites"]["1"]["roi_y"]), pixel_sizes=[1.0])
    t0 = time.perf_counter()
    r = cj.apply_to_csv(job)
    res["apply_s"] = time.perf_counter() - t0
    res["apply"] = {"state": r.state, "stage": r.stage, "reason": str(r.reason)[:160], "sites_done": r.sites_done,
                    "sites_skipped": r.sites_skipped, "lines_found": r.lines_found, "lines_asked": r.lines_asked,
                    "seconds": {k: round(v, 2) for k, v in r.seconds.items()},
                    "features_rows": 0 if r.features is None else int(len(r.features.table))}
    res["peak_working_set_mb"] = peak_working_set_mb()
    ws.close()
    print("PROBE16 " + json.dumps(res), flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--sites", type=int, default=2)
    ap.add_argument("--child", type=int, default=0)
    ap.add_argument("--shift-x", type=float, default=SHIFT[0])
    ap.add_argument("--shift-y", type=float, default=SHIFT[1])
    ap.add_argument("--bits", type=int, default=16, help="8 writes the same sites as 8-bit tiff (a comparison)")
    a = ap.parse_args(argv)
    if a.child:
        run(a.out, a.child)
        return 0
    os.makedirs(a.out, exist_ok=True)
    print("CPU/lateness baseline:", cpu_percent(), flush=True)
    if not os.path.exists(os.path.join(a.out, "meta.json")):
        make(a.out, a.sites, bits=a.bits, shift_max=(a.shift_x, a.shift_y))
    for n in range(1, a.sites + 1):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = 0x08000000          # CREATE_NO_WINDOW
        p = subprocess.run([PY, "-B", "-m", "tools.bench.probe_16bit_site", "--out", a.out, "--child", str(n)],
                           capture_output=True, text=True, env=env, **kw)
        for ln in p.stdout.splitlines():
            if ln.startswith("PROBE16 "):
                print(ln, flush=True)
        if p.returncode:
            print("child failed:", p.stderr[-1500:], flush=True)
    print("CPU/lateness baseline after:", cpu_percent(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
