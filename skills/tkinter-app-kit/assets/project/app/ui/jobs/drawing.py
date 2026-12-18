# tkkit-example: file
"""The arrays of the Explore charts, as a thread job.

Everything a chart would otherwise do on the Tk thread with the whole data is done here: dropping
the rows without a value, splitting the points by group or category, cutting them to what a chart
should draw when there are more (the kit's `sample_series`: every series its share, its extremes
and a seeded sample), counting every value of the feature into the bins of the histogram, and the
summary of each feature. What comes back is small and ready: the Tk thread only hands it to the
charts.
"""
from app.core import summary
from app.errors import need_numpy
from tkkit.plot import Series, histogram_bins, sample_series

SCATTER_MAX = 200000        # points drawn; more are sampled here, and the chart says "showing N of M"
BINS = (20, 40, 80)         # the bin counts the histogram offers: every value is counted here for each
BY_GROUP, BY_CATEGORY = "group", "category"


def explore(ctx, store, scope, x, y, feature, color_by=BY_GROUP):
    """What the two charts of a scope show.

    Returns {"scope", "x", "y", "feature", "rows", "pairs" (rows with both values), "drawn"
    (points of the series: SCATTER_MAX at most), "series": [tkkit.plot.Series] ready for
    `ScatterChart.set_data(series=..., total=pairs)`, "bins": {bin count: (counts, edges) of every
    value of `feature`, for each of BINS}, "values_total", "summary": {name: summary of x, y and
    feature}}.
    """
    np = need_numpy()
    rows = store.rows(scope)
    out = {"scope": scope, "x": x, "y": y, "feature": feature, "color_by": color_by, "rows": len(rows),
           "pairs": 0, "drawn": 0, "series": [], "bins": {}, "values_total": 0, "summary": {}}
    parts = []
    for t in rows.tables:
        ctx.check()
        cx, cy = t.column(x), t.column(y)
        if cx is None or cy is None or not t.n_rows:
            continue
        ax, ay = summary.as_array(cx), summary.as_array(cy)
        ok = np.isfinite(ax) & np.isfinite(ay)
        parts.append((t, ax, ay, ok))
    whole = []                          # (name, every x, every y) of each series
    if color_by == BY_CATEGORY:
        names = sorted(set(n for t, _, _, _ in parts for n in t.category_names))
        for name in names:
            ctx.check()
            xs, ys = [], []
            for t, ax, ay, ok in parts:
                if name not in t.category_names:
                    continue
                codes = np.frombuffer(t.category_codes, dtype=np.intc)
                keep = ok & (codes == t.category_names.index(name))
                xs.append(ax[keep])
                ys.append(ay[keep])
            if xs:
                whole.append((name, np.concatenate(xs), np.concatenate(ys)))
    else:
        for t, ax, ay, ok in parts:
            ctx.check()
            whole.append((t.name, ax[ok], ay[ok]))
    ctx.check()
    out["series"], out["pairs"] = sample_series([Series(name, xs, ys) for name, xs, ys in whole if xs.size],
                                                SCATTER_MAX)
    out["drawn"] = sum(len(s.x) for s in out["series"])
    ctx.check()
    for name in set((x, y, feature)):
        ctx.check()
        out["summary"][name] = summary.summarise_values(rows.numbers(name))
    values = summary.as_array(rows.numbers(feature))
    values = values[np.isfinite(values)]
    out["values_total"] = int(values.size)
    for count in BINS:                  # all of them, not a sample: the chart is handed the counts
        ctx.check()
        out["bins"][count] = histogram_bins(values, count)
    return out
