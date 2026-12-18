"""Work started on every keystroke or scroll event piles up; a timer restarted by every event never
fires during a long gesture; a timer cancelled by hand leaves its "busy" mark behind for ever.
One helper owns the timers: `Debouncer` for input, `Throttle` for continuous gestures.

    self.timers = Debouncer(frame, on_hold=shell.hold, on_release=shell.release)
    self.timers.call("filter", 120, self.apply_filter)     # once, 120 ms after the last keystroke
    self.timers.cancel("filter")                           # cancelled AND released

    self.thumbs = Throttle(frame, 80, self.make_visible_thumbs)
    canvas.bind("<MouseWheel>", lambda e=None: self.thumbs.call())   # at least every 80 ms

Debounce input (typing, a combobox, a field), then submit one keyed job. Work that follows a
continuous gesture (scroll, drag, slider) is throttled: it runs at once, then at most once per
interval while the gesture lasts, and once more after it ends with the newest arguments.

`on_hold(name)` / `on_release(name)` tell an owner (the shell's `wait_idle`) that work is pending;
every way a timer ends - it fires, `cancel`, `flush`, `cancel_all` - releases its name.
"""
import math
import time


class Debouncer(object):
    """Named one-shot timers on a widget: `call(name, ms, fn)` runs `fn` once, `ms` after the last
    call with that name.

    Guarantee: a name is held from `call` until its timer fires or is cancelled, never longer;
    after `cancel_all()` (call it when the owner is destroyed) no timer of it is left in Tk.
    """

    def __init__(self, widget, on_hold=None, on_release=None):
        self._widget = widget
        self._on_hold = on_hold
        self._on_release = on_release
        self._timers = {}          # name -> (after id, fn)

    def call(self, name, ms, fn):
        """Run `fn()` once, `ms` milliseconds after the last `call` with this name."""
        was_pending = name in self._timers
        self._drop(name)

        def fire():
            entry = self._timers.pop(name, None)
            self._release(name)
            if entry is not None:
                fn()
        self._timers[name] = (self._widget.after(int(ms), fire), fn)
        # held once per pending name, however often the call is repeated: every hold has exactly
        # one release, so an owner may count them
        if not was_pending and self._on_hold is not None:
            self._on_hold(name)

    def cancel(self, name):
        """Drop the pending call of `name` and release it. Returns whether one was pending."""
        if name not in self._timers:
            return False
        self._drop(name)
        self._release(name)
        return True

    def flush(self, name=None):
        """Run the pending call of `name` (every pending call when None) now. Returns how many."""
        names = [name] if name is not None else list(self._timers)
        n = 0
        for key in names:
            entry = self._timers.get(key)
            if entry is None:
                continue
            self._drop(key)
            self._release(key)
            entry[1]()
            n += 1
        return n

    def cancel_all(self):
        """Drop every pending call and release every name (the owner is going away)."""
        for name in list(self._timers):
            self.cancel(name)

    def pending(self):
        """The names with a call pending, oldest first."""
        return list(self._timers)

    def _drop(self, name):
        entry = self._timers.pop(name, None)
        if entry is not None:
            try:
                self._widget.after_cancel(entry[0])
            except Exception:  # noqa: BLE001 - the widget is gone
                pass

    def _release(self, name):
        if self._on_release is not None:
            self._on_release(name)


class Throttle(object):
    """`call(*args)` runs `fn(*args)` at once when `ms` passed since its last run, else once at the
    end of the interval with the newest arguments.

    Guarantee: during a gesture of any length `fn` runs at least every `ms` milliseconds and at
    most that often, and the last call of the gesture is never dropped.
    """

    def __init__(self, widget, ms, fn, clock=None):
        self._widget = widget
        self.ms = int(ms)
        self._fn = fn
        self._clock = clock or time.perf_counter
        self._last = None
        self._after = None
        self._args = ()
        self.runs = 0

    def call(self, *args):
        """Ask for a run with these arguments. Returns True when it ran now."""
        self._args = args
        now = self._clock()
        if self._after is not None:
            return False                       # a run is already due: it will take these arguments
        if self._last is None or (now - self._last) * 1000.0 >= self.ms:
            self._run()
            return True
        # rounded up: a wait cut to whole milliseconds would run fn up to 1 ms before `ms` passed
        wait = max(1, int(math.ceil(self.ms - (now - self._last) * 1000.0 - 1e-6)))
        self._after = self._widget.after(wait, self._due)
        return False

    def _due(self):
        self._after = None
        self._run()

    def _run(self):
        self._last = self._clock()
        self.runs += 1
        args, self._args = self._args, ()
        self._fn(*args)

    @property
    def pending(self):
        """Whether a run is due at the end of the interval."""
        return self._after is not None

    def cancel(self):
        """Drop the run that is due (the owner is going away)."""
        if self._after is not None:
            try:
                self._widget.after_cancel(self._after)
            except Exception:  # noqa: BLE001 - the widget is gone
                pass
            self._after = None
