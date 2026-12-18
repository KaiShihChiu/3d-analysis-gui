"""A SEM image of the owner's "FSW" structure made from numbers, not from the drawn pixels, and a
first try of the placing the owner described on it (case 20261217-104735).

The structure (owner, 2026-12-17): long bright bars along y; in every gap between two bars thin
lines cross from bar to bar, two per pitch, much darker than the bars (about 1 : 5); the csv has
one row per line; the point to find is the top of the line's gray peak along y, read on the
midline between the two bars over a strip a few pixels wide. 1 nm per pixel, pitch 49 nm.

    python -m sketchpad.fsw <case id> [--seed N]     writes sim_fsw.png, sim_fsw_truth.json and
                                                     claude.png into the case's folder

Everything is in pixels (= nm). This is a trial for the owner to correct, not the product's code.
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage, special

from . import render, store

DEFAULTS = dict(
    cols=20, pairs=15,              # gaps across x; pairs along y (two lines each: 30 rows)
    pitch=49.0, inside=20.6,        # one pair per pitch; the two lines of a pair this far apart
    bar=25.0, gap=34.0,             # a bar's width, and the gap the lines cross
    margin_x=38.0, margin_y=48.0,
    ground=0.17, bar_level=0.50, line_ratio=0.2,    # gray above the ground: bar, and line / bar
    rim=0.38, rim_decay=1.8,        # the bright edge of a bar
    ler=0.9, ler_length=14.0,       # edge roughness of a bar: sd and correlation length
    sigma_gentle=2.9, sigma_steep=1.5,      # a line's skewed cross-section (gentle side first in y)
    bow=1.8, bow_sd=0.8,            # how far a line's ends sit from its top on the midline
    jitter=1.0,                     # a line's own place against the csv's grid, sd
    amp_sd=0.15,                    # line to line brightness
    trend=0.035, wave=0.012,        # the ground along y: a slope and a slow wave
    blur=1.1,                       # the beam
    shot=0.075, streak=0.006, grain=0.012,          # noise: per pixel, per scan line, correlated
    csv_dx=7.0, csv_dy=-13.0)       # where the csv says the lines are, against where they are


def _edge(n, sd, length, rng):
    """A rough edge: n offsets with the asked spread, alike over the asked length."""
    v = ndimage.gaussian_filter1d(rng.standard_normal(n + 8 * int(length)), length)[4 * int(length):][:n]
    return v * (sd / (v.std() + 1e-12))


def generate(seed=0, **over) -> tuple:
    """(image uint8, truth dict). truth: the csv rows (what the csv says), where each line's top
    really is on its midline (x, y), which gap and which line of the pair."""
    p = dict(DEFAULTS, **over)
    rng = np.random.RandomState(seed)
    period = p["bar"] + p["gap"]
    w = int(round(2 * p["margin_x"] + (p["cols"] + 1) * p["bar"] + p["cols"] * p["gap"]))
    h = int(round(2 * p["margin_y"] + p["pairs"] * p["pitch"]))
    yy = np.arange(h, dtype=np.float64)[:, None]
    xx = np.arange(w, dtype=np.float64)[None, :]
    sig = np.zeros((h, w))
    lefts, rights = [], []
    for b in range(p["cols"] + 1):                              # the bars, each with two rough edges
        xl = p["margin_x"] + b * period + _edge(h, p["ler"], p["ler_length"], rng)[:, None]
        xr = p["margin_x"] + b * period + p["bar"] + _edge(h, p["ler"], p["ler_length"], rng)[:, None]
        plateau = 0.5 * (special.erf((xx - xl) / 0.9) - special.erf((xx - xr) / 0.9))
        rim = np.exp(-np.abs(xx - xl) / p["rim_decay"]) + np.exp(-np.abs(xx - xr) / p["rim_decay"])
        sig += p["bar_level"] * (plateau * (1.0 + 0.06 * rng.standard_normal()) + p["rim"] * rim)
        lefts.append(xl[:, 0])
        rights.append(xr[:, 0])
    lines = []
    fade = 1.0 - 0.2 * (yy[:, 0] / h)                           # the lines get weaker down the image
    for g in range(p["cols"]):
        x0 = int(np.floor(p["margin_x"] + g * period + p["bar"] - 3))
        x1 = int(np.ceil(x0 + p["gap"] + 6))
        mid_nominal = p["margin_x"] + g * period + p["bar"] + p["gap"] / 2.0
        u = (np.arange(x0, x1) - mid_nominal) / p["gap"]        # -0.5 .. 0.5 across the gap
        for pair in range(p["pairs"]):
            for k in (0, 1):
                grid_y = p["margin_y"] + pair * p["pitch"] + (p["pitch"] - p["inside"]) / 2.0 + k * p["inside"]
                top = grid_y + p["jitter"] * rng.standard_normal()
                bow = max(0.0, p["bow"] + p["bow_sd"] * rng.standard_normal()) * (1 if k == 0 else -1)
                amp = p["bar_level"] * p["line_ratio"] * max(0.3, 1.0 + p["amp_sd"] * rng.standard_normal())
                s_a = p["sigma_gentle"] * (1.0 + 0.15 * rng.standard_normal())
                s_b = p["sigma_steep"] * (1.0 + 0.15 * rng.standard_normal())
                r0 = int(top) - 16
                rows = np.arange(max(r0, 0), min(r0 + 33, h))
                centre = top + bow * (2.0 * u) ** 2             # the line's place at each column
                d = rows[:, None] - centre[None, :]
                shape = np.where(d < 0, np.exp(-0.5 * (d / s_a) ** 2), np.exp(-0.5 * (d / s_b) ** 2))
                sig[rows[0]:rows[-1] + 1, x0:x1] += amp * fade[rows][:, None] * shape
                r = int(round(top))
                mid = 0.5 * (rights[g][max(r - 4, 0):r + 5].mean() + lefts[g + 1][max(r - 4, 0):r + 5].mean())
                lines.append({"col": g, "row": 2 * pair + k, "x": round(float(mid), 3), "y": round(float(top), 3),
                              "csv_x": round(mid_nominal + p["csv_dx"], 3), "csv_y": round(grid_y + p["csv_dy"], 3)})
    ground = p["ground"] + p["trend"] * (yy / h - 0.5) * 2 + p["wave"] * np.sin(2 * np.pi * yy / 610.0 + 1.0)
    sig = ndimage.gaussian_filter(sig + ground, p["blur"])
    noisy = sig + np.sqrt(np.clip(sig, 0.02, None)) * p["shot"] * rng.standard_normal(sig.shape)
    noisy += p["streak"] * rng.standard_normal((h, 1))                       # each scan line a little off
    noisy += p["grain"] * ndimage.gaussian_filter(rng.standard_normal(sig.shape), (0.5, 1.6)) * 3.0
    img = (np.clip(noisy, 0, 1) * 255 + 0.5).astype(np.uint8)
    return img, {"params": p, "nm_per_px": 1.0, "size": [w, h], "lines": lines}


# ---------------------------------------------------------------- the placing, as the owner put it

def _top(v, k) -> float:
    """The place of a maximum to a part of a sample (a parabola through three)."""
    if k <= 0 or k >= len(v) - 1:
        return float(k)
    a, b, c = v[k - 1], v[k], v[k + 1]
    return k + (0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0)


def shift_of_csv(img, csv_x, csv_y, reach=24) -> tuple:
    """Step 1, the csv against the image as a whole: the (dx, dy) that puts the csv's gaps on the
    dark gaps and its lines on the bright lines. reach: how far the csv may be off, in pixels."""
    f = img.astype(np.float64)
    cols = ndimage.gaussian_filter1d(f.mean(axis=0), 1.5)
    xs = np.unique(np.round(csv_x)).astype(int)
    score = [-cols[np.clip(xs + s, 0, f.shape[1] - 1)].mean() for s in range(-reach, reach + 1)]
    dx = _top(np.array(score), int(np.argmax(score))) - reach
    strips = [f[:, int(round(x + dx)) - 4:int(round(x + dx)) + 5].mean(axis=1) for x in xs
              if 6 <= x + dx < f.shape[1] - 6]
    prof = np.mean(strips, axis=0)
    prof = ndimage.gaussian_filter1d(prof - ndimage.gaussian_filter1d(prof, 25), 1.2)
    ys = np.unique(np.round(csv_y)).astype(int)
    score = [prof[np.clip(ys + s, 0, len(prof) - 1)].mean() for s in range(-reach, reach + 1)]
    dy = _top(np.array(score), int(np.argmax(score))) - reach
    return float(dx), float(dy)


def midline(img, x, y, rows=8, reach=26) -> float:
    """Step 2: the middle between the two bars beside (x, y): halfway between the left bar's
    falling edge and the right bar's rising edge, read over a few rows around y."""
    xi, yi = int(round(x)), int(round(y))
    a = max(xi - reach, 0)
    part = img[max(yi - rows, 0):yi + rows + 1, a:xi + reach + 1].astype(np.float64).mean(axis=0)
    g = np.gradient(ndimage.gaussian_filter1d(part, 1.3))
    c = xi - a
    fall = int(np.argmin(g[:c + 1]))
    rise = c + int(np.argmax(g[c:]))
    return a + 0.5 * (_top(-g, fall) + _top(g, rise))


def strip_profile(img, mid, y, half_width=4, reach=11) -> tuple:
    """(first row, profile): the mean gray of the strip mid +- half_width, rows y +- reach."""
    m, yi = int(round(mid)), int(round(y))
    r0 = max(yi - reach, 0)
    return r0, img[r0:yi + reach + 1, m - half_width:m + half_width + 1].astype(np.float64).mean(axis=1)


def locate(img, csv_x, csv_y, rows_of_pair=None, half_width=4) -> dict:
    """The owner's order: the csv as a whole, then each line: the midline of its two bars, the
    strip's profile along y, the peak next to the csv's place, and then the same again by
    matching the mean line (a template made from this image) to a part of a pixel.
    Returns dx, dy, and per line x (midline), y_peak (plain peak top), y (template match)."""
    csv_x, csv_y = np.asarray(csv_x, float), np.asarray(csv_y, float)
    dx, dy = shift_of_csv(img, csv_x, csv_y)
    n = len(csv_x)
    mids, peaks, profs, starts = np.zeros(n), np.zeros(n), [], []
    for i in range(n):
        mids[i] = midline(img, csv_x[i] + dx, csv_y[i] + dy)
        r0, prof = strip_profile(img, mids[i], csv_y[i] + dy, half_width)
        s = ndimage.gaussian_filter1d(prof, 1.0)
        lo, hi = max(len(s) // 2 - 6, 1), min(len(s) // 2 + 7, len(s) - 1)       # the peak next to the csv
        k = lo + int(np.argmax(s[lo:hi]))
        peaks[i] = r0 + _top(s, k)
        profs.append(prof)
        starts.append(r0)
    # the mean line, one for each line of a pair (their neighbours sit on different sides)
    half = 7
    grid = np.arange(-half, half + 1)
    parity = np.asarray(rows_of_pair if rows_of_pair is not None else np.zeros(n), int) % 2
    templates = {}
    for q in (0, 1):
        cut = [np.interp(peaks[i] - starts[i] + grid, np.arange(len(profs[i])), profs[i])
               for i in range(n) if parity[i] == q]
        if cut:
            t = np.mean(cut, axis=0)
            templates[q] = (t - t.mean(), _top(ndimage.gaussian_filter1d(t, 0.8), int(np.argmax(t))) - half)
    ys = np.zeros(n)
    for i in range(n):
        t, t_top = templates[int(parity[i])]
        prof, best, scores = profs[i], None, []
        shifts = np.arange(-3.0, 3.01, 0.25)
        for s in shifts:                                    # the template slid by parts of a pixel
            at = peaks[i] - starts[i] + s + grid
            if at[0] < 0 or at[-1] > len(prof) - 1:
                scores.append(-np.inf)
                continue
            w = np.interp(at, np.arange(len(prof)), prof)
            w = w - w.mean()
            scores.append(float((w * t).sum() / (np.sqrt((w * w).sum() * (t * t).sum()) + 1e-12)))
        scores = np.array(scores)
        k = int(np.argmax(scores))
        fine = _top(scores, k) if np.isfinite(scores[max(k - 1, 0):k + 2]).all() else float(k)
        ys[i] = peaks[i] + (shifts[0] + 0.25 * fine) + t_top
    return {"dx": dx, "dy": dy, "x": mids, "y_peak": peaks, "y": ys}


# ---------------------------------------------------------------- the picture for the owner

def _stats(err) -> str:
    a = np.abs(err - err.mean())
    return "固定偏移 %+.2f px；扣掉後 中位數 %.2f、95%% %.2f、最大 %.2f px" % (
        err.mean(), np.median(a), np.percentile(a, 95), a.max())


def sheet(img, truth, found) -> Image.Image:
    lines = truth["lines"]
    tx = np.array([l["x"] for l in lines])
    ty = np.array([l["y"] for l in lines])
    out = Image.new("RGB", (1560, 1060), "#ffffff")
    d = ImageDraw.Draw(out)
    f20, f16 = render.font(20), render.font(16)
    h, w = img.shape
    d.text((20, 12), "照您的數字重新生成的影像：1 nm/px，pitch 49 nm（一對線），線：長條亮度約 1：5，%d 欄 x %d 列" % (
        truth["params"]["cols"], 2 * truth["params"]["pairs"]), fill="#111", font=f20)
    small = Image.fromarray(img, "L").resize((int(w * 0.5), int(h * 0.5)), Image.LANCZOS).convert("RGB")
    out.paste(small, (20, 50))
    d.text((20, 54 + small.size[1]), "整張（縮小一半，%d x %d px）" % (w, h), fill="#444", font=f16)
    # 1 : 1
    cx, cy = 500, 300
    crop = Image.fromarray(img[cy:cy + 420, cx:cx + 660], "L").convert("RGB")
    out.paste(crop, (20, 50 + small.size[1] + 40))
    d.text((20, 50 + small.size[1] + 40 + 424), "原尺寸 1：1 的一塊（一個像素 = 1 nm）", fill="#444", font=f16)
    # zoom with the strip, the truth and what was found
    z, zx, zy, zw, zh = 6, 560, 380, 130, 100
    zoom = Image.fromarray(img[zy:zy + zh, zx:zx + zw], "L").resize((zw * z, zh * z), Image.NEAREST).convert("RGB")
    ox, oy = 740, 50
    out.paste(zoom, (ox, oy))
    for i, l in enumerate(lines):
        if zx + 6 < tx[i] < zx + zw - 6 and zy + 3 < ty[i] < zy + zh - 3:
            px, py = ox + (found["x"][i] - zx + 0.5) * z, oy + (found["y"][i] - zy + 0.5) * z
            d.rectangle([px - 4.5 * z, oy + (ty[i] - zy - 11) * z, px + 4.5 * z, oy + (ty[i] - zy + 12) * z], outline="#38bdf8")
            qx, qy = ox + (tx[i] - zx + 0.5) * z, oy + (ty[i] - zy + 0.5) * z
            d.ellipse([qx - 5, qy - 5, qx + 5, qy + 5], outline="#22c55e", width=2)
            d.line([px - 9, py, px + 9, py], fill="#e11d48", width=2)
            d.line([px, py - 9, px, py + 9], fill="#e11d48", width=2)
            sx, sy = ox + (l["csv_x"] - zx + 0.5) * z, oy + (l["csv_y"] - zy + 0.5) * z
            if ox < sx < ox + zw * z and oy < sy < oy + zh * z:
                d.rectangle([sx - 4, sy - 4, sx + 4, sy + 4], outline="#f59e0b", width=2)
    d.text((ox, oy + zh * z + 6), "放大 6 倍。橘方塊＝csv 說的位置；藍框＝中線 ±4 px 的 ROI；綠圈＝真正的峰頂；紅十字＝找到的",
           fill="#111", font=f16)
    # one strip's profile down one gap
    g = 9
    idx = [i for i, l in enumerate(lines) if l["col"] == g][:12]
    mid = int(round(np.mean(found["x"][idx])))
    y0, y1 = int(ty[idx[0]] - 22), int(ty[idx[-1]] + 22)
    prof = img[y0:y1, mid - 4:mid + 5].astype(float).mean(axis=1)
    bx, by, bw, bh = 740, 730, 780, 200
    d.text((bx, by - 26), "第 %d 欄中線 ±4 px 沿 y 的灰階（6 個 pitch）：綠＝真正的峰頂，紅＝找到的" % (g + 1), fill="#111", font=f16)
    d.rectangle([bx, by, bx + bw, by + bh], outline="#c5cad3")
    lo, hi = prof.min(), prof.max()
    to = lambda y, v: (bx + bw * (y - y0) / float(y1 - y0 - 1), by + bh - 8 - (bh - 16) * (v - lo) / (hi - lo))
    d.line([to(y0 + k, v) for k, v in enumerate(prof)], fill="#1d4ed8", width=2)
    for i in idx:
        a = to(ty[i], lo)[0]
        d.line([a, by + 2, a, by + bh // 2], fill="#22c55e", width=2)
        a = to(found["y"][i], lo)[0]
        d.line([a, by + bh // 2, a, by + bh - 2], fill="#e11d48", width=2)
    ey, ep, ex = found["y"] - ty, found["y_peak"] - ty, found["x"] - tx
    words = ["照您的順序試了一次（%d 條線全部）：" % len(lines),
             "1. csv 整體對位：csv 比實際偏 (%+.0f, %+.0f) px，找到的修正量 (%+.1f, %+.1f)" % (
                 truth["params"]["csv_dx"], truth["params"]["csv_dy"], found["dx"], found["dy"]),
             "2. x：左右長條的中線　誤差 " + _stats(ex),
             "3. y：中線 ROI 直接取峰頂　誤差 " + _stats(ep),
             "4. y：再用平均線形當 template 微調　誤差 " + _stats(ey)]
    for k, line in enumerate(words):
        d.text((bx, by + bh + 14 + 24 * k), line, fill="#111", font=f16)
    return out


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    seed = int(argv[argv.index("--seed") + 1]) if "--seed" in argv else 0
    img, truth = generate(seed)
    lines = truth["lines"]
    found = locate(img, [l["csv_x"] for l in lines], [l["csv_y"] for l in lines], [l["row"] for l in lines])
    tx, ty = np.array([l["x"] for l in lines]), np.array([l["y"] for l in lines])
    print("image %s; csv off by (%.0f, %.0f), found shift (%.2f, %.2f)" % (
        img.shape, truth["params"]["csv_dx"], truth["params"]["csv_dy"], found["dx"], found["dy"]))
    for name, err in (("x midline", found["x"] - tx), ("y plain peak", found["y_peak"] - ty), ("y template", found["y"] - ty)):
        a = np.abs(err)
        print("%-13s median %.3f  p95 %.3f  max %.3f  mean %+.3f px" % (name, np.median(a), np.percentile(a, 95), a.max(), err.mean()))
    if argv and not argv[0].startswith("--"):
        folder = store.case_dir(store.BASE, argv[0])
        Image.fromarray(img, "L").save(os.path.join(folder, "sim_fsw.png"))
        with open(os.path.join(folder, "sim_fsw_truth.json"), "w", encoding="utf-8") as f:
            json.dump(truth, f, indent=1)
        sheet(img, truth, found).save(os.path.join(folder, "claude.png"))
        print("written to " + folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
