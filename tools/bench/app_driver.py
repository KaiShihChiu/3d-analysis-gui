"""Run `python -m semlab --workspace <folder>` in this process with a hook on `tkinter.Tk` that records
when the first window is mapped and closes it through its WM_DELETE_WINDOW handler (as the window
manager's close button does) `close_after` seconds later.

    python tools/bench/app_driver.py <workspace> [close_after_s] [extra semlab args...]

Prints `E2E_MAPPED <seconds from process start>` (or `E2E_MAPPED none`), `E2E_AT <x>,<y>` (where the
window was mapped; information only, D-18 promises no position), `E2E_BACKGROUND <when> <mode> <0|1>`
for `mapped` and `closing` (the root's `semlab.ui.background.mode_of` with spaces as underscores, `cloaked`,
`off_screen` or `none`, and its `is_background`) and `E2E_EXIT <code>` last. The caller starts it with
SEMLAB_BACKGROUND=1 and SW_SHOWNOACTIVATE (decision D-18).
Used by acceptance A3 and bench G1. No semlab import here: the application is started as a user would;
the window state is read through the background module the application itself imported.
"""
import os
import runpy
import sys
import time

T0 = time.perf_counter()

import tkinter  # noqa: E402

STATE = {"mapped": None, "closed": False, "background": []}
DEADLINE_S = 60.0


def _background_state(root, when):
    """(when, mode, is_background) of the root, read through the module the application imported."""
    bg = sys.modules.get("semlab.ui.background")
    if bg is None:
        return (when, "none", 0)
    try:
        return (when, bg.mode_of(root) or "none", 1 if bg.is_background(root) else 0)
    except Exception as e:  # noqa: BLE001 - reported to the test, which fails on it
        return (when, "error:%s" % type(e).__name__, 0)


def _hook(close_after):
    original = tkinter.Tk.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)
        root = self

        def close():
            STATE["closed"] = True
            STATE["background"].append(_background_state(root, "closing"))
            cmd = root.protocol("WM_DELETE_WINDOW")
            if cmd:
                root.tk.call(cmd)
            else:
                root.destroy()

        def tick():
            try:
                now = time.perf_counter() - T0
                if STATE["mapped"] is None and root.winfo_ismapped():
                    STATE["mapped"] = now
                    STATE["at"] = (root.winfo_rootx(), root.winfo_rooty())
                    STATE["background"].append(_background_state(root, "mapped"))
                if STATE["mapped"] is not None and now - STATE["mapped"] >= close_after:
                    close()
                    return
                if now > DEADLINE_S:
                    close()
                    return
                root.after(20, tick)
            except tkinter.TclError:
                pass                      # the root went away by itself

        root.after(1, tick)

    tkinter.Tk.__init__ = init


def main(argv):
    workspace = argv[0]
    close_after = float(argv[1]) if len(argv) > 1 else 1.0
    _hook(close_after)
    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if root_dir not in sys.path:
        sys.path.insert(0, root_dir)
    sys.argv = ["semlab", "--workspace", workspace] + list(argv[2:])
    code = 0
    try:
        runpy.run_module("semlab", run_name="__main__", alter_sys=True)
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    mapped = STATE["mapped"]
    print("E2E_MAPPED %s" % ("none" if mapped is None else "%.3f" % mapped))
    if STATE.get("at") is not None:
        print("E2E_AT %d,%d" % STATE["at"])
    for when, mode, ok in STATE["background"]:
        print("E2E_BACKGROUND %s %s %d" % (when, mode.replace(" ", "_"), ok))
    print("E2E_EXIT %d" % code)
    sys.stdout.flush()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
