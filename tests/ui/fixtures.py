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


def use_sample_tree(preset, seed=7):
    """W12-ui-suite-time: `tests.data.synth.fixture_tree(preset)` writes the preset's tree once a process (26 s for the
    8-bit `fsw_recipe`); sample_data/<preset> is that tree, file for file (md5 of its 168 files checked at this change,
    truth.json's "fsw_recipe" equal), so the process's cache takes it instead of generating it. Read only, as the
    generated one. Returns whether the sample tree was there."""
    import json
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    from tests.data import synth
    sample = os.path.join(ROOT, "sample_data")
    if (preset, seed) in synth._TREES:
        return False
    own = os.path.join(sample, preset, "truth.json")
    if os.path.isfile(own):
        # W14-ui-follow-ups D (E-644): a preset whose folder holds its own truth.json (the kept 16-bit sample): the tree's
        # root is that folder, so `os.path.join(root, "fsw_recipe")` is its csv / images / tem folder, as fixture_tree gives
        with open(own, encoding="utf-8") as fh:
            truth = json.load(fh)
        synth._TREES[(preset, seed)] = (os.path.join(sample, preset), truth)
        _said("[fixtures] %s: the kept sample_data/%s (read, not generated)" % (preset, preset))
        return True
    if not os.path.isdir(os.path.join(sample, preset)):
        _said("[fixtures] %s: sample_data/%s is absent, the tree is generated" % (preset, preset))
        return False
    with open(os.path.join(sample, "truth.json"), encoding="utf-8") as fh:
        truth = json.load(fh)
    if preset not in truth:
        return False
    synth._TREES[(preset, seed)] = (sample, truth)
    _said("[fixtures] %s: the kept sample_data (read, not generated)" % preset)
    return True


_SAMPLE_SAID = []        # the lines `use_sample_tree` says: which path ran (the suite's log keeps them)


def _said(line):
    _SAMPLE_SAID.append(line)
    sys.stderr.write(line + "\n")


def live_dir(name):
    """W12-ui-suite-time: a data folder at a path that is the same for every class and module of the process (the
    cache root's `live/<name>`), emptied. A workspace holds its data's absolute paths, so a scanned workspace
    (`workspace_copy`) can be shared by every class only if its data is always at one path; classes run one after
    the other, so each re-copies its data to the path (a test that writes into it harms no later class)."""
    import shutil
    import tempfile
    if "root" not in _CACHE:
        import atexit
        _CACHE["root"] = tempfile.mkdtemp(prefix="semlab-uifixture-cache-")
        atexit.register(shutil.rmtree, _CACHE["root"], True)
    path = os.path.join(_CACHE["root"], "live", name)
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def live_copy(source, name):
    """`source` (a read-only tree of the repository) copied to the live path of `name`; its path."""
    import shutil
    path = live_dir(name)
    shutil.copytree(source, path)
    return path


def drop_live(path):
    import shutil
    shutil.rmtree(path, ignore_errors=True)


def registered_workspace(ws, data, tems=("tem_row7",), alignment=True):
    """`register_project` done once per process for this data folder (it must be a `live_dir` path: the same for every
    class) and copied to `ws`; the caller opens an App on `ws` and sets the context again."""
    return workspace_copy(("p7", data, tems, alignment), ws, lambda a: register_project(a, data, tems, alignment))


def assert_registered(app, tems=("tem_row7",), alignment=True):
    """What `register_project` made, read back in the App a class opened on the copy (the asserts each class used to make
    while it made them): the three csv scanned, the TEM datasets there, the context, the alignment in use."""
    assert app.wait_idle(60), "the project did not open"
    assert app.tab("registry").test_state()["files_by_kind"]["sem_csv"] == 3
    assert len(app.ws.sem_datasets()) == 3
    assert app.state.tem_dataset is not None and app.state.sem_dataset is not None
    names = [str(n) for n in app.ws.tem_datasets()["name"]]
    assert all(t in names for t in tems), (tems, names)
    if alignment:
        a = app.tab("alignment")
        app.select_tab("alignment")
        assert app.wait_idle(60)
        assert a.test_state()["best"] == "Row 7, forward, offset +2", a.test_state()["best"]


def register_project(app, data, tems=("tem_row7",), alignment=True):
    """The steps every App class of the fixture project used to repeat (the scan 2.5 s, the TEM datasets, the context,
    the main feature, the alignment in use for the project), run once through `workspace_copy`:
    the folder scanned, each of `tems` (a file of tem/) made a dataset, LOT01_grid / LE500 / the first of them."""
    reg = app.tab("registry")
    reg.test_action("add_folder", path=data)
    assert app.wait_idle(120), "the scan did not finish"
    for n in tems:
        assert reg.test_action("create_tem_dataset", name=n + ".csv", dataset_name=n)
        assert app.wait_idle(60)
    app.set_context(sem_dataset="LOT01_grid", carearea="LE500", tem_dataset=tems[0])
    assert app.wait_idle(60)
    app.ws.set_main_feature(app.state.tem_dataset, "GLR_FSW_L0", carearea="LE500")
    if alignment:
        a = app.tab("alignment")
        app.select_tab("alignment")
        assert app.wait_idle(60)
        assert a.test_state()["best"] == "Row 7, forward, offset +2", a.test_state()["best"]
        assert a.test_action("use_alignment", scope="Project", confirm=True)
        assert app.wait_idle(60)


def by_dataset_workspace(ws, data):
    """The `by_dataset` data (a `live_dir` path) with its sem/ and tem/ folders added and scanned, made once per process
    and copied to `ws` (the two scans were 3 s of each class that starts from them)."""
    def build(app):
        reg = app.tab("registry")
        reg.test_action("add_folder", path=os.path.join(data, "sem"))
        assert app.wait_idle(180), "the scan did not finish"
        reg.test_action("add_folder", path=os.path.join(data, "tem"))
        assert app.wait_idle(180), "the scan did not finish"
    return workspace_copy(("by_dataset", data), ws, build)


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
