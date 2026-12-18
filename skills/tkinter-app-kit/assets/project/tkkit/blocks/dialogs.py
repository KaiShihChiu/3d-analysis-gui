"""A dialog that is made, shown and then moved to its place is seen jumping from the corner of the
screen; one that takes its size from its content can be larger than the screen and lose its buttons
under the task bar; one that waits in a modal loop stops every test and every unattended run that
opens it. One service makes every dialog of an application.

    dialogs = Dialogs(root)                              # the shell keeps one
    folder = dialogs.ask_directory("Choose the data folder")
    if dialogs.confirm("Delete", "Delete 3 files?"):
        ...

    def build(dialog):                                   # fills dialog.body
        ttk.Label(dialog.body, text="...").grid()
        dialog.add_buttons([("Apply", "apply"), ("Close", None)], default="apply")

    dialog = dialogs.open("Settings", build=build, size=(480, 320), on_close=self.settings_closed)
    answer = dialog.wait()                               # modal use; or leave it and use on_close

- Sized and placed before it is seen: `dialog_geometry` gives the whole "WxH+X+Y" before the
  window exists; the window is made, withdrawn at once, made transient, given the geometry and
  only then shown, with no `update` in between. It is centred on its parent, wholly inside the
  screen and never larger than it.
- A dialog of a background window is a background window (`tkkit.runtime.background.follow`).
- In test mode (the root is a background window, or `test_mode=True`) no native dialog is ever
  opened: every `ask_...` returns the answer a test queued with `answer_next(kind, answer)` (or
  the `answer` it was given) and is listed in `calls`, and `wait()` returns at once. A test drives
  a dialog made by `open()` through the `Dialog` object.
- The shell keeps the service as `shell.dialogs` (a tab: `self.dialogs`) and closes every open
  dialog when it closes. A tab never calls tkinter.messagebox or filedialog itself.

Variants: native (the system's file and message dialogs, real windows) and test (answers only).
"""
import re
import tkinter as tk
from tkinter import ttk

from tkkit import theme
from tkkit.runtime import background

SCREEN_MARGIN = (8, 32, 8, 48)      # px at 96 dpi kept free at the screen's left, top, right and
                                    # bottom: a window frame, a title bar, a task bar
_GEOMETRY = re.compile(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$")

__all__ = ["dialog_geometry", "parent_box", "screen_box", "Dialog", "Dialogs"]


def dialog_geometry(parent_box, size, screen_box):
    """The "WxH+X+Y" of a dialog of `size` (w, h) centred on `parent_box`, wholly inside
    `screen_box` and never larger than it. Boxes are (x, y, w, h) in screen pixels; a screen box
    may start at a negative place (a second screen at the left). Pure: no Tk call."""
    px, py, pw, ph = [int(v) for v in parent_box]
    sx, sy, sw, sh = [int(v) for v in screen_box]
    sw, sh = max(1, sw), max(1, sh)
    w = max(1, min(int(size[0]), sw))
    h = max(1, min(int(size[1]), sh))
    x = px + (pw - w) // 2
    y = py + (ph - h) // 2
    x = max(sx, min(x, sx + sw - w))
    y = max(sy, min(y, sy + sh - h))
    return "%dx%d+%d+%d" % (w, h, x, y)


def screen_box(widget):
    """(x, y, w, h) of the room a dialog may use: every screen together (the virtual screen),
    less `SCREEN_MARGIN`."""
    try:
        x, y = int(widget.winfo_vrootx()), int(widget.winfo_vrooty())
        w, h = int(widget.winfo_vrootwidth()), int(widget.winfo_vrootheight())
    except (tk.TclError, ValueError):
        x = y = w = h = 0
    if w <= 1 or h <= 1:
        x, y, w, h = 0, 0, int(widget.winfo_screenwidth()), int(widget.winfo_screenheight())
    left, top, right, bottom = [theme.P(m) for m in SCREEN_MARGIN]
    if w > 2 * (left + right) and h > 2 * (top + bottom):
        x, y, w, h = x + left, y + top, w - left - right, h - top - bottom
    return (x, y, w, h)


def parent_box(widget):
    """(x, y, w, h) on the screen of the window a widget stands in; the screen's own box while
    that window has no size yet (the dialog is then centred on the screen)."""
    top = widget.winfo_toplevel()
    w, h = int(top.winfo_width()), int(top.winfo_height())
    if w <= 1 or h <= 1:
        return screen_box(widget)
    return (int(top.winfo_rootx()), int(top.winfo_rooty()), w, h)


class Dialog(object):
    """One dialog window made by `Dialogs.open`: `body` to fill, a button row at the bottom right.

    Guarantee: its size and place are computed before the window exists and set while it is
    withdrawn, so it is never seen anywhere else or in another size; under a background window it
    is a background window; `close` calls `on_close(result)` exactly once and may be called again;
    after `close` no timer and no command of the dialog is left in Tk.

    Variants: "modal" (takes the input of the application while it is up), "modeless".
    """

    VARIANTS = ("modal", "modeless")

    def __init__(self, service, title, build=None, size=None, modal=True, on_close=None):
        root = service.root
        size = size or (theme.SIZE["dialog_w"], theme.SIZE["dialog_h"])
        want = (theme.P(size[0]), theme.P(size[1]))
        # the whole geometry first: nothing of the window exists yet
        geometry = dialog_geometry(parent_box(root), want, screen_box(root))
        w, h, x, y = [int(v) for v in _GEOMETRY.match(geometry).groups()]
        self.service = service
        self.title = title
        self.variant = "modal" if modal else "modeless"
        self.on_close = on_close
        self.result = None
        self.closed = False
        self.size = (w, h)
        self.position = (x, y)
        self.buttons = []
        self._default = None
        self._has_input = False

        top = self.top = self._new_window(root)
        top.withdraw()                                   # at once: it is not seen before it is placed
        top.title(title)
        dims = "%dx%d" % (w, h)
        if service.test_mode and not background.in_background(root):
            background.make_background(top, dims)        # a test dialog of a real window: still unseen
            top.transient(root.winfo_toplevel())
            self.background = True
        else:
            self.background = bool(background.follow(top, root, dims))   # transient while withdrawn
        if not self.background:
            top.geometry(geometry)                       # placed while withdrawn
        top.protocol("WM_DELETE_WINDOW", self.cancel)
        top.bind("<Escape>", self._on_escape, add="+")
        top.bind("<Return>", self._on_return, add="+")

        frame = ttk.Frame(top, padding=theme.S("l"))
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.body = ttk.Frame(frame)
        self.body.grid(row=0, column=0, sticky="nsew")
        # the buttons' room is there from the start, as high as a button really is: buttons added
        # after the dialog is up change no height
        probe = ttk.Button(frame, text="X")
        button_h = int(probe.winfo_reqheight())
        probe.destroy()
        self.button_row = ttk.Frame(frame, height=button_h)
        self.button_row.grid(row=1, column=0, sticky="ew", pady=(theme.S("m"), 0))
        if build is not None:
            try:
                build(self)
            except Exception:
                self.closed = True               # a dialog that could not be built leaves no window
                top.destroy()
                raise
        if not self.background and not self.closed:
            top.deiconify()                              # complete, sized and placed: shown once
            if modal:
                self._take_input()

    @staticmethod
    def _new_window(root):
        return tk.Toplevel(root)

    def _take_input(self, event=None):
        """Modal: the dialog takes the application's input, once. A window that is not viewable
        yet refuses; it is asked again when it is mapped (no `update` to wait for that). The
        keyboard goes to the widget `build` gave it to, else to the dialog."""
        if self.closed or self._has_input:
            return
        if event is not None and event.widget is not self.top:
            return                               # a child's <Map> arrives at the window's binding too
        try:
            self.top.grab_set()
        except tk.TclError:
            if event is None:
                self.top.bind("<Map>", self._take_input, add="+")
            return
        self._has_input = True
        try:
            (self.top.focus_lastfor() or self.top).focus_set()
        except (tk.TclError, KeyError):
            pass

    def add_buttons(self, buttons, default=None):
        """Buttons at the bottom right, in the order given: `(text, result)` pairs; a press closes
        the dialog with that result. `default` (a result or a text) names the button Return
        presses; it is drawn as the accent button. Returns the buttons."""
        made = []
        for text, result in buttons:
            is_default = default is not None and (result == default or text == default)
            b = ttk.Button(self.button_row, text=text, width=-8, takefocus=1,
                           style="Accent.TButton" if is_default else "TButton",
                           command=lambda r=result: self.close(r))
            if is_default and self._default is None:
                self._default = b
            made.append(b)
        for b in reversed(made):
            b.pack(side="right", padx=(theme.S("s"), 0))
        self.buttons.extend(made)
        return made

    def press(self, text):
        """What a click on the button named `text` does (a test drives the dialog with it)."""
        for b in self.buttons:
            if str(b.cget("text")) == text:
                b.invoke()
                return
        raise KeyError("the dialog has no button %r" % (text,))

    def _on_escape(self, event=None):
        self.cancel()
        return "break"

    def _on_return(self, event=None):
        if self._default is not None and not self.closed:
            self._default.invoke()
            return "break"
        return None

    def cancel(self):
        """Close without a result: what Escape and the window's close button do."""
        self.close(None)

    def close(self, result=None):
        """Close the dialog with `result`: `on_close(result)` is called once, then the window is
        destroyed. A second call does nothing."""
        if self.closed:
            return
        self.closed = True
        self.result = result
        try:
            if self.on_close is not None:
                self.on_close(result)
        finally:
            try:
                self.top.grab_release()
            except tk.TclError:
                pass
            try:
                self.top.destroy()
            except tk.TclError:              # its master went first
                pass
            self.service._forget(self)

    def wait(self):
        """Wait until the dialog is closed and return its result. In test mode and in the
        background it returns at once (nobody could answer): close the dialog from the test."""
        if not (self.closed or self.background or self.service.test_mode):
            self.service.root.wait_window(self.top)
        return self.result

    def test_state(self):
        """{"title", "size" (w, h in pixels), "position" (x, y on the screen), "background",
        "closed", "result", "variant", "buttons" (texts, left to right), "default"}."""
        texts = [str(b.cget("text")) for b in self.buttons] if not self.closed else []
        default = str(self._default.cget("text")) if (self._default is not None and not self.closed) else None
        return {"title": self.title, "size": self.size, "position": self.position,
                "background": self.background, "closed": self.closed, "result": self.result,
                "variant": self.variant, "buttons": texts, "default": default}


class Dialogs(object):
    """Every dialog of an application: the system's file and message dialogs, and windows of its own.

    Guarantee: in test mode no native dialog and no modal wait ever happens: each ask returns its
    `answer` and appends `(kind, title, answer)` to `calls`; a window made by `open()` is sized and
    placed before it is shown, and is a background window when its root is one.

    Variants: native (`test_mode` False), test (`test_mode` True, or None under a background root).
    """

    VARIANTS = ("native", "test")

    def __init__(self, root, test_mode=None):
        self.root = root
        self.test_mode = background.in_background(root) if test_mode is None else bool(test_mode)
        self.calls = []            # (kind, title, answer) of every ask made in test mode
        self.opened = []           # every Dialog made by open(), in order
        self.open_dialogs = []     # those not closed yet
        self._queued = {}          # kind -> the answers `answer_next` queued

    def answer_next(self, kind, answer):
        """For a test or a walk: the next ask of `kind` ("confirm", "ask_directory",
        "ask_open_file", "ask_open_files", "ask_save_file", "ask_string") returns `answer`,
        whatever the caller passed. The code under test calls `dialogs.confirm(...)` as it always
        does; the test says beforehand what the user will answer. Several calls queue up."""
        self._queued.setdefault(kind, []).append(answer)

    def _answer(self, kind, title, answer, shape=None):
        queued = self._queued.get(kind)
        if queued:
            answer = queued.pop(0)
        if shape is not None:
            answer = shape(answer)
        self.calls.append((kind, title, answer))
        return answer

    def _file_dialog(self, name, **options):
        from tkinter import filedialog
        options = dict((k, v) for k, v in options.items() if v)
        options["parent"] = self.root
        return getattr(filedialog, name)(**options)

    # ------------------------------------------------------------------ the system's dialogs

    def ask_directory(self, title="Choose a folder", answer=None):
        """A folder's path, or None when the user cancels."""
        if self.test_mode:
            return self._answer("ask_directory", title, answer)
        return self._file_dialog("askdirectory", title=title) or None

    def ask_open_file(self, title="Open a file", filetypes=(), answer=None):
        """One existing file's path, or None. `filetypes`: (label, pattern) pairs."""
        if self.test_mode:
            return self._answer("ask_open_file", title, answer)
        return self._file_dialog("askopenfilename", title=title, filetypes=list(filetypes)) or None

    def ask_open_files(self, title="Open files", filetypes=(), answer=None):
        """The paths of the files chosen, as a list ([] when the user cancels)."""
        if self.test_mode:
            return self._answer("ask_open_files", title, answer, lambda a: list(a) if a else [])
        return list(self._file_dialog("askopenfilenames", title=title, filetypes=list(filetypes)) or ())

    def ask_save_file(self, title="Save as", default_name="", filetypes=(), answer=None):
        """A path to write to, or None."""
        if self.test_mode:
            return self._answer("ask_save_file", title, answer)
        return self._file_dialog("asksaveasfilename", title=title, initialfile=default_name,
                                 filetypes=list(filetypes)) or None

    def confirm(self, title, text, answer=None):
        """Yes or no: True or False. In test mode True unless `answer` (or the answer queued with
        `answer_next("confirm", False)`) is False."""
        if self.test_mode:
            return self._answer("confirm", title, answer, lambda a: a is not False)
        from tkinter import messagebox
        return bool(messagebox.askyesno(title, text, parent=self.root))

    def info(self, title, text):
        """A message with an OK button."""
        if self.test_mode:
            self._answer("info", title, None)
            return
        from tkinter import messagebox
        messagebox.showinfo(title, text, parent=self.root)

    def ask_string(self, title, prompt, initial="", answer=None):
        """A line of text, or None when the user cancels."""
        if self.test_mode:
            return self._answer("ask_string", title, answer)
        got = {}

        def build(dialog):
            body = dialog.body
            body.columnconfigure(0, weight=1)
            ttk.Label(body, text=prompt, justify="left",
                      wraplength=dialog.size[0] - 2 * theme.S("l")).grid(row=0, column=0, sticky="w")
            var = tk.StringVar(master=dialog.top, value=initial)
            entry = ttk.Entry(body, textvariable=var)
            entry.grid(row=1, column=0, sticky="ew", pady=(theme.S("m"), 0))
            entry.select_range(0, "end")
            entry.focus_set()
            got["read"] = var.get
            dialog.add_buttons([("OK", True), ("Cancel", None)], default="OK")

        def closed(result):
            got["text"] = got["read"]() if result else None

        dialog = self.open(title, build=build, size=(theme.SIZE["dialog_w"], theme.SIZE["dialog_h"] // 2),
                           on_close=closed)
        dialog.wait()
        return got.get("text")

    # ------------------------------------------------------------------ windows of its own

    def open(self, title, build=None, size=None, modal=True, on_close=None):
        """Open a dialog window and return its `Dialog`. `build(dialog)` fills `dialog.body` (and
        calls `dialog.add_buttons`) before the window is shown; `size` is (w, h) in pixels at
        96 dpi (the theme's dialog size when None); `on_close(result)` is called once when it
        closes. Modal use: `result = dialogs.open(...).wait()`."""
        dialog = Dialog(self, title, build=build, size=size, modal=modal, on_close=on_close)
        self.opened.append(dialog)
        if not dialog.closed:
            self.open_dialogs.append(dialog)
        return dialog

    def _forget(self, dialog):
        if dialog in self.open_dialogs:
            self.open_dialogs.remove(dialog)

    def close_all(self):
        """Close every dialog still open, each without a result (the application is closing)."""
        for dialog in list(self.open_dialogs):
            dialog.close(None)

    def test_state(self):
        """{"test_mode", "calls" (how many asks were answered), "last" (the last one or None),
        "open" (titles of the dialogs still open)}."""
        return {"test_mode": self.test_mode, "calls": len(self.calls),
                "last": self.calls[-1] if self.calls else None,
                "open": [d.title for d in self.open_dialogs]}
