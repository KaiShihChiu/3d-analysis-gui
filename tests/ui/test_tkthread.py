"""A Tk interpreter is deleted on the thread that made it (semlab.ui.tkthread, W3-ui-flow).

The role's check once died with `Tcl_AsyncDelete: async handler deleted by the wrong thread`: a
destroyed root whose last reference sat in a garbage cycle was collected by another thread (the
next test's window watcher). Each case runs in a child process, because the fault aborts it."""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def run_child(mode):
    from tests.ui.helpers import background_subprocess_kwargs
    kw = background_subprocess_kwargs()
    kw["env"]["PYTHONPATH"] = ROOT
    return subprocess.run([sys.executable, "-B", os.path.join(HERE, "_tk_cycle_child.py"), mode],
                          cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, timeout=90, **kw)


@unittest.skipUnless(sys.platform == "win32", "the background root is a Windows window here")
class InterpreterThreadTest(unittest.TestCase):
    def test_without_the_keeper_a_cycle_collected_in_another_thread_aborts(self):
        """The control: the fault is real, and this child shows it."""
        r = run_child("bare")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("Tcl_AsyncDelete", r.stderr)

    def test_with_the_keeper_the_process_lives_and_the_interpreter_goes_on_its_thread(self):
        r = run_child("kept")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Tcl_AsyncDelete", r.stderr)
        self.assertIn("alive kept freed 1 kept 0", r.stdout)

    def test_release_lets_go_only_of_what_nothing_holds(self):
        import gc
        from semlab.ui import tkthread

        class App(object):
            pass
        def kept(obj_id):
            return sum(1 for _, a in tkthread._kept if id(a) == obj_id)

        app = App()
        app.tk = App()                   # stands in for the _tkinter app object
        tkthread.keep(app)
        tkthread.keep(app)               # once only
        held = app.tk
        key = id(held)
        self.assertEqual(kept(key), 1)
        del app
        gc.collect()
        tkthread.release()
        self.assertEqual(kept(key), 1, "still held by `held`")
        del held
        tkthread.release()
        self.assertEqual(kept(key), 0)


if __name__ == "__main__":
    unittest.main()
