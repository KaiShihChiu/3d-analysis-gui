---
name: lessons-builder-ui-widget-subclass-and-close
description: Use when you subclass a tk or ttk widget, bind a Tk callback, hide or reuse a canvas image item, build a tab that reads the store, or write the code that closes a window or cancels its timers.
---

# widget-subclass-and-close

A widget subclass shares its namespace with tkinter, Tk calls a callback with arguments of its own and swallows what it raises, a canvas item keeps naming a photo after Python let it go, a tab is built before the project is open, and a window's close runs through Tk timers the Python wrapper does not own. Each of these fails away from the line that caused it, and most of them pass every test.

## Do first

- Name a subclass's attributes and test hook after their purpose (`_buttons`, `page_state`), never `_options`, `state`, `cget`, `_w`, `_name`, `tk`, `children`, `master`; run `scripts/shadow_scan.py` on the file at once.
- Every bound callback is `lambda e=None: ...`; an App test asserts `app.errors` empty, a bare-root test reads stderr.
- A canvas image slot gets `image=""` when hidden, and its new image before it is shown.
- A tab that reads the store or project at build does it through `app.when_ready`.
- In a handler that calls a table's `select`, set the state the handler compares first; keep a row in view with `see`, never `select`.
- Close: cancel afters through Tcl, every step in its own try, `root.destroy` last.

## Rules

### Never name or override a widget-subclass attribute, method or test hook after a tkinter internal, and run shadow_scan as soon as the subclass exists

tkinter keeps its own state in plain attributes and methods of the widget (`_options` in ttk, `state()` on ttk widgets, `cget`, `_w`, `_name`, `tk`, `children`, `master`). Give your attributes and methods names tkinter cannot use; a widget's test hook is `page_state`, a tab's `test_state`. To give readers something other than what tkinter holds (a label's whole text when it shows a cut one), add a method of your own rather than overriding a tkinter one. Run `scripts/shadow_scan.py` on the file right after you create or extend the subclass, not only in the check at the end.

Why: a ttk subclass with `self._options` and another with `self.state` broke tkinter's own methods, and the error came from inside tkinter, not from the line that set them. In W3-ui-tabs-c the test hook `PredictPage.state` on a ttk.Frame subclass shadowed ttk's `state()`; the shadow scan caught it before the check. In W7-ui-layout-stable `CutLabel` first overrode `cget` so readers got the whole text; the scan refused it only in the final check, after code and tests had been built on the override.

Example: `semlab/ui/widgets/predict.py` `PredictPage.page_state()`; `semlab/ui/widgets/segmented.py` keeps its options as `self._buttons` and `self._value`; `semlab/ui/widgets/cutlabel.py` `CutLabel` gives the whole text as `whole_text` and the drawn one as `shown_text()`. `python docs/crew/roles/builder-ui/skills/widget-subclass-and-close/scripts/shadow_scan.py semlab/ui/widgets/cutlabel.py` right after writing the class; it reports `Picker sets attribute _options` for a subclass that stores `self._options`.

A name is also taken when a mixin or the page class already holds it: before adding an attribute to a mixin of a page class, grep the whole class (every mixin and the page) for the name.

Why (L-380): `self.check_var` and a combobox were added to the Lines page and the Proof page already had a `check_var`: the new combobox got bound to it and overwrote the Proof value.

Example (L-380): `semlab/ui/tabs/placing.py` `PlacePage(LinesMixin, object)` holds `check_var` (its `check_cb` combobox); `grep -n "check_var" semlab/ui/tabs/placing.py semlab/ui/tabs/placing_lines.py` before any new `*_var` in the mixin.

Lessons: L-9, L-113, L-329, L-380

### A reset that runs before the new data is read must not redraw from the old data; after changing a page's open path run the old page's tests too

A structure reset that runs when a new site or file is opened happens before the new data is read. If it redraws from `self.data`, it draws the previous site and writes its state (a turn, a selection) into the new one. After any change to a page's open path, run the old page's own tests, not only the tests of the new code.

Why: a structure reset redrew the previous site's profiles and that set the new care area's turn to 90; QaFindingsTest failed, found by the check and not by the new tests.

Example: `semlab/ui/tabs/placing.py` `PlacePage` open path; run `tests/ui/test_placing.py` after any change to it, and read `QaFindingsTest` first.

Lessons: L-381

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

### Read a ttk button's state with instate(["disabled"]), never cget("state")

`cget("state")` on a ttk button can say enabled for a button that is disabled, because ttk keeps its state flags apart from the option. Ask the widget: `btn.instate(["disabled"])`.

Why: a test read `cget("state")` and got enabled for a disabled button, so it asserted the wrong thing.

Example: `assert btn.instate(["disabled"])` in a tab test that checks a button is off while a job runs.

Lessons: L-412

## Before hand-back

- `python docs/crew/roles/builder-ui/skills/widget-subclass-and-close/scripts/shadow_scan.py` prints OK.
- The check's log has no "Exception in Tkinter callback" line, and every new `bind` / `tag_bind` callback takes `e=None`.
- A new tab that reads the store is tested across a close and reopen of the App.
- A new selection handler is exercised by a test that selects through the action and through a click once each.
- A new attribute of a mixin was grepped across the whole page class; a changed open path ran the page's old tests.
- A new window or dialog closes through guarded steps; a test closes it early (within 0.5 s of mapping) and the process exits.

## References

- `references/lessons.md`: the full lessons, read when a rule's reason is unclear.
- `scripts/shadow_scan.py`: the scan named in Before hand-back.
