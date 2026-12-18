"""A bare value shown outside its box ("500" alone in a sentence) can be taken for something else;
labels that are numbers sort as text (1, 10, 2) and 1, 1.0 and 01 look like three values; counts
spelt by hand read "1 rows"; a note about a whole set is copied into every row of it. The words of
an interface are built through one small set of functions.

    from tkkit.widgets import words

    words.count(1250, "row")                    -> "1,250 rows"
    words.labelled("Category", 500)             -> "Category 500"
    words.blank(None)                           -> "(blank)"
    words.numeric_order(["10", "2", "b", 1.0])  -> [1.0, "2", "10", "b"]
    words.join_more(names, limit=3)             -> "a, b, c +2 more"
    words.status("4 images in wafer_07")        -> ("4 images in wafer_07", "info")
    words.status("4 images in wafer_07", "2 files not read")
                                                -> ("4 images in wafer_07; 2 files not read", "warn")

    notes = words.OnceNotes()
    if notes.say(dataset_key, load_notes):      # True only the first time for these notes
        status_bar.set_message(...)             # once, for the whole set: not in every row

No tkinter here: the functions work in a job as well as on the Tk thread.
"""
import numbers

BLANK = "(blank)"

__all__ = ["BLANK", "count", "blank", "labelled", "numeric_order", "join_more", "status", "OnceNotes"]


def count(n, singular, plural=None):
    """A count with its noun: "1 row", "1,250 rows", "0 rows". `plural` is given for a noun that
    does not take an s ("1 entry", "3 entries"). The number has thousands separators."""
    n = int(n)
    noun = singular if n == 1 else (plural if plural is not None else singular + "s")
    return "{:,} {}".format(n, noun)


def _is_blank(value):
    if value is None:
        return True
    if isinstance(value, float) and value != value:
        return True
    return isinstance(value, str) and value.strip() == ""


def blank(value, text=BLANK):
    """The value as text; "(blank)" for None, an empty or all-space text and NaN, so that a missing
    value is never shown as nothing. A float that is a whole number reads without ".0"."""
    if _is_blank(value):
        return text
    if isinstance(value, float) and value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return str(value)


def labelled(label, value):
    """The value with its label before it ("Category 500"): how a value is written anywhere
    outside its own box. A blank value reads "Category (blank)"."""
    return "%s %s" % (label, blank(value))


def _number_of(value):
    """The number a value reads as, or None: 1, 1.0, "01" and " 1 " are all 1.0."""
    if isinstance(value, bool):
        return None
    if isinstance(value, numbers.Real):
        f = float(value)
        return None if f != f else f
    if isinstance(value, str):
        try:
            f = float(value.strip())
        except ValueError:
            return None
        return None if f != f or f in (float("inf"), float("-inf")) else f
    return None


def numeric_order(values):
    """The values sorted for a list a person reads: numbers, and texts that read as numbers, by
    value (2 before 10; 1, "1.0" and "01" side by side, in the order given); then the other texts
    without regard to case; blanks last. Stable; returns a new list of the same objects."""
    def key(value):
        if _is_blank(value):
            return (2, 0.0, "")
        n = _number_of(value)
        if n is not None:
            return (0, n, "")
        return (1, 0.0, str(value).lower())
    return sorted(values, key=key)


def join_more(items, limit=3, sep=", "):
    """The first `limit` items joined, and how many more there are: "a, b, c +2 more". All of
    them when they are no more than `limit`; "" for none."""
    items = [blank(i) for i in items]
    limit = max(1, int(limit))
    if len(items) <= limit:
        return sep.join(items)
    return "%s +%d more" % (sep.join(items[:limit]), len(items) - limit)


def status(sentence, *problems):
    """A status line and its kind, made together: `(text, kind)`.

    The kind belongs to the sentence, not to the place that shows it. With no problem the line is
    neutral ("info"): "4 images in wafer_07". With problems they are part of the text and the line
    is a warning: "4 images in wafer_07; 2 files not read". A neutral sentence is therefore never
    drawn in the warning colour because something else was refused; say what was refused in the
    sentence, or leave the warning out. Pass the result to `set_status` / `TabBase.status` whole.
    """
    problems = [str(p).strip() for p in problems if p is not None and str(p).strip()]
    if not problems:
        return str(sentence), "info"
    return "%s; %s" % (sentence, "; ".join(problems)), "warn"


class OnceNotes(object):
    """Remembers which notes were said, so a note about a whole set is shown once.

    Guarantee: `say(key, notes)` is True exactly once for the same key and the same notes; it is
    True again only when the notes of that key change or after `reset`.
    """

    def __init__(self):
        self._said = {}            # key -> set of note tuples

    def say(self, key, notes):
        """Whether these notes of `key` are to be shown now: True the first time, False after.
        `notes` is one text or a sequence of texts; no notes at all is never said."""
        notes = (notes,) if isinstance(notes, str) else tuple(notes or ())
        if not notes:
            return False
        said = self._said.setdefault(key, set())
        if notes in said:
            return False
        said.add(notes)
        return True

    def seen(self, key):
        """Whether any note of `key` was said."""
        return bool(self._said.get(key))

    def reset(self, key=None):
        """Forget what was said of `key` (of everything when None): the next `say` is True again."""
        if key is None:
            self._said.clear()
        else:
            self._said.pop(key, None)
