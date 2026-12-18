"""Sizes written as numbers inside widgets drift apart, ignore the display's dpi and cannot be
checked. Every length, font and colour of the kit is a token of this module, scaled by one factor.

    from tkkit import theme
    from tkkit.theme import P, COLOR, FONT, SPACE

    theme.enable_dpi_awareness()        # before tk.Tk()
    root = tk.Tk()
    theme.init(root)                    # reads the dpi, makes the named fonts and the ttk styles
    ttk.Label(parent, text="Name", font=FONT["bold"]).grid(padx=P(SPACE["m"]))

Lengths are written in pixels at 96 dpi and pass through `P` (or `S` for a spacing token), so a
window at 125 % is the same window, larger. Fonts are named fonts in points; `init` sets Tk's own
scaling from the same factor, so text follows.

The module imports without tkinter and works without `init` (scale 1.0, estimated text metrics), so
charts and tests can read tokens headless.

ttk styles made by `init` (names a widget may be given):
    Frames   TFrame  Bar.TFrame  Panel.TFrame  Card.TFrame  CardBody.TFrame  Toast.TFrame
             Popover.TFrame  NoticeInfo.TFrame  NoticeOk.TFrame  NoticeWarn.TFrame  NoticeError.TFrame
    Labels   TLabel  Muted.TLabel  Title.TLabel  Ok.TLabel  Warn.TLabel  Error.TLabel  Busy.TLabel
             Bar.TLabel  BarMuted.TLabel  BarOk.TLabel  BarWarn.TLabel  BarError.TLabel
             Card.TLabel  CardMuted.TLabel  CardTitle.TLabel  CardOk.TLabel  CardWarn.TLabel
             CardError.TLabel  CardBusy.TLabel  Toast.TLabel  Popover.TLabel  PopoverMuted.TLabel
             PopoverError.TLabel  NoticeInfo.TLabel  NoticeOk.TLabel  NoticeWarn.TLabel
             NoticeError.TLabel
    Buttons  TButton  Accent.TButton  Small.TButton  Link.TButton  CardLink.TButton  Seg.TButton
             SegOn.TButton  Toast.TButton  Notice.TButton
    Others   TEntry  TCombobox  TNotebook  Treeview  TCheckbutton  TRadiobutton  Card.TCheckbutton
             Card.TRadiobutton  Horizontal.TProgressbar  TPanedwindow  TScrollbar

`label_style(kind, on)` gives the label style for a message kind on a surface, so a widget never
spells a style name from a kind by hand.
"""
import sys

__all__ = ["init", "P", "S", "FONT", "COLOR", "SPACE", "SIZE", "ROW_H", "CONTROL_H", "scale",
           "enable_dpi_awareness", "forget", "font", "measure", "line_h", "char_w", "row_h", "control_h",
           "kind_color", "label_style", "frame_style", "surface_of", "initialised", "KINDS",
           "TK_FONTS", "TEXT_ON", "MIN_CONTRAST", "contrast"]

# ---------------------------------------------------------------------------------------- tokens

SPACE = {"xs": 2, "s": 4, "m": 8, "l": 12, "xl": 16}     # px at 96 dpi
ROW_H = 24            # a table or list row, px at 96 dpi (the least: see row_h())
CONTROL_H = 28        # one line of controls (entry, combobox, button), px at 96 dpi (the least)

# lengths that are not spacings, px at 96 dpi; a widget reads them by name
SIZE = {
    "border": 1,              # a card's outline
    "card_pad": 8,            # inside a card, on all four sides
    "card_gap": 8,            # between two cards
    "sash": 6,                # a splitter's sash
    "scrollbar": 14,          # the room always reserved for a scrollbar
    "progress_w": 120,        # the job indicator's bar
    "progress_h": 8,          # a progress bar's thickness
    "indicator": 13,          # a check or radio box
    "arrow": 12,              # a combobox arrow
    "cell_pad": 6,            # left and right of a table cell's text
    "tip_dx": 12,             # a tooltip's offset from the pointer
    "tip_dy": 16,
    "tip_w": 480,             # a tooltip wraps at this width
    "popover_w": 320,         # the job list
    "min_window_w": 900,
    "min_window_h": 600,
    "label_chrome": 2,        # what a ttk label keeps around its text on each side (not scaled)
    "busy_line": 3,           # the thin line a card without a title line shows while it works
    "dialog_w": 480,
    "dialog_h": 320,
    "fold_h": 640,            # REAL pixels, never scaled: a tab lower than this is "short"
    "step_dot": 24,           # the circle of a step in a StepBar
    "step_link": 20,          # the connector between two steps
    "step_label_chars": 14,   # the least room (mean characters) a step's label has
    "image_w": 480,           # an ImageView's picture area (px at 96 dpi): what it asks for
    "image_h": 320,
    "strip": 56,              # the thickness of an ImageView's profile strip
    "marker": 4,              # the radius of an overlay point of an ImageView
    "overlay_w": 2,           # the width of an overlay line or rectangle
    "readout_chars": 38,      # an ImageView's pointer read-out
    "batch_state_chars": 14,  # a BatchTable's state column: the longest state word
}

# family None: the platform's sans (Segoe UI on Windows) or fixed font
FONT_SPEC = {
    "body": (None, 10, "normal"),
    "small": (None, 9, "normal"),
    "bold": (None, 10, "bold"),
    "title": (None, 12, "bold"),
    "mono": ("mono", 10, "normal"),
}
# the named fonts `init` makes; the names are valid `font=` values of any widget of that root
FONT = {"body": "TkkitBody", "small": "TkkitSmall", "bold": "TkkitBold", "title": "TkkitTitle",
        "mono": "TkkitMono"}
# Tk's own named fonts -> the token each is given, so a widget made without a font option matches
TK_FONTS = {"TkDefaultFont": "body", "TkTextFont": "body", "TkMenuFont": "body", "TkIconFont": "body",
            "TkHeadingFont": "bold", "TkCaptionFont": "bold", "TkSmallCaptionFont": "small",
            "TkTooltipFont": "small", "TkFixedFont": "mono"}

# Every colour a text is drawn in reaches a contrast of 4.5 : 1 on every ground it is used on
# (TEXT_ON below names the pairs; tests/kit/test_widgets_theme.py computes them). Change a colour
# only together with that test.
COLOR = {
    "bg": "#f3f4f6",            # the window
    "panel": "#ffffff",         # a card, a table, a chart
    "bar": "#e9ebef",           # the context bar and the status bar
    "border": "#cfd4dc",
    "button_border": "#a9b1bd",
    "text": "#1f2328",
    "muted": "#606773",         # secondary text a user reads: counts, hints, captions (4.58 on select)
    "faint": "#9ca3af",         # 2.5 : 1, for nothing a user must read: the text of a disabled
                                # control and the placeholder lying in an empty field. Never a hint,
                                # a count or a caption: those are "muted"
    "accent": "#2460e4",        # also the colour of links and of busy words (4.55 on a bar)
    "accent_hover": "#1d4ed8",
    "accent_text": "#ffffff",
    "ok": "#067647",
    "warn": "#b04508",
    "error": "#b42318",
    "select": "#dbe7fd",
    "select_text": "#0b1220",
    "stripe": "#f7f8fa",
    "header": "#eef0f3",
    "toast": "#1f2937",
    "toast_text": "#f9fafb",
    "toast_link": "#93c5fd",
    "info_bg": "#eef4ff",       # the tinted grounds of a notice
    "ok_bg": "#ecfdf3",
    "warn_bg": "#fff6e5",
    "error_bg": "#fef3f2",
}

# text colour -> the grounds it is drawn on (a selected or striped table row shows muted and state
# texts; a link stands on a bar; a table says "busy" in its header)
_GROUNDS = ("panel", "bg", "bar", "header", "select", "stripe")
TEXT_ON = {
    "text": _GROUNDS + ("info_bg",),
    "muted": _GROUNDS,
    "ok": _GROUNDS + ("ok_bg",),
    "warn": _GROUNDS + ("warn_bg",),
    "error": _GROUNDS + ("error_bg",),
    "accent": ("panel", "bg", "bar", "header"),
    "accent_hover": ("panel", "bg", "bar"),
    "accent_text": ("accent", "accent_hover"),
    "select_text": ("select",),
    "toast_text": ("toast",),
    "toast_link": ("toast",),
}
MIN_CONTRAST = 4.5


def contrast(color_a, color_b):
    """The WCAG contrast ratio of two "#rrggbb" colours (1.0 to 21.0)."""
    def luminance(color):
        h = color.lstrip("#")
        parts = []
        for i in (0, 2, 4):
            v = int(h[i:i + 2], 16) / 255.0
            parts.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    la, lb = luminance(color_a), luminance(color_b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


KINDS = ("info", "ok", "warn", "error", "muted", "busy")
_KIND_COLOR = {"info": "text", "ok": "ok", "warn": "warn", "error": "error", "muted": "muted",
               "busy": "accent"}
_KIND_STYLE = {"info": "", "ok": "Ok", "warn": "Warn", "error": "Error", "muted": "Muted",
               "busy": "Busy"}

_scale = 1.0
_root = None          # the root `init` was last called on
_fonts = {}           # key -> tkinter.font.Font of that root
_metrics = {}         # (key, what) or (key, text) -> pixels


# --------------------------------------------------------------------------------------- lengths

def scale():
    """The current factor: 1.0 at 96 dpi, 1.25 at 120."""
    return _scale


def P(px):
    """A length written in pixels at 96 dpi, in pixels at the current scale (an int)."""
    return int(round(px * _scale))


def S(name):
    """A spacing token (`SPACE[name]`) in pixels at the current scale."""
    return int(round(SPACE[name] * _scale))


def initialised(root=None):
    """Whether `init` ran on a root that still exists (with `root`: on that root)."""
    return _alive() and (root is None or root is _root)


def _alive():
    if _root is None:
        return False
    try:
        return bool(_root.winfo_exists())
    except Exception:  # noqa: BLE001 - the interpreter is gone
        return False


def forget(root=None):
    """Drop the fonts and the root `init` kept, after that window was destroyed (whatever root when
    none is named), so nothing of a closed window stays referenced here. The scale stays."""
    global _root, _fonts
    if root is None or root is _root:
        _root, _fonts = None, {}
        _metrics.clear()


def enable_dpi_awareness():
    """Ask Windows for real pixels instead of a blurred bitmap stretch. Call before making the root;
    does nothing elsewhere and never raises."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:  # noqa: BLE001 - an older Windows
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass


# ----------------------------------------------------------------------------------------- fonts

def font(name="body"):
    """The tkinter Font object behind `FONT[name]` (for measuring); None before `init`."""
    return _fonts.get(name) if _alive() else None


def _estimate_px(name):
    size = FONT_SPEC[name][1]
    return size * _scale * 96.0 / 72.0


def measure(text, font_name="body"):
    """The width of `text` in pixels in a named font. Remembered per text (a Tcl call each time
    would wait for the GIL while a job runs); an estimate before `init`."""
    key = (font_name, text)
    w = _metrics.get(key)             # looked up first: a remembered width costs no Tcl call at all
    if w is not None:
        return w
    f = font(font_name)
    if f is None:
        return int(round(len(text) * _estimate_px(font_name) * 0.52))
    if len(_metrics) > 20000:
        _metrics.clear()
    w = _metrics[key] = int(f.measure(text))
    return w


def line_h(font_name="body"):
    """The height of one line of text in a named font, in pixels."""
    key = (font_name, "\0line")
    h = _metrics.get(key)
    if h is not None:
        return h
    f = font(font_name)
    if f is None:
        return int(round(_estimate_px(font_name) * 1.33))
    h = _metrics[key] = int(f.metrics("linespace"))
    return h


def char_w(font_name="body"):
    """The mean width of a character of a named font (a float): what `width_chars` is counted in."""
    return max(1.0, measure("abcdefghijklmnopqrstuvwxyz0123456789", font_name) / 36.0)


def row_h():
    """The height of a table or list row: `ROW_H`, or more when the font needs it."""
    return max(P(ROW_H), line_h("body") + 2 * S("s"))


def control_h():
    """The height reserved for one line of controls: `CONTROL_H`, or more when the font needs it
    (a button asks its text line, its padding, its focus ring and its border)."""
    return max(P(CONTROL_H), line_h("body") + 2 * S("s") + 2 * S("xs") + 2 * P(SIZE["border"]))


def kind_color(kind):
    """The colour of a message kind: info, ok, warn, error, muted, busy."""
    return COLOR[_KIND_COLOR.get(kind, "text")]


def label_style(kind="info", on="bg"):
    """The ttk label style of a message kind on a surface: on="bg" (the window), "panel" (a card),
    "bar" (context and status bar). label_style("error", "panel") -> "CardError.TLabel"."""
    k = _KIND_STYLE.get(kind, "")
    if on == "panel":
        return "Card%s.TLabel" % k if k else "Card.TLabel"
    if on == "bar":
        k = "" if k == "Busy" else k
        return "Bar%s.TLabel" % k if k else "Bar.TLabel"
    return "%s.TLabel" % k if k else "TLabel"


def frame_style(on="bg"):
    """The ttk frame style of a surface: "bg" -> TFrame, "panel" -> CardBody.TFrame, "bar" ->
    Bar.TFrame."""
    return {"panel": "CardBody.TFrame", "bar": "Bar.TFrame"}.get(on, "TFrame")


def surface_of(widget):
    """The surface a widget stands on, read from its ancestors: "panel" inside a card or a white
    frame, "bar" inside a bar, else "bg". A module made with on=None asks this, so the same module
    is white in a card and grey on the window without being told."""
    w = widget
    while w is not None:
        try:
            if w.winfo_class() == "Card":
                return "panel"
            style = str(w.cget("style"))
        except Exception:  # noqa: BLE001 - a tk widget, or one without a style option
            style = ""
        if style.startswith("Bar"):
            return "bar"
        if style in ("Panel.TFrame", "CardBody.TFrame", "Card.TFrame", "Popover.TFrame"):
            return "panel"
        w = getattr(w, "master", None)
    return "bg"


def _make_fonts(root):
    import tkinter as tk
    from tkinter import font as tkfont
    if sys.platform == "win32":
        sans, mono = "Segoe UI", "Consolas"
    else:
        sans = tkfont.Font(root=root, name="TkDefaultFont", exists=True).actual("family")
        mono = tkfont.Font(root=root, name="TkFixedFont", exists=True).actual("family")
    made = {}
    for key, name in FONT.items():
        family, size, weight = FONT_SPEC[key]
        family = mono if family == "mono" else (family or sans)
        try:
            f = tkfont.Font(root=root, name=name, exists=True)
            f.configure(family=family, size=size, weight=weight)
        except tk.TclError:
            f = tkfont.Font(root=root, name=name, family=family, size=size, weight=weight)
            # the Font object that made a named font deletes it when it is collected: a second
            # init() on the same root would take the fonts from under every widget
            f.delete_font = False
        made[key] = f
    # Tk's own named fonts follow, so a widget made without a font option matches
    for tkname, key in sorted(TK_FONTS.items()):
        family, size, weight = FONT_SPEC[key]
        family = mono if family == "mono" else (family or sans)
        try:
            tkfont.Font(root=root, name=tkname, exists=True).configure(family=family, size=size,
                                                                       weight=weight)
        except tk.TclError:
            pass
    return made


# ------------------------------------------------------------------------------------------ init

def init(root, scale=None):
    """Set the scale (from the display's dpi, or the factor given), Tk's scaling, the named fonts
    and every ttk style on `root`. Returns the scale. Calling it again (another root, another
    factor) restyles; widgets built afterwards take the new lengths through `P`."""
    global _scale, _root, _fonts
    from tkinter import ttk
    if scale is None:
        dpi = float(root.winfo_fpixels("1i"))
        scale = max(1.0, dpi / 96.0)
    _scale = float(scale)
    root.tk.call("tk", "scaling", _scale * 96.0 / 72.0)
    _metrics.clear()
    _fonts = _make_fonts(root)
    _root = root

    c = COLOR
    body, bold = FONT["body"], FONT["bold"]
    root.configure(background=c["bg"])
    # tk (not ttk) widgets take the body font; a ttk widget that wants another font is given it as
    # a widget option, because this option outranks a style's font
    root.option_add("*Font", body)
    root.option_add("*TCombobox*Listbox.font", body)
    root.option_add("*TCombobox*Listbox.selectBackground", c["accent"])
    root.option_add("*TCombobox*Listbox.selectForeground", c["accent_text"])
    root.option_add("*Menu.activeBackground", c["select"])
    root.option_add("*Menu.activeForeground", c["text"])

    s = ttk.Style(root)
    s.theme_use("clam")
    xs, sm, m = S("xs"), S("s"), S("m")
    s.configure(".", background=c["bg"], foreground=c["text"], bordercolor=c["border"],
                lightcolor=c["bg"], darkcolor=c["border"], troughcolor=c["bar"],
                focuscolor=c["accent"], selectbackground=c["accent"],
                selectforeground=c["accent_text"], fieldbackground=c["panel"], font=body,
                insertcolor=c["text"])
    s.map(".", foreground=[("disabled", c["faint"])])

    # frames
    s.configure("TFrame", background=c["bg"])
    s.configure("Bar.TFrame", background=c["bar"])
    s.configure("Panel.TFrame", background=c["panel"])
    s.configure("Card.TFrame", background=c["panel"], relief="solid", borderwidth=P(SIZE["border"]),
                bordercolor=c["border"], lightcolor=c["border"], darkcolor=c["border"])
    s.configure("CardBody.TFrame", background=c["panel"], borderwidth=0, relief="flat")
    s.configure("Toast.TFrame", background=c["toast"])
    s.configure("Popover.TFrame", background=c["panel"], relief="solid", borderwidth=P(SIZE["border"]))

    # labels: on the window, on a bar, on a card
    s.configure("TLabel", background=c["bg"], foreground=c["text"])
    s.configure("Title.TLabel", background=c["bg"], font=bold)
    s.configure("Bar.TLabel", background=c["bar"])
    s.configure("Card.TLabel", background=c["panel"])
    s.configure("CardTitle.TLabel", background=c["panel"], font=bold)
    for kind in ("ok", "warn", "error", "muted", "busy"):
        col, name = kind_color(kind), _KIND_STYLE[kind]
        s.configure("%s.TLabel" % name, background=c["bg"], foreground=col)
        s.configure("Card%s.TLabel" % name, background=c["panel"], foreground=col)
        if kind != "busy":
            s.configure("Bar%s.TLabel" % name, background=c["bar"], foreground=col)
    s.configure("Toast.TLabel", background=c["toast"], foreground=c["toast_text"])
    s.configure("Popover.TLabel", background=c["panel"])
    s.configure("PopoverMuted.TLabel", background=c["panel"], foreground=c["muted"])
    s.configure("PopoverError.TLabel", background=c["panel"], foreground=c["error"])
    for kind, name in (("info", "Info"), ("ok", "Ok"), ("warn", "Warn"), ("error", "Error")):
        ground = c["%s_bg" % kind]
        s.configure("Notice%s.TFrame" % name, background=ground)
        s.configure("Notice%s.TLabel" % name, background=ground, foreground=kind_color(kind))

    # buttons: a secondary button is outlined, so that on a card's white it still reads as a
    # button and a disabled one is told from a label
    s.configure("TButton", padding=(m + xs, sm), background=c["panel"], relief="solid",
                borderwidth=P(SIZE["border"]), bordercolor=c["button_border"], lightcolor=c["panel"],
                darkcolor=c["panel"])
    s.map("TButton",
          background=[("disabled", c["panel"]), ("pressed", c["select"]), ("active", c["header"])],
          bordercolor=[("disabled", c["border"]), ("active", c["muted"])],
          lightcolor=[("active", c["header"]), ("pressed", c["select"])],
          darkcolor=[("active", c["header"]), ("pressed", c["select"])])
    s.configure("Accent.TButton", background=c["accent"], foreground=c["accent_text"],
                lightcolor=c["accent"], darkcolor=c["accent_hover"], bordercolor=c["accent_hover"])
    s.map("Accent.TButton",
          background=[("disabled", c["border"]), ("pressed", c["accent_hover"]),
                      ("active", c["accent_hover"])],
          foreground=[("disabled", c["panel"])])
    s.configure("Small.TButton", padding=(sm, xs // 2))
    for name, ground in (("Link.TButton", c["bar"]), ("CardLink.TButton", c["panel"])):
        s.configure(name, padding=(xs, 0), background=ground, foreground=c["accent"], relief="flat",
                    borderwidth=0, lightcolor=ground, darkcolor=ground, bordercolor=ground)
        s.map(name, background=[("active", ground), ("pressed", ground)],
              foreground=[("disabled", c["faint"]), ("active", c["accent_hover"])])
    s.configure("Notice.TButton", padding=(sm, 0))
    s.configure("Seg.TButton", padding=(m, xs), background=c["panel"])
    s.configure("SegOn.TButton", padding=(m, xs), background=c["accent"], foreground=c["accent_text"],
                lightcolor=c["accent"], darkcolor=c["accent_hover"], bordercolor=c["accent_hover"])
    s.map("SegOn.TButton", background=[("active", c["accent_hover"]), ("pressed", c["accent_hover"])],
          foreground=[("disabled", c["panel"])])
    s.configure("Toast.TButton", background=c["toast"], foreground=c["toast_link"], relief="flat",
                borderwidth=0, lightcolor=c["toast"], darkcolor=c["toast"], bordercolor=c["toast"],
                padding=(sm, 0))
    s.map("Toast.TButton", background=[("active", c["toast"]), ("pressed", c["toast"])])

    # fields
    s.configure("TEntry", padding=(sm, xs))
    s.configure("TCombobox", padding=(sm, xs), arrowsize=P(SIZE["arrow"]))
    s.map("TCombobox", fieldbackground=[("readonly", c["panel"]), ("disabled", c["bg"])],
          foreground=[("disabled", c["faint"])])
    # the indicators of the clam theme have a fixed size: they grow with the scale
    ind = P(SIZE["indicator"])
    for kind in ("TCheckbutton", "TRadiobutton"):
        s.configure(kind, background=c["bg"], indicatorsize=ind,
                    indicatormargin=(xs // 2, xs // 2, sm, xs // 2), indicatorbackground=c["panel"],
                    indicatorforeground=c["accent"], upperbordercolor=c["border"],
                    lowerbordercolor=c["border"])
        s.map(kind, indicatorbackground=[("disabled", c["bg"]), ("pressed", c["select"])])
        s.configure("Card." + kind, background=c["panel"])
        s.map("Card." + kind, background=[("active", c["panel"])])

    # the tab strip, lists, bars
    s.configure("TNotebook", background=c["bg"], borderwidth=0, tabmargins=(m, sm, m, 0))
    s.configure("TNotebook.Tab", padding=(2 * m, sm + xs // 2), background=c["bar"],
                foreground=c["muted"], lightcolor=c["bar"], bordercolor=c["border"])
    s.map("TNotebook.Tab", background=[("selected", c["panel"])],
          foreground=[("selected", c["text"])], lightcolor=[("selected", c["panel"])])
    s.configure("Treeview", background=c["panel"], fieldbackground=c["panel"], rowheight=row_h())
    s.map("Treeview", background=[("selected", c["select"])],
          foreground=[("selected", c["select_text"])])
    s.configure("Treeview.Heading", background=c["header"], relief="flat", padding=(sm, xs),
                font=bold)
    s.configure("Horizontal.TProgressbar", troughcolor=c["bar"], background=c["accent"],
                lightcolor=c["accent"], darkcolor=c["accent"], bordercolor=c["border"],
                thickness=P(SIZE["progress_h"]))
    s.configure("TPanedwindow", background=c["bg"])
    s.configure("Sash", sashthickness=P(SIZE["sash"]), gripcount=0, background=c["bg"])
    s.configure("TScrollbar", arrowsize=P(SIZE["scrollbar"]), troughcolor=c["bg"],
                background=c["bar"], bordercolor=c["border"])

    # a ttk Frame, Label, Checkbutton or Radiobutton made anywhere under a widget of Tk class
    # "Card" is white without being told
    for cls, style in (("TFrame", "CardBody.TFrame"), ("TLabel", "Card.TLabel"),
                       ("TCheckbutton", "Card.TCheckbutton"),
                       ("TRadiobutton", "Card.TRadiobutton")):
        root.option_add("*Card*%s.style" % cls, style)
    return _scale
