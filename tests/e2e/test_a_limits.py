"""Acceptance A: limits (docs/spec/acceptance.md)."""
import os
import subprocess
import unittest

from tests.e2e import _support as S


class LimitsTest(unittest.TestCase):

    def test_A1_py38_and_allowed_imports_only(self):
        """Every .py under semlab/, tests/ and tools/ parses as 3.8 and imports only what is allowed."""
        r = subprocess.run([S.PY, "-B", os.path.join(S.ROOT, "checks", "_scan.py"), "semlab", "tests", "tools"],
                           cwd=S.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                           timeout=120, **S.background_kwargs())
        print("\n  " + r.stdout.strip().replace("\n", "\n  "))
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_A2_layers_import_without_tkinter(self):
        for m in ("semlab.data", "semlab.ml", "semlab.runtime"):
            S.need(m)
        code = ("import sys\n"
                "sys.modules['tkinter'] = None\n"
                "sys.modules['_tkinter'] = None\n"
                "import semlab.data, semlab.ml, semlab.runtime\n"
                "print('imported without tkinter')\n")
        r = subprocess.run([S.PY, "-B", "-c", code], cwd=S.ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, timeout=120, **S.background_kwargs())
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_A3_app_starts_shows_window_and_exits_cleanly(self):
        """Started as a test starts it (SEMLAB_BACKGROUND=1, SW_SHOWNOACTIVATE): the window is mapped
        and in the background (decision D-18: `background.is_background`, mode cloaked or, the
        fallback, off screen; no position is promised), it stays so until it is closed, and the
        application exits cleanly."""
        bg = S.need("semlab.ui.background", "is_background", "mode_of", "CLOAKED", "OFF_SCREEN")
        S.need("semlab.ui.app", "main")
        ws = os.path.join(S.tmpdir(), "ws")
        r = subprocess.run([S.PY, "-B", os.path.join(S.ROOT, "tools", "bench", "app_driver.py"), ws, "1.5"],
                           cwd=S.ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                           timeout=120, **S.background_kwargs())
        out = r.stdout.splitlines()
        lines = dict(l.split(" ", 1) for l in out if l.startswith("E2E_"))
        states = {}
        for l in out:
            if l.startswith("E2E_BACKGROUND "):
                when, mode, ok = l.split()[1:4]
                states[when] = (mode.replace("_", " "), ok == "1")
        print("\n  window mapped after %s s (at %s), background %s, exit code %s" % (
            lines.get("E2E_MAPPED"), lines.get("E2E_AT"),
            ", ".join("%s: %s%s" % (w, m, "" if ok else " NOT is_background") for w, (m, ok) in sorted(states.items())),
            r.returncode))
        self.assertNotEqual(lines.get("E2E_MAPPED", "none"), "none", "the window was never mapped\n" + r.stderr)
        self.assertIn("mapped", states, "the driver reported no background state\n" + r.stdout + r.stderr)
        for when, (mode, ok) in states.items():
            self.assertTrue(ok, "%s: the window is not in the background (mode %s, at %s)" % (
                when, mode, lines.get("E2E_AT")))
            self.assertIn(mode, (bg.CLOAKED, bg.OFF_SCREEN), "%s: mode %r" % (when, mode))
        if states["mapped"][0] != bg.CLOAKED:
            print("  note: the cloak failed, the window lies outside the screen (fallback)", end="")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
