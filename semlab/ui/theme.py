"""The look: ttk `clam` restyled (ui.md section 2). One sans font at 10 points, an 8 pixel spacing unit,
a light neutral background and one accent colour. Scaling follows the system DPI.

Style names the tabs use:
    Accent.TButton      the primary button of a view
    Muted.TLabel        secondary text          Title.TLabel   a panel title
    Error.TLabel        an error line           Status.TLabel  the status bar message
    Card.TFrame         a section (semlab.ui.widgets.card.Card; its children take CardBody.TFrame,
                        Card.TLabel, CardMuted.TLabel, CardError.TLabel, CardTitle.TLabel, Card.TCheckbutton
                        and Card.TRadiobutton)
    Bar.TFrame          the context bar and status bar
    Seg.TButton / SegOn.TButton   the Segmented control (off / on)
    Toast.TFrame / Toast.TLabel / Toast.TButton    a toast
    Popover.TFrame / Popover.TLabel                 the job popover
"""
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk
from typing import Dict

PAD = 8            # the spacing unit, in pixels at 96 dpi (scaled with `px`)
CARD_PAD = 6       # inside a Card, on all four sides (semlab.ui.widgets.card, D-24)
CARD_GAP = 6       # between two cards, everywhere

COLORS = {
    "bg": "#f3f4f6",
    "panel": "#ffffff",
    "bar": "#e9ebef",
    "border": "#cfd4dc",
    "button_border": "#a9b1bd",     # the outline of a secondary button: a step darker than a card's
    "text": "#1f2328",
    "muted": "#6b7280",
    "faint": "#9ca3af",
    "accent": "#2563eb",
    "accent_hover": "#1d4ed8",
    "accent_text": "#ffffff",
    "select": "#dbe7fd",
    "select_text": "#0b1220",
    "stripe": "#f7f8fa",
    "header": "#eef0f3",
    "error": "#b42318",
    "warn": "#b54708",
    "ok": "#067647",
    "toast": "#1f2937",
    "toast_text": "#f9fafb",
}

_scale = 1.0
_ui = 1.0          # View > Interface size (ui.md section 2): fonts and spacing of the widgets
UI_STEPS = (0.9, 1.0, 1.15, 1.3, 1.5)


def ui_scale() -> float:
    return _ui


def enable_dpi_awareness() -> None:
    """Ask Windows for real pixels instead of a blurred bitmap stretch. Call before creating Tk."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001 - older Windows
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass


def px(n: float) -> int:
    """`n` pixels at 96 dpi in screen pixels, times the interface size."""
    return int(round(n * _scale * _ui))


def font_family() -> str:
    return "Segoe UI" if sys.platform == "win32" else tkfont.nametofont("TkDefaultFont").actual("family")


# W7-ui-layout-rest (D-55 leftovers): Tk 8.6 places a combobox's drop-down list as wide as the box
# (ttk::combobox::PlacePopdown, `set w [winfo width $cb]`), so a box narrower than its names cut them in the list
# too. After Tk's own placement the list is widened to its longest value (scrollbar and borders added), and moved
# left only by what would run past the screen's right edge. The box itself keeps its width (the layout does not
# move); only the list, a window of its own, grows.
# Tk's own placement (8.6.12) with the width taken to the longest value; the placement is kept in
# ttk::combobox::semlab_placed($popdown) too (`wm geometry` of a withdrawn window reads its old size, so a test
# reads the placement there without showing the list).
_POPDOWN_TCL = """
proc ttk::combobox::PlacePopdown {cb popdown} {
    set x [winfo rootx $cb]
    set y [winfo rooty $cb]
    set w [winfo width $cb]
    set h [winfo height $cb]
    set style [$cb cget -style]
    if {$style eq {}} { set style TCombobox }
    set postoffset [ttk::style lookup $style -postoffset {} {0 0 0 0}]
    foreach var {x y w h} delta $postoffset { incr $var $delta }
    set H [winfo reqheight $popdown]
    if {$y + $h + $H > [winfo screenheight $popdown]} {
        set Y [expr {$y - $H}]
    } else {
        set Y [expr {$y + $h}]
    }
    set lb $popdown.f.l
    if {[winfo exists $lb]} {
        set font [$lb cget -font]
        set need 0
        foreach v [$cb cget -values] {
            set m [font measure $font $v]
            if {$m > $need} { set need $m }
        }
        set sb 0
        if {[winfo exists $popdown.f.sb]} { set sb [winfo reqwidth $popdown.f.sb] }
        set need [expr {$need + $sb + 2 * [$lb cget -borderwidth] + 2 * [$lb cget -highlightthickness] + 12}]
        if {$need > $w} {
            set sw [winfo screenwidth $popdown]
            if {$x < $sw && $x + $need > $sw} {
                set x [expr {max($x + $w - $need, $sw - $need)}]
            }
            set w $need
        }
    }
    set ::ttk::combobox::semlab_placed($popdown) ${w}x${H}+${x}+${Y}
    wm geometry $popdown ${w}x${H}+${x}+${Y}
}
"""


def popdown_placed(cb: tk.Misc) -> str:
    """The geometry the combobox's drop-down list was last placed at ("" before it was)."""
    try:
        pop = cb.tk.call("ttk::combobox::PopdownWindow", str(cb))
        return str(cb.tk.eval("set ::ttk::combobox::semlab_placed(%s)" % pop))
    except tk.TclError:
        return ""


def wide_popdowns(root: tk.Misc) -> None:
    """Every combobox's drop-down list as wide as its longest value (once per interpreter)."""
    try:
        if root.tk.eval("info procs ::ttk::combobox::PlacePopdown_semlab"):
            return
        if not root.tk.eval("info procs ::ttk::combobox::PlacePopdown"):
            return
        root.tk.eval("rename ::ttk::combobox::PlacePopdown ::ttk::combobox::PlacePopdown_semlab")
        root.tk.eval(_POPDOWN_TCL)
    except tk.TclError:
        pass


def apply(root: tk.Tk, ui: float = None) -> Dict[str, str]:
    """Restyle `root` and every ttk widget; returns COLORS. `ui` is the interface size (UI_STEPS; None
    keeps the current one). Called again with a new size it restyles at once: the named fonts change
    every widget's text, the styles' padding the buttons, fields and tabs; widgets built later take the
    new spacing through `px`."""
    global _scale, _ui
    if ui is not None:
        _ui = min(UI_STEPS[-1], max(UI_STEPS[0], float(ui)))
    dpi = float(root.winfo_fpixels("1i"))
    root.tk.call("tk", "scaling", dpi / 72.0)
    _scale = max(1.0, dpi / 96.0)

    family = font_family()
    for name, size, weight in (("TkDefaultFont", 10, "normal"), ("TkTextFont", 10, "normal"),
                               ("TkMenuFont", 10, "normal"), ("TkHeadingFont", 10, "bold"),
                               ("TkCaptionFont", 10, "bold"), ("TkSmallCaptionFont", 9, "normal"),
                               ("TkIconFont", 10, "normal"), ("TkTooltipFont", 9, "normal")):
        try:
            tkfont.nametofont(name).configure(family=family, size=int(round(size * _ui)), weight=weight)
        except tk.TclError:
            pass
    try:
        tkfont.nametofont("TkFixedFont").configure(size=int(round(10 * _ui)))
    except tk.TclError:
        pass

    c = COLORS
    root.configure(background=c["bg"])
    root.option_add("*Font", "TkDefaultFont")
    root.option_add("*TCombobox*Listbox.font", "TkDefaultFont")
    root.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
    root.option_add("*Menu.activeBackground", c["select"])
    root.option_add("*Menu.activeForeground", c["text"])
    wide_popdowns(root)

    s = ttk.Style(root)
    s.theme_use("clam")
    p = px(PAD)
    s.configure(".", background=c["bg"], foreground=c["text"], bordercolor=c["border"],
                lightcolor=c["bg"], darkcolor=c["border"], troughcolor=c["bar"],
                focuscolor=c["accent"], selectbackground=c["accent"], selectforeground=c["accent_text"],
                fieldbackground=c["panel"], font="TkDefaultFont", insertcolor=c["text"])
    s.map(".", foreground=[("disabled", c["faint"])])
    s.configure("TFrame", background=c["bg"])
    s.configure("Bar.TFrame", background=c["bar"])
    s.configure("TLabel", background=c["bg"], foreground=c["text"])
    s.configure("Bar.TLabel", background=c["bar"])
    s.configure("Card.TLabel", background=c["panel"])
    s.configure("Muted.TLabel", foreground=c["muted"])
    s.configure("Title.TLabel", font="TkHeadingFont")
    s.configure("Error.TLabel", foreground=c["error"])
    s.configure("Tight.TLabel", padding=0)     # W15 round 6: a word beside a small control (start, n, Direction by) takes its own width
    s.configure("Compact.TCombobox", padding=(4, 0))   # W15 round 6: a picker under a one-line label inside two text lines' height
    s.configure("Status.TLabel", background=c["bar"], padding=(p, p // 2))
    # a secondary button is outlined (one pixel of the border colour, a fill on hover), so that on a
    # card's white it still reads as a button and a disabled one is told from a label (main's walk8)
    s.configure("TButton", padding=(p + 2, p // 2), background=c["panel"], relief="solid", borderwidth=1,
                bordercolor=c["button_border"], lightcolor=c["panel"], darkcolor=c["panel"])
    s.map("TButton", background=[("disabled", c["panel"]), ("pressed", c["select"]), ("active", c["header"])],
          bordercolor=[("disabled", c["border"]), ("active", c["muted"])],
          lightcolor=[("active", c["header"]), ("pressed", c["select"])],
          darkcolor=[("active", c["header"]), ("pressed", c["select"])])
    s.configure("Accent.TButton", background=c["accent"], foreground=c["accent_text"],
                lightcolor=c["accent"], darkcolor=c["accent_hover"], bordercolor=c["accent_hover"])
    s.map("Accent.TButton", background=[("disabled", c["border"]), ("pressed", c["accent_hover"]),
                                        ("active", c["accent_hover"])],
          foreground=[("disabled", c["panel"])])
    s.configure("Small.TButton", padding=(p // 2, 1))
    # D-48: the context bar's Rows control, as high as a combobox, its words at the left; a condition in use is
    # said in the accent colour, one that keeps no row in the error colour
    s.configure("Rows.TButton", padding=(p // 2, p // 4), anchor="w")
    s.configure("RowsOn.TButton", padding=(p // 2, p // 4), anchor="w", foreground=c["accent"])
    s.configure("RowsNone.TButton", padding=(p // 2, p // 4), anchor="w", foreground=c["error"])
    s.configure("Link.TButton", padding=(2, 0), background=c["bar"], foreground=c["accent"],
                relief="flat", borderwidth=0, lightcolor=c["bar"], darkcolor=c["bar"], bordercolor=c["bar"])
    s.map("Link.TButton", background=[("active", c["bar"]), ("pressed", c["bar"])],
          foreground=[("active", c["accent_hover"])])
    s.configure("Seg.TButton", padding=(p, p // 4), background=c["panel"])
    s.configure("SegOn.TButton", padding=(p, p // 4), background=c["accent"], foreground=c["accent_text"],
                lightcolor=c["accent"], darkcolor=c["accent_hover"])
    s.map("SegOn.TButton", background=[("active", c["accent_hover"]), ("pressed", c["accent_hover"])])
    s.configure("TEntry", padding=(p // 2, p // 4))
    s.configure("TCombobox", padding=(p // 2, p // 4), arrowsize=px(12))
    s.map("TCombobox", fieldbackground=[("readonly", c["panel"]), ("disabled", c["bg"])],
          foreground=[("disabled", c["faint"])])
    s.configure("TNotebook", background=c["bg"], borderwidth=0, tabmargins=(p, p // 2, p, 0))
    s.configure("TNotebook.Tab", padding=(p * 2, p // 2 + 1), background=c["bar"], foreground=c["muted"],
                lightcolor=c["bar"], bordercolor=c["border"])
    s.map("TNotebook.Tab", background=[("selected", c["panel"])], foreground=[("selected", c["text"])],
          lightcolor=[("selected", c["panel"])])
    s.configure("Treeview", background=c["panel"], fieldbackground=c["panel"],
                rowheight=tkfont.nametofont("TkDefaultFont").metrics("linespace") + px(6))
    s.map("Treeview", background=[("selected", c["select"])], foreground=[("selected", c["select_text"])])
    s.configure("Treeview.Heading", background=c["header"], relief="flat", padding=(p // 2, p // 4))
    # clam draws its indicators at a fixed 10 pixels: grow them with the display scale (125 %)
    for kind in ("TCheckbutton", "TRadiobutton"):
        s.configure(kind, background=c["bg"], indicatorsize=px(13), indicatormargin=(px(1), px(1), px(5), px(1)),
                    indicatorbackground=c["panel"], indicatorforeground=c["accent"], upperbordercolor=c["border"],
                    lowerbordercolor=c["border"])
        s.map(kind, indicatorbackground=[("disabled", c["bg"]), ("pressed", c["select"])])
    s.configure("Horizontal.TProgressbar", troughcolor=c["bar"], background=c["accent"],
                lightcolor=c["accent"], darkcolor=c["accent"], bordercolor=c["border"], thickness=px(8))
    s.configure("TPanedwindow", background=c["bg"])
    s.configure("Sash", sashthickness=px(6), gripcount=0, background=c["bg"])
    s.configure("Toast.TFrame", background=c["toast"])
    s.configure("Toast.TLabel", background=c["toast"], foreground=c["toast_text"])
    s.configure("Toast.TButton", background=c["toast"], foreground="#93c5fd", relief="flat",
                borderwidth=0, lightcolor=c["toast"], darkcolor=c["toast"], bordercolor=c["toast"],
                padding=(p // 2, 0))
    s.map("Toast.TButton", background=[("active", c["toast"]), ("pressed", c["toast"])])
    # Card (D-24): the white section; its children take the twins below through the option database
    s.configure("Card.TFrame", background=c["panel"], relief="solid", borderwidth=1, bordercolor=c["border"],
                lightcolor=c["border"], darkcolor=c["border"])
    s.configure("CardBody.TFrame", background=c["panel"], borderwidth=0, relief="flat")
    s.configure("CardMuted.TLabel", background=c["panel"], foreground=c["muted"])
    s.configure("CardError.TLabel", background=c["panel"], foreground=c["error"])
    s.configure("CardTitle.TLabel", background=c["panel"], font="TkHeadingFont")
    for kind in ("TCheckbutton", "TRadiobutton"):
        s.configure("Card." + kind, background=c["panel"])
        s.map("Card." + kind, background=[("active", c["panel"])])
    for cls, style in (("TFrame", "CardBody.TFrame"), ("TLabel", "Card.TLabel"),
                       ("TCheckbutton", "Card.TCheckbutton"), ("TRadiobutton", "Card.TRadiobutton")):
        root.option_add("*Card*%s.style" % cls, style)
    s.configure("Popover.TFrame", background=c["panel"], relief="solid", borderwidth=1)
    s.configure("Popover.TLabel", background=c["panel"])
    s.configure("PopoverMuted.TLabel", background=c["panel"], foreground=c["muted"])
    s.configure("PopoverError.TLabel", background=c["panel"], foreground=c["error"])
    return COLORS
