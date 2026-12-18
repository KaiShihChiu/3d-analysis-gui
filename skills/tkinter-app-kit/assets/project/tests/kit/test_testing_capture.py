"""tkkit.testing.capture: the pixels of a window that nobody sees are read into a PNG of the
window's size; a widget is cropped to its box; equal pixels give equal bytes, so a hash tells two
pictures of the same view; a flat picture and a window that is not painted are said, not shown as
if they were evidence.
"""
import os
import shutil
import struct
import sys
import tempfile
import tkinter as tk
import unittest
import zlib

from tkkit.testing import capture, harness, watch

WIN = sys.platform == "win32"
WATCH = None


def setUpModule():
    global WATCH
    WATCH = watch.begin()


def tearDownModule():
    watch.end(WATCH, __name__)


def read_png(path):
    """(w, h, RGB bytes) of a PNG written by capture.write_png (8-bit RGB, filter 0)."""
    with open(path, "rb") as fh:
        data = fh.read()
    w, h = struct.unpack(">II", data[16:24])
    pos, idat = 8, b""
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        if data[pos + 4:pos + 8] == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    rows = [raw[y * (w * 3 + 1) + 1:(y + 1) * (w * 3 + 1)] for y in range(h)]
    return w, h, b"".join(rows)


class PngTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="tkkit-capture-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_a_png_reads_back_with_its_size_and_pixels(self):
        rgb = bytes(bytearray([255, 0, 0, 0, 255, 0, 0, 0, 255, 9, 9, 9, 8, 8, 8, 7, 7, 7]))
        path = os.path.join(self.tmp, "a.png")
        capture.write_png(path, 3, 2, rgb)
        self.assertEqual(capture.png_size(path), (3, 2))
        self.assertEqual(read_png(path), (3, 2, rgb))

    def test_equal_pixels_give_equal_bytes_and_are_grouped(self):
        rgb = bytes(bytearray(range(48)))
        paths = [os.path.join(self.tmp, n) for n in ("a.png", "b.png", "c.png")]
        capture.write_png(paths[0], 4, 4, rgb)
        capture.write_png(paths[1], 4, 4, rgb)
        capture.write_png(paths[2], 4, 4, bytes(bytearray(reversed(range(48)))))
        self.assertEqual(capture.sha256(paths[0]), capture.sha256(paths[1]))
        self.assertEqual(capture.same_images(paths), [[paths[0], paths[1]]])
        self.assertEqual(capture.same_images([paths[0], paths[2]]), [])

    def test_a_file_that_is_no_png_is_said(self):
        path = os.path.join(self.tmp, "x.png")
        with open(path, "wb") as fh:
            fh.write(b"not a picture at all, only text")
        with self.assertRaises(ValueError):
            capture.png_size(path)

    def test_colours_are_counted_up_to_a_limit(self):
        self.assertEqual(capture.count_colors(bytes(bytearray([5, 5, 5] * 400))), 1)
        many = bytearray()
        for i in range(2000):
            many += bytearray([i % 256, (i // 7) % 256, (i * 3) % 256])
        self.assertEqual(capture.count_colors(bytes(many), most=16), 16)


@unittest.skipUnless(WIN, "pixels of an unseen window are read on Windows only")
class CaptureTest(harness.HeadlessCase):
    SIZE = (640, 400)

    def setUp(self):
        harness.HeadlessCase.setUp(self)
        self.tmp = tempfile.mkdtemp(prefix="tkkit-capture-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.title = tk.Label(self.root, text="Captured without being seen", background="#204060",
                              foreground="white")
        self.title.pack(fill="x")
        self.red = tk.Frame(self.root, width=120, height=60, background="#ff0000")
        self.red.pack(anchor="nw")
        self.count = tk.Label(self.root, text="3 rows")
        self.count.pack(anchor="nw")
        self.pump(30)

    def shot(self, name, what=None):
        return capture.capture(what or self.root, os.path.join(self.tmp, name))

    def test_the_whole_window_is_a_png_of_its_size_with_content(self):
        info = self.shot("window.png")
        self.assertEqual(tuple(info["size"]), (640, 400))
        self.assertEqual(capture.png_size(info["path"]), (640, 400))
        self.assertFalse(info["uniform"], "a painted window is not one flat colour")
        self.assertGreater(info["colors"], 3)
        self.assertFalse(info["clipped"])
        self.assertEqual(info["sha256"], capture.sha256(info["path"]))
        self.assert_unseen()

    def test_the_pixels_are_the_window_s_own(self):
        info = self.shot("window.png")
        w, h, rgb = read_png(info["path"])
        x0, y0, x1, y1 = capture.widget_box(self.red)
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        self.assertEqual(tuple(bytearray(rgb[(cy * w + cx) * 3:(cy * w + cx) * 3 + 3])), (255, 0, 0),
                         "the middle of the red frame is red in the picture")
        tx0, ty0, _, _ = capture.widget_box(self.title)
        self.assertEqual(tuple(bytearray(rgb[((ty0 + 2) * w + tx0 + 2) * 3:((ty0 + 2) * w + tx0 + 2) * 3 + 3])),
                         (0x20, 0x40, 0x60))

    def test_a_widget_is_cropped_to_its_box(self):
        info = self.shot("red.png", self.red)
        self.assertEqual(tuple(info["size"]), (120, 60))
        self.assertTrue(info["uniform"], "a frame of one colour is one colour")
        w, h, rgb = read_png(info["path"])
        self.assertEqual(set(zip(rgb[0::3], rgb[1::3], rgb[2::3])), {(255, 0, 0)})

    def test_the_same_view_twice_is_byte_identical_and_a_changed_view_is_not(self):
        a = self.shot("a.png")
        b = self.shot("b.png")
        self.assertEqual(a["sha256"], b["sha256"])
        self.assertEqual(capture.same_images([a["path"], b["path"]]), [[a["path"], b["path"]]])
        self.count.configure(text="4 rows")
        c = self.shot("c.png")
        self.assertNotEqual(a["sha256"], c["sha256"], "one changed digit changes the hash")
        self.assertEqual(capture.same_images([a["path"], c["path"]]), [])

    def test_a_picture_taken_right_after_a_change_shows_the_change(self):
        # Read without waiting for the compositor, about 2 in 100 such pictures were the picture of
        # the state before the change (measured: 13 of 600); with the wait, 0 of 900.
        stale = []
        before = bytes(capture.grab(self.root)[2])
        for i in range(30):
            self.count.configure(text="%d rows" % (i + 10))
            now = bytes(capture.grab(self.root)[2])
            if now == before:
                stale.append(i)
            before = now
        self.assertEqual(stale, [], "a capture right after a change was the picture of the state before it")

    def test_a_window_with_nothing_painted_is_said_to_be_flat(self):
        top = harness.make_toplevel(self.root, (200, 100))
        self.pump(30)
        info = capture.capture(top, os.path.join(self.tmp, "empty.png"))
        self.assertEqual(tuple(info["size"]), (200, 100))
        self.assertTrue(info["uniform"])
        self.assertEqual(info["colors"], 1)

    def test_a_window_outside_the_screen_is_refused_and_not_returned_black(self):
        self.root.geometry(harness.OFFSCREEN)
        self.root.update()
        self.assertFalse(capture.can_capture(self.root))
        with self.assertRaises(capture.CaptureUnavailable) as caught:
            self.shot("far.png")
        self.assertIn("not painted inside the screen", str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "far.png")))


@unittest.skipUnless(WIN, "pixels of an unseen window are read on Windows only")
class BigWindowTest(harness.HeadlessCase):
    SIZE = (2048, 1152)
    DPI = 120

    def test_the_large_size_at_125_percent_is_captured_whole(self):
        tk.Label(self.root, text="top left").place(x=4, y=4)
        corner = tk.Label(self.root, text="bottom right", background="#00aa00")
        corner.place(relx=1.0, rely=1.0, anchor="se")
        self.pump(40)
        tmp = tempfile.mkdtemp(prefix="tkkit-capture-")
        self.addCleanup(shutil.rmtree, tmp, True)
        info = capture.capture(self.root, os.path.join(tmp, "big.png"))
        self.assertEqual(tuple(info["size"]), (2048, 1152))
        w, h, rgb = read_png(info["path"])
        x0, y0, x1, y1 = capture.widget_box(corner)
        self.assertEqual((x1, y1), (2048, 1152))
        px = ((y0 + 1) * w + x0 + 1) * 3
        self.assertEqual(tuple(bytearray(rgb[px:px + 3])), (0, 0xaa, 0),
                         "the far corner is painted, not left black")


if __name__ == "__main__":
    unittest.main()
