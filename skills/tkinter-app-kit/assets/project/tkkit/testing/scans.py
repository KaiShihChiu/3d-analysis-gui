"""Some defects are in the code before they are on the screen: a `grid_remove` that will shift a
panel, a `time.sleep` on the Tk thread, a test that will put a window in front of somebody. A test
finds them only in the state it happens to drive; a scan of the source finds each line, every run.

    findings = scan_tree(root, product=["myapp", "tkkit"], tests=["tests"], support=["tools"])
    for f in findings:
        print(format_finding(f))        # myapp/ui/tabs/data.py:41: [layout-insert] ...: the line

A finding is (file, line, rule, text, message): the file relative to the project, the line number,
the rule's name, the line's text and what is wrong. One line is silenced by a comment on it, or
alone on the line above, that names the rule and gives a reason:

    self.detail.grid_remove()    # tkkit: allow layout-insert - the dialog is rebuilt as a whole

Rules of product code (`kind="product"`):
    mainloop       `mainloop()` outside the entry point (a function `main`/`run`, `__main__`)
    update         `widget.update()`: re-enters the event loop inside a callback, reorders events
    sleep          `time.sleep` in a module that imports tkinter: the Tk thread waits
    literal-px     a literal pixel number or font size where a token of the theme belongs
    literal-color  a literal colour where a token of the theme belongs: "#rgb"/"#rrggbb" or a Tk
                   colour name given to a colour option (background, fg, fill, outline, ...,
                   also inside `style.configure`/`style.map` values and `widget["bg"] = ...`), and
                   a hex colour written anywhere else in product code
    layout-insert `grid_remove`/`grid_forget`/`pack_forget` outside a Slot (the layout moves), or
                   `fit_columns()` called from a fill path (columns are sized once)
    canvas-text    `create_text` in code that exposes no `layout()` or `test_state()` to check it
    shadow         a tk/ttk subclass that sets an attribute or method named after a tkinter internal
    no-tk          tkinter imported in a layer that must work without a display
    font-family    a named font ("TkDefaultFont") given as a family: Tk falls back to another face
    measure        `font.measure(...)` outside the theme's cache: a Tcl call per text in a draw path
Rules of tests (`kind="test"`):
    test-window    `Tk()` or `Toplevel()` made outside the harness (it would be visible)
    test-focus     `deiconify`, `lift`, `focus_force`, `grab_set`, `-topmost`
    test-mainloop  `mainloop()` in a test (it never returns by itself)
    test-grab      a screen grab (`ImageGrab`, `pyautogui`, `mss`) instead of `capture`
    test-clipboard reading the clipboard of the person at the machine
    budget-last    a budget check that is not the last statement of its test, or stands in a loop
Rules of every file (also `kind="support"`: tools, checks, test support):
    syntax         does not parse as Python 3.8 UTF-8
    import         imports a third-party package that is not allowed
    main-guard     a window, a process pool or `main()` started at module level outside
                   `if __name__ == "__main__":` (each spawned worker would start it again)
    kill-pattern   processes killed by a name or a command-line pattern, not by a pid it started

Where tokens are defined, their literals are not findings: files named `theme.py`, `style.py` or
`tokens.py` for sizes and colours, `palette.py` for colours, and the product modules the caller
names with `token_modules=` ("myapp/ui/look.py" or "myapp.ui.look") for both.

Standard library only; no window is opened and nothing of the project is imported.
"""
import ast
import importlib.util
import os
import re
import sys
from collections import namedtuple

Finding = namedtuple("Finding", "file line rule text message")

RULES = {
    "mainloop": ("product", "mainloop() outside the entry point"),
    "update": ("product", "update() re-enters the event loop; use after() or update_idletasks()"),
    "sleep": ("product", "time.sleep in a module that imports tkinter: the Tk thread waits"),
    "literal-px": ("product", "a literal size where a token of the theme belongs"),
    "literal-color": ("product", "a literal colour where a token of the theme belongs"),
    "layout-insert": ("product", "geometry that changes with the data"),
    "canvas-text": ("product", "canvas text drawn outside a chart's layout"),
    "shadow": ("product", "a tkinter internal is shadowed"),
    "no-tk": ("product", "tkinter imported in a layer that must work without a display"),
    "font-family": ("product", "a named font given as a family"),
    "measure": ("product", "font.measure outside the theme's cache"),
    "test-window": ("test", "a window made outside the harness"),
    "test-focus": ("test", "a focus or stacking call"),
    "test-mainloop": ("test", "mainloop() in a test"),
    "test-grab": ("test", "a screen grab instead of capture"),
    "test-clipboard": ("test", "reads the clipboard"),
    "budget-last": ("test", "a budget check that is not the last statement of its test"),
    "syntax": ("all", "does not parse as Python 3.8"),
    "import": ("all", "a third-party import that is not allowed"),
    "main-guard": ("all", "a window or a process pool started at module level without a main guard"),
    "kill-pattern": ("all", "kills processes by a name or a pattern"),
}

ALLOW = re.compile(r"#\s*tkkit:\s*allow\s+([\w,\- ]+?)\s+-\s+\S")
DEFAULT_ALLOWED_IMPORTS = ("numpy", "PIL")
TOKEN_FILES = ("theme.py", "style.py", "tokens.py")       # where the numbers are allowed to live
COLOR_FILES = TOKEN_FILES + ("palette.py",)               # ... and the colours
ENTRY_FUNCTIONS = ("main", "_main", "run", "run_app")

# An option that takes a colour: bg, fg, fill, outline, and every name that ends in background,
# foreground, color or colour, fill or outline (activebackground, troughcolor, disabledfill, ...).
COLOR_OPTION = re.compile(r"^(bg|fg)$|(background|foreground|colou?r|fill|outline)$", re.I)
HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}){1,4}$")       # #rgb, #rrggbb, #rrrgggbbb, #rrrrggggbbbb
COLOR_MESSAGE = "a literal colour where a token of the theme belongs"
# The colour names Tk knows, lower case and without blanks, digits and the "grey" spelling
# ("Dodger Blue 3" and "grey50" are read as dodgerblue and gray).
COLOR_NAMES = frozenset("""
    aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet
    brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan
    darkblue darkcyan darkgoldenrod darkgray darkgreen darkkhaki darkmagenta darkolivegreen
    darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray
    darkturquoise darkviolet deeppink deepskyblue dimgray dodgerblue firebrick floralwhite
    forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow honeydew
    hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue
    lightcoral lightcyan lightgoldenrod lightgoldenrodyellow lightgray lightgreen lightpink
    lightsalmon lightseagreen lightskyblue lightslateblue lightslategray lightsteelblue
    lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid
    mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise
    mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy navyblue oldlace
    olive olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred
    papayawhip peachpuff peru pink plum powderblue purple red rosybrown royalblue saddlebrown
    salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray snow
    springgreen steelblue tan teal thistle tomato turquoise violet violetred wheat white
    whitesmoke yellow yellowgreen""".split())

PX_KEYWORDS = ("padx", "pady", "ipadx", "ipady", "wraplength", "minsize", "padding", "borderwidth",
               "bd", "highlightthickness", "sashwidth", "rowheight", "minwidth")
SIZED_CALLS = ("Frame", "LabelFrame", "Labelframe", "Canvas", "PanedWindow", "Panedwindow",
               "Toplevel", "place", "place_configure", "create_window", "column")
FORGET_CALLS = ("grid_remove", "grid_forget", "pack_forget")
FILL_NAME = re.compile(r"^_?(fill|load|populate|refresh|reload|update|set_rows|set_data|set_items|"
                       r"show_rows|add_rows?|insert|append|extend|on_data|on_done|on_result|on_rows)")
FOCUS_CALLS = ("deiconify", "wm_deiconify", "lift", "tkraise", "focus_force", "grab_set",
               "grab_set_global")
GRAB_MODULES = ("pyautogui", "mss", "PIL.ImageGrab", "pyscreenshot")
KILL = re.compile(r"taskkill\s+.*/(FI|IM)\b|\bpkill\b|\bkillall\b|Stop-Process\s+-(Name|ProcessName)\b"
                  r"|wmic\s+process\s+where\s.*\b(delete|terminate)\b", re.I)
NAMED_FONT = re.compile(r"^Tk[A-Z]\w*Font$")
MEASURE_OWNERS = ("theme", "T", "tokens", "style")      # `theme.measure(text, font)` is the cache
MEASURE_NAME = re.compile(r"measure|text_width|text_size", re.I)
GUARDED_CALLS = ("Tk", "mainloop", "ProcessPoolExecutor", "Pool", "Process", "main", "_main")
BUDGET_CALLS = ("check_budget", "check_readings", "not_measured")     # the calls that may skip
TK_INTERNAL = {"_options", "_w", "_name", "_last_child_ids", "_tclCommands", "tk", "master", "children",
               "widgetName", "state", "instate", "configure", "config", "cget", "keys", "destroy",
               "_register", "_bind", "_configure", "_root", "_nametowidget", "_report_exception",
               "_windowingsystem"}
TK_BASES = {"tk", "ttk", "tkinter"}


def is_stdlib(name):
    """Whether a top-level module name belongs to the standard library of this interpreter."""
    known = getattr(sys, "stdlib_module_names", None)
    if known is not None:
        return name in known
    if name in sys.builtin_module_names:
        return True
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError, AttributeError):
        return False
    if spec is None:
        return False
    origin = (spec.origin or "").replace("\\", "/").lower()
    if origin in ("built-in", "frozen"):
        return True
    return "site-packages" not in origin and "dist-packages" not in origin and origin != ""


def _parse(src, path):
    if sys.version_info >= (3, 8):
        return ast.parse(src, filename=path, feature_version=(3, 8))
    return ast.parse(src, filename=path)


def _call_name(node):
    """The last name of what a Call calls: `a.b.c(...)` -> "c", `f(...)` -> "f"."""
    f = node.func
    if isinstance(f, ast.Attribute):
        return f.attr
    if isinstance(f, ast.Name):
        return f.id
    return ""


def _number(node):
    """The value of a literal number node (also a negated one), else None."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        node = node.operand
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
            and not isinstance(node.value, bool):
        return node.value
    return None


def _literal_sizes(node):
    """The literal numbers of 2 or more in a keyword's value: the value itself or the items of a
    tuple or list."""
    items = node.elts if isinstance(node, (ast.Tuple, ast.List)) else [node]
    return [v for v in (_number(i) for i in items) if v is not None and abs(v) >= 2]


def is_color_literal(text):
    """Whether a text is a colour written out: a hex colour, a colour name of Tk ("white",
    "Dodger Blue 3", "grey50") or a system colour ("SystemButtonFace"). The empty text (no fill,
    no outline) is not."""
    if not isinstance(text, str) or not text or len(text) > 40:
        return False
    if HEX_COLOR.match(text):
        return True
    if re.match(r"^[Ss]ystem[A-Z]\w+$", text):
        return True
    name = re.sub(r"\d{1,3}$", "", text.replace(" ", "").lower()).replace("grey", "gray")
    return name in COLOR_NAMES


def _color_literals(node):
    """The string constants of an option's value that are colours written out: the value itself,
    the items of tuples, lists and dicts (as `style.map` takes them) and both arms of a
    conditional. What is read from somewhere (a subscript, a call, a name) is not followed."""
    if isinstance(node, ast.Constant):
        return [node] if is_color_literal(node.value) else []
    found = []
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        parts = node.elts
    elif isinstance(node, ast.Dict):
        parts = node.values
    elif isinstance(node, ast.IfExp):
        parts = [node.body, node.orelse]
    elif isinstance(node, ast.BoolOp):
        parts = node.values
    elif isinstance(node, ast.Starred):
        parts = [node.value]
    else:
        parts = []
    for part in parts:
        if part is not None:
            found += _color_literals(part)
    return found


def is_token_module(path, token_modules=()):
    """Whether the file at `path` (relative to the project) is one the caller named as a place
    where tokens are defined: by its path ("myapp/ui/look.py"), its dotted name ("myapp.ui.look")
    or its file name ("look.py")."""
    rel = path.replace("\\", "/")
    for name in token_modules:
        name = name.replace("\\", "/")
        if not name.endswith(".py"):
            name = name.replace(".", "/") + ".py"
        if rel == name or rel.endswith("/" + name):
            return True
    return False


def _is_main_guard(node):
    t = node.test
    return (isinstance(node, ast.If) and isinstance(t, ast.Compare) and isinstance(t.left, ast.Name)
            and t.left.id == "__name__")


class _Scan(ast.NodeVisitor):
    def __init__(self, kind, path, imports_tk, token_module=False):
        self.kind, self.path, self.imports_tk = kind, path, imports_tk
        self.base = os.path.basename(path)
        self.sizes_here = token_module or self.base in TOKEN_FILES      # literals are at home here
        self.colors_here = token_module or self.base in COLOR_FILES
        self.colors_said = set()        # id of the constants already reported with their option
        self.found = []                 # (line, rule, message)
        self.classes, self.functions, self.main_guard = [], [], 0
        self.tk_names = set()           # names imported from tkinter: `from tkinter import Frame`

    def add(self, node, rule, message):
        self.found.append((getattr(node, "lineno", 1), rule, message))

    # -- structure
    def visit_ClassDef(self, node):
        self.classes.append(node)
        if self.kind == "product":
            self._shadow(node)
        self.generic_visit(node)
        self.classes.pop()

    def visit_FunctionDef(self, node):
        if self.kind == "test" and node.name.startswith("test"):
            self._budget_last(node)
        self.functions.append(node.name)
        self.generic_visit(node)
        self.functions.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self.functions.append("<lambda>")       # its body does not run at import
        self.generic_visit(node)
        self.functions.pop()

    def _budget_last(self, fn):
        """A budget check may skip the test (a miss on a loaded machine is "not shown"): what
        stands after it does not run then, and in a loop the other rounds are lost."""
        def holds(stmt, call):
            return any(n is call for n in ast.walk(stmt))

        def place(body, call):
            """None when the call ends this block, else what is wrong."""
            for i, stmt in enumerate(body):
                if not holds(stmt, call):
                    continue
                if isinstance(stmt, (ast.For, ast.While, ast.AsyncFor)):
                    return "stands in a loop: a skip in one round loses the others"
                if i != len(body) - 1:
                    return "is not the last statement of its test: a skip leaves the lines after it unrun"
                for name in ("body", "orelse", "finalbody"):
                    block = getattr(stmt, name, None)
                    if isinstance(block, list) and any(holds(s, call) for s in block):
                        return place(block, call)
                for handler in getattr(stmt, "handlers", []):
                    if holds(handler, call):
                        return place(handler.body, call)
                return None
            return None
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and _call_name(node) in BUDGET_CALLS:
                wrong = place(fn.body, node)
                if wrong:
                    self.add(node, "budget-last", "%s() %s; put the correctness asserts first"
                             % (_call_name(node), wrong))

    def visit_If(self, node):
        guard = _is_main_guard(node)
        self.main_guard += 1 if guard else 0
        self.generic_visit(node)
        self.main_guard -= 1 if guard else 0

    def visit_ImportFrom(self, node):
        if node.module and node.module.split(".")[0] == "tkinter":
            for a in node.names:
                self.tk_names.add(a.asname or a.name)
        if self.kind == "test" and node.module:
            full = [node.module + "." + a.name for a in node.names] + [node.module]
            if any(m in GRAB_MODULES or m.split(".")[0] in ("pyautogui", "mss") for m in full):
                self.add(node, "test-grab", "a screen grab needs the window on the screen: use "
                                            "tkkit.testing.capture")
        self.generic_visit(node)

    def visit_Import(self, node):
        if self.kind == "test":
            for a in node.names:
                if a.name in GRAB_MODULES or a.name.split(".")[0] in ("pyautogui", "mss"):
                    self.add(node, "test-grab", "a screen grab needs the window on the screen: use "
                                                "tkkit.testing.capture")
        self.generic_visit(node)

    KILL_MESSAGE = ("ends processes by a name or a command-line pattern, which also matches the "
                    "work of others on the machine: end only a pid this code started")

    def visit_Constant(self, node):
        if isinstance(node.value, str) and "\n" not in node.value and KILL.search(node.value):
            self.add(node, "kill-pattern", self.KILL_MESSAGE)
        if (self.kind == "product" and not self.colors_here and id(node) not in self.colors_said
                and isinstance(node.value, str) and HEX_COLOR.match(node.value)):
            self.add(node, "literal-color", "%s: %r" % (COLOR_MESSAGE, node.value))

    def _literal_color(self, option, value):
        """A colour option given a colour written out."""
        if self.kind != "product" or self.colors_here or not option or not COLOR_OPTION.search(option):
            return
        for const in _color_literals(value):
            self.colors_said.add(id(const))
            self.add(const, "literal-color", "%s: %s=%r" % (COLOR_MESSAGE, option, const.value))

    def visit_Assign(self, node):
        for target in node.targets:                 # widget["background"] = "#ffffff"
            if isinstance(target, ast.Subscript):
                key = target.slice
                key = getattr(key, "value", key) if key.__class__.__name__ == "Index" else key
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    self._literal_color(key.value, node.value)
        self.generic_visit(node)

    def _sequence(self, node):
        words = [e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)]
        if len(words) >= 2 and all("\n" not in w for w in words) and KILL.search(" ".join(words)):
            self.add(node, "kill-pattern", self.KILL_MESSAGE)        # ["taskkill", "/IM", name]
        if (self.kind == "product" and isinstance(node, ast.Tuple) and len(node.elts) >= 2
                and isinstance(node.elts[0], ast.Constant) and isinstance(node.elts[0].value, str)
                and NAMED_FONT.match(node.elts[0].value)):
            self.add(node, "font-family", "%r is the name of a font, not a family: Tk finds no such "
                     "family and draws another face; read the family with font.actual(), or "
                     "use the theme's named font as it is" % node.elts[0].value)
        self.generic_visit(node)

    visit_List = _sequence
    visit_Tuple = _sequence

    # -- helpers
    def _class_has(self, *methods):
        if not self.classes:
            return False
        cls = self.classes[-1]
        return any(isinstance(n, ast.FunctionDef) and n.name in methods for n in cls.body)

    def _class_is_chart(self):
        for cls in self.classes:
            for b in cls.bases:
                name = b.attr if isinstance(b, ast.Attribute) else getattr(b, "id", "")
                if name.endswith("Chart"):
                    return True
        return False

    def _in_slot(self):
        return self.base == "slot.py" or any("Slot" in c.name for c in self.classes)

    def _shadow(self, cls):
        widget = False
        for b in cls.bases:
            if isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name) and b.value.id in TK_BASES:
                widget = True
            elif isinstance(b, ast.Name) and b.id in self.tk_names:
                widget = True
        if not widget:
            return
        for node in ast.walk(cls):
            if isinstance(node, ast.FunctionDef) and node in cls.body \
                    and node.name in TK_INTERNAL - {"destroy", "configure", "config"}:
                self.add(node, "shadow", "class %s defines method `%s`, a tkinter internal: rename it"
                         % (cls.name, node.name))
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    if (isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name)
                            and t.value.id == "self" and t.attr in TK_INTERNAL):
                        self.add(node, "shadow", "class %s sets attribute `%s`, a tkinter internal: "
                                                 "rename it" % (cls.name, t.attr))

    # -- calls
    def visit_Call(self, node):
        name = _call_name(node)
        attr = isinstance(node.func, ast.Attribute)
        if name in GUARDED_CALLS and not (self.functions or self.classes or self.main_guard):
            what = {"Tk": "a window", "mainloop": "the event loop", "main": "the program"}.get(
                name, "worker processes")
            self.add(node, "main-guard", "%s() starts %s at module level: a spawned worker imports "
                     "this module again and starts it once more; put it under "
                     "`if __name__ == \"__main__\":`" % (name, what))
        if self.kind == "product":
            self._product_call(node, name, attr)
        elif self.kind == "test":
            self._test_call(node, name, attr)
        self.generic_visit(node)

    def _product_call(self, node, name, attr):
        if attr and name == "mainloop":
            entry = (self.main_guard or self.base == "__main__.py"
                     or any(f in ENTRY_FUNCTIONS for f in self.functions))
            if not entry:
                self.add(node, "mainloop", "mainloop() belongs to the entry point only (main(), "
                                           "__main__): a second loop nests the first")
        if attr and name == "update" and not node.args and not node.keywords:
            self.add(node, "update", "update() runs other callbacks inside this one: use after() "
                                     "or update_idletasks()")
        if self.imports_tk and name == "sleep":
            f = node.func
            if (attr and isinstance(f.value, ast.Name) and f.value.id == "time") or not attr:
                self.add(node, "sleep", "time.sleep in a module of the interface: the Tk thread "
                                        "waits; use after(), or move the work to a job")
        if attr and name in FORGET_CALLS and not self._in_slot():
            self.add(node, "layout-insert", "%s() takes a widget out of the layout and its neighbours "
                                            "move: reserve the room (a Slot) or place an overlay" % name)
        if attr and name == "fit_columns" and self.functions and FILL_NAME.match(self.functions[-1]):
            self.add(node, "layout-insert", "fit_columns() in %s(): columns are sized once, not on "
                                            "each fill" % self.functions[-1])
        if attr and name == "create_text":
            in_plot = any(part in ("plot", "charts") for part in self.path.replace("\\", "/").split("/"))
            if not (in_plot or self._class_is_chart() or self._class_has("layout", "test_state")):
                self.add(node, "canvas-text", "create_text() in code with no layout() or test_state(): "
                                              "nothing can check where the text lies or that it fits")
        if self.imports_tk and not self.sizes_here:
            self._literal_px(node, name)
        for kw in node.keywords:
            self._literal_color(kw.arg, kw.value)
            if kw.arg == "family" and isinstance(kw.value, ast.Constant) \
                    and isinstance(kw.value.value, str) and NAMED_FONT.match(kw.value.value):
                self.add(kw.value, "font-family", "family=%r names a font, not a family: Tk finds no "
                         "such family and draws another face; read it with font.actual(\"family\")"
                         % kw.value.value)
        if attr and name == "measure" and self.base not in TOKEN_FILES:
            owner = node.func.value
            cached = isinstance(owner, ast.Name) and owner.id in MEASURE_OWNERS
            if not cached and not any(MEASURE_NAME.search(f) for f in self.functions):
                self.add(node, "measure", "measure() asks Tk for a text's width each time it runs: "
                                          "in a draw path use the theme's cached measure(text, font)")
        if attr and name == "call" and len(node.args) >= 2 and self.base not in TOKEN_FILES \
                and [getattr(a, "value", None) for a in node.args[:2]] == ["font", "measure"] \
                and not any(MEASURE_NAME.search(f) for f in self.functions):
            self.add(node, "measure", "`font measure` asks Tk for a text's width each time it runs: "
                                      "in a draw path use the theme's cached measure(text, font)")

    def _literal_px(self, node, name):
        for kw in node.keywords:
            if kw.arg is None:
                continue
            if kw.arg in PX_KEYWORDS or (kw.arg in ("width", "height") and name in SIZED_CALLS):
                got = _literal_sizes(kw.value)
                if got:
                    self.add(kw.value, "literal-px", "%s=%s is a number of pixels: write a token "
                             "of the theme through P(...)" % (kw.arg, got[0] if len(got) == 1 else tuple(got)))
            elif kw.arg == "font" and isinstance(kw.value, (ast.Tuple, ast.List)):
                if any(_number(i) is not None for i in kw.value.elts):
                    self.add(kw.value, "literal-px", "a font with a literal size: use a named font "
                                                     "of the theme")
            elif kw.arg == "size" and name == "Font" and _number(kw.value) is not None:
                self.add(kw.value, "literal-px", "a font with a literal size: use a named font of "
                                                 "the theme")

    def _test_call(self, node, name, attr):
        if name == "Tk" and (attr or "Tk" in self.tk_names):
            self.add(node, "test-window", "a Tk root made in a test is visible: use "
                                          "tkkit.testing.harness.make_root")
        if name == "Toplevel" and (attr or "Toplevel" in self.tk_names):
            self.add(node, "test-window", "a Toplevel made in a test is visible: use "
                                          "tkkit.testing.harness.make_toplevel")
        if attr and name in FOCUS_CALLS:
            self.add(node, "test-focus", "%s() in a test shows a window or takes the keyboard from "
                                         "whoever works at the machine" % name)
        if attr and name in ("attributes", "wm_attributes"):
            for a in node.args:
                if isinstance(a, ast.Constant) and a.value == "-topmost":
                    self.add(node, "test-focus", "-topmost in a test puts a window over the work "
                                                 "of whoever is at the machine")
        if attr and name == "mainloop":
            self.add(node, "test-mainloop", "mainloop() never returns by itself: pump with "
                                            "harness.pump or harness.wait_for")
        if attr and name == "clipboard_get":
            self.add(node, "test-clipboard", "reads the clipboard of whoever works at the machine: "
                                             "route copies through a method the test replaces")
        if attr and name == "grab" and isinstance(node.func.value, (ast.Name, ast.Attribute)):
            owner = node.func.value
            if (owner.id if isinstance(owner, ast.Name) else owner.attr) == "ImageGrab":
                self.add(node, "test-grab", "a screen grab needs the window on the screen: use "
                                            "tkkit.testing.capture")


def _imports(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node, a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                yield node, node.module.split(".")[0]


def allowed_rules(line):
    """The rule names an allow comment on this line silences (empty when it has none, or when the
    comment gives no reason)."""
    m = ALLOW.search(line)
    if not m:
        return set()
    return set(n for n in re.split(r"[,\s]+", m.group(1)) if n)


def scan_source(src, path="<source>", kind="product", no_tk=False,
                allowed_imports=DEFAULT_ALLOWED_IMPORTS, local=(), rules=None, token_modules=()):
    """The findings of one file's text. `kind` is "product", "test" or "support"; `no_tk` says the
    file belongs to a layer that must not import tkinter; `local` names the project's own top-level
    packages; `rules` limits the scan to those rule names; `token_modules` names the product
    modules that define tokens (see `is_token_module`), where literal sizes and colours are at
    home. Allow comments are applied."""
    lines = src.splitlines()
    try:
        tree = _parse(src, path)
    except (SyntaxError, ValueError) as e:
        line = getattr(e, "lineno", 1) or 1
        text = lines[line - 1].strip() if 0 < line <= len(lines) else ""
        return [Finding(path, line, "syntax", text, "does not parse as Python 3.8: %s"
                        % (getattr(e, "msg", None) or e))]
    raw = []
    imported = [(node, name) for node, name in _imports(tree)]
    imports_tk = any(name in ("tkinter", "_tkinter") for _, name in imported)
    for node, name in imported:
        if name in ("tkinter", "_tkinter") and no_tk and kind == "product":
            raw.append((node.lineno, "no-tk", "imports tkinter in a layer that must work without "
                                              "a display (it runs in worker processes and is "
                                              "tested without a window)"))
        if name in allowed_imports or name in local or name == "__future__":
            continue
        if not is_stdlib(name):
            raw.append((node.lineno, "import", "imports `%s`: only the standard library and %s are "
                                               "allowed" % (name, ", ".join(sorted(allowed_imports)) or "nothing else")))
    visitor = _Scan(kind, path, imports_tk, is_token_module(path, token_modules))
    visitor.visit(tree)
    raw += visitor.found
    out, seen = [], set()
    for line, rule, message in sorted(raw):
        if rules is not None and rule not in rules:
            continue
        text = lines[line - 1] if 0 < line <= len(lines) else ""
        allow = allowed_rules(text)
        above = lines[line - 2].strip() if line >= 2 else ""
        if above.startswith("#"):
            allow |= allowed_rules(above)
        if rule in allow or (line, rule) in seen:
            continue
        seen.add((line, rule))
        out.append(Finding(path, line, rule, text.strip()[:160], message))
    return out


def scan_file(path, kind="product", root=None, **options):
    """The findings of one file (see `scan_source`); its name is given relative to `root`."""
    rel = path
    if root:
        try:
            rel = os.path.relpath(path, root)
        except ValueError:
            rel = path
    rel = rel.replace("\\", "/")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            src = fh.read()
    except UnicodeDecodeError as e:
        return [Finding(rel, 1, "syntax", "", "is not UTF-8: %s" % e)]
    beside = []                 # a script imports the modules beside it by their bare names
    try:
        for name in os.listdir(os.path.dirname(os.path.abspath(path))):
            beside.append(name[:-3] if name.endswith(".py") else name)
    except OSError:
        pass
    options["local"] = tuple(options.get("local", ())) + tuple(beside)
    return scan_source(src, rel, kind, **options)


def python_files(folder, exclude=()):
    """Every .py file under a folder (or the file itself), sorted, without __pycache__ and without
    the paths in `exclude`."""
    skip = [os.path.normpath(e) for e in exclude]
    if os.path.isfile(folder):
        return [folder] if folder.endswith(".py") else []
    out = []
    for where, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not d.startswith(".")
                         and os.path.normpath(os.path.join(where, d)) not in skip)
        for f in sorted(files):
            p = os.path.join(where, f)
            if f.endswith(".py") and os.path.normpath(p) not in skip:
                out.append(p)
    return out


def scan_tree(root, product=(), tests=(), support=(), no_tk=(),
              allowed_imports=DEFAULT_ALLOWED_IMPORTS, rules=None, token_modules=()):
    """The findings of a project: the folders (relative to `root`) of product code, of tests and of
    support code (tools, checks, test support). A folder listed in `support` or `tests` that lies
    inside a product folder is scanned as what it is listed as. `no_tk` lists product folders that
    must not import tkinter; `token_modules` the product modules that define tokens. Returns
    (findings, number of files scanned)."""
    root = os.path.abspath(root)

    def full(rel):
        return os.path.normpath(os.path.join(root, rel))
    local = set()
    for name in os.listdir(root):
        p = os.path.join(root, name)
        if os.path.isdir(p) and not name.startswith("."):
            local.add(name)
        elif name.endswith(".py"):
            local.add(name[:-3])
    plan = []                           # (path, kind), the most specific listing wins
    seen = {}
    inner = [full(d) for d in list(tests) + list(support)]
    for kind, dirs in (("test", tests), ("support", support), ("product", product)):
        for d in dirs:
            top = full(d)
            if not os.path.exists(top):
                continue
            exclude = [p for p in inner if p != top and p.startswith(top + os.sep)] if kind == "product" else ()
            for path in python_files(top, exclude):
                if path not in seen:
                    seen[path] = kind
                    plan.append((path, kind))
    no_tk_full = [full(d) for d in no_tk]
    findings = []
    for path, kind in sorted(plan):
        in_no_tk = any(path.startswith(n + os.sep) or path == n for n in no_tk_full)
        findings += scan_file(path, kind, root, no_tk=in_no_tk, allowed_imports=tuple(allowed_imports),
                              local=tuple(local), rules=rules, token_modules=tuple(token_modules))
    return findings, len(plan)


def format_finding(f):
    """'file:line: [rule] message: the line'."""
    return "%s:%d: [%s] %s: %s" % (f.file, f.line, f.rule, f.message, f.text)
