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


def install_quiet_tk():
    """Make every `tkinter.Tk()` of this process a root that never takes the foreground (D-18).

    Tk activates the first frame window a thread makes, at its creation; it reaches the real foreground
    whenever Windows grants this process the right at that moment (see semlab.ui.background), which
    depends on how the run was launched: the gallery tests passed the poll at W13 and took the
    foreground at W14 on the same code. A bare `tk.Tk(); withdraw()` has no guard against it, so the
    window poller found 'tk'. The replacement class makes the frame withdrawn inside the same foreground
    lock `make_background` uses and gives the foreground back if it moved anyway. Called by
    tests/plot/__init__.py (every test of the package) and by `_gallery_child` (the gallery subprocess).
    Where semlab.ui.background is missing it changes nothing."""
    import sys
    import tkinter
    if getattr(tkinter.Tk, "_semlab_quiet", False) or sys.platform != "win32":
        return
    try:
        bg = importlib.import_module("semlab.ui.background")
        bg._foreground, bg._lock_foreground, bg._unlock_foreground, bg._give_back_foreground
    except Exception:  # noqa: BLE001
        return
    plain = tkinter.Tk

    class QuietTk(plain):
        _semlab_quiet = True

        def __init__(self, *args, **kw):
            before = bg._foreground()
            locked = bg._lock_foreground(before)
            try:
                plain.__init__(self, *args, **kw)
                self.withdraw()
            finally:
                bg._unlock_foreground(locked)
            bg._give_back_foreground(before)
            # The root's frame window is made by the first update of the application, not by Tk(), and
            # a widget of it (a Toplevel) can make that call: so the first `update` or `update_idletasks`
            # of any widget after a root was made runs guarded too (a withdrawn root keeps the size of
            # its first content, so the frame cannot be made early).
            pending.append(1)

    pending = []

    def guarded(name):
        orig = getattr(tkinter.Misc, name)

        def call(self, *a, **k):
            if not pending:
                return orig(self, *a, **k)
            del pending[:]
            before = bg._foreground()
            locked = bg._lock_foreground(before)
            try:
                return orig(self, *a, **k)
            finally:
                bg._unlock_foreground(locked)
                bg._give_back_foreground(before)
        call.__name__ = name
        return call

    tkinter.Misc.update = guarded("update")
    tkinter.Misc.update_idletasks = guarded("update_idletasks")
    tkinter.Tk = QuietTk


def background(win, size):
    """Make `win` (a Tk root or Toplevel, before its first update) a background window of `size`
    ("WxH"); returns its mode ("cloaked", or "off screen" where cloaking failed)."""
    bg = need()
    bg.make_background(win, size)
    win.update()
    return bg.mode_of(win)
