"""The dialog service: the geometry is right before a window exists, no ask opens anything in test
mode, and a dialog under a background root is a background window that a test can drive."""
import random
import re
import tkinter as tk
import tkinter.filedialog
import tkinter.messagebox
import unittest
from unittest import mock

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.blocks import dialogs as dialogs_module
from tkkit.blocks.dialogs import Dialog, Dialogs, dialog_geometry, parent_box, screen_box
from tkkit.runtime import background

SCREEN = (0, 0, 1920, 1080)
FILE_ASKS = ("askdirectory", "askopenfilename", "askopenfilenames", "asksaveasfilename")
MESSAGE_ASKS = ("askyesno", "showinfo")


def parse(geometry):
    return tuple(int(v) for v in re.match(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", geometry).groups())


class DialogGeometryTest(unittest.TestCase):
    """`dialog_geometry` is pure: no window, no Tk."""

    def test_centred_on_a_parent_in_the_middle(self):
        self.assertEqual(dialog_geometry((400, 300, 800, 600), (480, 320), SCREEN), "480x320+560+440")
        self.assertEqual(dialog_geometry((0, 0, 1920, 1080), (480, 320), SCREEN), "480x320+720+380")

    def test_a_parent_at_a_corner_keeps_the_dialog_inside(self):
        self.assertEqual(dialog_geometry((1700, 900, 400, 300), (480, 320), SCREEN), "480x320+1440+760")
        self.assertEqual(dialog_geometry((-100, -50, 300, 200), (480, 320), SCREEN), "480x320+0+0")
        self.assertEqual(dialog_geometry((1800, -40, 300, 200), (480, 320), SCREEN), "480x320+1440+0")
        self.assertEqual(dialog_geometry((-60, 1000, 300, 200), (480, 320), SCREEN), "480x320+0+760")

    def test_a_parent_smaller_than_the_dialog(self):
        self.assertEqual(dialog_geometry((900, 500, 200, 100), (480, 320), SCREEN), "480x320+760+390")
        self.assertEqual(dialog_geometry((100, 100, 200, 100), (480, 320), SCREEN), "480x320+0+0")

    def test_never_larger_than_the_screen(self):
        self.assertEqual(dialog_geometry((400, 300, 800, 600), (3000, 2000), SCREEN), "1920x1080+0+0")
        self.assertEqual(dialog_geometry((400, 300, 800, 600), (3000, 320), SCREEN), "1920x320+0+440")
        self.assertEqual(dialog_geometry((0, 0, 5000, 4000), (480, 320), (0, 0, 800, 600)), "480x320+320+280")

    def test_a_screen_box_that_starts_at_a_negative_place(self):
        left = (-1920, 0, 1920, 1080)                          # a second screen at the left
        self.assertEqual(dialog_geometry((-1500, 200, 800, 600), (480, 320), left), "480x320+-1340+340")
        self.assertEqual(dialog_geometry((-2000, -90, 300, 200), (480, 320), left), "480x320+-1920+0")
        self.assertEqual(dialog_geometry((-200, 200, 400, 300), (480, 320), left), "480x320+-480+190")
        both = (-1920, -200, 3840, 1280)                       # two screens as one room
        self.assertEqual(dialog_geometry((-1500, -150, 800, 600), (480, 320), both), "480x320+-1340+-10")

    def test_any_boxes_give_a_dialog_inside_the_screen(self):
        rng = random.Random(7)
        for _ in range(500):
            sx, sy = rng.randint(-3000, 3000), rng.randint(-2000, 2000)
            sw, sh = rng.randint(200, 4000), rng.randint(200, 3000)
            parent = (rng.randint(-5000, 5000), rng.randint(-5000, 5000), rng.randint(1, 4000), rng.randint(1, 3000))
            size = (rng.randint(1, 5000), rng.randint(1, 4000))
            w, h_, x, y = parse(dialog_geometry(parent, size, (sx, sy, sw, sh)))
            what = "parent %s size %s screen %s" % (parent, size, (sx, sy, sw, sh))
            self.assertEqual((w, h_), (min(size[0], sw), min(size[1], sh)), what)
            self.assertTrue(sx <= x and x + w <= sx + sw and sy <= y and y + h_ <= sy + sh, what)
            centre = parent[0] + (parent[2] - w) // 2
            if sx <= centre <= sx + sw - w:
                self.assertEqual(x, centre, "not centred though there is room: " + what)


class DialogCase(h.KitCase):
    SIZE = (900, 600)

    def forbid_native(self):
        """Every native dialog function fails the test when it is called."""
        for module, names in ((tkinter.filedialog, FILE_ASKS), (tkinter.messagebox, MESSAGE_ASKS)):
            for name in names:
                patch = mock.patch.object(module, name, side_effect=AssertionError(
                    "a native dialog was opened: %s" % name))
                patch.start()
                self.addCleanup(patch.stop)

    def windows(self):
        return [w for w in self.root.winfo_children() if w.winfo_class() == "Toplevel"]


class AsksTest(DialogCase):
    def test_test_mode_follows_the_root(self):
        self.assertTrue(Dialogs(self.root).test_mode, "a background root did not give test mode")
        self.assertFalse(Dialogs(self.root, test_mode=False).test_mode)
        self.assertTrue(Dialogs(self.root, test_mode=True).test_mode)
        self.assertEqual(Dialogs.VARIANTS, ("native", "test"))

    def test_every_ask_returns_its_answer_and_opens_nothing(self):
        self.forbid_native()
        d = Dialogs(self.root)
        self.assertEqual(d.ask_directory(answer="/data/in"), "/data/in")
        self.assertIsNone(d.ask_directory("Pick"))
        self.assertEqual(d.ask_open_file(filetypes=[("Tables", "*.csv")], answer="a.csv"), "a.csv")
        self.assertEqual(d.ask_open_files(answer=("a.csv", "b.csv")), ["a.csv", "b.csv"])
        self.assertEqual(d.ask_open_files(), [])
        self.assertEqual(d.ask_save_file(default_name="out.csv", answer="/data/out.csv"), "/data/out.csv")
        self.assertIs(d.confirm("Delete", "Delete 3 files?"), True)
        self.assertIs(d.confirm("Delete", "Delete 3 files?", answer=True), True)
        self.assertIs(d.confirm("Delete", "Delete 3 files?", answer=False), False)
        self.assertEqual(d.ask_string("Name", "A name for the set", initial="set 1", answer="set 2"), "set 2")
        self.assertIsNone(d.ask_string("Name", "A name for the set"))
        self.assertIsNone(d.info("Done", "12 files were written"))
        self.assertEqual(d.calls, [
            ("ask_directory", "Choose a folder", "/data/in"),
            ("ask_directory", "Pick", None),
            ("ask_open_file", "Open a file", "a.csv"),
            ("ask_open_files", "Open files", ["a.csv", "b.csv"]),
            ("ask_open_files", "Open files", []),
            ("ask_save_file", "Save as", "/data/out.csv"),
            ("confirm", "Delete", True),
            ("confirm", "Delete", True),
            ("confirm", "Delete", False),
            ("ask_string", "Name", "set 2"),
            ("ask_string", "Name", None),
            ("info", "Done", None),
        ])
        self.settle()
        self.assertEqual(self.windows(), [], "an ask made a window")
        self.assertEqual((d.opened, d.open_dialogs), ([], []))
        st = d.test_state()
        self.assertEqual((st["test_mode"], st["calls"], st["last"], st["open"]),
                         (True, 12, ("info", "Done", None), []))

    def test_the_native_path_asks_the_system_with_the_root_as_parent(self):
        asked = []

        def stub(name, value):
            def call(*args, **kw):
                asked.append((name, args, kw))
                return value
            return call

        answers = {"askdirectory": "", "askopenfilename": "a.csv", "askopenfilenames": ("a.csv", "b.csv"),
                   "asksaveasfilename": "", "askyesno": True, "showinfo": "ok"}
        for module, names in ((tkinter.filedialog, FILE_ASKS), (tkinter.messagebox, MESSAGE_ASKS)):
            for name in names:
                patch = mock.patch.object(module, name, stub(name, answers[name]))
                patch.start()
                self.addCleanup(patch.stop)
        d = Dialogs(self.root, test_mode=False)
        self.assertIsNone(d.ask_directory(answer="ignored"), "a cancelled folder dialog is not None")
        self.assertEqual(d.ask_open_file(filetypes=[("Tables", "*.csv")]), "a.csv")
        self.assertEqual(d.ask_open_files(), ["a.csv", "b.csv"])
        self.assertIsNone(d.ask_save_file(default_name="out.csv"))
        self.assertIs(d.confirm("Delete", "Delete 3 files?", answer=False), True)
        d.info("Done", "12 files were written")
        self.assertEqual(d.calls, [], "the native path recorded test answers")
        self.assertEqual([a[0] for a in asked], list(FILE_ASKS) + list(MESSAGE_ASKS))
        for name, _args, kw in asked:
            self.assertIs(kw.get("parent"), self.root, name)
        self.assertEqual(asked[0][2], {"title": "Choose a folder", "parent": self.root})
        self.assertEqual(asked[1][2]["filetypes"], [("Tables", "*.csv")])
        self.assertNotIn("filetypes", asked[2][2], "an empty filetypes list was passed on")
        self.assertEqual(asked[3][2]["initialfile"], "out.csv")
        self.assertEqual(asked[4][1], ("Delete", "Delete 3 files?"))

    def test_ask_string_outside_test_mode_builds_its_own_dialog(self):
        # under a background root the dialog is a background window and wait() returns at once
        d = Dialogs(self.root, test_mode=False)
        self.assertIsNone(d.ask_string("Name", "A name for the set", initial="set 1"))
        self.assertEqual(len(d.open_dialogs), 1)
        dialog = d.open_dialogs[0]
        st = dialog.test_state()
        self.assertEqual((st["title"], st["buttons"], st["default"], st["background"]),
                         ("Name", ["OK", "Cancel"], "OK", True))
        self.assertTrue(background.is_background(dialog.top))
        entries = [w for w in dialog.body.winfo_children() if w.winfo_class() == "TEntry"]
        self.assertEqual(entries[0].get(), "set 1")
        d.close_all()
        self.assertEqual((dialog.closed, d.open_dialogs), (True, []))


class OpenTest(DialogCase):
    WANT = (400, 240)

    def open(self, service=None, **kw):
        self.built, self.closed_with = [], []
        service = service or Dialogs(self.root)

        def build(dialog):
            self.built.append(dialog)
            tk.Label(dialog.body, text="content").pack()
            dialog.add_buttons([("Apply", "apply"), ("Close", None)], default="apply")

        kw.setdefault("build", build)
        kw.setdefault("size", self.WANT)
        kw.setdefault("on_close", self.closed_with.append)
        dialog = service.open("Settings", **kw)
        self.settle()
        return service, dialog

    def test_a_dialog_of_a_background_root_is_a_background_window(self):
        service, dialog = self.open()
        self.assertIsInstance(dialog, Dialog)
        self.assertTrue(background.is_background(dialog.top))
        self.assertTrue(background.mode_of(dialog.top))
        self.assertEqual(dialog.top.title(), "Settings")
        self.assertEqual(self.built, [dialog], "build was not called once with the dialog")
        self.assertIs(dialog.body.winfo_toplevel(), dialog.top)
        want = (theme.P(self.WANT[0]), theme.P(self.WANT[1]))
        st = dialog.test_state()
        self.assertEqual((st["title"], st["size"], st["background"], st["closed"], st["result"], st["variant"]),
                         ("Settings", want, True, False, None, "modal"))
        self.assertEqual((dialog.top.winfo_width(), dialog.top.winfo_height()), want)
        box = screen_box(self.root)
        x, y = st["position"]
        self.assertTrue(box[0] <= x and x + want[0] <= box[0] + box[2], "the place is outside the screen")
        self.assertTrue(box[1] <= y and y + want[1] <= box[1] + box[3], "the place is outside the screen")
        self.assertEqual("%dx%d+%d+%d" % (want + (x, y)),
                         dialog_geometry(parent_box(self.root), want, box))
        self.assertEqual((service.opened, service.open_dialogs), ([dialog], [dialog]))
        self.assertEqual(service.test_state()["open"], ["Settings"])
        self.assertFalse(background.foreground_is(dialog.top))

    def test_close_calls_on_close_once_and_wait_returns_at_once(self):
        service, dialog = self.open()
        self.assertIsNone(dialog.wait(), "wait() blocked or gave a result before the close")
        self.assertFalse(dialog.closed)
        dialog.close("saved")
        self.assertEqual(self.closed_with, ["saved"])
        self.assertEqual((dialog.closed, dialog.result, dialog.wait()), (True, "saved", "saved"))
        dialog.close("again")
        dialog.cancel()
        self.assertEqual(self.closed_with, ["saved"], "on_close was called again")
        self.assertEqual(dialog.result, "saved")
        self.assertEqual((service.open_dialogs, self.windows()), ([], []))
        st = dialog.test_state()
        self.assertEqual((st["closed"], st["result"], st["buttons"]), (True, "saved", []))

    def test_cancel_escape_and_the_window_button_close_without_a_result(self):
        service, dialog = self.open()
        self.assertTrue(any("Escape" in seq for seq in dialog.top.bind()), "Escape is not bound")
        dialog.cancel()
        self.assertEqual((dialog.closed, dialog.result, self.closed_with), (True, None, [None]))
        service, dialog = self.open()
        # what the window manager calls when the user closes the window
        self.root.tk.call(dialog.top.protocol("WM_DELETE_WINDOW"))
        self.assertEqual((dialog.closed, self.closed_with), (True, [None]))
        service, dialog = self.open()
        self.assertEqual(dialog._on_escape(), "break")
        self.assertEqual((dialog.closed, self.closed_with), (True, [None]))

    def test_buttons_stand_at_the_bottom_right_and_close_with_their_result(self):
        service, dialog = self.open()
        st = dialog.test_state()
        self.assertEqual((st["buttons"], st["default"]), (["Apply", "Close"], "Apply"))
        apply_b, close_b = dialog.buttons
        self.assertEqual(str(apply_b.cget("style")), "Accent.TButton")
        row, top = dialog.button_row, dialog.top
        self.assertLess(apply_b.winfo_rootx(), close_b.winfo_rootx())
        self.assertEqual(close_b.winfo_rootx() + close_b.winfo_width(), row.winfo_rootx() + row.winfo_width())
        self.assertGreater(row.winfo_rooty(), dialog.body.winfo_rooty())
        for b in dialog.buttons:
            self.assertEqual(h.ends_outside(b, top), 0, "a button ends outside the dialog")
        self.assertLessEqual(top.winfo_rooty() + top.winfo_height() - (row.winfo_rooty() + row.winfo_height()),
                             theme.S("l") + 1)
        dialog.press("Apply")
        self.assertEqual((dialog.result, self.closed_with), ("apply", ["apply"]))
        service, dialog = self.open()
        self.assertEqual(dialog._on_return(), "break")       # Return presses the default button
        self.assertEqual(dialog.result, "apply")
        service, dialog = self.open()
        with self.assertRaises(KeyError):
            dialog.press("Nothing")
        dialog.press("Close")
        self.assertEqual((dialog.closed, dialog.result), (True, None))

    def test_buttons_added_later_change_no_height(self):
        service, dialog = self.open(build=None)
        before = (h.box(dialog.body), h.box(dialog.button_row))
        dialog.add_buttons([("OK", True)])
        self.settle()
        self.assertEqual((h.box(dialog.body), h.box(dialog.button_row)), before)
        self.assertGreaterEqual(before[1][3], dialog.buttons[0].winfo_reqheight(),
                                "the button row was not as high as a button from the start")
        self.assertEqual(h.ends_outside(dialog.buttons[0], dialog.top), 0)
        self.assertEqual(self.built, [])
        self.assertIsNone(dialog._on_return(), "Return pressed a button though none is the default")
        self.assertFalse(dialog.closed)

    def test_default_size_and_a_size_larger_than_the_screen(self):
        service, dialog = self.open(size=None, modal=False)
        st = dialog.test_state()
        self.assertEqual(st["size"], (theme.P(theme.SIZE["dialog_w"]), theme.P(theme.SIZE["dialog_h"])))
        self.assertEqual(st["variant"], "modeless")
        service, huge = self.open(service, size=(20000, 20000))
        box = screen_box(self.root)
        self.assertEqual(huge.test_state()["size"], (box[2], box[3]))
        self.assertEqual(huge.test_state()["position"], (box[0], box[1]))
        self.assertEqual(len(service.open_dialogs), 2)
        service.close_all()
        self.assertEqual((service.open_dialogs, dialog.closed, huge.closed), ([], True, True))
        self.assertEqual(len(service.opened), 2)

    def test_test_mode_keeps_a_dialog_in_the_background_whatever_the_root(self):
        # test_mode=True with a root the service is told nothing about: still no visible window
        with mock.patch.object(dialogs_module.background, "in_background", return_value=False):
            service = Dialogs(self.root, test_mode=True)
            dialog = service.open("Forced", size=self.WANT)
        self.settle()
        self.assertTrue(dialog.background)
        self.assertTrue(background.is_background(dialog.top))
        self.assertIsNone(dialog.wait())
        dialog.close(1)

    def test_nothing_is_left_in_tk_after_a_close(self):
        service, dialog = self.open()                        # the first use of every style
        dialog.close(0)
        self.settle()
        tcl = self.root.tk
        timers = set(tcl.splitlist(tcl.call("after", "info")))
        commands = len(tcl.splitlist(tcl.call("info", "commands")))
        for result in ("a", None, "c"):
            service, dialog = self.open(service)
            dialog.close(result)
            self.settle()
        self.assertEqual(set(tcl.splitlist(tcl.call("after", "info"))) - timers, set())
        self.assertEqual(len(tcl.splitlist(tcl.call("info", "commands"))), commands,
                         "a closed dialog left a command in Tk")
        self.assertEqual(self.windows(), [])


class OpenScaledTest(OpenTest):
    SCALE = 1.25


class _RecordingWindow(tk.Frame):
    """Stands for the Toplevel in the order test: a frame inside the background root that records
    the window-manager calls a dialog makes. No window is made."""

    def __init__(self, master, log, viewable=True):
        tk.Frame.__init__(self, master)
        self.log = log
        self.viewable = viewable

    def _note(self, what):
        self.log.append(what)

    def withdraw(self):
        self._note("withdraw")

    def title(self, text=None):
        self._note("title %s" % text)

    def transient(self, master=None):
        self._note("transient")

    def geometry(self, spec=None):
        self._note("geometry %s" % spec)

    def protocol(self, name=None, func=None):
        self._note("protocol %s" % name)

    def deiconify(self):
        self._note("show")

    def grab_set(self):
        if not self.viewable:
            self._note("grab refused")
            raise tk.TclError("grab failed: window not viewable")
        self._note("grab")

    def grab_release(self):
        self._note("release")

    def focus_lastfor(self):
        return self

    def focus_set(self):
        self._note("focus")

    def update(self):
        self._note("update")

    def update_idletasks(self):
        self._note("update_idletasks")


class OrderTest(DialogCase):
    """The path of a real (not background) window, with the window replaced by a recorder: the
    order of the calls is what keeps a dialog from being seen before it is sized and placed."""

    def test_withdrawn_then_transient_then_placed_then_shown(self):
        log = []

        def follow(top, master, size=""):                    # what background.follow does for a real window
            top.transient(master.winfo_toplevel())
            top.geometry(size)
            return False

        with mock.patch.object(Dialog, "_new_window", staticmethod(lambda root: _RecordingWindow(root, log))), \
                mock.patch.object(dialogs_module.background, "follow", follow):
            service = Dialogs(self.root, test_mode=False)
            dialog = service.open("Order", size=(300, 200), build=lambda d: log.append("build"),
                                  on_close=lambda result: log.append("on_close %s" % result))
        want = (theme.P(300), theme.P(200))
        whole = dialog_geometry(parent_box(self.root), want, screen_box(self.root))
        self.assertEqual(log, ["withdraw", "title Order", "transient", "geometry %dx%d" % want,
                               "geometry " + whole, "protocol WM_DELETE_WINDOW", "build", "show",
                               "grab", "focus"])
        self.assertFalse(dialog.test_state()["background"])
        self.assertEqual(parse(whole)[2:], dialog.test_state()["position"])
        del log[:]
        dialog.close("done")
        self.assertEqual(log, ["on_close done", "release"])
        self.assertEqual(dialog.wait(), "done")              # closed: no wait_window

    def test_a_window_not_viewable_yet_is_grabbed_once_when_it_is_mapped(self):
        log, made = [], []

        def window(root):
            made.append(_RecordingWindow(root, log, viewable=False))
            return made[0]

        def build(dialog):
            self.child = tk.Label(dialog.body, text="content")
            self.child.pack()

        with mock.patch.object(Dialog, "_new_window", staticmethod(window)), \
                mock.patch.object(dialogs_module.background, "follow", lambda top, master, size="": False):
            dialog = Dialogs(self.root, test_mode=False).open("Late", build=build)
        self.assertEqual(log[-2:], ["show", "grab refused"])
        self.assertNotIn("update", " ".join(log), "the dialog waited for its window in a nested loop")
        self.assertTrue(any("Map" in seq for seq in made[0].bind()), "nothing waits for the window to be mapped")
        del log[:]
        event = mock.Mock(widget=self.child)                 # a child's <Map> reaches the window's binding
        dialog._take_input(event)
        self.assertEqual(log, [], "a child's <Map> was taken for the window's")
        made[0].viewable = True
        dialog._take_input(mock.Mock(widget=made[0]))
        dialog._take_input(mock.Mock(widget=made[0]))        # mapped again later: nothing more
        self.assertEqual(log, ["grab", "focus"])
        dialog.close()

    def test_a_dialog_that_cannot_be_built_leaves_no_window(self):
        def build(dialog):
            raise RuntimeError("no content")

        service = Dialogs(self.root)
        before = len(self.root.winfo_children())
        with self.assertRaises(RuntimeError):
            service.open("Broken", build=build)
        self.settle()
        self.assertEqual((len(self.root.winfo_children()), service.open_dialogs, service.opened),
                         (before, [], []))

    def test_a_modeless_dialog_takes_no_grab(self):
        log = []
        with mock.patch.object(Dialog, "_new_window", staticmethod(lambda root: _RecordingWindow(root, log))), \
                mock.patch.object(dialogs_module.background, "follow", lambda top, master, size="": False):
            dialog = Dialogs(self.root, test_mode=False).open("Tool", modal=False)
        self.assertEqual(log[-1], "show")
        self.assertNotIn("grab", log)
        dialog.close()


if __name__ == "__main__":
    unittest.main()
