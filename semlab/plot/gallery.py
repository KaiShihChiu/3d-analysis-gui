"""A window with every widget filled with generated data: how the widgets are looked at.

    python -m semlab.plot                                open the gallery (two pages)
    python -m semlab.plot --export DIR                   write one PNG per widget into DIR and exit
    python -m semlab.plot --export DIR --page scale      only the page at the owner's scale
                                                         (600 structures per die, 50 dies)
    python -m semlab.plot --export DIR --page folds      only the validation folds page (heat
                                                         maps, permutation histograms)
    python -m semlab.plot --export DIR --scale 2.0 --size 1440x960
                                                         every chart at 1440 by 960 with the
                                                         user's plot factor 2.0 (--auto off: no
                                                         growth with the size; --resolution N:
                                                         PNG pixels per screen pixel, default 2)

In the window, Ctrl+= / Ctrl+- / Ctrl+0 and Ctrl + mouse wheel change the plot size factor.
"""
import argparse
import os
import sys
import tkinter as tk
from tkinter import ttk

import numpy as np
from PIL import Image

from .bar import BarChart
from .box import BoxChart
from .diemap import DieMap
from .imageview import ImageView
from .line import LineChart, LineSeries
from .scatter import ScatterChart
from .wafermap import WaferMap


def demo_die_layout(seed: int = 3):
    """Positions of a feature inside one die: 3 rows by 8 columns with jitter and two gaps."""
    rs = np.random.RandomState(seed)
    xs, ys, rows, cols = [], [], [], []
    for r, y in enumerate((120.0, 260.0, 400.0)):
        for c in range(8):
            if (r, c) in ((0, 6), (2, 1)):
                continue
            xs.append(60.0 + 95.0 * c + rs.uniform(-4, 4))
            ys.append(y + rs.uniform(-5, 5))
            rows.append(r)
            cols.append(c)
    xs, ys = np.array(xs), np.array(ys)
    values = 40.0 + 0.012 * xs - 0.004 * ys + rs.normal(0, 0.35, len(xs))
    return xs, ys, np.array(rows), np.array(cols), values


def demo_wafer_dies(radius: float = 5.4):
    xi, yi = [], []
    for x in range(-6, 7):
        for y in range(-6, 7):
            if x * x + y * y <= radius * radius:
                xi.append(x)
                yi.append(y)
    xi, yi = np.array(xi), np.array(yi)
    v = 41.0 + 0.08 * xi - 0.05 * yi - 0.02 * (xi ** 2 + yi ** 2)
    return xi, yi, v


def demo_image(w: int = 1200, h: int = 900):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    rs = np.random.RandomState(1)
    a = 90 + 50 * np.sin(xx / 37.0) * np.cos(yy / 53.0) + 0.05 * xx + rs.normal(0, 8, (h, w))
    a[(np.abs((xx % 160) - 80) < 6)] += 60
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L")


def fill(widgets) -> None:
    """Put the demo data into the widgets made by `build`."""
    rs = np.random.RandomState(0)

    s = widgets["scatter"]
    n = 600
    g = np.array(["Wafer %d" % (i % 4 + 1) for i in range(n)])
    tem = rs.normal(30, 3, n)
    sem = 0.9 * tem + 4 + rs.normal(0, 1.1, n) + (g == "Wafer 3") * 1.2
    s.set_title("GLR_FSW_L0 against TEM")
    s.set_axis_labels("TEM thickness (nm)", "GLR_FSW_L0")
    s.set_data(tem, sem, groups=g, labels=["die (%d,%d)" % (i % 7 - 3, i % 5 - 2) for i in range(n)],
               fit=True, fit_label="least-squares fit", annotation="R2 = 0.84   n = 600   slope +0.90")

    s = widgets["parity"]
    y = rs.normal(30, 3, 66)
    pred = y + rs.normal(0, 0.9, 66)
    fold = np.array(["LOWO W%02d" % (i % 3 + 1) for i in range(66)])
    s.set_title("Predicted against TEM (LOWO)")
    s.set_axis_labels("TEM", "Predicted")
    # W7: a shape per point (the held-out dies filled, every sixth a training die's ring, TEM diamonds
    # where a die has its own) and the y = x line named in the legend
    mk = np.where(np.arange(66) % 6 == 0, "ring", np.where(np.arange(66) % 6 == 3, "diamond", "circle"))
    s.set_data(y, pred, groups=fold, identity=True, identity_label="y = x", marker=mk,
               marker_names={"circle": "held out", "diamond": "TEM site", "ring": "training die"},
               annotation="R2 0.87   RMSE 0.41   n 66")

    s = widgets["raster"]
    n = 200000
    x = rs.normal(0, 1, n)
    yv = 0.7 * x + rs.normal(0, 0.6, n)
    s.set_title("200,000 points (raster)")
    s.set_axis_labels("feature A", "feature B")
    s.set_data(x, yv, groups=np.where(x > 0.8, "edge", "centre"), fit=True)

    ln = widgets["line"]
    cats = ["P%d" % i for i in range(12)]
    base = 40 + 0.6 * np.sin(np.arange(12) / 2.0)
    series = []
    dies = []
    for d in range(120):
        yv = base + rs.normal(0, 0.25) + rs.normal(0, 0.15, 12)
        if d % 17 == 0:
            yv[rs.randint(0, 12)] = np.nan
        dies.append(yv)
        series.append(LineSeries("die %d" % d, yv))
    allv = np.array(dies)
    mean = np.nanmean(allv, axis=0)
    sd = np.nanstd(allv, axis=0)
    series.append(LineSeries("die 7 (current)", dies[7], color="#D55E00", emphasis=True))
    series.append(LineSeries("Wafer mean", mean, color="#1a1a1a", emphasis=True, width=1.3))
    # the two TEM lines as the Features tab draws them: the wafer's solid, this die's dashed; both are
    # kept in the legend when it is cut to "+N more"
    tem = 30 + 2 * np.sin(np.arange(12) / 2.0)
    series.append(LineSeries("TEM (right axis)", tem, color="#009E73", emphasis=True, width=2.2,
                             axis="right", keep_in_legend=True))
    series.append(LineSeries("TEM of this die", tem + 0.8 + 0.4 * np.cos(np.arange(12) * 1.3), color="#0072B2",
                             emphasis=True, width=1.6, dashed=True, axis="right", keep_in_legend=True))
    ln.set_title("GLR_FSW_L0 across structures, Row 0")
    ln.set_axis_labels("Position", "GLR_FSW_L0")
    ln.set_series(series, categories=cats, band=(mean - sd, mean + sd))

    b = widgets["box"]
    cats = ["(%d,%d)" % (i % 6 - 3, i // 6 - 2) for i in range(30)]
    samples = [rs.normal(40 + 0.1 * i, 0.5 + 0.02 * i, 40 + i) for i in range(30)]
    samples[4] = np.concatenate([samples[4], [46.0, 33.5]])
    b.set_title("GLR_FSW_L0 by die")
    b.set_axis_labels("Die", "GLR_FSW_L0")
    b.set_data(cats, samples)

    b = widgets["bars"]
    names = ["GLR_FSW_L0", "GLR_BSW_L0", "EDGE_RGH_L1", "CD_TOP_L2", "CD_BOT_L2", "SWA_L0",
             "IMG_PC1", "IMG_PC2", "TEXTURE_ENT", "HEIGHT_L1"]
    coef = np.array([0.82, -0.45, 0.31, 0.12, -0.08, 0.05, -0.27, 0.02, 0.15, -0.6])
    freq = np.array([1.0, 0.9, 0.75, 0.4, 0.3, 0.2, 0.6, 0.1, 0.35, 0.95])
    b.set_title("Selected features")
    b.set_axis_labels("standardised coefficient", "")
    b.set_data(names, coef, secondary=freq, value_format="{:+.2f}")

    b = widgets["vbars"]
    b.set_title("R2 by fold")
    b.set_data(["W%02d" % (i + 1) for i in range(24)], rs.uniform(-0.2, 0.95, 24), horizontal=False,
               value_format="{:.2f}")

    wm = widgets["wafer"]
    xi, yi, v = demo_wafer_dies()
    marked = (xi + yi) % 4 == 0
    wm.set_title("Mean GLR_FSW_L0 per die")
    wm.set_axis_labels("XINDEX", "YINDEX")
    wm.set_dies(xi, yi, v, marked=marked, unit="nm")
    wm.set_selected((1, -1))

    wp = widgets["wpoints"]
    n = 3000
    ang = rs.uniform(0, 2 * np.pi, n)
    rad = 148 * np.sqrt(rs.uniform(0, 1, n))
    px, py = rad * np.cos(ang), rad * np.sin(ang)
    wp.set_title("Measured points on the wafer")
    wp.set_axis_labels("WAFERXREL (mm)", "WAFERYREL (mm)")
    wp.set_points(px, py, 40 + 0.01 * px + 0.00008 * (px ** 2 + py ** 2), radius=150.0, unit="nm")

    dm = widgets["diemap"]
    xs, ys, rows, cols, vals = demo_die_layout()
    dm.set_title("Positions in die (3,-1): GLR_FSW_L0")
    dm.set_axis_labels("XLOCAL (um)", "YLOCAL (um)")
    dm.set_points(xs, ys, row=rows, col=cols, values=vals, unit="nm")
    sel = np.nonzero(rows == 1)[0]
    sel = sel[np.argsort(-xs[sel])][:6]  # reversed: TEM T1 is the rightmost point
    dm.set_alignment(xs[sel], ys[sel], ["T%d" % (k + 1) for k in range(len(sel))], direction=True)

    iv = widgets["image"]
    iv.set_title("Internal_Site_12_")
    iv.set_image(demo_image())


WIDGETS = [("scatter", ScatterChart), ("parity", ScatterChart), ("raster", ScatterChart),
           ("diemap", DieMap), ("line", LineChart), ("wafer", WaferMap),
           ("box", BoxChart), ("bars", BarChart), ("vbars", BarChart),
           ("wpoints", WaferMap), ("image", ImageView)]


def build(parent, width: int = 440, height: int = 330, columns: int = 4):
    widgets = {}
    for k, (name, cls) in enumerate(WIDGETS):
        w = cls(parent, width=width, height=height)
        w.grid(row=k // columns, column=k % columns, padx=4, pady=4, sticky="nsew")
        widgets[name] = w
    for c in range(columns):
        parent.columnconfigure(c, weight=1)
    for r in range((len(WIDGETS) + columns - 1) // columns):
        parent.rowconfigure(r, weight=1)
    return widgets


def export_all(widgets, folder: str, scale: int = 2, prefix: str = ""):
    os.makedirs(folder, exist_ok=True)
    out = []
    for name, w in widgets.items():
        path = os.path.join(folder, prefix + name + ".png")
        w.export_png(path, scale=scale)
        out.append(path)
    return out


# --------------------------------------------------------------------- page 2: the owner's scale
# One die holds 600 structures, there are 50 dies (decision D-8). Layouts as data-formats.md
# section 4, preset `real`: a grid of 20 rows by 30 columns, and one line of 600.

def scale_grid_layout(seed: int = 5):
    """600 positions as 20 rows by 30 columns: x = 0.5 + 0.3 c, y = 0.5 + 0.5 r, small jitter."""
    rs = np.random.RandomState(seed)
    r, c = np.meshgrid(np.arange(20), np.arange(30), indexing="ij")
    r, c = r.ravel(), c.ravel()
    x = 0.5 + 0.3 * c + rs.uniform(-0.005, 0.005, 600)
    y = 0.5 + 0.5 * r + rs.uniform(-0.005, 0.005, 600)
    v = 40 + 0.8 * np.sin(c / 4.0) + 0.05 * r + rs.normal(0, 0.12, 600)
    return x, y, r, c, v


def scale_line_layout(seed: int = 6):
    """600 positions on one line: x = 0.01 + 0.015 c, y = 5.0."""
    rs = np.random.RandomState(seed)
    c = np.arange(600)
    x = 0.01 + 0.015 * c
    y = np.full(600, 5.0) + rs.uniform(-0.002, 0.002, 600)
    v = 40 + 0.9 * np.sin(c / 40.0) + rs.normal(0, 0.1, 600)
    return x, y, np.zeros(600, dtype=int), c, v


def scale_profiles(n_dies: int = 50, n_pos: int = 600, seed: int = 8):
    rs = np.random.RandomState(seed)
    t = np.arange(n_pos)
    base = 40 + 0.9 * np.sin(t / 40.0) + 0.4 * np.sin(t / 7.0)
    out = base[None, :] + rs.normal(0, 0.25, (n_dies, 1)) + rs.normal(0, 0.12, (n_dies, n_pos))
    for d in range(0, n_dies, 9):
        out[d, rs.randint(0, n_pos, 3)] = np.nan
    return out


def scale_wafer_dies(n: int = 25):
    """The `n` dies nearest the wafer centre on a 10 by 12 pitch."""
    xi, yi = np.meshgrid(np.arange(-4, 4), np.arange(-4, 4))
    xi, yi = xi.ravel(), yi.ravel()
    d = np.hypot(10.0 * xi + 5, 12.0 * yi + 6)
    k = np.argsort(d, kind="stable")[:n]
    return xi[k], yi[k]


SCALE_WIDGETS = [("diemap_grid", DieMap, 560, 420), ("diemap_line", DieMap, 560, 420),
                 ("line600", LineChart, 560, 420), ("parity30k", ScatterChart, 560, 420),
                 ("wafer_w01", WaferMap, 300, 300), ("wafer_w02", WaferMap, 300, 300)]


def build_scale(parent, size=None):
    """Row 0: the two position diagrams and the line chart; row 1: the parity plot and the two wafer
    maps side by side (300 by 300 each, as the UI's small multiples). `size`: (w, h) for every chart."""
    widgets = {}
    pair = tk.Frame(parent)
    pair.grid(row=1, column=1, columnspan=2, padx=4, pady=4, sticky="nw")
    for k, (name, cls, w, h) in enumerate(SCALE_WIDGETS):
        if size is not None:
            w, h = size
        if name.startswith("wafer"):
            c = cls(pair, width=w, height=h)
            c.pack(side="left", padx=(0, 8))
        else:
            c = cls(parent, width=w, height=h)
            c.grid(row=k // 3, column=k % 3, padx=4, pady=4, sticky="nw")
        widgets[name] = c
    return widgets


def fill_scale(widgets) -> None:
    rs = np.random.RandomState(11)

    dm = widgets["diemap_grid"]
    x, y, r, c, v = scale_grid_layout()
    dm.set_title("Die (3,-1): 600 positions, grid 20 x 30")
    dm.set_axis_labels("XLOCAL", "YLOCAL")
    dm.set_points(x, y, row=r, col=c, values=v, unit="nm")
    sel = np.nonzero((r == 7) & (c >= 3) & (c <= 26))[0]
    sel = sel[np.argsort(-x[sel])]           # reversed: T1 is column 26
    dm.set_alignment(x[sel], y[sel], ["T%d" % (k + 1) for k in range(len(sel))], direction=True)

    dm = widgets["diemap_line"]
    x, y, r, c, v = scale_line_layout()
    dm.set_title("Die (3,-1): 600 positions on one line")
    dm.set_axis_labels("XLOCAL", "YLOCAL")
    dm.set_points(x, y, row=r, col=c, values=v, unit="nm")
    sel = np.arange(200, 280)
    dm.set_alignment(x[sel], y[sel], ["T%d" % (k + 1) for k in range(80)], direction=True)

    ln = widgets["line600"]
    prof = scale_profiles()
    series = [LineSeries("die %d" % d, prof[d]) for d in range(50)]
    mean = np.nanmean(prof, axis=0)
    sd = np.nanstd(prof, axis=0)
    series.append(LineSeries("die 7 (current)", prof[7], color="#D55E00", emphasis=True))
    series.append(LineSeries("Wafer mean", mean, color="#1a1a1a", emphasis=True, width=1.2))
    tem_x = np.arange(200, 280, dtype=float)
    series.append(LineSeries("TEM", 20 + 3.0 * (mean[200:280] - 40) + rs.normal(0, 0.2, 80), x=tem_x,
                             color="#009E73", emphasis=True, dashed=True, axis="right", keep_in_legend=True))
    ln.set_title("GLR_FSW_L0 across 600 structures, 50 dies")
    ln.set_axis_labels("Position", "GLR_FSW_L0")
    ln.set_series(series, categories=["P%d" % i for i in range(600)], band=(mean - sd, mean + sd))

    s = widgets["parity30k"]
    n = 30000
    die = np.repeat(np.arange(50), 600)
    tem = 20 + rs.normal(0, 3, n) + 0.15 * (die % 7)
    pred = tem + rs.normal(0, 0.8, n)
    s.set_title("Predicted against TEM, 30,000 points (LODO)")
    s.set_axis_labels("TEM", "Predicted")
    s.set_data(tem, pred, groups=["die %02d" % d for d in die], identity=True,
               annotation="R2 0.93   RMSE 0.80   n 30,000")

    xi, yi = scale_wafer_dies()
    vals = [41.0 + 0.08 * xi - 0.05 * yi - 0.02 * (xi ** 2 + yi ** 2) + rs.normal(0, 0.05, len(xi)) + off
            for off in (0.0, 0.25)]
    lo = float(min(a.min() for a in vals))
    hi = float(max(a.max() for a in vals))
    for name, wafer, v in (("wafer_w01", "W01", vals[0]), ("wafer_w02", "W02", vals[1])):
        wm = widgets[name]
        wm.set_title("LOT01 / %s" % wafer)
        wm.set_dies(xi, yi, v, marked=(xi + yi) % 3 == 0, vmin=lo, vmax=hi, unit="nm")


# ------------------------------------------------- page 3: validation folds (decision D-14)
# The stability heat map (folds down, features across, coefficient; blank where the fold did not
# select the feature) and the permutation test histogram (shuffled R2 against the observed one).

_STEMS = ["GLR_FSW_L0_LE1000", "IMG_Topography3_glcm_homogeneity", "GLR_BSW_L1_LE500",
          "IMG_Topography1_glcm_contrast", "CD_TOP_L2", "EDGE_RGH_L1_LE250", "SWA_L0",
          "IMG_PC1", "HEIGHT_L1_mean", "IMG_Topography2_glcm_entropy"]


def fold_feature_names(n: int):
    """`n` distinct feature names, long ones as in the owner's data."""
    out = []
    k = 0
    while len(out) < n:
        stem = _STEMS[k % len(_STEMS)]
        out.append(stem if k < len(_STEMS) else "%s_%d" % (stem, k // len(_STEMS)))
        k += 1
    return out


def fold_coefficients(n_folds: int, n_features: int, seed: int = 21):
    """(values, row labels, column labels): a few stable features selected in every fold with one
    sign, the others selected now and then with either sign, NaN where a fold did not select one."""
    rs = np.random.RandomState(seed)
    true = rs.normal(0, 0.5, n_features)
    p_sel = np.clip(0.15 + 0.85 * np.abs(true) / (np.abs(true).max() or 1.0), 0, 1)
    p_sel[: max(1, n_features // 6)] = 1.0
    v = true[None, :] + rs.normal(0, 0.18, (n_folds, n_features))
    sel = rs.uniform(0, 1, (n_folds, n_features)) < p_sel[None, :]
    v[~sel] = np.nan
    rows = ["W%02d" % (i + 1) for i in range(n_folds)] if n_folds <= 24 else \
        ["Fold %d" % (i + 1) for i in range(n_folds)]
    return v, rows, fold_feature_names(n_features)


def permutation_r2(n: int = 200, seed: int = 23):
    rs = np.random.RandomState(seed)
    return np.minimum(0.35, rs.normal(-0.06, 0.09, n))


FOLD_WIDGETS = [("heat_2x3", "HeatMap", 560, 420), ("heat_24x12", "HeatMap", 560, 420),
                ("heat_72x40", "HeatMap", 560, 420), ("heat_600x40", "HeatMap", 560, 420),
                ("hist_far", "Histogram", 420, 300), ("hist_inside", "Histogram", 420, 300),
                ("hist_edge", "Histogram", 420, 300)]


def build_folds(parent, size=None):
    from .heatmap import HeatMap
    from .histogram import Histogram
    classes = {"HeatMap": HeatMap, "Histogram": Histogram}
    widgets = {}
    hist = tk.Frame(parent)
    hist.grid(row=1, column=1, columnspan=2, padx=4, pady=4, sticky="nw")
    for k, (name, cls, w, h) in enumerate(FOLD_WIDGETS):
        if size is not None:
            w, h = size
        if cls == "Histogram":
            c = classes[cls](hist, width=w, height=h)
            c.pack(side="left", padx=(0, 8))
        else:
            c = classes[cls](parent, width=w, height=h)
            c.grid(row=k // 3, column=k % 3, padx=4, pady=4, sticky="nw")
        widgets[name] = c
    return widgets


def fill_folds(widgets) -> None:
    for name, nf, nx, title in (("heat_2x3", 2, 3, "Stability: 2 folds (LOWO), 3 features"),
                                ("heat_24x12", 24, 12, "Stability: 24 folds, 12 features"),
                                ("heat_72x40", 72, 40, "Stability: 72 folds, 40 features"),
                                ("heat_600x40", 600, 40, "Stability: 600 folds, 40 features")):
        v, rows, cols = fold_coefficients(nf, nx)
        hm = widgets[name]
        hm.set_title(title)
        hm.set_data(v, rows, cols, value_format="{:+.2f}")
    widgets["heat_24x12"].set_selected((3, 1))
    r2 = permutation_r2()
    for name, marker, text in (("hist_far", 0.90, "observed R2 0.90   p = 0.005"),
                               ("hist_inside", -0.03, "observed R2 -0.03   p = 0.41"),
                               ("hist_edge", float(r2.max()), "observed R2 %.2f   p = 0.005" % r2.max())):
        h = widgets[name]
        h.set_title("Permutation test, 200 shuffles")
        h.set_axis_labels("R2 with TEM shuffled", "count")
        h.set_data(r2, bins=30, marker=marker, marker_label=text)


PAGES = ("basic", "scale", "folds")


def parse_size(text):
    """'1440x960' -> (1440, 960); None stays None."""
    if not text:
        return None
    try:
        w, h = text.lower().split("x")
        w, h = int(w), int(h)
    except ValueError:
        raise argparse.ArgumentTypeError("--size wants WIDTHxHEIGHT, e.g. 1440x960")
    if w < 40 or h < 40:
        raise argparse.ArgumentTypeError("--size: at least 40x40")
    return w, h


def step_scale(current: float, direction: int) -> float:
    """The next of SCALE_STEPS above (direction 1) or below (-1) `current`; 0 resets to 1.0."""
    from .core import SCALE_STEPS
    if direction == 0:
        return 1.0
    if direction > 0:
        return next((s for s in SCALE_STEPS if s > current + 1e-9), SCALE_STEPS[-1])
    return next((s for s in reversed(SCALE_STEPS) if s < current - 1e-9), SCALE_STEPS[0])


def main(argv=None) -> int:
    from .core import get_plot_scale, set_auto_scale, set_plot_scale
    ap = argparse.ArgumentParser(prog="python -m semlab.plot", description="Gallery of the chart widgets.")
    ap.add_argument("--export", metavar="DIR", help="write one PNG per widget into DIR and exit")
    ap.add_argument("--scale", type=float, default=1.0,
                    help="the user's plot size factor (0.5 to 3.0; Ctrl+= / Ctrl+- / Ctrl+0 in the window)")
    ap.add_argument("--size", type=parse_size, default=None, metavar="WxH",
                    help="every chart at this size, e.g. 1440x960")
    ap.add_argument("--auto", choices=("on", "off"), default="on",
                    help="charts grow what they draw with their size (default on)")
    ap.add_argument("--resolution", type=int, default=2, help="pixels per screen pixel in the PNGs")
    ap.add_argument("--page", choices=PAGES + ("all",), default="all",
                    help="basic: every widget with small data; scale: 600 structures, 50 dies; "
                         "folds: heat maps and histograms of the validation folds")
    args = ap.parse_args(argv)
    set_plot_scale(args.scale)
    set_auto_scale(args.auto == "on")
    root = tk.Tk()
    root.title("semlab.plot gallery")
    if args.export:
        root.withdraw()
    frame = ttk.Frame(root, padding=6)
    frame.pack(fill="both", expand=True)
    book = ttk.Notebook(frame)
    book.pack(fill="both", expand=True)
    grid = ttk.Frame(book)
    page2 = ttk.Frame(book)
    page3 = ttk.Frame(book)
    book.add(grid, text="Every widget")
    book.add(page2, text="600 structures, 50 dies")
    book.add(page3, text="Validation folds")
    if args.size is not None:
        widgets = build(grid, args.size[0], args.size[1], columns=3) if args.page in ("basic", "all") else {}
    else:
        widgets = build(grid) if args.page in ("basic", "all") else {}
    scale_widgets = build_scale(page2, args.size) if args.page in ("scale", "all") else {}
    fold_widgets = build_folds(page3, args.size) if args.page in ("folds", "all") else {}
    if args.page == "scale":
        book.select(page2)
    elif args.page == "folds":
        book.select(page3)
    status = tk.StringVar(value="Hover or click a mark. Wheel zooms, drag pans, double click resets. "
                                "Ctrl+= / Ctrl+- / Ctrl+0 or Ctrl + wheel: plot size.")

    def change_scale(direction):
        set_plot_scale(step_scale(get_plot_scale(), direction))
        status.set("Plots %d %%" % int(round(get_plot_scale() * 100)))
        return "break"

    for seq in ("<Control-equal>", "<Control-plus>", "<Control-KP_Add>"):
        root.bind_all(seq, lambda e: change_scale(1))
    for seq in ("<Control-minus>", "<Control-KP_Subtract>"):
        root.bind_all(seq, lambda e: change_scale(-1))
    root.bind_all("<Control-0>", lambda e: change_scale(0))
    root.bind_all("<Control-MouseWheel>", lambda e: change_scale(1 if e.delta > 0 else -1))
    root.bind_all("<Control-Button-4>", lambda e: change_scale(1))
    root.bind_all("<Control-Button-5>", lambda e: change_scale(-1))
    bar = ttk.Frame(frame)
    bar.pack(fill="x", pady=(6, 0))
    ttk.Label(bar, textvariable=status).pack(side="left")

    busy = {"on": False}
    every = dict(widgets)
    every.update(scale_widgets)
    every.update(fold_widgets)

    def toggle_busy():
        busy["on"] = not busy["on"]
        for w in every.values():
            w.set_busy(busy["on"])

    def show_states():
        if widgets:
            widgets["box"].show_message("Could not compute the statistics: no valid values", "error")
            widgets["vbars"].clear()
            widgets["vbars"].set_empty_message("Pick a feature on the left")

    def export_to(folder, scale):
        return (export_all(widgets, folder, scale) + export_all(scale_widgets, folder, scale, prefix="scale_")
                + export_all(fold_widgets, folder, scale, prefix="folds_"))

    def export_dialog():
        from tkinter import filedialog
        folder = filedialog.askdirectory(parent=root)
        if folder:
            paths = export_to(folder, 2)
            status.set("Wrote %d PNG files to %s" % (len(paths), folder))

    def refill():
        if widgets:
            fill(widgets)
        if scale_widgets:
            fill_scale(scale_widgets)
        if fold_widgets:
            fill_folds(fold_widgets)

    ttk.Button(bar, text="Export PNGs...", command=export_dialog).pack(side="right")
    ttk.Button(bar, text="States", command=show_states).pack(side="right", padx=4)
    ttk.Button(bar, text="Busy", command=toggle_busy).pack(side="right")
    ttk.Button(bar, text="Refill", command=refill).pack(side="right", padx=4)

    for name, w in every.items():
        w.on_hover(lambda p, n=name: status.set("hover %s: %r" % (n, p)) if p is not None else None)
        w.on_select(lambda p, n=name: status.set("select %s: %r" % (n, p)))
    root.update()
    refill()
    root.update()
    if args.export:
        for path in export_to(args.export, args.resolution):
            print(path)
        root.destroy()
        return 0
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
