"""theme: the tokens read headless without tkinter, one factor scales every length and font, every
style the module names exists, and a remembered text costs no Tcl call."""
import os
import re
import subprocess
import sys
import tkinter as tk
import unittest
from tkinter import font as tkfont
from tkinter import ttk

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.widgets.card import Card

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SURFACES = ("bg", "panel", "bar")


def styles_of_the_docstring():
    """The style names the module's docstring lists (the block between its two marker lines)."""
    block = theme.__doc__.split("ttk styles made by `init`", 1)[1].split("`label_style(kind, on)`", 1)[0]
    words = " ".join(block.split("\n")[1:]).split()
    return [w for w in words if w not in ("Frames", "Labels", "Buttons", "Others")]


class ThemeHeadlessTest(unittest.TestCase):
    """No window here: the module is read in a child process that never imports tkinter."""

    def run_child(self, code):
        flags = 0x08000000 if sys.platform == "win32" else 0          # CREATE_NO_WINDOW
        done = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=120, creationflags=flags)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        return done.stdout.decode("utf-8", "replace").split()

    def test_it_imports_and_answers_without_tkinter(self):
        out = self.run_child(
            "import sys\n"
            "from tkkit import theme\n"
            "theme.enable_dpi_awareness()\n"
            "print('tkinter' in sys.modules, theme.scale(), theme.P(8), theme.S('m'),"
            " theme.initialised(), theme.font('body'), theme.label_style('error', 'panel'),"
            " theme.frame_style('bar'), theme.kind_color('ok') == theme.COLOR['ok'])\n"
            "print(theme.measure('abcdef') > 0, theme.measure('abcdefabcdef') > theme.measure('abcdef'),"
            " theme.line_h() > 0, theme.line_h('title') > theme.line_h('small'),"
            " theme.char_w() >= 1.0, theme.row_h() >= theme.ROW_H,"
            " theme.control_h() >= theme.CONTROL_H)\n"
            "theme.forget()\n"
            "print('tkinter' in sys.modules, '_tkinter' in sys.modules)\n")
        self.assertEqual(out, ["False", "1.0", "8", "8", "False", "None", "CardError.TLabel", "Bar.TFrame",
                               "True"] + ["True"] * 7 + ["False", "False"])

    def test_the_tokens_are_there(self):
        for key in ("bg", "panel", "border", "text", "muted", "accent", "ok", "warn", "error", "select"):
            self.assertIn(key, theme.COLOR)
        for key, value in theme.COLOR.items():
            self.assertTrue(re.match(r"^#[0-9a-f]{6}$", value), "COLOR[%r] = %r" % (key, value))
        self.assertEqual(sorted(theme.SPACE), sorted(("xs", "s", "m", "l", "xl")))
        steps = [theme.SPACE[k] for k in ("xs", "s", "m", "l", "xl")]
        self.assertEqual(steps, sorted(set(steps)), "the spacings must grow from xs to xl")
        self.assertEqual(sorted(theme.FONT), sorted(("body", "small", "bold", "title", "mono")))
        self.assertEqual(sorted(theme.FONT_SPEC), sorted(theme.FONT))
        self.assertEqual(len(set(theme.FONT.values())), len(theme.FONT))
        for key, value in theme.SIZE.items():
            self.assertIsInstance(value, int, "SIZE[%r]" % key)
            self.assertGreater(value, 0, "SIZE[%r]" % key)
        for key in ("border", "card_pad", "scrollbar", "busy_line", "label_chrome"):
            self.assertIn(key, theme.SIZE)
        self.assertEqual(theme.KINDS, ("info", "ok", "warn", "error", "muted", "busy"))
        for kind in theme.KINDS:
            self.assertIn(theme.kind_color(kind), theme.COLOR.values())
        for name in theme.__all__:
            self.assertTrue(hasattr(theme, name), "__all__ names %r" % name)

    def test_contrast_is_the_wcag_ratio(self):
        self.assertAlmostEqual(theme.contrast("#000000", "#ffffff"), 21.0, places=2)
        self.assertAlmostEqual(theme.contrast("#ffffff", "#000000"), 21.0, places=2)
        self.assertAlmostEqual(theme.contrast("#777777", "#777777"), 1.0, places=6)
        self.assertAlmostEqual(theme.contrast("#767676", "#ffffff"), 4.54, places=2)

    def test_every_text_colour_reaches_4_5_on_every_ground_it_is_used_on(self):
        """The numbers are held here: text, muted, ok, warn and error on panel, window, bar, table
        header, selected row and striped row (and each state on its notice ground); the accent as
        a link or busy word on panel, window, bar and header; the texts of the filled buttons,
        of a selected row and of a note."""
        self.assertEqual(theme.MIN_CONTRAST, 4.5)
        for name in ("text", "muted", "ok", "warn", "error"):
            for ground in ("panel", "bg", "bar", "header", "select", "stripe"):
                self.assertIn(ground, theme.TEXT_ON[name], "%s is used on %s" % (name, ground))
        for kind in ("ok", "warn", "error"):
            self.assertIn(kind + "_bg", theme.TEXT_ON[kind])
        self.assertIn("bar", theme.TEXT_ON["accent"], "a link stands on a bar")
        self.assertEqual(theme.TEXT_ON["accent_text"], ("accent", "accent_hover"))
        low, table = [], []
        for name in sorted(theme.TEXT_ON):
            for ground in theme.TEXT_ON[name]:
                ratio = theme.contrast(theme.COLOR[name], theme.COLOR[ground])
                table.append("%s on %s %.2f" % (name, ground, ratio))
                if ratio < theme.MIN_CONTRAST:
                    low.append(table[-1])
        self.assertEqual(low, [], "under %.1f : 1 (all: %s)" % (theme.MIN_CONTRAST, "; ".join(table)))

    def test_faint_is_only_for_disabled_text_and_placeholders(self):
        """faint is 2.5 : 1 on purpose: nothing a user must read may use it. Every use in the kit
        is the text of a disabled control or the placeholder lying in an empty field."""
        self.assertLess(theme.contrast(theme.COLOR["faint"], theme.COLOR["panel"]), theme.MIN_CONTRAST)
        self.assertNotIn("faint", theme.TEXT_ON)
        folder = os.path.dirname(os.path.abspath(theme.__file__))
        wrong, uses = [], 0
        for base, _dirs, files in os.walk(folder):
            if os.path.basename(base) in ("testing", "plot", "__pycache__"):
                continue                       # other parts of the kit; the chart tokens are their own
            for name in sorted(files):
                if not name.endswith(".py"):
                    continue
                with open(os.path.join(base, name), encoding="utf-8") as f:
                    lines = f.read().split("\n")
                for i, line in enumerate(lines):
                    code = line.split("#")[0]
                    if '["faint"]' not in code:
                        continue
                    uses += 1
                    near = " ".join(lines[max(0, i - 1):i + 1])
                    if not ("disabled" in near or "_hint" in near):
                        wrong.append("%s:%d %s" % (name, i + 1, line.strip()))
        self.assertGreater(uses, 2, "the scan found no use of faint: it reads the wrong folder")
        self.assertEqual(wrong, [], "faint used for something a user must read")

    def test_label_style_and_frame_style_spell_the_names(self):
        self.assertEqual(theme.label_style(), "TLabel")
        self.assertEqual(theme.label_style("info", "bg"), "TLabel")
        self.assertEqual(theme.label_style("muted", "bg"), "Muted.TLabel")
        self.assertEqual(theme.label_style("busy", "bg"), "Busy.TLabel")
        self.assertEqual(theme.label_style("error", "panel"), "CardError.TLabel")
        self.assertEqual(theme.label_style("info", "panel"), "Card.TLabel")
        self.assertEqual(theme.label_style("busy", "panel"), "CardBusy.TLabel")
        self.assertEqual(theme.label_style("warn", "bar"), "BarWarn.TLabel")
        self.assertEqual(theme.label_style("info", "bar"), "Bar.TLabel")
        self.assertEqual(theme.label_style("busy", "bar"), "Bar.TLabel")
        self.assertEqual(theme.label_style("no such kind", "panel"), "Card.TLabel")
        self.assertEqual(theme.frame_style(), "TFrame")
        self.assertEqual(theme.frame_style("bg"), "TFrame")
        self.assertEqual(theme.frame_style("panel"), "CardBody.TFrame")
        self.assertEqual(theme.frame_style("bar"), "Bar.TFrame")


class ThemeTest(h.KitCase):
    SIZE = (600, 400)

    # ------------------------------------------------------------------ lengths

    def test_p_and_s_scale_a_length_written_at_96_dpi(self):
        self.assertEqual(theme.scale(), self.SCALE)
        for px in (0, 1, 2, 3, 4, 6, 8, 12, 14, 16, 24, 28, 120, 480):
            self.assertEqual(theme.P(px), int(round(px * self.SCALE)))
            self.assertIsInstance(theme.P(px), int)
        for name, px in theme.SPACE.items():
            self.assertEqual(theme.S(name), theme.P(px))
        expected = {1.0: (8, 24, 28, 1), 1.25: (10, 30, 35, 1)}[self.SCALE]
        self.assertEqual((theme.P(8), theme.P(24), theme.P(28), theme.P(1)), expected)
        self.assertGreaterEqual(theme.row_h(), theme.P(theme.ROW_H))
        self.assertGreaterEqual(theme.row_h(), theme.line_h("body"))
        self.assertGreaterEqual(theme.control_h(), theme.P(theme.CONTROL_H))
        self.assertGreaterEqual(theme.control_h(), theme.row_h())

    def test_tk_scaling_and_the_named_fonts_follow_the_scale(self):
        self.assertAlmostEqual(float(self.root.tk.call("tk", "scaling")), self.SCALE * 96.0 / 72.0, places=2)
        names = tkfont.names(self.root)
        for key, name in theme.FONT.items():
            self.assertIn(name, names, "FONT[%r] is not a named font of the root" % key)
            font = theme.font(key)
            self.assertEqual(str(font), name)
            family, size, weight = theme.FONT_SPEC[key]
            self.assertEqual(int(font.actual("size")), size)
            self.assertEqual(font.actual("weight"), weight)
            # about size * scale * 96 / 72 pixels high and a little more: never the 1.0 height at 1.25
            em = size * self.SCALE * 96.0 / 72.0
            self.assertGreater(theme.line_h(key), em)
            self.assertLess(theme.line_h(key), em * 1.8)
        self.assertTrue(theme.font("mono").metrics("fixed"), "the mono font is not a fixed one")
        self.assertEqual(theme.measure("iiii", "mono"), theme.measure("WWWW", "mono"))
        self.assertGreater(theme.measure("Bold text 123", "bold"), theme.measure("Bold text 123", "body"))
        self.assertGreater(theme.line_h("title"), theme.line_h("small"))
        self.assertTrue(theme.initialised())
        # Tk's own fonts follow, so a widget made without a font matches
        default = tkfont.Font(root=self.root, name="TkDefaultFont", exists=True)
        self.assertEqual(default.actual("family"), theme.font("body").actual("family"))
        self.assertEqual(int(default.actual("size")), theme.FONT_SPEC["body"][1])

    def test_measure_is_what_the_font_measures(self):
        for key in theme.FONT:
            for text in ("", "a", "A text of some words, 0123456789", "W" * 40):
                self.assertEqual(theme.measure(text, key), int(theme.font(key).measure(text)))
            self.assertEqual(theme.line_h(key), int(theme.font(key).metrics("linespace")))
            self.assertAlmostEqual(theme.char_w(key),
                                   theme.measure("abcdefghijklmnopqrstuvwxyz0123456789", key) / 36.0)

    # ------------------------------------------------------------------ styles

    def test_every_style_the_docstring_names_exists(self):
        names = styles_of_the_docstring()
        self.assertGreaterEqual(len(names), 55, "the docstring's list was not read: %r" % names)
        for must in ("TFrame", "CardBody.TFrame", "Card.TLabel", "CardBusy.TLabel", "Accent.TButton",
                     "Horizontal.TProgressbar", "TScrollbar", "Treeview"):
            self.assertIn(must, names)
        style = ttk.Style(self.root)
        missing = [name for name in names if not style.configure(name)]
        self.assertEqual(missing, [], "styles the docstring names that init() did not make")
        self.assertFalse(style.configure("NoSuchStyleOfTheKit.TLabel"), "the check cannot tell a missing style")
        self.assertEqual(style.theme_use(), "clam")

    def test_every_label_style_of_a_kind_on_a_surface_exists_with_its_colours(self):
        style = ttk.Style(self.root)
        ground = {"bg": theme.COLOR["bg"], "panel": theme.COLOR["panel"], "bar": theme.COLOR["bar"]}
        for on in SURFACES:
            self.assertEqual(str(style.lookup(theme.frame_style(on), "background")), ground[on])
            for kind in theme.KINDS:
                name = theme.label_style(kind, on)
                self.assertTrue(style.configure(name), "%s (kind %s on %s) does not exist" % (name, kind, on))
                self.assertEqual(str(style.lookup(name, "background")), ground[on], name)
                if not (kind == "busy" and on == "bar"):
                    self.assertEqual(str(style.lookup(name, "foreground")), theme.kind_color(kind), name)

    def test_every_style_that_draws_text_reaches_4_5_on_its_own_ground(self):
        """What the styles really ask Tk for, not what the table says: each named style with a
        text colour, in its normal state and in every enabled state it maps."""
        style = ttk.Style(self.root)
        low, checked = [], 0
        for name in styles_of_the_docstring() + ["TNotebook.Tab", "Treeview", "Treeview.Heading"]:
            if "Progressbar" in name:
                continue                       # a bar draws no text: its "background" is the bar
            # only a button is ever active or pressed, only a tab or a row selected
            states = [()]
            if "Button" in name:
                states += [("active",), ("pressed",)]
            if name in ("TNotebook.Tab", "Treeview"):
                states += [("selected",)]
            for state in states:
                fg = str(style.lookup(name, "foreground", state) or "")
                bg = str(style.lookup(name, "background", state) or "")
                if not (fg.startswith("#") and bg.startswith("#")) or "Frame" in name:
                    continue
                checked += 1
                ratio = theme.contrast(fg, bg)
                if ratio < theme.MIN_CONTRAST:
                    low.append("%s %s: %s on %s is %.2f" % (name, state or "normal", fg, bg, ratio))
        self.assertGreater(checked, 30, "the styles were not read")
        self.assertEqual(low, [])

    def test_surface_of_reads_the_ancestors(self):
        plain = ttk.Frame(self.root)
        self.assertEqual(theme.surface_of(plain), "bg")
        self.assertEqual(theme.surface_of(ttk.Label(plain)), "bg")
        self.assertEqual(theme.surface_of(self.root), "bg")
        card = Card(self.root, "Sources")
        self.assertEqual(card.winfo_class(), "Card")
        self.assertEqual(theme.surface_of(ttk.Label(card.body)), "panel")
        self.assertEqual(theme.surface_of(ttk.Frame(ttk.Frame(card.body))), "panel")
        bar = ttk.Frame(self.root, style="Bar.TFrame")
        self.assertEqual(theme.surface_of(ttk.Label(bar)), "bar")
        self.assertEqual(theme.surface_of(bar), "bar")
        white = ttk.Frame(self.root, style="Panel.TFrame")
        self.assertEqual(theme.surface_of(tk.Canvas(white)), "panel")     # a tk widget has no style
        self.assertEqual(theme.surface_of(ttk.Frame(self.root, style="Popover.TFrame")), "panel")

    def test_widgets_made_under_a_card_are_white_without_being_told(self):
        card = Card(self.root, "Sources")
        self.assertEqual(str(ttk.Label(card.body, text="x").cget("style")), "Card.TLabel")
        self.assertEqual(str(ttk.Frame(card.body).cget("style")), "CardBody.TFrame")
        self.assertEqual(str(ttk.Checkbutton(card.body, text="x").cget("style")), "Card.TCheckbutton")
        self.assertEqual(str(ttk.Radiobutton(card.body, text="x").cget("style")), "Card.TRadiobutton")
        deep = ttk.Frame(ttk.Frame(card.body))
        self.assertEqual(str(ttk.Label(deep, text="x").cget("style")), "Card.TLabel")
        self.assertEqual(str(ttk.Label(self.root, text="x").cget("style")), "")

    # ------------------------------------------------------------------ fonts on widgets (P-DPI-3)

    def test_a_label_given_the_bold_font_as_an_option_really_is_bold(self):
        text = "A title in the bold font 0123456789"
        chrome = 2 * theme.SIZE["label_chrome"]
        plain = ttk.Label(self.root, text=text)
        bold = ttk.Label(self.root, text=text, font=theme.FONT["bold"])
        title = ttk.Label(self.root, text=text, font=theme.FONT["title"])
        self.assertEqual(str(bold.cget("font")), "TkkitBold")
        self.assertEqual(tkfont.Font(root=self.root, name=str(bold.cget("font")), exists=True).actual("weight"),
                         "bold")
        self.assertEqual(plain.winfo_reqwidth(), theme.measure(text, "body") + chrome)
        self.assertEqual(bold.winfo_reqwidth(), theme.measure(text, "bold") + chrome,
                         "the label is not drawn in the bold font")
        self.assertGreater(bold.winfo_reqwidth(), plain.winfo_reqwidth())
        self.assertEqual(bold.winfo_reqheight(), theme.line_h("bold") + chrome)
        self.assertEqual(title.winfo_reqwidth(), theme.measure(text, "title") + chrome)
        self.assertEqual(title.winfo_reqheight(), theme.line_h("title") + chrome)
        # a tk (not ttk) widget takes the body font from the option database
        self.assertEqual(str(tk.Label(self.root, text=text).cget("font")), theme.FONT["body"])

    def test_one_line_of_controls_is_the_room_of_a_button_an_entry_and_a_combobox(self):
        room = theme.control_h()
        asked = {"TButton": ttk.Button(self.root, text="Apply").winfo_reqheight(),
                 "TEntry": ttk.Entry(self.root).winfo_reqheight(),
                 "TCombobox": ttk.Combobox(self.root, values=("a", "b")).winfo_reqheight()}
        over = dict((name, px) for name, px in asked.items() if px > room)
        self.assertEqual(over, {}, "control_h() is %d px, lower than what these controls ask" % room)

    # ------------------------------------------------------------------ the remembered widths

    def test_measure_of_a_remembered_text_makes_no_tcl_call(self):
        text = "a text measured once and remembered"
        width, line = theme.measure(text, "body"), theme.line_h("body")
        calls = []

        class Counting(object):
            def winfo_exists(self):
                calls.append("winfo_exists")
                return True

            def measure(self, s):
                calls.append("measure")
                return 7

            def metrics(self, what):
                calls.append("metrics")
                return 7

        real_root, real_font = theme._root, theme._fonts["body"]
        theme._root = theme._fonts["body"] = Counting()
        try:
            for _ in range(3):
                self.assertEqual(theme.measure(text, "body"), width)
                self.assertEqual(theme.line_h("body"), line)
            self.assertEqual(calls, [], "a remembered width asked Tk again")
            self.assertEqual(theme.measure("a text never measured before", "body"), 7)
            self.assertIn("measure", calls, "the stand-in font is not what measure() asks")
        finally:
            theme._root, theme._fonts["body"] = real_root, real_font
            theme._metrics.pop(("body", "a text never measured before"), None)

    def test_forget_drops_the_fonts_and_the_root(self):
        theme.measure("something to remember", "body")
        self.assertTrue(theme._metrics)
        theme.forget(object())                              # another root: nothing happens
        self.assertTrue(theme.initialised())
        self.assertIsNotNone(theme.font("body"))
        theme.forget(self.root)
        self.assertFalse(theme.initialised())
        self.assertIsNone(theme.font("body"))
        self.assertIsNone(theme._root)
        self.assertEqual(theme._fonts, {})
        self.assertEqual(theme._metrics, {})
        self.assertEqual(theme.scale(), self.SCALE, "the scale stays")
        self.assertGreater(theme.measure("an estimate without a font", "body"), 0)
        self.assertGreater(theme.line_h("body"), 0)
        theme.init(self.root, scale=self.SCALE)             # and it can be made again
        self.assertTrue(theme.initialised())
        self.assertEqual(theme.measure("abc", "body"), int(theme.font("body").measure("abc")))
        theme.forget()                                      # no root named: whatever root
        self.assertFalse(theme.initialised())


class ThemeTest125(ThemeTest):
    SCALE = 1.25


class ThemeInitTest(h.KitCase):
    SIZE = (600, 400)

    def fonts_now(self):
        """key -> (is a named font of the root, the family drawn, the size in points)."""
        names = tkfont.names(self.root)
        return dict((key, (name in names, theme.font(key).actual("family"),
                           int(theme.font(key).actual("size"))))
                    for key, name in theme.FONT.items())

    def test_a_second_init_on_the_same_root_keeps_the_named_fonts(self):
        first = self.fonts_now()                            # as make_root's init() made them
        self.assertEqual([key for key, value in first.items() if not value[0]], [])
        for scale in (1.0, 1.25, 1.25, 1.0):
            theme.init(self.root, scale=scale)              # the Font objects of the init before go
            self.assertEqual(self.fonts_now(), first,
                             "init() again (scale %s) on the same root lost or changed the named fonts" % scale)

    def test_init_at_125_scales_tk_the_fonts_and_the_lengths(self):
        text = "A text of some words, 0123456789"
        at_100 = (theme.P(8), theme.line_h("body"), theme.measure(text, "body"), theme.row_h(),
                  theme.control_h())
        self.assertEqual(theme.init(self.root, scale=1.25), 1.25)
        self.assertEqual(theme.scale(), 1.25)
        self.assertAlmostEqual(float(self.root.tk.call("tk", "scaling")), 1.25 * 96.0 / 72.0, places=2)
        names = tkfont.names(self.root)
        for key, name in theme.FONT.items():
            self.assertIn(name, names, "FONT[%r] is no named font after init(scale=1.25)" % key)
            self.assertEqual(str(theme.font(key)), name)
            self.assertEqual(int(theme.font(key).actual("size")), theme.FONT_SPEC[key][1])
        at_125 = (theme.P(8), theme.line_h("body"), theme.measure(text, "body"), theme.row_h(),
                  theme.control_h())
        self.assertEqual(at_125[0], 10)
        for what, small, large in zip(("line_h", "measure", "row_h", "control_h"), at_100[1:], at_125[1:]):
            ratio = large / float(small)
            self.assertTrue(1.12 <= ratio <= 1.40, "%s grew %.2f times (%d -> %d), not about 1.25" % (
                what, ratio, small, large))
        # the remembered widths of the old scale are gone (P-DPI-9)
        self.assertEqual(theme.measure(text, "body"), int(theme.font("body").measure(text)))
        style = ttk.Style(self.root)
        self.assertEqual(int(style.lookup("Treeview", "rowheight")), theme.row_h())
        self.assertEqual(theme.init(self.root, scale=1.0), 1.0)
        self.assertEqual((theme.P(8), theme.line_h("body"), theme.measure(text, "body"), theme.row_h(),
                          theme.control_h()), at_100, "back at 1.0 the lengths are not what they were")

    def test_init_without_a_scale_reads_it_from_the_window(self):
        got = theme.init(self.root)
        self.assertGreaterEqual(got, 1.0)
        self.assertEqual(got, theme.scale())
        self.assertAlmostEqual(got, max(1.0, float(self.root.winfo_fpixels("1i")) / 96.0), places=3)
        self.assertEqual(theme.P(100), int(round(100 * got)))

    def test_init_on_a_second_root_makes_its_fonts_there(self):
        first = theme.font("body")
        other = h.make_root((300, 200), scale=1.25)
        try:
            self.assertIsNot(theme.font("body"), first)
            self.assertIn(theme.FONT["bold"], tkfont.names(other))
            label = ttk.Label(other, text="Bold", font=theme.FONT["bold"])
            self.assertEqual(label.winfo_reqwidth(),
                             theme.measure("Bold", "bold") + 2 * theme.SIZE["label_chrome"])
        finally:
            h.close(other)
        self.assertFalse(theme.initialised(), "closing a root must drop what the theme kept of it")
        theme.init(self.root, scale=1.0)
        self.assertTrue(theme.initialised())


if __name__ == "__main__":
    unittest.main()
