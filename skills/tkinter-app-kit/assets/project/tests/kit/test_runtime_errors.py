"""CallbackErrors: an exception in a Tk callback is kept, named and makes a test fail
(problem P-RUN-4)."""
import io
import os
import unittest

from tests.kit._a_helper import KitCase
from tkkit.runtime import errors
from tkkit.runtime.errors import CallbackErrors

THIS_FILE = os.path.basename(__file__)


def raising_binding(event=None):
    raise ValueError("raised in a binding")


def raising_timer():
    raise KeyError("raised in an after callback")


class RecorderTests(KitCase):
    def setUp(self):
        super(RecorderTests, self).setUp()
        import tkinter as tk
        self.out = io.StringIO()
        self.rec = errors.record(self.root, stream=self.out)      # KitCase's own recorder, made quiet
        self.assertIs(self.rec, self.callback_errors)
        self.frame = tk.Frame(self.root, width=40, height=40)
        self.frame.pack()
        self.settle()

    def test_an_exception_in_a_binding_is_kept_with_the_callbacks_name(self):
        self.frame.bind("<<Boom>>", raising_binding)
        self.frame.event_generate("<<Boom>>")
        self.pump(10)
        self.assertEqual(len(self.rec.errors), 1)
        text = self.rec.errors[0]
        self.assertTrue(text.startswith("Tk callback raising_binding: "), text[:80])
        self.assertIn("ValueError: raised in a binding", text)
        self.assertIn(THIS_FILE, text, "the traceback says where")
        self.assertIn("raising_binding", self.out.getvalue(), "it is written to the stream as well")
        self.rec.clear()

    def test_an_exception_in_an_after_callback_is_kept(self):
        self.root.after(1, raising_timer)
        self.assertTrue(self.wait_for(lambda: self.rec.errors, 3.0))
        self.assertTrue(self.rec.errors[0].startswith("Tk callback raising_timer: "), self.rec.errors[0][:80])
        self.assertIn("KeyError", self.rec.errors[0])
        self.rec.clear()

    def test_a_lambda_bound_without_an_event_parameter_is_named_with_file_and_line(self):
        self.frame.bind("<<Boom>>", lambda: None)            # Tk passes an event: TypeError before line 1
        self.frame.event_generate("<<Boom>>")
        self.pump(10)
        self.assertEqual(len(self.rec.errors), 1)
        head = self.rec.errors[0].split(": ", 1)[0]
        self.assertIn("<lambda>", head)
        self.assertIn(THIS_FILE + ":", head, "file and line of the function that could not be called")
        self.assertIn("TypeError", self.rec.errors[0])
        self.rec.clear()

    def test_an_after_callback_that_cannot_be_called_is_named_too(self):
        self.root.after(1, lambda needed: None)
        self.assertTrue(self.wait_for(lambda: self.rec.errors, 3.0))
        head = self.rec.errors[0].split(": ", 1)[0]
        self.assertIn("<lambda>", head)
        self.assertIn(THIS_FILE + ":", head)
        self.rec.clear()

    def test_the_loop_goes_on_and_every_error_is_kept_in_order(self):
        ran = []
        self.frame.bind("<<Boom>>", raising_binding)
        self.frame.event_generate("<<Boom>>")
        self.root.after(1, raising_timer)
        self.root.after(2, lambda: ran.append("still running"))
        self.assertTrue(self.wait_for(lambda: ran, 3.0))
        self.assertEqual(len(self.rec.errors), 2)
        self.assertIn("raising_binding", self.rec.errors[0])
        self.assertIn("raising_timer", self.rec.errors[1])
        self.assertEqual(errors.errors_of(self.root), self.rec.errors)
        self.rec.clear()
        self.assertEqual(errors.errors_of(self.root), [])

    def test_on_error_is_called_and_may_itself_fail(self):
        seen = []
        errors.record(self.root, on_error=lambda text, exc: seen.append((text, exc)))
        self.frame.bind("<<Boom>>", raising_binding)
        self.frame.event_generate("<<Boom>>")
        self.assertEqual(len(seen), 1)
        self.assertIsInstance(seen[0][1], ValueError)
        self.assertEqual(seen[0][0], self.rec.errors[0])

        def bad(text, exc):
            raise RuntimeError("the reporter failed")
        errors.record(self.root, on_error=bad)
        self.frame.event_generate("<<Boom>>")
        self.assertEqual(len(self.rec.errors), 2, "kept even when on_error raises")
        self.rec.clear()

    def test_add_records_an_error_that_did_not_come_through_tk(self):
        try:
            raise OSError("the file is gone")
        except OSError as exc:
            self.rec.add("event 'context_changed'", exc)
        self.assertEqual(len(self.rec.errors), 1)
        self.assertTrue(self.rec.errors[0].startswith("event 'context_changed': "))
        self.assertIn("OSError: the file is gone", self.rec.errors[0])
        self.rec.add("job 'Load'", ValueError("x"), text="a text made elsewhere")
        self.assertEqual(self.rec.errors[1], "job 'Load': a text made elsewhere")
        self.rec.clear()

    def test_record_gives_one_recorder_per_root(self):
        self.assertIs(errors.record(self.root), self.rec)
        self.assertEqual(self.root.report_callback_exception, self.rec._report)

    def test_a_path_with_the_word_tkinter_in_it_is_not_taken_for_tkinter(self):
        import tkinter
        self.assertTrue(errors._in_tkinter(tkinter.__file__))
        self.assertFalse(errors._in_tkinter(os.path.join(os.sep, "work", "tkinter-app", "views.py")))
        self.assertFalse(errors._in_tkinter(__file__))


class UninstallTests(KitCase):
    def test_uninstall_restores_the_former_reporter(self):
        import tkinter as tk
        kit = self.callback_errors                   # KitCase's recorder
        out = io.StringIO()
        inner = CallbackErrors(self.root, stream=out)
        self.assertIs(getattr(self.root, errors.ATTR), inner)
        frame = tk.Frame(self.root, width=40, height=40)
        frame.pack()
        self.settle()                                # an event reaches only a window that exists
        frame.bind("<<Boom>>", raising_binding)
        kit.stream = out
        frame.event_generate("<<Boom>>")
        self.assertEqual((len(inner.errors), len(kit.errors)), (1, 1), "the one it stands over still hears")
        inner.uninstall()
        self.assertIs(getattr(self.root, errors.ATTR), kit, "the recorder it stood over is back")
        self.assertEqual(self.root.report_callback_exception, kit._report)
        frame.event_generate("<<Boom>>")
        self.assertEqual((len(inner.errors), len(kit.errors)), (1, 2))
        inner.uninstall()                            # twice: nothing happens
        kit.clear()

    def test_a_reporter_installed_before_still_hears_every_exception(self):
        """A test harness keeps a list of its own through root.report_callback_exception: a
        recorder made later (the shell's) must not make that list deaf."""
        import tkinter as tk
        self.callback_errors.uninstall()             # a root as a harness hands it over
        heard = []
        self.root.report_callback_exception = lambda exc_type, exc, tb: heard.append(exc_type.__name__)
        out = io.StringIO()
        rec = errors.record(self.root, stream=out)
        frame = tk.Frame(self.root, width=40, height=40)
        frame.pack()
        self.settle()
        frame.bind("<<Boom>>", raising_binding)
        frame.event_generate("<<Boom>>")
        self.assertEqual(len(rec.errors), 1)
        self.assertEqual(len(heard), 1, "the earlier reporter was not called")
        self.assertEqual(out.getvalue(), "", "written twice: the earlier reporter writes it")
        rec.uninstall()
        frame.event_generate("<<Boom>>")
        self.assertEqual((len(rec.errors), len(heard)), (1, 2), "the earlier reporter is back alone")
        del self.root.report_callback_exception
        self.callback_errors = errors.record(self.root)          # the teardown reads this one

    def test_uninstall_of_the_only_recorder_gives_tk_its_own_reporter_back(self):
        import tkinter as tk
        kit = self.callback_errors
        kit.uninstall()
        self.assertFalse(hasattr(self.root, errors.ATTR))
        self.assertEqual(self.root.report_callback_exception.__func__, tk.Tk.report_callback_exception)
        self.assertEqual(errors.errors_of(self.root), [])
        self.callback_errors = errors.record(self.root)          # the teardown reads this one


class TeardownTests(unittest.TestCase):
    """KitCase fails a test in whose window a Tk callback raised, and passes one that cleared."""

    def _run(self, case_class):
        stream = io.StringIO()
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(case_class)
        return unittest.TextTestRunner(stream=stream, verbosity=0).run(suite), stream.getvalue()

    def test_a_window_test_fails_when_a_callback_raised(self):
        class Inner(KitCase):
            def test_it(self):
                errors.record(self.root, stream=io.StringIO())
                self.root.after(1, raising_timer)
                self.assertTrue(self.wait_for(lambda: self.callback_errors.errors, 3.0))

        result, text = self._run(Inner)
        self.assertEqual(result.testsRun, 1)
        self.assertEqual(len(result.failures) + len(result.errors), 1, text)
        self.assertIn("an exception was raised in a Tk callback", text)
        self.assertIn("raising_timer", text)

    def test_a_window_test_that_cleared_what_it_raised_passes(self):
        class Inner(KitCase):
            def test_it(self):
                errors.record(self.root, stream=io.StringIO())
                self.root.after(1, raising_timer)
                self.assertTrue(self.wait_for(lambda: self.callback_errors.errors, 3.0))
                self.callback_errors.clear()

        result, text = self._run(Inner)
        self.assertTrue(result.wasSuccessful(), text)


if __name__ == "__main__":
    unittest.main()
