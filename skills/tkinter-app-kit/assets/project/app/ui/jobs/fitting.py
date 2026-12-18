# tkkit-example: file
"""The fit's first step, as a thread job; its blocks and its solve are app/core/fit.py's own
top-level functions, run in the process pool.

    plan (thread)  ->  fit_block per block (process map: progress, cancel)  ->  fit_solve (process)

The plan holds views of the loaded columns and copies nothing; the blocks are pickled for the pool
by the pool's own threads, never by the Tk thread.
"""
from app.core import fit
from app.ui import words
from app.ui.jobs import wait_released


def plan(ctx, tables, target, features, validation, seed=0, hold=None):
    """(plan, blocks) of a fit: see `fit.plan_fit`. Raises `UserError` when nothing can be fitted."""
    ctx.progress(None, words.PREPARING)
    wait_released(ctx, hold)
    ctx.check()
    return fit.plan_fit(tables, target, features, validation=validation, seed=seed)


def sparse_features(store, scope, features):
    """[(feature, share of the scope's rows without a value)] of those the fit will leave out.
    Read from the counts made at load time: cheap enough for the Tk thread."""
    rows = store.n_rows(scope)
    if not rows:
        return []
    missing = store.missing(scope)
    out = []
    for f in features:
        share = missing.get(f, rows) / float(rows)
        if share > fit.SPARSE_SHARE:
            out.append((f, share))
    return out
