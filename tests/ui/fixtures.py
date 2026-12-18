"""A project folder at the owner's scale for the tab tests (not a test module).

`make_project(folder)` writes, with tests/data/synth.py (600 positions per die on 30 rows by 20 columns,
50 dies per csv, two care areas):
    sem/LOT01_grid.csv, sem/LOT02_grid.csv, sem/LOT03_fewer_rows.csv   the three csv files of one project
    tem/tem_2dies.csv     TEM of row 7 on two dies (one per wafer), wide: die, lot, wafer, T1..T20
    tem/tem_row7.csv      TEM of row 7, columns 2..17, on 24 dies (12 per wafer), wide
    tem/tem_project.csv   TEM of row 7 on the middle die of each of the 5 wafers of the three csv files
                          (in LOT03_fewer_rows that row is its own row 5)
    wide/tem_600.csv      600 structures on 50 dies (the line layout), for the 600-column dialogs
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _wide(long):
    w = long.pivot_table(index=["LOTID", "WAFERID", "XINDEX", "YINDEX"], columns="STRUCTURE", values="TEM")
    order = sorted(w.columns, key=lambda s: int(s[1:]))
    w = w[order].reset_index()
    w.insert(0, "die", ["%d,%d" % (x, y) for x, y in zip(w["XINDEX"], w["YINDEX"])])
    w = w.drop(columns=["XINDEX", "YINDEX"]).rename(columns={"LOTID": "lot", "WAFERID": "wafer"})
    return w


_CACHE = {}


def _cached(kind, folder, build):
    """E-503: a fixture is generated once per process (`build(where)`) and copied to `folder` for each caller (12 MB:
    0.05 s against 1.3 s for make_project and 3.0 s for by_dataset). Each caller gets its own copy, so a test that
    writes into its data folder changes no other test's. The cache folder goes at the process's exit."""
    import shutil
    import tempfile
    src = _CACHE.get(kind)
    if src is None or not os.path.isdir(src):
        if "root" not in _CACHE:
            import atexit
            _CACHE["root"] = tempfile.mkdtemp(prefix="semlab-uifixture-cache-")
            atexit.register(shutil.rmtree, _CACHE["root"], True)
        src = os.path.join(_CACHE["root"], kind)
        build(src)
        _CACHE[kind] = src
    shutil.copytree(src, folder, dirs_exist_ok=True)
    return folder


def workspace_copy(key, folder, build):
    """E-503: a workspace made once per process and `key` by `build(app)` in an App of its own (a SEMLAB_HOME of its
    own, closed after), copied to `folder` for each class that starts from it. The key names the data folder too:
    a workspace holds its data's absolute paths. Only the workspace is copied, never a home's settings."""
    import gc
    import shutil
    src = _CACHE.get(("ws", key))
    if src is None or not os.path.isdir(src):
        import tempfile
        from semlab.ui.app import App
        base = tempfile.mkdtemp(prefix="semlab-uiws-template-")
        import atexit
        atexit.register(shutil.rmtree, base, True)
        old = os.environ.get("SEMLAB_HOME")
        os.environ["SEMLAB_HOME"] = os.path.join(base, "home")
        app = App(workspace=os.path.join(base, "ws"), test_mode=True)
        try:
            assert app.wait_idle(60), "the project did not open"
            build(app)
        finally:
            app.close()
            app.jobs.shutdown(wait=True)
            del app
            gc.collect()
            if old is None:
                os.environ.pop("SEMLAB_HOME", None)
            else:
                os.environ["SEMLAB_HOME"] = old
        src = _CACHE[("ws", key)] = os.path.join(base, "ws")
    shutil.copytree(src, folder)
    return folder


def make_project(folder, line=True):
    return _cached("project_line" if line else "project", folder, lambda where: _make_project(where, line))


def by_dataset(folder):
    """qa's `by_dataset` fixture (tools/synth, seed 7): six csv W01_LE ... W06_LE and a TEM folder."""
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)

    def build(where):
        from tools.synth.generate import make_fixtures
        make_fixtures(where, preset="by_dataset", seed=7)
    return _cached("by_dataset", folder, build)


def _make_project(folder, line=True):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from tests.data import synth
    lot01, lot02, lot03 = synth.project_csvs()
    for sub in ("sem", "tem", "wide"):
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
    for name, r in (("LOT01_grid", lot01), ("LOT02_grid", lot02), ("LOT03_fewer_rows", lot03)):
        synth.write_csv(r.sem, os.path.join(folder, "sem", name + ".csv"))
    import pandas as pd
    two, _ = lot01.case("grid_row_2dies")
    _wide(two).to_csv(os.path.join(folder, "tem", "tem_2dies.csv"), index=False)
    # the project's TEM: row 7 on the middle die of every wafer of the three lots (LOT03's row 5)
    parts = [r.case("grid_row_2dies")[0] for r in (lot01, lot02, lot03)]
    _wide(pd.concat(parts, ignore_index=True)).to_csv(os.path.join(folder, "tem", "tem_project.csv"), index=False)
    row, _ = lot01.case("grid_row")
    _wide(row).to_csv(os.path.join(folder, "tem", "tem_row7.csv"), index=False)
    if line:
        full, _ = synth.Real("line", careareas=("LE500",)).case("line_full")
        _wide(full).to_csv(os.path.join(folder, "wide", "tem_600.csv"), index=False)
    return folder


if __name__ == "__main__":
    print(make_project(sys.argv[1]))
