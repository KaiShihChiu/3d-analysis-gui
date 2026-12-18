# tkkit-example: file
"""Reading a folder, as a thread job."""
from app.data import store as storemod
from app.ui import words
from app.ui.jobs import wait_released


def load_folder(ctx, folder, hold=None):
    """Scan `folder` and read every csv in it; returns the Store. The progress text names the file
    being read."""
    ctx.progress(None, words.SCANNING)
    wait_released(ctx, hold)

    def progress(fraction, what):
        ctx.progress(fraction, words.load_progress(what))

    return storemod.load_folder(folder, check=ctx.check, progress=progress)
