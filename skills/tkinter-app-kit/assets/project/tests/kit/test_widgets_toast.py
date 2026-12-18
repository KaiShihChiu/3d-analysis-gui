"""Toast: a note appears and goes inside its slot; nothing else moves, nothing is covered."""
import unittest
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit.widgets import toast as toast_mod
from tkkit.widgets.slot import Slot
from tkkit.widgets.toast import Toast

LONG = ("The export of twelve thousand rows finished and three files were left out because they "
        "were empty, see the list for their names and what to do about each of them")


def after_ids(root):
    return set(root.tk.splitlist(root.tk.call("after", "info")))


class ToastTest(h.KitCase):

    def build(self, chars=30):
        f = ttk.Frame(self.root)
        f.pack(fill="both", expand=True)
        self.above = ttk.Label(f, text="above")
        self.above.grid(row=0, column=0, sticky="w")
        self.slot = Slot(f, lines=1, width_chars=chars)
        self.slot.grid(row=1, column=0, sticky="w")
        self.beside = ttk.Button(f, text="beside")
        self.beside.grid(row=1, column=1)
        self.below = ttk.Label(f, text="below")
        self.below.grid(row=2, column=0, sticky="w")
        self.toast = Toast(self.slot)
        self.settle()
        return {"above": self.above, "slot": self.slot, "beside": self.beside, "below": self.below}

    def test_show_and_dismiss_move_nothing(self):
        widgets = self.build()
        before = h.snapshot(widgets)
        req = (self.slot.winfo_reqwidth(), self.slot.winfo_reqheight())
        steps = [("short", lambda: self.toast.show("Saved", kind="ok")),
                 ("long", lambda: self.toast.show(LONG, kind="warn")),
                 ("action", lambda: self.toast.show(LONG, "info", "Open", lambda: None)),
                 ("dismissed", self.toast.dismiss)]
        for name, step in steps:
            step()
            self.settle()
            self.assert_no_move(before, h.snapshot(widgets), name)
            self.assertEqual((self.slot.winfo_reqwidth(), self.slot.winfo_reqheight()), req, name)

    def test_note_stays_inside_its_slot(self):
        self.build()
        self.toast.show(LONG, "info", "Open the list", lambda: None)
        self.settle()
        self.assert_inside(self.toast.frame, self.slot, "the note")
        self.assert_inside(self.toast.label, self.toast.frame, "the note's text")
        self.assert_inside(self.toast.button, self.toast.frame, "the note's action")
        label_end = self.toast.label.winfo_rootx() + self.toast.label.winfo_width()
        self.assertLessEqual(label_end, self.toast.button.winfo_rootx(), "the text runs under the action")

    def test_new_note_replaces_the_old(self):
        self.build()
        self.toast.show("first")
        self.toast.show("second", kind="ok")
        self.settle()
        st = self.toast.test_state()
        self.assertTrue(st["shown"])
        self.assertIn("second", st["text"])
        self.assertNotIn("first", st["text"])
        self.assertEqual(st["kind"], "ok")
        self.assertIsNone(st["action"])
        self.assertTrue(self.slot.test_state()["child"])

    def test_action_dismisses_then_calls(self):
        self.build()
        seen = []
        self.toast.show("2 results saved", "ok", "Open", lambda: seen.append(self.toast.shown))
        self.settle()
        self.assertEqual(self.toast.test_state()["action"], "Open")
        self.toast.button.invoke()
        self.assertEqual(seen, [False], "the note was still up when its action ran")
        self.assertFalse(self.toast.shown)
        self.assertEqual(self.toast.text, "")
        self.assertFalse(self.slot.test_state()["shown"])

    def test_timer_dismisses(self):
        self.build()
        self.toast.show("soon gone", ms=40)
        self.assertTrue(self.toast.shown)
        self.assertTrue(self.wait_for(lambda: not self.toast.shown, 3.0))
        self.assertEqual(self.toast.test_state()["shown_text"], "")

    def test_default_times(self):
        self.assertEqual(toast_mod.INLINE_MS, 6000)
        self.assertEqual(toast_mod.ACTION_MS, 12000)

    def test_set_lifetimes_is_read_when_a_note_is_shown_and_can_be_restored(self):
        """A test that reads a toast sets the lifetimes long, and puts them back in cleanup."""
        self.build()
        before = toast_mod.set_lifetimes(40, 60000)
        self.addCleanup(toast_mod.set_lifetimes, *before)
        self.assertEqual(before, (6000, 12000))
        self.assertEqual((toast_mod.INLINE_MS, toast_mod.ACTION_MS), (40, 60000))
        self.toast.show("soon gone")                       # no ms: the module's value, read now
        self.assertTrue(self.wait_for(lambda: not self.toast.shown, 3.0), "the short lifetime was not used")
        self.toast.show("stays", "info", "Open", lambda: None)
        self.pump(150)
        self.assertTrue(self.toast.shown, "a note with an action uses the other lifetime")
        self.assertEqual(toast_mod.set_lifetimes(inline_ms=600000), (40, 60000), "None keeps one")
        self.assertEqual((toast_mod.INLINE_MS, toast_mod.ACTION_MS), (600000, 60000))
        self.toast.show("long enough to be read")
        self.pump(150)
        self.assertEqual(self.toast.text, "long enough to be read")
        self.assertEqual(toast_mod.set_lifetimes(*before), (600000, 60000))
        self.assertEqual((toast_mod.INLINE_MS, toast_mod.ACTION_MS), (6000, 12000))
        self.toast.dismiss()

    def test_text_cut_after_a_whole_word_and_kept_whole(self):
        self.build()
        self.toast.show(LONG)
        self.settle()
        st = self.toast.test_state()
        self.assertEqual(st["text"], LONG)
        self.assertTrue(st["shown_text"].endswith(" … more"), st["shown_text"])
        kept = st["shown_text"][:st["shown_text"].rindex(" …")]
        self.assertTrue(LONG.startswith(kept))
        self.assertEqual(LONG[len(kept)], " ", "cut inside a word: %r" % kept)
        self.assertEqual(self.toast.tooltip.test_state()["text"], LONG)

    def test_short_text_is_whole_and_has_no_tooltip(self):
        self.build()
        self.toast.show("Saved")
        self.settle()
        st = self.toast.test_state()
        self.assertEqual(st["shown_text"], "Saved")
        self.assertIsNone(self.toast.tooltip.test_state()["text"])

    def test_never_takes_the_focus(self):
        self.build()
        self.toast.show("note", "info", "Do", lambda: None)
        for w in (self.toast.frame, self.toast.label, self.toast.button):
            self.assertEqual(str(w.cget("takefocus")), "0")

    def test_destroy_leaves_no_timer(self):
        self.build()
        base = after_ids(self.root)
        self.toast.show("a note", ms=60000)
        self.assertTrue(after_ids(self.root) - base)
        self.toast.destroy()
        self.assertEqual(after_ids(self.root) - base, set())


class ToastAt125Test(ToastTest):
    SCALE = 1.25


if __name__ == "__main__":
    unittest.main()
