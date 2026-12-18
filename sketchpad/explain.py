"""Two pictures for the owner on the FSW placing (case 20261217-104735), made from the generated
image of `sketchpad.fsw`:

    python -m sketchpad.explain <case id>     writes explain_columns.png and explain_constants.png

1. Columns aligned against columns staggered: what the y profile averaged over all gaps looks
   like in each case, beside one gap's own profile.
2. The constants of the refinement drawn on a line's profile: the search window, the bound, the
   other line of the pair, the peak top, the 15 % level and the geometric centre, the least
   height; and what the match says on a good line, a faint line and bare ground.

Explanation only; the product's code is semlab/ml/fswlines.py and fswrefine.py.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from . import fsw, render, store

BLUE, GRAY, RED, GREEN, AMBER, VIOLET = "#1d4ed8", "#9ca3af", "#e11d48", "#16a34a", "#d97706", "#7c3aed"


def _mid(p, g) -> float:
    return p["margin_x"] + g * (p["bar"] + p["gap"]) + p["bar"] + p["gap"] / 2.0


def _detrend(v):
    return v - ndimage.gaussian_filter1d(v, 25)


class Plot(object):
    def __init__(self, d, box, xr, yr):
        self.d, self.box, self.xr, self.yr = d, box, xr, yr
        d.rectangle(box, outline="#c5cad3")

    def at(self, x, y):
        x0, y0, x1, y1 = self.box
        return (x0 + (x1 - x0) * (x - self.xr[0]) / float(self.xr[1] - self.xr[0]),
                y1 - 6 - (y1 - y0 - 12) * (y - self.yr[0]) / float(self.yr[1] - self.yr[0]))

    def line(self, xs, ys, color, width=2):
        self.d.line([self.at(x, y) for x, y in zip(xs, ys)], fill=color, width=width)

    def vline(self, x, color, width=2, dash=False):
        (a, t), (_, b) = self.at(x, self.yr[1]), self.at(x, self.yr[0])
        if not dash:
            self.d.line([a, t, a, b], fill=color, width=width)
            return
        y = t
        while y < b:
            self.d.line([a, y, a, min(y + 6, b)], fill=color, width=width)
            y += 11

    def hline(self, y, color, x0=None, x1=None):
        a = self.at(self.xr[0] if x0 is None else x0, y)
        b = self.at(self.xr[1] if x1 is None else x1, y)
        self.d.line([a, b], fill=color, width=1)

    def band(self, x0, x1, color):
        (a, t), (b, bt) = self.at(x0, self.yr[1]), self.at(x1, self.yr[0])
        self.d.rectangle([a, t, b, bt], fill=color)


def columns(img, truth) -> Image.Image:
    p = truth["params"]
    stag = img.copy()
    for g in range(1, p["cols"], 2):                    # every second gap moved down by 12 px
        m = int(round(_mid(p, g)))
        stag[:, m - 17:m + 18] = np.roll(img[:, m - 17:m + 18], 12, axis=0)
    out = Image.new("RGB", (1560, 1000), "#ffffff")
    d = ImageDraw.Draw(out)
    f20, f16 = render.font(20), render.font(16)
    d.text((20, 12), "ROI Y 的 y 投影：各欄對齊 與 各欄錯開 的差別", fill="#111", font=f20)
    y0, y1, x0, x1 = 200, 420, 480, 800
    for k, (a, title) in enumerate(((img, "例一：各欄的線同高（目前測試資料）"),
                                    (stag, "例二：奇數欄整欄往下錯開 12 px（假設的情況）"))):
        ox = 20 + k * 780
        d.text((ox, 50), title, fill="#111", font=f16)
        crop = Image.fromarray(a[y0:y1, x0:x1], "L").resize(((x1 - x0) * 2, (y1 - y0) * 2), Image.NEAREST)
        out.paste(crop.convert("RGB"), (ox, 78))
        for g in range(p["cols"]):                      # the gap columns the y profile reads
            m = _mid(p, g)
            if x0 < m - 12 and m + 12 < x1:
                d.rectangle([ox + (m - 12 - x0) * 2, 78, ox + (m + 12 - x0) * 2, 78 + (y1 - y0) * 2], outline=AMBER)
        d.text((ox, 78 + (y1 - y0) * 2 + 4), "橘框＝y 投影實際讀的欄位（每個間隙中心 ±12 px），長條不讀", fill="#444", font=f16)
        cols = np.zeros(a.shape[1], bool)
        for g in range(p["cols"]):
            m = int(round(_mid(p, g)))
            cols[m - 12:m + 13] = True
        allp = _detrend(a[:, cols].astype(float).mean(axis=1))[y0:y1]
        m = int(round(_mid(p, 8)))
        one = _detrend(a[:, m - 12:m + 13].astype(float).mean(axis=1))[y0:y1]
        top = 78 + (y1 - y0) * 2 + 40
        pl = Plot(d, [ox, top, ox + 640, top + 290], (y0, y1), (-12, 28))
        pl.line(range(y0, y1), one, GRAY, 2)
        pl.line(range(y0, y1), allp, BLUE, 3)
        d.text((ox, top + 298), "藍＝20 欄平均的 y profile　灰＝只看其中一欄", fill="#111", font=f16)
        words = (["峰又高又尖：一組列位置可套用到所有欄，", "20 欄平均後雜訊比單欄低很多。"] if k == 0 else
                 ["平均後每條線變成兩個矮峰（高度減半），", "線數從 30 變 60，csv 的梳子套不上；",
                  "單欄（灰）仍然清楚 → 這種影像要改成每欄各自找列。"])
        for i, w in enumerate(words):
            d.text((ox, top + 328 + 24 * i), w, fill="#111" if k == 0 else RED, font=f16)
    return out


def constants(img, truth) -> Image.Image:
    lines = [l for l in truth["lines"] if l["row"] % 2 == 0 and 30 < l["y"] < img.shape[0] - 50]
    rel = np.arange(-14, 31)

    def strip(l, dy=0, half=4):
        x, y = int(round(l["x"])), int(round(l["y"])) + dy
        return img[y - 14:y + 31, x - half:x + half + 1].astype(float).mean(axis=1)

    profs = np.array([strip(l) for l in lines])
    mean = profs.mean(axis=0)
    ground = np.percentile(mean, 12)
    mean = mean - ground
    height = mean.max()
    fine = np.linspace(rel[0], rel[-1], 901)
    mf = np.interp(fine, rel, ndimage.gaussian_filter1d(mean, 0.8))
    win = (fine > -9) & (fine < 9)
    top = fine[win][int(np.argmax(mf[win]))]
    level = 0.15 * mf[win].max()
    above = fine[win][mf[win] >= level]
    lo, hi = above[0], above[-1]
    centre = 0.5 * (lo + hi)

    out = Image.new("RGB", (1560, 980), "#ffffff")
    d = ImageDraw.Draw(out)
    f20, f16, f14 = render.font(20), render.font(16), render.font(14)
    d.text((20, 12), "精修的內部常數，畫在一條線的 profile 上（中線 ±4 px 沿 y 的灰階，%d 條線的平均）" % len(lines),
           fill="#111", font=f20)
    pl = Plot(d, [60, 60, 1000, 520], (-14, 30), (-0.15 * height, 1.25 * height))
    pl.band(-10.3, 10.3, "#fef3c7")
    pl.band(-8.2, 8.2, "#dcfce7")
    d.rectangle(pl.box, outline="#c5cad3")
    pl.hline(0, GRAY)
    pl.hline(level, VIOLET, lo - 4, hi + 4)
    pl.hline(0.3 * height, AMBER, -14, -6)
    pl.line(fine, mf, BLUE, 3)
    pl.vline(top, RED, 3)
    pl.vline(centre, VIOLET, 2, dash=True)
    pl.vline(lo, VIOLET, 1)
    pl.vline(hi, VIOLET, 1)
    for x in range(-10, 31, 10):
        a, b = pl.at(x, pl.yr[0])
        d.text((a - 10, b + 10), "%+d" % x, fill="#444", font=f14)
    d.text((440, 548), "相對這條線標稱位置的距離（px，往下為正）", fill="#444", font=f14)
    px, py = pl.at(20.6, height)
    d.text((px - 60, 66), "同一對的另一條線", fill="#111", font=f14)
    d.text((px - 60, 84), "（相距 20.6 px）", fill="#111", font=f14)
    notes = [
        (GREEN, "綠底：搜尋範圍 ±8 px（最小線距的 0.4 倍）", "每條線只在這個範圍內找。太小：csv 偏多一點就找不到；太大：可能跳到另一條線。"),
        (AMBER, "黃底：移動上限 ±10 px（最小線距的 0.5 倍）", "找到的點離粗定位超過這個就不採用，保證不會落在另一條線上。"),
        (RED, "紅線：峰值中心（峰頂）＝%+.2f px" % top, "用平均線形對位後取峰頂，到小數點像素。"),
        (VIOLET, "紫線：15 %% 高度處的上下邊界，虛線＝幾何中心 %+.2f px" % centre,
         "線是偏斜的，所以幾何中心和峰頂差 %.2f px。比例調高（例如 50 %%）邊界離雜訊較遠、較穩，但只看得到線的上半部。" % (centre - top)),
        (AMBER, "橘短線：最低高度＝平均線高的 0.3 倍", "比這個矮的視為缺線，回報「找不到」。實際的線若亮度差很多，這個值要調低。"),
    ]
    y = 70
    for color, head, body in notes:
        d.rectangle([1030, y + 4, 1044, y + 18], fill=color)
        d.text((1052, y), head, fill="#111", font=f16)
        words, row = body, ""
        yy = y + 24
        for ch in words:                                # wrap by width
            if d.textlength(row + ch, font=f14) > 480:
                d.text((1052, yy), row, fill="#444", font=f14)
                yy += 20
                row = ""
            row += ch
        d.text((1052, yy), row, fill="#444", font=f14)
        y = yy + 34

    # the match: a good line, a faint one, bare ground, each against the mean line
    d.text((20, 590), "最低 match 0.5：每條線的 profile 和平均線形的相似度（1＝一模一樣）。低於 0.5 視為「找不到」，留在粗定位",
           fill="#111", font=f20)
    t = mean[14 - 7:14 + 8] - mean[14 - 7:14 + 8].mean()

    def match(v):
        w = v[14 - 7:14 + 8] - v[14 - 7:14 + 8].mean()
        return float((w * t).sum() / (np.sqrt((w * w).sum() * (t * t).sum()) + 1e-12))

    scores = np.array([match(q) for q in profs])
    order = np.argsort(scores)
    good, weak = profs[order[len(order) // 2]], profs[order[2]]
    bare = strip(lines[40], dy=-14)                     # half-way to the pair above: no line in the window
    for k, (v, name) in enumerate(((good, "一般的線"), (weak, "這張圖裡最差的幾條之一"), (bare, "沒有線的地方（背景）"))):
        ox = 20 + k * 515
        v = v - np.percentile(v, 12)
        pl = Plot(d, [ox, 640, ox + 480, 880], (-14, 30), (-0.5 * height, 1.9 * height))
        pl.band(-7, 7, "#eef2ff")
        d.rectangle(pl.box, outline="#c5cad3")
        pl.line(rel, mean, GRAY, 2)
        pl.line(rel, v, BLUE, 2)
        m = match(v + 0.0)
        d.text((ox, 888), "%s：match %.2f　%s" % (name, m, "採用" if m >= 0.5 else "找不到"),
               fill=GREEN if m >= 0.5 else RED, font=f16)
    d.text((20, 920), "灰＝平均線形　藍＝這條線自己的 profile　淡藍底＝比對的範圍。這張模擬圖 %d 條線的 match：中位數 %.2f，最低 %.2f，低於 0.5 的有 %d 條"
           % (len(scores), np.median(scores), scores.min(), int((scores < 0.5).sum())), fill="#444", font=f16)
    return out


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    img, truth = fsw.generate(0)
    folder = store.case_dir(store.BASE, argv[0])
    columns(img, truth).save(os.path.join(folder, "explain_columns.png"))
    constants(img, truth).save(os.path.join(folder, "explain_constants.png"))
    print("written to " + folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
