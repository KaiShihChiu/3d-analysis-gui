"""Shared helpers of the e2e tests: fixtures built once per test process, the skip rule, and the calls
of contracts.md that several acceptance lines share."""
import atexit
import importlib
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PY = sys.executable
STRICT = os.environ.get("SEMLAB_E2E_STRICT", "") not in ("", "0")

# the tests print their numbers; line buffering keeps them before unittest's summary (on stderr) when
# both go to one pipe, so the check's tail still shows "Ran N tests ... OK (skipped=K)"
try:
    sys.stdout.reconfigure(line_buffering=True)
except (AttributeError, ValueError):
    pass

def _real_pixels():
    """The process asks Windows for real pixels (what `App` does when it is made) before any module of the suite makes a
    Tk root: a root made first leaves the whole process at 100 %, where a window test that reads the layout at the
    owner's 125 % (1280 x 775, D-55) sees another layout than the owner's (W8-qa-posfeat-accept)."""
    try:
        from semlab.ui import theme
        theme.enable_dpi_awareness()
    except Exception:  # noqa: BLE001 - a package still being written, or no Windows: the tests say what they need
        pass


_real_pixels()

_TMP = []
_FIXTURES = {}


def _cleanup():
    for d in _TMP:
        shutil.rmtree(d, ignore_errors=True)


atexit.register(_cleanup)


def tmpdir(prefix="semlab-e2e-"):
    d = tempfile.mkdtemp(prefix=prefix)
    _TMP.append(d)
    return d


def fixture(preset="small", seed=7):
    """(root, truth) of a fixture tree, generated once per test process into a temporary folder."""
    key = (preset, seed)
    if key not in _FIXTURES:
        from tools.synth import make_fixtures
        root = os.path.join(tmpdir("semlab-fx-"), preset)
        _FIXTURES[key] = (root, make_fixtures(root, preset=preset, seed=seed))
    return _FIXTURES[key]


def need(module, *names):
    """Import `module` and check it has `names`; skip the calling test (with the reason) when not."""
    try:
        mod = importlib.import_module(module)
    except Exception as e:  # a half-written package may raise anything on import
        _skip("needs %s: not importable yet (%s: %s)" % (module, type(e).__name__, str(e)[:120]))
    missing = [n for n in names if not hasattr(mod, n)]
    if missing:
        _skip("needs %s.%s: not there yet" % (module, ", ".join(missing)))
    return mod


def need_call(owner, name, *params):
    """`owner.name` (a module, a class or an object), skipping the calling test when it is not there or does
    not take `params` yet (a call a role is building). Only the call's absence skips: once it exists, what
    it returns or raises is the test's to judge, never a reason to skip."""
    import inspect
    what = getattr(owner, "__name__", type(owner).__name__)
    fn = getattr(owner, name, None)
    if fn is None:
        _skip("needs %s.%s: not there yet" % (what, name))
    if params:
        try:
            have = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            return fn
        lacking = [p for p in params if p not in have]
        if lacking:
            _skip("needs %s.%s(%s): not taken yet" % (what, name, ", ".join("%s=" % p for p in lacking)))
    return fn


def _skip(reason):
    if STRICT:
        raise AssertionError("SEMLAB_E2E_STRICT: " + reason)
    raise unittest.SkipTest(reason)


CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def background_kwargs(env=None):
    """subprocess.run arguments for any child a test starts (decision D-18): SEMLAB_BACKGROUND=1 so a
    semlab window it opens is mapped in the background (cloaked) and cannot activate, SW_SHOWNOACTIVATE for its first
    window, and no console window (the check runs without a console, so a console child would get a
    new one that flashes on screen)."""
    import subprocess
    e = dict(os.environ if env is None else env)
    e["SEMLAB_BACKGROUND"] = "1"
    kw = {"env": e}
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 4          # SW_SHOWNOACTIVATE
        kw["startupinfo"] = si
        kw["creationflags"] = CREATE_NO_WINDOW
    return kw


def rel(path, root):
    return os.path.relpath(os.path.abspath(path), os.path.abspath(root)).replace(os.sep, "/")


def tk_root(size="900x640"):
    """A Tk root in the background (decision D-18): mapped at its real size and cloaked (or, when the
    cloak fails, outside the virtual screen), with no taskbar button, unable to activate
    (`semlab.ui.background.make_background`, called before the first update). Charts draw in it as
    on screen; `background.capture` reads its pixels. Callback errors are collected in
    `root.e2e_errors`."""
    import tkinter
    bg = need("semlab.ui.background", "make_background")
    try:
        root = tkinter.Tk()  # desktop-ok: the e2e background helper; make_background runs before the first update
    except tkinter.TclError as e:
        _skip("needs a display for tkinter: %s" % e)
    bg.make_background(root, size)
    root.e2e_errors = []

    def report(exc, val, tb):
        root.e2e_errors.append("%s: %s" % (exc.__name__, val))
    root.report_callback_exception = report
    return root


# ---- timing budgets (inbox E-38; rule R-1: a miss counts only on a quiet machine) ------------------
# One rule for every package (plan item W4-acceptance part 15): the functions are main's
# tests/_timing.py; the names stay here so the e2e tests keep calling S.timed / S.check_budget.

from tests._timing import (CPU_LOADED_PCT, SLEEP_LATE_LOADED_MS, check_budget, is_loaded,  # noqa: E402,F401
                           quiet_baseline, timed)


# ---- contracts.md calls shared by several lines -------------------------------------------------


_FRAMES = {}


def sem_files_of(truth, tem_name):
    """The SEM csv files a TEM file of the fixture pairs with (small: every csv; real: its own, one csv per
    wafer, so a list of the csv of its wafers)."""
    sem = truth["tem_files"][tem_name]["sem"]
    if sem == "sem/*.csv":
        return sorted(truth["sem_files"])
    return list(sem) if isinstance(sem, list) else [sem]


def former_files(truth, name):
    """The csv of `real` that hold the rows of a csv of before W6 (`LOT01_grid` -> LOT01_W01, LOT01_W02)."""
    return list(truth["former"][name]["files"])


def sem_frame(data, root, truth, carearea="LE500", files=None):
    """SEM csv files of the fixture loaded, filtered to one care area, with local coordinates (cached
    per process: the frames are not modified by the tests)."""
    import pandas as pd
    files = tuple(files or sorted(truth["sem_files"]))
    key = (root, files, carearea)
    if key not in _FRAMES:
        tables = [data.load_sem_csv(os.path.join(root, f)) for f in files]
        df = pd.concat([t.df for t in tables], ignore_index=True) if len(tables) > 1 else tables[0].df
        features = list(tables[0].features)
        if carearea is None:
            df, features = data.expand_careareas(df, features, mode="ignore")
        else:
            df, features = data.expand_careareas(df, features, mode="filter", carearea=carearea)
        df, _ = data.add_local_coords(df)
        _FRAMES[key] = (df, features)
    return _FRAMES[key]


def tem_values(data, root, truth, name, path=None, info=None):
    """The long form of one fixture TEM file, through its guessed mapping (the dialog's default lot and
    wafer filled in for a file without them, as the user does)."""
    info = info or truth["tem_files"][name]
    path = path or os.path.join(root, info["path"])
    sniff = data.sniff_tem_csv(path)
    if sniff.mapping is None:
        raise AssertionError("%s: no mapping guessed (%s)" % (name, sniff.reason))
    mapping = sniff.mapping
    if not info["has_lot_wafer"]:
        mapping.default_lot = info["default_lot"]
        mapping.default_wafer = info["default_wafer"]
    return data.load_tem_csv(path, mapping)


def spec_of(data, d):
    return data.AlignmentSpec(kind=d["kind"], axis=d["axis"], index=d["index"], reverse=d["reverse"],
                              offset=d["offset"])


def same_spec(spec, d):
    if spec.kind != d["kind"]:
        return False
    if spec.kind == "die":
        return True
    return (spec.axis, spec.index, spec.reverse, spec.offset) == (d["axis"], d["index"], d["reverse"], d["offset"])


def search(data, df, tem, feature="GLR_FSW_L0", **kw):
    points = data.feature_points(df, feature)
    points, grid = data.position_grid(points)
    return data.search_alignment(points, tem, grid, feature=feature, **kw)


def group_a(data, df, features):
    return [g for g in data.location_groups(df, features) if "GLR_FSW_L0" in g.features][0]


def group_alignments(data, df, features, spec_a, other="die"):
    """Location group key -> spec: group A (the one with GLR_FSW_L0) gets `spec_a`; the others get one
    value per die when `other == "die"`, nothing when `other` is None."""
    out = {}
    for g in data.location_groups(df, features):
        if "GLR_FSW_L0" in g.features:
            out[g.key] = spec_a
        elif other == "die":
            out[g.key] = data.AlignmentSpec(kind="die")
    return out


def model_table(data, root, truth, tem_name="tem_forward", other="die", files=None):
    df, features = sem_frame(data, root, truth, files=files or sem_files_of(truth, tem_name))
    tem = tem_values(data, root, truth, tem_name)
    spec = spec_of(data, truth["tem_files"][tem_name]["expected"])
    return data.build_model_table(df, features, tem, group_alignments(data, df, features, spec, other))
