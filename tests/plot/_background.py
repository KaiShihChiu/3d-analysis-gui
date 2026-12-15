"""Background windows for the plot tests (decision D-18, rule R-11).

A window the tests map (timing, a redraw on a process change) goes through
`semlab.ui.background.make_background`: mapped, so Tk paints it and the paint is inside a timing; cloaked
inside the screen, so it is never seen, never foreground, and its pixels are real. semlab/plot itself
never imports semlab.ui; only these tests do, through `need` (the shape of tests/e2e/_support.py), so a
missing or broken helper skips the test with the reason instead of failing the import of the module.
"""
import importlib
import unittest


def need():
    """The module semlab.ui.background, or SkipTest with the reason."""
    try:
        mod = importlib.import_module("semlab.ui.background")
    except Exception as e:  # noqa: BLE001  a half-written package may raise anything
        raise unittest.SkipTest("needs semlab.ui.background: %s: %s" % (type(e).__name__, str(e)[:120]))
    for name in ("make_background", "mode_of", "is_background"):
        if not hasattr(mod, name):
            raise unittest.SkipTest("needs semlab.ui.background.%s" % name)
    return mod


def background(win, size):
    """Make `win` (a Tk root or Toplevel, before its first update) a background window of `size`
    ("WxH"); returns its mode ("cloaked", or "off screen" where cloaking failed)."""
    bg = need()
    bg.make_background(win, size)
    win.update()
    return bg.mode_of(win)
