"""Child process of tests/ui/test_tkthread.py (not a test module).

Makes a background root, puts it in a garbage cycle, destroys it, drops every name and runs the
cyclic collector in another thread: the Tcl_AsyncDelete crash of W3-ui-flow. With `bare` the
keeper of semlab.ui.tkthread is switched off (the control: the process must abort); with `kept`
it is the product's path and the process must live."""
import gc
import os
import sys
import threading

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    mode = sys.argv[1]
    gc.disable()                      # only the collection below, in the other thread, may run
    from semlab.ui import tkthread
    if mode == "bare":
        tkthread.keep = lambda root: root
    from tests.ui.helpers import background_root
    root = background_root("4x4")

    class Holder(object):
        pass

    holder = Holder()
    holder.root = root
    holder.me = holder                # the cycle that holds the root's last reference
    root.update()
    root.destroy()
    del root, holder
    worker = threading.Thread(target=gc.collect, name="not-the-tk-thread")
    worker.start()
    worker.join()
    freed = tkthread.release()        # back on the Tk thread: the interpreter may go now
    print("alive %s freed %d kept %d" % (mode, freed, tkthread.kept_count()))
    sys.stdout.flush()
