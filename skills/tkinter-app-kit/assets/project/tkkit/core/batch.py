"""Many items run one after another (files to read, wafers to fit, images to process) go wrong in
three ways: the first failure stops the rest, a refusal is a line in a log nobody reads, and the
end says "done" without saying that nine of the ten were skipped. This is the result model that
prevents them: every item ends in a state with a reason in words, the numbers it made, the
sub-items it skipped and why, and the batch has totals and a rendering a table can show.

    from tkkit.core.batch import BatchResult, Refused, AlreadyHolds, run_batch

    def work(name):                                  # one item; raise to say why it was not done
        if name in finished:
            raise AlreadyHolds("the output of this run is already in the workspace")
        pts = load(name)
        if pts is None:
            raise Refused("the file has no header row")
        return {"numbers": {"points": len(pts)}, "skipped": [("point 17", "outside the image")]}

    result = run_batch(names, work, cancelled=cancel.is_set, progress=progress)
    print(result.text())                             # plain text, for a log or a dialog
    header, rows = result.columns(), result.rows()   # for a table widget (one tuple of text per row)
    result.ok, result.counts(), result.totals()

States (`STATES`): `done`, `refused` (the item cannot be done, and the reason says what to change),
`cancelled` (not started because the person cancelled), `already holds` (the result was there
before; nothing was done, nothing is wrong). An item that raises anything else is `refused` with the
exception's words, so one bad item never stops the rest; KeyboardInterrupt and SystemExit are not
caught. A reason is a sentence for the person, not an exception name. Pure Python, standard library
only; it never imports tkinter, and a result is plain data (it pickles, so a process job can return it).
"""
import traceback

DONE, REFUSED, CANCELLED, HELD = "done", "refused", "cancelled", "already holds"
STATES = (DONE, REFUSED, CANCELLED, HELD)
COLUMNS = ("Item", "State", "Reason", "Numbers", "Skipped")


class Refused(Exception):
    """Raised by an item's work: it cannot be done; the message says why and what to change."""


class AlreadyHolds(Exception):
    """Raised by an item's work: the result is already there; nothing was done."""


class Item(object):
    """One item of a batch."""

    def __init__(self, name, state, reason="", numbers=None, skipped=None, detail=""):
        if state not in STATES:
            raise ValueError("state %r is not one of %s" % (state, ", ".join(STATES)))
        self.name = str(name)
        self.state = state
        self.reason = reason
        self.numbers = dict(numbers or {})
        self.skipped = [(str(n), str(r)) for n, r in (skipped or [])]
        self.detail = detail                       # a traceback for a defect; never shown by default

    def __repr__(self):
        return "Item(%r, %r, %r)" % (self.name, self.state, self.reason)


def format_number(x):
    """A number as a person reads it: thousands separated, floats to four significant digits."""
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, int):
        return "{:,}".format(x)
    if isinstance(x, float):
        if x != x:
            return "nan"
        return "{:,}".format(int(x)) if x.is_integer() and abs(x) < 1e15 else "%.4g" % x
    return str(x)


def _numbers_text(numbers):
    return ", ".join("%s %s" % (k, format_number(v)) for k, v in numbers.items())


class BatchResult(object):
    """The items of a batch, in the order they were run."""

    def __init__(self, items=None):
        self.items = list(items or [])

    def add(self, name, state, reason="", numbers=None, skipped=None, detail=""):
        item = Item(name, state, reason, numbers, skipped, detail)
        self.items.append(item)
        return item

    def counts(self):
        """{state: how many items}; every state is a key, also with 0."""
        out = dict((s, 0) for s in STATES)
        for it in self.items:
            out[it.state] += 1
        return out

    def totals(self):
        """{number name: sum over the items that are done}; an item that already held its result
        or was refused adds nothing."""
        out = {}
        for it in self.items:
            if it.state == DONE:
                for k, v in it.numbers.items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        out[k] = out.get(k, 0) + v
        return out

    def skipped_count(self):
        return sum(len(it.skipped) for it in self.items)

    @property
    def ok(self):
        """True when no item was refused or cancelled (items that already held their result are fine)."""
        c = self.counts()
        return not (c[REFUSED] or c[CANCELLED])

    def summary(self):
        """One sentence that does not hide anything."""
        c = self.counts()
        n = len(self.items)
        if not n:
            return "Nothing to do: the batch has no items."
        parts = ["%d %s" % (c[s], s) for s in STATES if c[s]]
        text = "%d item%s: %s" % (n, "" if n == 1 else "s", ", ".join(parts))
        sk = self.skipped_count()
        if sk:
            text += "; %d sub-item%s skipped" % (sk, "" if sk == 1 else "s")
        return text + "."

    def columns(self):
        return COLUMNS

    def rows(self, with_skipped=True):
        """One tuple of text per row for a table: an item's row, then (when `with_skipped`) one row per
        skipped sub-item, its name indented, its state `skipped` and its reason. A last row sums the
        numbers of the done items."""
        out = []
        for it in self.items:
            out.append((it.name, it.state, it.reason, _numbers_text(it.numbers),
                        str(len(it.skipped)) if it.skipped else ""))
            if with_skipped:
                for name, reason in it.skipped:
                    out.append(("    " + name, "skipped", reason, "", ""))
        tot = self.totals()
        if tot:
            out.append(("Total of the done items", "", "", _numbers_text(tot), str(self.skipped_count())))
        return out

    def row_states(self, with_skipped=True):
        """The state of each row of `rows()` (for colouring or filtering); the totals row is ''."""
        out = []
        for it in self.items:
            out.append(it.state)
            if with_skipped:
                out.extend("skipped" for _ in it.skipped)
        if self.totals():
            out.append("")
        return out

    def text(self, with_skipped=True):
        """The summary and the rows as plain text with aligned columns."""
        rows = [self.columns()] + self.rows(with_skipped)
        widths = [max(len(r[i]) for r in rows) for i in range(len(COLUMNS))]
        lines = ["  ".join(c.ljust(widths[i]) for i, c in enumerate(r)).rstrip() for r in rows]
        lines.insert(1, "  ".join("-" * w for w in widths))
        return self.summary() + "\n\n" + "\n".join(lines)


def run_batch(names, work, cancelled=None, progress=None):
    """Run `work(name)` for each name, one after another, and return a BatchResult.

    `work` returns None, or a dict of numbers, or a dict `{"numbers": {...}, "skipped": [(name,
    reason), ...], "reason": "..."}`; it raises `Refused(reason)` or `AlreadyHolds(reason)` to say why
    nothing was made. Any other exception refuses that item with its words and goes on. `cancelled()`
    is asked before each item: once true, the items not started are `cancelled`. `progress(done,
    total, name)` is called after each item (it must be cheap)."""
    names = list(names)
    result = BatchResult()
    for i, name in enumerate(names):
        if cancelled is not None and cancelled():
            for rest in names[i:]:
                result.add(rest, CANCELLED, "cancelled before it was started")
            if progress:
                progress(len(names), len(names), names[-1])
            break
        try:
            got = work(name)
        except AlreadyHolds as e:
            result.add(name, HELD, str(e) or "the result is already there; nothing was done")
        except Refused as e:
            result.add(name, REFUSED, str(e) or "refused")
        except Exception as e:                                       # one failure must not stop the rest
            result.add(name, REFUSED, "failed: %s: %s" % (type(e).__name__, e), detail=traceback.format_exc())
        else:
            if isinstance(got, dict) and ("numbers" in got or "skipped" in got or "reason" in got):
                result.add(name, DONE, got.get("reason", ""), got.get("numbers"), got.get("skipped"))
            else:
                result.add(name, DONE, "", got if isinstance(got, dict) else None)
        if progress:
            progress(i + 1, len(names), name)
    return result
