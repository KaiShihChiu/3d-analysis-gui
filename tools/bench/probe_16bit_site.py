"""One probe, no window: the lines pipeline at the owner's image scale (decision D-60, plan item W12-qa-16bit): 2000 x 2000
pixels, 16-bit, five images a site (Internal and Topography1..4), 90 sites a wafer.

    python -m tools.bench.probe_16bit_site --out <scratch folder> --sites 90 --counts 3,10,30,90 --channels internal,sumex [--arrays]

Writes `--sites` sites of simulated lines between bars (the fsw generator with a bigger pattern: 30 gaps x 76 lines = 2280 lines
a site, the same noise as `fsw_recipe`) as 16-bit tiff (uncompressed, as an instrument writes them) with their csv, then runs
the product's steps in a CHILD process of its own, so its peak working set is its own: once `scan_source(sum_external=True)`
(SumEx written: its file size and time), then per count of sites and channel (internal, sumex) `csvjob.apply_to_csv` (lines,
gate, features) with every site's image given as the `ImageFile` that `Workspace.image_file` makes (the way semlab/ui/siteimage.py
does; nothing read until a step needs it), or with `--arrays` as the array read now (the old way). Sites past 4 reuse the die
modulo 4 (E-614).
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


def make(out, n_sites, seed=7, bits=16, shift_max=SHIFT, cols=30, pairs=38):
    from tools.synth import fsw as F
    from tools.synth import fsw_recipe as R
    from tools.synth import images
    from tools.synth import placed as P
    p = R.params_of("LOT11_W01")
    p.update(cols=cols, pairs=pairs, margin_x=52.5, margin_y=69.0)
    w0, h, period = F.image_size(p)
    w = w0 + F.ANCHOR_PAD
    assert (cols, pairs) != (30, 38) or (w, h) == (2000, 2000), (w, h)      # the owner's scale; a test takes a tiny one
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
        df, keys, nom, err, xy = R._csv_site(crng, {"wafer": "W01"}, (site - 1) % len(R.DIES) + 1, lines, shift, k, centre, ysign, S, p)
        df["SITE"] = site
        frames.append(df)
        mids = np.array([lines[key]["mid_x"] for key in keys])
        colidx = np.array([key[1] for key in keys])
        colmid = [float(np.median(mids[colidx == g])) for g in range(p["cols"])]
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
    meta = {"size": [w, h], "roi_x": [0, 0, abox[0] - F.ANCHOR_CLEAR, rows_ok], "sites": meta_sites, "lines_per_site": cols * 2 * pairs,
            "rows": 2 * pairs, "cols": cols, "data_bar_rows": images.DATA_BAR_ROWS}
    with open(os.path.join(out, "meta.json"), "w") as fh:
        json.dump(meta, fh)
    return meta


def cpu_percent(seconds=1.0):
    from tests._timing import quiet_baseline
    return quiet_baseline(seconds)


def scan(out):
    """The child that registers the folder once and writes every site's SumEx file (the workspace stays in `out/ws`)."""
    from semlab.data import Workspace
    folder = os.path.join(out, "images")
    ws = Workspace(os.path.join(out, "ws"))
    sid = ws.add_source(folder)
    res = {"scan": True}
    t0 = time.perf_counter()
    rep = ws.scan_source(sid, sum_external=True).sum_external
    res["scan_with_sumex_s"] = time.perf_counter() - t0
    res["sumex_computed"] = rep["computed"]
    sizes = []
    for d, _, fs in os.walk(ws.cache_dir):
        sizes += [os.path.getsize(os.path.join(d, f)) for f in fs if f.startswith("SumEx_Site_")]
    res["sumex_files"] = len(sizes)
    res["sumex_mb_per_site"] = float(np.mean(sizes)) / 1e6 if sizes else None
    res["sumex_total_mb"] = float(sum(sizes)) / 1e6
    res["peak_working_set_mb"] = peak_working_set_mb()
    ws.close()
    with open(os.path.join(out, "scan.json"), "w") as fh:
        json.dump(res, fh)
    print("PROBE16 " + json.dumps(res), flush=True)


def site_images(ws, folder, n_sites, channel, crop, arrays):
    """{site: image or ImageFile} of the channel: the references `Workspace.image_file` gives (what semlab/ui/siteimage.py
    does), or with `arrays` each one read now and held (the old way)."""
    from semlab.data import SUM_EXTERNAL
    name = SUM_EXTERNAL if channel == "sumex" else "Internal"
    folder = str(ws.image_folders()["folder"].iloc[0])          # the folder as the workspace stores it
    out = {}
    for s in range(1, n_sites + 1):
        f = ws.image_file(s, name, folder=folder, crop_bottom=crop)
        out[s] = f() if arrays else f
    return name, out


def job_of(df, meta, imgs, name, n_sites):
    """The `CsvJob` of the first `n_sites` sites: `imgs[site]` is an `ImageFile` (a reference) or an array."""
    import semlab.ml as ml
    from semlab.data import placement as PL
    from semlab.ml import profiles as pf
    from semlab.ml.posfeat import RoiBox, RoiSet
    cs = []
    for s in range(1, n_sites + 1):
        d = df[df["SITE"] == s]
        rel = d["RELATIVEID"].to_numpy() - 1           # the generator wrote RELATIVEID in (row, col) order
        frame = pd.DataFrame({"WAFERXREL": d["WAFERXREL"].to_numpy(float), "WAFERYREL": d["WAFERYREL"].to_numpy(float),
                              "ROW": rel // meta["cols"], "COL": rel % meta["cols"]})
        cs.append(ml.CsvSite(s, frame, d.index.to_numpy(), d[CHECK].to_numpy(float), imgs[s], {name: imgs[s]},
                             roi_y=tuple(meta["sites"][str(s)]["roi_y"])))
    roiset = RoiSet("LE500", (60.0, 60.0), (RoiBox("strip3", -4.5, -1.5, 4.5, 1.5), RoiBox("dn", -4.5, -11.5, 4.5, -8.5)), "",
                    (("strip3", "dn"),))
    return ml.CsvJob("probe", "LE500", cs, tuple(meta["size"]), pf.arithmetic_of(PL), 1000.0, CHECK, roiset, [name],
                     name, roi_x=tuple(meta["roi_x"]), roi_y=tuple(meta["sites"]["1"]["roi_y"]), pixel_sizes=[1.0])


def run(out, n_sites, channel="internal", arrays=False):
    """The child: the csv job (lines, gate, features) on the first `n_sites` sites of the folder."""
    from semlab.data import Workspace
    from semlab.ml import csvjob as cj
    with open(os.path.join(out, "meta.json")) as fh:
        meta = json.load(fh)
    folder = os.path.join(out, "images")
    res = {"n_sites": n_sites, "channel": channel, "mode": "arrays" if arrays else "references"}
    ws = Workspace(os.path.join(out, "ws"))
    df = pd.read_csv(os.path.join(out, "lot.csv"))
    t0 = time.perf_counter()
    name, imgs = site_images(ws, folder, n_sites, channel, meta["data_bar_rows"], arrays)
    res["setup_s"] = time.perf_counter() - t0          # references: one query a site; arrays: every file read
    res["peak_before_job_mb"] = peak_working_set_mb()
    job = job_of(df, meta, imgs, name, n_sites)
    t0 = time.perf_counter()
    r = cj.apply_to_csv(job)
    res["apply_s"] = time.perf_counter() - t0
    res["apply"] = {"state": r.state, "stage": r.stage, "reason": str(r.reason)[:160], "sites_done": r.sites_done,
                    "sites_skipped": r.sites_skipped, "lines_found": r.lines_found, "lines_asked": r.lines_asked,
                    "seconds": {k: round(v, 2) for k, v in r.seconds.items()},
                    "features_rows": 0 if r.features is None else int(len(r.features.table)),
                    "features_mb": 0.0 if r.features is None else float(r.features.table.memory_usage(deep=True).sum()) / 1e6}
    res["peak_working_set_mb"] = peak_working_set_mb()
    ws.close()
    print("PROBE16 " + json.dumps(res), flush=True)


def dir_mb(path):
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(path) for f in fs) / 1e6


def child(out, args, timeout=7200):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    kw = {"creationflags": 0x08000000} if os.name == "nt" else {}       # CREATE_NO_WINDOW
    p = subprocess.run([PY, "-B", "-m", "tools.bench.probe_16bit_site", "--out", out] + args, capture_output=True,
                       text=True, env=env, timeout=timeout, **kw)
    got = [json.loads(ln[8:]) for ln in p.stdout.splitlines() if ln.startswith("PROBE16 ")]
    if p.returncode or not got:
        print("child failed:", args, p.stderr[-1500:], flush=True)
        return None
    return got[0]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--sites", type=int, default=2, help="sites written (any number; the die repeats every 4)")
    ap.add_argument("--counts", default="", help="site counts measured, e.g. 3,10,30,90 (default: 1..--sites)")
    ap.add_argument("--channels", default="internal", help="internal, sumex or both separated by a comma")
    ap.add_argument("--arrays", action="store_true", help="the old way: every site's image read and held as an array")
    ap.add_argument("--child", type=int, default=0)
    ap.add_argument("--channel", default="internal")
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--shift-x", type=float, default=SHIFT[0])
    ap.add_argument("--shift-y", type=float, default=SHIFT[1])
    ap.add_argument("--bits", type=int, default=16, help="8 writes the same sites as 8-bit tiff (a comparison)")
    a = ap.parse_args(argv)
    if a.scan:
        scan(a.out)
        return 0
    if a.child:
        run(a.out, a.child, a.channel, a.arrays)
        return 0
    os.makedirs(a.out, exist_ok=True)
    print("CPU/lateness baseline:", cpu_percent(), flush=True)
    if not os.path.exists(os.path.join(a.out, "meta.json")):
        make(a.out, a.sites, bits=a.bits, shift_max=(a.shift_x, a.shift_y))
    print("fixture: %.0f MB on disk" % dir_mb(os.path.join(a.out, "images")), flush=True)
    if not os.path.exists(os.path.join(a.out, "scan.json")):
        r = child(a.out, ["--scan"])
        print("scan:", json.dumps(r), flush=True)
    counts = [int(c) for c in a.counts.split(",") if c] or list(range(1, a.sites + 1))
    for ch in a.channels.split(","):
        for n in counts:
            args = ["--child", str(n), "--channel", ch] + (["--arrays"] if a.arrays else [])
            r = child(a.out, args)
            if r:
                print("PROBE16 " + json.dumps(r), flush=True)
    print("CPU/lateness baseline after:", cpu_percent(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
