"""After Cancel a page said "no file was written", and a moment later one file was finished: the
cancel callback runs at the click, on the Tk thread, while the worker is still inside a file. A
ledger shared by the writer and the page makes the words true.

    ledger = WriteLedger()

    def export(ctx, ledger, tables):                 # the thread job
        for name, table in tables:
            ctx.check()
            if not ledger.write(name, to_csv(table)):   # False: cancelled meanwhile, nothing appeared
                return

    def on_cancel():                                 # the Tk thread, at the click
        job.cancel()
        written = ledger.close()                     # from here on no further file appears
        status("Cancelled: " + ledger.summary())     # "2 files were written."

Every file is written under a staging name beside its target and moved into place under the
ledger's lock, only while the ledger is open. `close()` takes the same lock: a write in flight
either finished before the close and is in the list, or is discarded when it ends. So what
`close()` returns is exactly what the disk holds, now and later.

No tkinter here; `write` may be called from any thread.
"""
import os
import threading

STAGING_MARK = ".part-"


class WriteLedger(object):
    """What a cancellable background writer really wrote.

    Guarantee: after `close()` returns, the files of this ledger on disk are exactly the paths it
    returned, in the order they were finished; no staging file is left by a write that ended.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._written = []
        self._closed = False

    @staticmethod
    def staging_name(path):
        """The name a file has while it is written: beside its target (same folder, so the move
        into place is atomic), marked with the process and the thread."""
        return "%s%s%d-%d" % (path, STAGING_MARK, os.getpid(), threading.get_ident())

    def write(self, path, data=None, writer=None, mode="wb"):
        """Write one file and put it in place if the ledger is still open. `data` is bytes or str
        (a str is encoded as UTF-8 in a binary mode), or `writer(staging_path)` writes the file
        itself. Returns True when the file is in place and recorded; False when the ledger was
        closed before or meanwhile (then nothing appears at `path` and the staging file is
        removed). An exception of the writing removes the staging file and is raised."""
        if self._closed:
            return False
        staging = self.staging_name(path)
        try:
            if writer is not None:
                writer(staging)
            else:
                if isinstance(data, str) and "b" in mode:
                    data = data.encode("utf-8")
                if "b" in mode:
                    with open(staging, mode) as fh:
                        fh.write(data if data is not None else b"")
                else:
                    with open(staging, mode, encoding="utf-8", newline="") as fh:
                        fh.write(data if data is not None else "")
        except BaseException:
            self._remove(staging)
            raise
        with self._lock:
            if not self._closed:
                os.replace(staging, path)
                self._written.append(path)
                return True
        self._remove(staging)
        return False

    @staticmethod
    def _remove(staging):
        try:
            os.remove(staging)
        except OSError:
            pass

    def close(self):
        """Close the ledger and return the paths written, in order. Safe to call twice (the same
        list again). From the moment it returns no further file of this ledger appears."""
        with self._lock:
            self._closed = True
            return list(self._written)

    def written(self):
        """The paths in place so far, in order."""
        with self._lock:
            return list(self._written)

    @property
    def closed(self):
        """Whether `close` was called."""
        return self._closed

    def summary(self, noun="file"):
        """The sentence a page shows: "2 files were written.", "1 file was written.", "No file was
        written."."""
        from tkkit.widgets.words import count
        n = len(self.written())
        if n == 0:
            return "No %s was written." % noun
        return "%s %s written." % (count(n, noun), "was" if n == 1 else "were")
