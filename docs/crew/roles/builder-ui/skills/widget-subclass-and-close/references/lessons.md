# Lessons behind lessons-builder-ui-widget-subclass-and-close

## L-9 — 2026-12-14 — [crew-builder-ui] I named a ttk subclass attribute `_options` and another `state
- What: [crew-builder-ui] I named a ttk subclass attribute `_options` and another `state`, which broke tkinter's own methods => rule: never name a widget-subclass attribute after a tkinter internal (`_options`, `state`, `_w`, `_name`, `tk`, `children`, `master`).
- Why: tkinter's widget classes keep their own state in plain attributes and methods with these names; shadowing one breaks configure or state() far from the line that did it
- How to apply: prefix a widget subclass's own attributes with the class's purpose (`_sl_options`, `_view_state`), and grep a new subclass for the listed names
- Rule: Never name a widget-subclass attribute after a tkinter internal (_options, state, _w, _name, tk, children, master)
- Source: handoff-rule of run 20261214-204521-b54e61#83552b075f

## L-13 — 2026-12-14 — [crew-builder-ui] `after_cancel` raised `TypeError` on Tk's own progressbar time
- What: [crew-builder-ui] `after_cancel` raised `TypeError` on Tk's own progressbar timer, so `close()` stopped before `destroy()` => rule: cancel pending afters at the Tcl level, and run every step of a close in its own try.
- Why: Tk's own timers (a ttk progressbar's) carry a Tcl list as their script, which `after_cancel` cannot take, and one exception in a close sequence skipped `destroy()` and left the process alive
- How to apply: `semlab/ui/app.py` `_cancel_pending_afters` cancels through `after info` at the Tcl level; each step of `close` sits in its own try, so a later step still runs
- Rule: Cancel pending afters at the Tcl level, and run every step of a close in its own try
- Source: handoff-rule of run 20261214-204521-b54e61#b51c9ff621

## L-113 — 2026-12-15 — [crew-builder-ui] I named a widget's test-hook method `state` on a ttk.Frame sub
- What: [crew-builder-ui] I named a widget's test-hook method `state` on a ttk.Frame subclass; the shadow scan caught it => rule: a widget's test hook is `page_state` / `test_state`, never a ttk method name.
- Why: in W3-ui-tabs-c `PredictPage.state` on a ttk.Frame subclass shadowed ttk's `state()`; the shadow scan caught it before the check and it became `page_state` (run 20261215-021305-91c45e)
- How to apply: name a widget's test hook `page_state` (widgets) or `test_state` (tabs), and run shadow_scan.py after adding a method or attribute to a widget subclass
- Rule: Never name a widget-subclass attribute after a tkinter internal (_options, state, _w, _name, tk, children, master)
- Source: handoff-rule of run 20261215-021305-91c45e#5f679472f9

## L-122 — 2026-12-15 — [crew-builder-ui] In the Models list, `list_table.select` fired on_select, which
- What: [crew-builder-ui] In the Models list, `list_table.select` fired on_select, which called act_select again: infinite recursion on the first test run => rule: set the selection state before calling a table's `select` from inside its own handler, or select without firing.
- Why: in W3-ui-models `act_select` called `list_table.select`, whose `_selection_changed` fired on_select, which called `act_select` again: infinite recursion on the first test run (run 20261215-025647-35ffeb)
- How to apply: inside a table's own handler set the state the handler compares (`self.sel_name = name`) before calling `select`, and let the click handler return when nothing changed (`semlab/ui/tabs/models.py` `_list_clicked`)
- Rule: Set the state a table's handler compares before calling its select from inside that handler
- Source: handoff-rule of run 20261215-025647-35ffeb#b51ac5ce0e

## L-130 — 2026-12-15 — [crew-builder-ui] The Experiments tab, built before the store was open, listed n
- What: [crew-builder-ui] The Experiments tab, built before the store was open, listed nothing after a reopen => rule: a tab that reads the store at build runs its reload through `app.when_ready`.
- Why: the tabs are built before `_after_first_paint` opens the project and its store; an Experiments tab that reloaded in its constructor read no store and listed nothing after the App was closed and reopened (W3-ui-experiments, run 20261215-034331-9bc012; test_experiments test 7 now reopens the App with 2,000 runs)
- How to apply: a tab whose build reads the store, the workspace or the project calls `self.app.when_ready(self.act_reload)` instead of reloading at once (experiments.py, models.py, images.py and registry.py do); a test closes and reopens the App and reads the list back
- Rule: A tab that reads the store or the project at build runs that read through app.when_ready
- Source: handoff-rule of run 20261215-034331-9bc012#7afa8a5594

## L-139 — 2026-12-15 — [crew-builder-ui] The Tk canvas re-reads -image on any itemconfigure, so hiding
- What: [crew-builder-ui] The Tk canvas re-reads -image on any itemconfigure, so hiding a slot whose PhotoImage was dropped raised "image doesn't exist" => rule: a hidden canvas image item gets image="" before its photo can be freed, and a slot is painted before it is shown.
- Why: the Images tab's ThumbGrid keeps at most the photos on screen plus 160 recent; a slot hidden with its old -image still set raised "image doesn't exist" once that PhotoImage was dropped, because Tk re-reads -image on any itemconfigure (W3-ui-tabs-d, run 20261215-045803-5c279a)
- How to apply: when a canvas slot goes hidden, `itemconfigure(img, image="", state="hidden")` in one call (`semlab/ui/widgets/thumbgrid.py` `_release_row`); give a reused slot its new image before setting it to normal
- Rule: Blank a hidden canvas image item (image="") before its PhotoImage can be freed, and paint a slot before it is shown
- Source: handoff-rule of run 20261215-045803-5c279a#40495f9729

## L-148 — 2026-12-15 — [crew-builder-ui] A tag_bind lambda with a required event argument raised TypeEr
- What: [crew-builder-ui] A tag_bind lambda with a required event argument raised TypeError in a Tk callback, which the App's error list did not record => rule: Tk callbacks of tag_bind and widgets take `e=None`, and a test run uses report_callback_exception that names the callback.
- Why: a tag_bind lambda on the Experiments Summary link took a required event argument; Tk reported a TypeError in a callback, which `App.errors` (filled only by job, bus and `_report_error` errors) did not hold, so the test passed and only the log of img1 named it (W3-ui-tabs-e, run 20261215-054934-e2478c)
- How to apply: write every bound lambda as `lambda e=None: ...` (`semlab/ui/tabs/experiments.py` "ref_link" bindings); since E-215 `semlab/ui/app.py` `_on_tk_error` is the root's `report_callback_exception` and records "Tk callback <name>: ..." in `App.errors`, so an App test asserts `app.errors` empty; a test on a bare `background_root` reads its stderr for "Exception in Tkinter callback"
- Rule: Give every Tk callback of tag_bind and widget bindings a default event argument (e=None), and check a test run for Tk callback errors: App.errors on an App, stderr on a bare root
- Source: handoff-rule of run 20261215-054934-e2478c#3873de72be

## L-219 — 2026-12-15 — [crew-builder-ui] Two after-idle `select()` calls that kept a row in view re-ran
- What: [crew-builder-ui] Two after-idle `select()` calls that kept a row in view re-ran the click and looped forever => rule: keep-in-view code scrolls (`see`) and never re-selects.
- Why: the Predict page's two note lines kept the selected row in view with after-idle `select()` calls; each select ran the page's click again, the two re-selected each other, the CPU stayed busy and a test hung (run 20261215-131225-ee8ef1)
- How to apply: keep a row in view with `semlab/ui/widgets/virtualtable.py` `VirtualTable.see(row)`, which scrolls and leaves the selection and on_select alone; call `select` only for a selection the owner asked for
- Rule: Keep a row in view with VirtualTable.see, never with select, which runs the click again
- Source: handoff-rule of run 20261215-131225-ee8ef1#437616ec50

## L-329 — 2026-12-17 — [crew-builder-ui] I overrode `cget` in CutLabel so readers got the whole text, a
- What: [crew-builder-ui] I overrode `cget` in CutLabel so readers got the whole text, and the shadow scan refused it at the end => rule: run the lesson-skill scans right after creating a widget subclass, not only before the check.
- Why: overriding `cget` on the new CutLabel (`semlab/ui/widgets/cutlabel.py`) shadows a tkinter method; the shadow scan in `checks/builder-ui.py` refused it only at the end of the run, after code and tests had been built on the override (run 20261217-005115-5e7748).
- How to apply: right after creating or extending a widget subclass, run the role's lesson-skill scans on it (`docs/crew/roles/builder-ui/skills/widget-subclass-and-close/scripts/shadow_scan.py`, and desktop_scan for a test that builds it); give the whole text its own method (`whole_text`, `shown_text()`) instead of overriding a tkinter one.
- Rule: Never name a widget-subclass attribute after a tkinter internal (_options, state, _w, _name, tk, children, master)
- Source: handoff-rule of run 20261217-005115-5e7748#5dffa81e4a

## L-380 — 2026-12-17 — [crew-builder-ui] I added `self.check_var` (and a combobox) to the Lines page an
- What: [crew-builder-ui] I added `self.check_var` (and a combobox) to the Lines page and the Proof page already had one: my combo got bound to it and overwrote the Proof value => rule: before adding an attribute to a mixin of a page class, grep the whole class (all mixins and the page) for the name.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-222917-06416c#c2c42d1956

## L-381 — 2026-12-17 — [crew-builder-ui] My structure reset redrew the previous site's profiles, and th
- What: [crew-builder-ui] My structure reset redrew the previous site's profiles, and that set the new care area's turn to 90 (QaFindingsTest failed, found by the check, not by my tests) => rule: a reset that runs before the new site is read must not redraw from `self.data`; run the old page's tests (test_placing) after any change to its open path, not only the new tests.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261217-222917-06416c#13694928a9

## L-412 — 2026-12-18 — [crew-builder-ui] ttk `cget("state")` said enabled for a disabled button => rule
- What: [crew-builder-ui] ttk `cget("state")` said enabled for a disabled button => rule: read a ttk button's state with `instate(["disabled"])`.
- Why: - pending
- How to apply: - pending
- Rule: unclaimed
- Source: handoff-rule of run 20261218-085439-04c3a5#1571c7b5f4
