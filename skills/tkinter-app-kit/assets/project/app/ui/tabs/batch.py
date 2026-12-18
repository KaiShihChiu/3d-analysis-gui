# tkkit-example: file
"""Batch: many items run one after another, and what happened to each one is a table.

A BatchPanel fills the tab: a form with the number of items, a readiness line, Run and Cancel with
their progress, and under it a BatchTable. The work here is simulated (`app/ui/jobs/batching.py`): a
seventh of the items is refused, another seventh already holds its output, and a third of the rest
skip some sub-items. It shows what a batch of real files would need:

    - the run is one thread job; Cancel sets an Event, and the items not started come back as
      "cancelled" in the same result, so the table says what was left (a job cancelled through the
      manager would bring nothing);
    - the summary line says every end ("24 items: 15 done, 3 refused, 3 already holds, ...; 8.4 s");
    - a double click on an item opens it (here: says so in the status bar), choosing one shows the
      sub-items it skipped and why;
    - "Run the refused again" runs only those items, and their new ends replace the old rows.

A job brings its result; the tab keeps it and is marked stale; the widgets are touched in `redraw()`,
which runs only while the tab is shown.
"""
import threading

from app.errors import UserError
from app.ui import words
from app.ui.jobs import batching
from app.ui.tabs.common import SessionTab, pad
from tkkit.blocks.stepped import BatchPanel
from tkkit.core.batch import BatchResult

DEFAULT_ITEMS = "24"
PAUSE_S = 0.02                  # the simulated work of one item
HEIGHT_ROWS = 8
DETAIL_ROWS = 4
IDLE, RUNNING, DONE, CANCELLED, FAILED = "idle", "running", "done", "cancelled", "error"


def merged(old, new):
    """`old` with the items of `new` in place of those of the same name (the refused run again)."""
    fresh = dict((it.name, it) for it in new.items)
    return BatchResult([fresh.get(it.name, it) for it in old.items])


class BatchTab(SessionTab):
    name, title = "batch", "Batch"

    def build(self):
        frame = self.frame
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self._run_state = IDLE
        self._result = None
        self._seconds = None
        self._outcome = None                    # ("loaded" | "error" | "empty", text) the panel has yet to show
        self._progress = None                   # (fraction, text) the panel has yet to show
        self._stop = None
        self._hold = None
        self._hold_next = False
        self._fail_next = False
        self._pause = PAUSE_S
        self._repaired = set()
        self._again = False
        self._opened = None
        self.panel = BatchPanel(
            frame, "", fields=[{"key": "items", "label": "Items", "kind": "entry", "value": DEFAULT_ITEMS}],
            variant="detail", jobs=self.shell.jobs, on_run=self._run, on_cancel=self._cancel,
            on_rerun=self._rerun, on_open=self._open, readiness_lines=1, height_rows=HEIGHT_ROWS,
            detail_rows=DETAIL_ROWS, form_options={"on_change": self._changed, "label_chars": 9,
                                                   "control_chars": 14, "message_chars": 1})
        self.panel.grid(row=0, column=0, sticky="nsew", padx=pad(), pady=pad())
        self.panel.set_state("empty", words.EMPTY_BATCH)
        self._show_readiness()

    # ------------------------------------------------------------------ the form

    def _changed(self, key, value):
        if self._run_state != RUNNING:
            self._show_readiness()

    def _show_readiness(self):
        try:
            names = batching.item_names(self.panel.values()["items"])
        except UserError as exc:
            self.panel.set_readiness([("error", words.user_error(exc))])
        else:
            self.panel.set_readiness([("ok", words.batch_ready(len(names)))])

    # ------------------------------------------------------------------ the run

    def _run(self, values):
        try:
            names = batching.item_names(values["items"])
        except UserError as exc:
            self._run_state = FAILED
            self._outcome = ("error", words.user_error(exc))
            self.mark_stale()
            return
        self._repaired = set()
        self._start(names, again=False)

    def _rerun(self, names):
        """"Run the refused again": the person has fixed the files; only those items run."""
        if self._run_state == RUNNING or not names:
            return
        self._repaired |= set(names)
        self.panel.set_state("busy", words.BATCH_RUNNING)
        self._start(list(names), again=True)

    def _start(self, names, again):
        self._run_state = RUNNING
        self._again = again
        self._outcome = self._progress = None
        self._stop = threading.Event()
        self._hold = threading.Event() if self._hold_next else None
        self._hold_next = False
        fail, self._fail_next = self._fail_next, False
        self.panel.set_state("busy", words.BATCH_RUNNING)
        self.submit(batching.simulate, names, self._pause, self._stop, frozenset(self._repaired), self._hold,
                    fail, view="run", name=words.job_batch(len(names), again), on_done=self._done,
                    on_error=self._failed, on_cancel=self._stopped, on_progress=self._progressed)

    def _progressed(self, fraction, text):
        self._progress = (fraction, text)
        if self.visible:
            self.panel.set_progress(fraction, text)

    def _done(self, answer):
        result, seconds = answer
        if self._again and self._result is not None:
            result = merged(self._result, result)
        self._run_state = CANCELLED if result.counts()["cancelled"] else DONE
        self._result, self._seconds = result, seconds
        self._outcome = ("loaded", "")
        self.mark_stale()

    def _failed(self, exc, text):
        self._run_state = FAILED
        if isinstance(exc, UserError):
            message = words.user_error(exc)
        else:
            message = words.failure(exc)
            self.shell.error_log.add(words.job_where(self.key("run")), exc, text)
        self._outcome = ("error", message)
        self.mark_stale()

    def _cancel(self):
        """The Cancel button: the items not started become "cancelled" and the result comes back."""
        self._release()
        if self._stop is not None:
            self._stop.set()

    def _stopped(self):
        """The job was cancelled from outside (the window closes): nothing came back."""
        self._run_state = CANCELLED
        self._outcome = ("empty", words.BATCH_CANCELLED)
        self.mark_stale()

    def _release(self):
        if self._hold is not None:
            self._hold.set()

    def _open(self, item):
        """A double click on an item: an application opens the item's file; this one says so."""
        self._opened = item.name
        self.status(words.batch_opened(item.name, item.state))

    # ------------------------------------------------------------------ drawing

    def redraw(self):
        if self._outcome is not None:
            (state, text), self._outcome = self._outcome, None
            if state == "loaded":
                self.panel.set_result(self._result, self._seconds)
            else:
                self.panel.set_state(state, text)
        if self._run_state == RUNNING and self._progress is not None:
            self.panel.set_progress(*self._progress)

    def probe_widgets(self):
        out = {"frame": self.frame}
        for part, widget in self.panel.probe_widgets().items():
            out["panel.%s" % part] = widget
        return out

    # ------------------------------------------------------------------ actions for tests and walks

    def act_set(self, items=None):
        """Fill the form as the user does."""
        if items is not None:
            self.panel.form.rows["items"].set(str(items))
            self._show_readiness()

    def act_run(self, hold=False, pause_ms=None, fail=False):
        """Press Run. `hold`: the batch waits in its job for `release` (or Cancel); `pause_ms`: the
        simulated work of one item; `fail`: the run fails as a whole."""
        self._hold_next = bool(hold)
        self._fail_next = bool(fail)
        if pause_ms is not None:
            self._pause = pause_ms / 1000.0
        self.panel.form.run_button.invoke()
        self._hold_next = self._fail_next = False

    def act_release(self):
        self._release()
        SessionTab.act_release(self)

    def act_cancel(self):
        """Press Cancel."""
        self.panel.form.cancel_button.invoke()

    def act_rerun(self):
        """Press "Run the refused again"."""
        self.panel.table.rerun_button.invoke()

    def act_choose(self, name):
        """Click an item's row."""
        return self.panel.table.choose(name)

    def act_open(self, name):
        """Double click an item's row (what it does, called as the table does)."""
        for item in (self._result.items if self._result else ()):
            if item.name == name:
                self.panel.table._activated(self._result.items.index(item))
                return True
        return False

    def test_state(self):
        state = SessionTab.test_state(self)
        st = self.panel.test_state()
        form, table = st["form"], st["table"]
        state.update({"run": self._run_state, "panel": st["state"], "run_enabled": form["run_enabled"],
                      "cancel_enabled": form["cancel_enabled"], "ready": form["ready"],
                      "readiness_text": form["readiness_shown"], "progress": form["progress_text"],
                      "summary": table["summary"], "summary_kind": table["summary_kind"],
                      "items": table["items"], "counts": sorted(table["counts"].items()), "refused": table["refused"],
                      "rerun_enabled": table["rerun_enabled"], "chosen": table["chosen"],
                      "detail": table["detail"], "caption": table["caption"], "opened": self._opened,
                      "message": self.panel.table.table.test_state()["empty_text"]})
        return state
