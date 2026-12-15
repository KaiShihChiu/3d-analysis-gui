---
name: lessons-builder-ui-widget-subclass-and-close
description: Use when you subclass a tk or ttk widget, bind a Tk callback, hide or reuse a canvas image item, build a tab that reads the store, or write the code that closes a window or cancels its timers.
---

# widget-subclass-and-close

A widget subclass shares its namespace with tkinter, Tk calls a callback with arguments of its own and swallows what it raises, a canvas item keeps naming a photo after Python let it go, a tab is built before the project is open, and a window's close runs through Tk timers the Python wrapper does not own. Each of these fails away from the line that caused it, and most of them pass every test.

## Do first

- Name a subclass's attributes and test hook after their purpose (`_buttons`, `page_state`), never `_options`, `state`, `_w`, `_name`, `tk`, `children`, `master`; then `scripts/shadow_scan.py`.
- Every bound callback is `lambda e=None: ...`; an App test asserts `app.errors` empty, a bare-root test reads stderr.
- A canvas image slot gets `image=""` when hidden, and its new image before it is shown.
- A tab that reads the store or project at build does it through `app.when_ready`.
- In a handler that calls a table's `select`, set the state the handler compares first; keep a row in view with `see`, never `select`.
- Close: cancel afters through Tcl, every step in its own try, `root.destroy` last.

## Rules

### Never name a widget-subclass attribute or test hook after a tkinter internal

tkinter keeps its own state in plain attributes and methods of the widget (`_options` in ttk, `state()` on ttk widgets, `_w`, `_name`, `tk`, `children`, `master`). Give your attributes and methods names tkinter cannot use; a widget's test hook is `page_state`, a tab's `test_state`.

Why: a ttk subclass with `self._options` and another with `self.state` broke tkinter's own methods, and the error came from inside tkinter, not from the line that set them. In W3-ui-tabs-c the test hook `PredictPage.state` on a ttk.Frame subclass shadowed ttk's `state()`; the shadow scan caught it before the check.

Example: `semlab/ui/widgets/predict.py` `PredictPage.page_state()`; `semlab/ui/widgets/segmented.py` keeps its options as `self._buttons` and `self._value`. `python docs/crew/roles/builder-ui/skills/widget-subclass-and-close/scripts/shadow_scan.py` reports `Picker sets attribute _options` for a subclass that stores `self._options`.

Lessons: L-9, L-113

### Give every bound Tk callback e=None and read the test's stderr for callback errors

Tk passes an event to a `bind` or `tag_bind` callback, and some paths call the same function with none. Write every bound lambda and handler with a default event argument (`lambda e=None: ...`, `def _on_x(self, e=None)`). An exception inside a Tk callback does not stop the test. Since E-215 the App's root sends it to `App._on_tk_error`, which records "Tk callback <name>: <traceback>" in `App.errors`, writes "semlab: Exception in Tkinter callback" to stderr and shows "Internal error (...)" in the status. A test on an App can therefore assert that `app.errors` is empty. A root made without the App (`background_root` in a widget test) has no such hook, so read that test's stderr for "Exception in Tkinter callback" before calling a run clean.

Why: a `tag_bind` lambda on the Experiments Summary link took a required event argument and raised `TypeError` in a Tk callback. `App.errors` did not record it then, so the tests passed and only the img1 run's log named it. After the hook was added, check1 of W3-ui-tabs-f caught "Tk callback ?: TypeError: <lambda>() missing 1 required positional argument: 'e'", and the name now gives the wrapped function's file and line.

Example: `semlab/ui/tabs/experiments.py` binds the "ref_link" tag with `lambda e=None: self.act_use_reference()` and `lambda e=None: t.configure(cursor="hand2")`; `semlab/ui/app.py` sets `root.report_callback_exception = self._on_tk_error`; tests/ui/test_app.py `test_an_exception_in_a_tk_callback_is_recorded` raises in a binding and in an `after` and reads both back. For a widget test, `grep -n "Exception in Tkinter callback" <scratch>/check.log`.

Lessons: L-148

### Blank a hidden canvas image item before its photo can be freed, and paint a slot before showing it

Tk re-reads an image item's `-image` on any `itemconfigure`, also one that only hides it. When a slot of a virtual grid goes hidden, set `image=""` in the same call, so the PhotoImage can be dropped from the cache; when a slot is reused, give it its new image before setting it to normal, so the owner never sees the old one.

Why: the Images tab's ThumbGrid keeps the photos on screen plus 160 recent; hiding a slot whose PhotoImage had been dropped raised "image doesn't exist".

Example: `semlab/ui/widgets/thumbgrid.py` `_release_row`: `self.canvas.itemconfigure(img, image="", state="hidden")`; LargeGridTest holds the photos at most 184 (20 on screen plus 160) and canvas items at most 98 over 20,000 names.

Lessons: L-139

### Run a tab's reads of the store at build through app.when_ready

Tabs are built before `_after_first_paint` opens the project and its experiment store. A tab whose build reads the store, the workspace or the project registers that read with `self.app.when_ready(...)`, which calls it at once when the App is ready and otherwise after the project opens. Test it by closing and reopening the App and reading the list back.

Why: the Experiments tab reloaded in its constructor, read no store, and listed nothing after the App was reopened.

Example: `semlab/ui/tabs/experiments.py` `self.app.when_ready(self.act_reload)`; the same in `models.py`, `images.py` and `registry.py` (`self.reload`); tests/ui/test_experiments.py test 7 reopens the App with 2,000 runs and reads the notes back.

Lessons: L-130

### Set the state a handler compares before calling select from inside it, and keep a row in view with see, never select

`VirtualTable.select` fires the table's on_select. When a tab's action selects a row and on_select leads back to that action, set the state the handler compares (the selected name) before `select`, and let the click handler return when nothing changed. Code that only keeps a row in view (after a resize, after a note line appears) calls `VirtualTable.see(row)`, which scrolls and leaves the selection and on_select alone; `select` is for a selection the owner asked for.

Why: in W3-ui-models `act_select` of the Models tab called `list_table.select`, whose on_select called `act_select` again: infinite recursion on the first test run. In W3-ui-train-facts two after-idle `select()` calls that kept the Predict page's row in view under its note lines re-ran the click and re-selected each other: the CPU stayed busy and a test hung.

Example: `semlab/ui/tabs/models.py` `act_select` sets `self.sel_name = name` ("before select(): its on_select comes back here otherwise") and then calls `self.list_table.select([...])`; `_list_clicked` returns when the row's name equals `self.sel_name`. `semlab/ui/widgets/virtualtable.py` `see(row)` ("a re-select would run the page's click again"), and `_layout` keeps the cursor row in view when the table loses lines.

Lessons: L-122, L-219

### Cancel pending afters at the Tcl level and run each close step in its own try

Before `destroy`, cancel every scheduled `after` of the interpreter through Tcl, because Tk's own timers (a ttk progressbar's) carry a Tcl list as their script, which `after_cancel` cannot take. Run each close step in its own try and log what failed.

Why: `after_cancel` raised `TypeError` on the progressbar's timer, `close()` stopped before `destroy()`, and the process hung; qa saw 3 of 14 early closes hang with no stderr (E-24) until this was fixed.

Example: `semlab/ui/app.py` `_cancel_pending_afters` loops over `tcl.splitlist(tcl.call("after", "info"))` and calls `after cancel` on each; `close` ends with `[..., self._cancel_pending_afters, self.root.destroy, tkthread.release]`, each in a try. tests/ui/test_tabs.py `CloseEarlyTest` covers a close right after mapping.

Lessons: L-13

## Before hand-back

- `python docs/crew/roles/builder-ui/skills/widget-subclass-and-close/scripts/shadow_scan.py` prints OK.
- The check's log has no "Exception in Tkinter callback" line, and every new `bind` / `tag_bind` callback takes `e=None`.
- A new tab that reads the store is tested across a close and reopen of the App.
- A new selection handler is exercised by a test that selects through the action and through a click once each.
- A new window or dialog closes through guarded steps; a test closes it early (within 0.5 s of mapping) and the process exits.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/shadow_scan.py`: the scan named in Before hand-back.
