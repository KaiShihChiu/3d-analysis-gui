# tkkit-example: file
"""A simulated batch, as a thread job: what the Batch tab runs in place of real work, so that the
pattern (a form, Run and Cancel with progress, a table of what happened to each item) can be seen
and tested before an application has any batch of its own.

    simulate (thread)   run_batch over the item names; some items are refused, some already hold
                        their result, some are done with sub-items they skipped

Each item's end is decided by its index alone, so a run is the same every time: a seventh of the
items is refused (one of the files "has no header row"), another seventh already holds its output,
a third of the rest skips three points. Items in `repaired` are not refused (the person fixed the
file and runs the refused again). A cancel is the `stop` event, not `ctx.check()`: the items that
were not started come back as "cancelled" inside the result, so the table says what was left.
"""
import time

from app.errors import UserError
from app.ui import words
from app.ui.jobs import wait_released
from tkkit.core import batch

REFUSE_EVERY, REFUSE_AT = 7, 3
HOLD_AT = 5
SKIP_EVERY = 3
MAX_ITEMS = 5000


def item_names(count):
    """The names of `count` items: "wafer-01", "wafer-02", ..."""
    try:
        n = int(str(count).replace(",", "").strip())
    except ValueError:
        raise UserError("The number of items is not a whole number", "Give a number such as 24")
    if n < 1 or n > MAX_ITEMS:
        raise UserError("There is nothing to run" if n < 1 else "That is too many items for this example",
                        "Give a number from 1 to %d" % MAX_ITEMS)
    return ["wafer-%02d" % (i + 1) for i in range(n)]


def outcome_of(name):
    """What a simulated item does on its first run: "refused", "already holds" or "done"."""
    i = int(name.rsplit("-", 1)[-1]) - 1
    if i % REFUSE_EVERY == REFUSE_AT:
        return batch.REFUSED
    if i % REFUSE_EVERY == HOLD_AT:
        return batch.HELD
    return batch.DONE


def work_of(name, pause_s, repaired=()):
    """The work of one item (what `run_batch` calls)."""
    i = int(name.rsplit("-", 1)[-1]) - 1
    if pause_s:
        time.sleep(pause_s)      # tkkit: allow sleep - the simulated work of an item, in a worker thread
    first = outcome_of(name)
    if first == batch.REFUSED and name not in repaired:
        raise batch.Refused("%s has no header row: add one and run it again" % name)
    if first == batch.HELD:
        raise batch.AlreadyHolds("the output of %s is already in the workspace" % name)
    skipped = []
    if i % SKIP_EVERY == 0:
        skipped = [("point %d" % (k + 1), "outside the image") for k in range(3)]
    return {"numbers": {"points": 90 + (i * 7) % 40, "area": 12.5 + (i % 9) / 4.0}, "skipped": skipped}


def simulate(ctx, names, pause_s=0.02, stop=None, repaired=(), hold=None, fail=False):
    """Run the items one after another; returns (BatchResult, seconds). `stop` (a threading.Event)
    ends it early with the rest "cancelled"; `hold` keeps it from starting until it is set (how a
    test or a walk keeps the run in its running state); `fail` makes the run fail as a whole (the
    workspace cannot be written), which is the error state of the tab."""
    names = list(names)
    wait_released(ctx, hold)
    if fail:
        raise UserError("The workspace cannot be written", "Choose another folder and run again")
    t0 = time.perf_counter()

    def progress(done, total, name):
        ctx.progress(done / float(max(1, total)), words.batch_progress(done, total, name))

    result = batch.run_batch(names, lambda name: work_of(name, pause_s, repaired),
                             cancelled=stop.is_set if stop is not None else None, progress=progress)
    return result, time.perf_counter() - t0
