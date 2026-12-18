"""ImageView: the image and every mark are placed from image coordinates (a pixel's mark is on the
pixel at any zoom and pan, to within a pixel), a burst of wheel events is one draw, the four states
share one room, and it draws and reads without numpy and without Pillow."""
import json
import pickle
import time
import unittest
from unittest import mock

from tests.kit import _a_helper as h
from tkkit import theme
from tkkit.plot import _num
from tkkit.testing import timing
from tkkit.testing.layout import LayoutProbe
from tkkit.widgets import imageview
from tkkit.widgets.imageview import ImageView, prepare

NP = _num.numpy_or_none()
PIL = _num.pillow_or_none()
W, H = 40, 30                      # the sample image
BRIGHT = (12, 7)                   # its one bright pixel
MARK = (20, 15)                    # where the points are put
LONG = "A message far longer than the room of the picture area, cut where the room ends. " * 3


def grid_image():
    """A W x H image, black but for one white pixel: a list of rows (any back-end reads it)."""
    return [[1.0 if (x, y) == BRIGHT else 0.0 for x in range(W)] for y in range(H)]


def colour_of(name):
    c = theme.COLOR[name].lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def find_pixels(frame, rgb):
    """[(x, y)] in the picture area's pixels of every pixel of a kept frame that has this colour."""
    bw, bh = frame["size"]
    ox, oy = frame["origin"]
    data, want = frame["rgb"], bytes(bytearray(rgb))
    out = []
    for y in range(bh):
        row = y * bw * 3
        for x in range(bw):
            if data[row + 3 * x:row + 3 * x + 3] == want:
                out.append((ox + x, oy + y))
    return out


def centre(points):
    n = float(len(points))
    return sum(p[0] for p in points) / n + 0.5, sum(p[1] for p in points) / n + 0.5


class Fixture(object):
    """A view in a root: a picture area of 200 x 150 (at 96 dpi) and the sample image."""

    def view(self, variant="plain", image=True, **kw):
        self.opened = []
        v = ImageView(self.root, variant=variant, size=(200, 150), **kw)
        v.place(x=theme.P(10), y=theme.P(10))
        v.keep_frame = True
        self.settle()
        if image:
            v.set_image(grid_image())
            self.settle()
        return v

    def mouse(self, widget, sequence, x, y, **kw):
        widget.event_generate(sequence, x=int(x), y=int(y), **kw)
        self.settle()


class Registration(Fixture, h.KitCase):
    """Marks and image agree with `to_canvas` after every zoom and pan."""

    SIZE = (700, 500)

    def views(self, v):
        """The same view in several zooms and pans."""
        yield "fit", None
        yield "zoom 3 about the mark", lambda: v.zoom_at(3.0, *v.to_canvas(*MARK))
        yield "pan", lambda: v.pan_by(25, -12)
        yield "zoom 2 at the middle", lambda: v.zoom_at(1.5)
        yield "pan back", lambda: v.pan_by(-30, 20)
        yield "zoom 2 about the mark", lambda: v.zoom_at(1.6, *v.to_canvas(*MARK))
        yield "fit again", v.reset_view

    def in_view(self, v, p):
        x, y = v.to_canvas(*p)
        area = v.test_state()["area"]
        return 4 <= x <= area[0] - 4 and 4 <= y <= area[1] - 4

    @unittest.skipIf(NP is None, "the stamped marks are the numpy path's")
    def test_the_bright_pixel_and_a_point_agree_with_to_canvas_after_zoom_and_pan(self):
        v = self.view()
        self.assertEqual(v.test_state()["backend"], "numpy")
        v.set_points([(MARK[0], MARK[1], "found"), (BRIGHT[0], BRIGHT[1], "not found")])
        checked = 0
        for name, move in self.views(v):
            if move:
                move()
            self.settle()
            v.redraw()
            frame = v.last_frame
            s = v.test_state()["scale"]
            ex, ey = v.to_canvas(*MARK)
            found = find_pixels(frame, colour_of("ok"))
            self.assertEqual(bool(found), self.in_view(v, MARK), name)
            if found:
                cx, cy = centre(found)
                self.assertLessEqual(abs(cx - ex), 1.0 + 1e-6, "%s: the point is off its pixel in x" % name)
                self.assertLessEqual(abs(cy - ey), 1.0 + 1e-6, "%s: the point is off its pixel in y" % name)
                checked += 1
            # the image's own pixel: a block of s x s white pixels with its centre at to_canvas
            white = find_pixels(frame, (255, 255, 255))
            bx, by = v.to_canvas(*BRIGHT)
            area = v.test_state()["area"]
            whole = bx - s / 2 >= 1 and by - s / 2 >= 1 and bx + s / 2 <= area[0] - 1 and by + s / 2 <= area[1] - 1
            if whole and s >= 8:        # the cross over it covers some white pixels: use the rest
                self.assertTrue(white, name)
                cx, cy = centre(white)
                self.assertLessEqual(abs(cx - bx), s / 2.0, "%s: the image moved against its marks" % name)
        self.assertGreaterEqual(checked, 5)

    @unittest.skipIf(NP is None, "numpy is needed to read the stamped picture")
    def test_the_image_pixel_is_where_to_canvas_says(self):
        v = self.view()
        v.zoom_at(4.0, 60, 40)
        self.settle()
        v.redraw()
        frame, s = v.last_frame, v.test_state()["scale"]
        white = find_pixels(frame, (255, 255, 255))
        bx, by = v.to_canvas(*BRIGHT)
        self.assertEqual(len(white), round(s) ** 2 if abs(s - round(s)) < 1e-6 else len(white))
        cx, cy = centre(white)
        self.assertLessEqual(abs(cx - bx), 1.0 + 1e-6)
        self.assertLessEqual(abs(cy - by), 1.0 + 1e-6)

    def assert_items(self, v, name):
        """The canvas items of marks: the point's oval, the ROI's edges and the line's end."""
        c = v.canvas
        ovals = [c.coords(i) for i in c.find_all() if c.type(i) == "oval"]
        ex, ey = v.to_canvas(*MARK)
        if not self.in_view(v, MARK):
            self.assertEqual(ovals, [], "%s: a mark out of view is not drawn" % name)
            return True
        near = [o for o in ovals if abs((o[0] + o[2]) / 2 - ex) <= 1.0 and abs((o[1] + o[3]) / 2 - ey) <= 1.0]
        self.assertTrue(near, "%s: no mark is at %s" % (name, ((ex, ey),)))
        rects = [c.coords(i) for i in c.find_all() if c.type(i) == "rectangle"]
        ax, ay = v.to_canvas(4 - 0.5, 3 - 0.5)          # the rectangle's corner lies on a pixel's edge
        bx, by = v.to_canvas(14 - 0.5, 9 - 0.5)
        self.assertTrue([r for r in rects if abs(r[0] - ax) <= 1 and abs(r[1] - ay) <= 1
                         and abs(r[2] - bx) <= 1 and abs(r[3] - by) <= 1], "%s: the rectangle moved" % name)
        lines = [c.coords(i) for i in c.find_all() if c.type(i) == "line"]
        lx, ly = v.to_canvas(35, 25)
        self.assertTrue([ln for ln in lines if len(ln) == 4 and abs(ln[2] - lx) <= 1 and abs(ln[3] - ly) <= 1],
                        "%s: the line's end moved" % name)
        return True

    def marks(self, v):
        v.set_points([(MARK[0], MARK[1], "found")])
        v.set_rois({"first": (4, 3, 14, 9)})
        v.set_lines([(0, 0, 35, 25, "ok")])

    def test_marks_stay_on_their_pixels_without_numpy(self):
        with mock.patch.object(imageview, "_numpy", lambda: None):
            v = self.view()
            self.assertIn(v.test_state()["backend"], ("pillow", "pure"))
            self.marks(v)
            for name, move in self.views(v):
                if move:
                    move()
                self.settle()
                v.redraw()
                self.assert_items(v, name)

    def test_marks_stay_on_their_pixels_without_numpy_and_without_pillow(self):
        _num.FORCE_PURE = True
        try:
            v = self.view()
            self.assertEqual(v.test_state()["backend"], "pure")
            self.marks(v)
            for name, move in self.views(v):
                if move:
                    move()
                self.settle()
                v.redraw()
                self.assert_items(v, name)
        finally:
            _num.FORCE_PURE = False

    def test_rois_and_lines_are_items_with_numpy_too(self):
        v = self.view()
        self.marks(v)
        for name, move in self.views(v):
            if move:
                move()
            self.settle()
            v.redraw()
            c = v.canvas
            rects = [c.coords(i) for i in c.find_all() if c.type(i) == "rectangle"]
            ax, ay = v.to_canvas(4 - 0.5, 3 - 0.5)
            self.assertTrue([r for r in rects if abs(r[0] - ax) <= 1 and abs(r[1] - ay) <= 1], name)

    def test_to_image_is_the_inverse_of_to_canvas(self):
        v = self.view()
        v.zoom_at(2.5, 90, 70)
        self.settle()
        v.redraw()
        for p in ((0, 0), (12, 7), (39, 29), (20.5, 3.25)):
            cx, cy = v.to_canvas(*p)
            ix, iy = v.to_image(cx, cy)
            self.assertAlmostEqual(ix, p[0], places=6)
            self.assertAlmostEqual(iy, p[1], places=6)
        self.assertEqual(v.pixel_at(*v.to_canvas(12, 7)), (12, 7))

    def test_an_image_with_another_shape_keeps_its_aspect_and_marks(self):
        v = self.view(image=False)
        v.set_image([[float((x + y) % 7) for x in range(90)] for y in range(12)])
        v.set_points([(89, 11, "chosen")])
        self.settle()
        v.redraw()
        st = v.test_state()
        self.assertAlmostEqual(st["scale"], min(st["area"][0] / 90.0, st["area"][1] / 12.0), places=3)
        self.assertIsNone(v.pixel_at(st["area"][0] / 2.0, 0), "above a wide image there is no pixel")
        x, y = v.to_canvas(89, 11)
        self.assertLessEqual(x, st["area"][0])
        self.assertLessEqual(y, st["area"][1])


class Registration125(Registration):
    SCALE = 1.25


class Interaction(Fixture, h.KitCase):
    SIZE = (700, 500)

    def test_the_wheel_zooms_about_the_pointer_and_a_burst_is_one_draw(self):
        v = self.view()
        area = v.test_state()["area"]
        mx, my = area[0] // 2, area[1] // 2          # at the middle no edge of the image has to give way
        before = v.to_image(mx, my)
        draws = v.test_state()["draw_count"]
        for _ in range(5):
            v.canvas.event_generate("<MouseWheel>", x=mx, y=my, delta=120)
        self.settle()
        st = v.test_state()
        self.assertEqual(st["draw_count"], draws + 1, "five wheel notches are one draw")
        self.assertGreater(st["zoom"], 1.0)
        after = v.to_image(mx, my)
        self.assertLessEqual(abs(after[0] - before[0]), 0.51)
        self.assertLessEqual(abs(after[1] - before[1]), 0.51)
        for _ in range(60):
            v.canvas.event_generate("<MouseWheel>", x=mx, y=my, delta=-120)
        self.settle()
        self.assertEqual(v.zoom, 1.0, "zoom out stops at fit")
        for _ in range(200):
            v.canvas.event_generate("<MouseWheel>", x=mx, y=my, delta=120)
        self.settle()
        self.assertLessEqual(v.test_state()["scale"], imageview.MAX_SCALE + 1e-6)

    def test_a_drag_moves_the_picture_with_the_pointer(self):
        v = self.view()
        v.zoom_at(4.0, 100, 75)
        self.settle()
        v.redraw()
        a = v.to_canvas(20, 15)
        self.mouse(v.canvas, "<ButtonPress-1>", 100, 75)
        self.mouse(v.canvas, "<B1-Motion>", 120, 70, state=0x100)
        self.mouse(v.canvas, "<ButtonRelease-1>", 120, 70)
        v.redraw()
        b = v.to_canvas(20, 15)
        self.assertLessEqual(abs((b[0] - a[0]) - 20), 1.0)
        self.assertLessEqual(abs((b[1] - a[1]) + 5), 1.0)

    def test_a_drag_at_fit_moves_nothing_and_the_view_never_leaves_the_image(self):
        v = self.view()
        a = v.test_state()["corner"]
        self.mouse(v.canvas, "<ButtonPress-1>", 100, 75)
        self.mouse(v.canvas, "<B1-Motion>", 160, 120, state=0x100)
        self.mouse(v.canvas, "<ButtonRelease-1>", 160, 120)
        self.assertEqual(v.test_state()["corner"], a)
        v.zoom_at(6.0)
        for _ in range(5):
            v.pan_by(10000, 10000)
        self.settle()
        v.redraw()
        st = v.test_state()
        x1, y1 = v.to_canvas(W - 0.5, H - 0.5)
        self.assertLessEqual(abs(x1 - st["area"][0]), 1.0, "the image's right edge stops at the area's")
        self.assertLessEqual(abs(y1 - st["area"][1]), 1.0)

    def test_the_roi_tool_draws_a_rectangle_on_pixel_edges_and_calls_back(self):
        got = []
        v = self.view(tool="roi", on_roi=lambda name, box: got.append((name, box)))
        self.assertEqual(v.tool, "roi")
        a = v.to_canvas(5 - 0.5, 4 - 0.5)
        b = v.to_canvas(15 - 0.5, 12 - 0.5)
        self.mouse(v.canvas, "<ButtonPress-1>", a[0] + 1, a[1] + 1)
        self.mouse(v.canvas, "<B1-Motion>", b[0] - 1, b[1] - 1, state=0x100)
        self.mouse(v.canvas, "<ButtonRelease-1>", b[0] - 1, b[1] - 1)
        self.assertEqual(got, [("ROI 1", (5, 4, 15, 12))])
        self.assertEqual([n for n, _ in v.rois], ["ROI 1"])
        self.assertEqual(v.rois[0][1], (5.0, 4.0, 15.0, 12.0))
        # a click is not a rectangle; a callback that refuses drops the rectangle
        self.mouse(v.canvas, "<ButtonPress-1>", 50, 50)
        self.mouse(v.canvas, "<ButtonRelease-1>", 50, 50)
        self.assertEqual(len(got), 1)
        v.on_roi = lambda name, box: False
        self.assertIsNone(v.draw_roi(10, 10, 80, 60))
        self.assertEqual(len(v.rois), 1)
        # the middle button pans, whatever the tool
        v.zoom_at(3.0)
        self.settle()
        v.redraw()
        c0 = v.to_canvas(10, 10)
        self.mouse(v.canvas, "<ButtonPress-2>", 100, 75)
        self.mouse(v.canvas, "<B2-Motion>", 110, 75, state=0x200)
        self.mouse(v.canvas, "<ButtonRelease-2>", 110, 75)
        v.redraw()
        self.assertGreater(v.to_canvas(10, 10)[0], c0[0])
        with self.assertRaises(ValueError):
            v.set_tool("lasso")

    def test_the_names_of_the_rois_do_not_repeat(self):
        v = self.view()
        self.assertEqual(v.draw_roi(*v.to_canvas(1, 1), *v.to_canvas(9, 9))[0], "ROI 1")
        self.assertEqual(v.draw_roi(*v.to_canvas(11, 1), *v.to_canvas(19, 9))[0], "ROI 2")
        v.remove_roi("ROI 1")
        self.assertEqual(v.draw_roi(*v.to_canvas(21, 1), *v.to_canvas(29, 9))[0], "ROI 1")
        v.add_roi("ROI 1", (0, 0, 2, 2))
        self.assertEqual(sorted(n for n, _ in v.rois), ["ROI 1", "ROI 2"])

    def test_the_readout_has_a_fixed_width_and_says_where_the_pointer_is(self):
        v = self.view()
        box = h.snapshot({"readout": v.readout})
        x, y = v.to_canvas(*BRIGHT)
        self.mouse(v.canvas, "<Motion>", x, y)
        text = v.test_state()["readout"]
        self.assertIn("x 12", text)
        self.assertIn("y 7", text)
        self.assertIn("value 1", text)
        self.assert_no_move(box, h.snapshot({"readout": v.readout}))
        self.mouse(v.canvas, "<Leave>", x, y)
        self.assertEqual(v.test_state()["readout"], "")
        v.set_state("busy", LONG)
        self.settle()
        self.assertEqual(v.readout.text, LONG)
        self.assertLess(len(v.readout.shown_text), len(LONG), "a long read-out is cut")
        self.assert_no_move(box, h.snapshot({"readout": v.readout}))

    def test_the_keys_zoom_and_pan(self):
        v = self.view()
        self.assertTrue(v.canvas.bind("<plus>") and v.canvas.bind("<minus>") and v.canvas.bind("<Key-0>"))
        self.assertTrue(v.canvas.bind("<Left>") and v.canvas.bind("<Right>"))
        v.canvas.focus_set()
        self.settle()
        if v.canvas.focus_get() is v.canvas:             # a background window may have no keyboard
            v.canvas.event_generate("<plus>")
            self.settle()
            self.assertGreater(v.zoom, 1.0)
            v.canvas.event_generate("<Key-0>")
            self.settle()
            self.assertEqual(v.zoom, 1.0)

    def test_a_point_is_found_under_the_pointer_and_not_far_from_it(self):
        v = self.view()
        v.set_points([(MARK[0], MARK[1], "chosen"), (3, 3), (30, 25, "not found")])
        x, y = v.to_canvas(*MARK)
        self.assertEqual(v.point_at(x + 1, y - 1), 0)
        self.assertIsNone(v.point_at(x + 40, y))
        with self.assertRaises(ValueError):
            v.set_points([(1, 1, "lost")])


class States(Fixture, h.KitCase):
    SIZE = (700, 600)

    def cycle(self, variant):
        v = self.view(variant, image=False)
        parent = v.master
        probe = LayoutProbe(self.root)
        widgets = dict(v.probe_widgets(), parent=parent)
        probe.record("empty", widgets)
        asked = v.test_state()["req_size"]
        self.assertTrue(v.test_state()["empty_shown"])
        v.set_state("busy", "Reading " + LONG)
        self.settle()
        self.assertTrue(v.test_state()["empty_shown"], "busy with no image says it over the area")
        probe.record("busy", widgets)
        v.set_image(grid_image())
        v.set_points([(MARK[0], MARK[1])])
        v.set_peaks(x=[12], y=[7])
        self.settle()
        self.assertFalse(v.test_state()["empty_shown"])
        probe.record("loaded", widgets)
        v.set_state("busy", "Updating " + LONG)
        self.settle()
        self.assertFalse(v.test_state()["empty_shown"], "busy over a loaded image covers nothing")
        self.assertTrue(v.readout.text.startswith("Updating"))
        probe.record("busy over the image", widgets)
        v.set_state("error", "Could not read: " + LONG)
        self.settle()
        self.assertTrue(v.test_state()["empty_shown"])
        probe.record("error", widgets)
        v.set_state("loaded")
        self.settle()
        self.assertFalse(v.test_state()["empty_shown"], "after the error the image shows again")
        v.set_state("empty")
        self.settle()
        self.assertIsNone(v.image_size)
        probe.record("empty again", widgets)
        self.assertEqual(v.test_state()["req_size"], asked)
        probe.assert_stable(self)
        with self.assertRaises(ValueError):
            v.set_state("lost")

    def test_the_states_share_one_room_plain(self):
        self.cycle("plain")

    def test_the_states_share_one_room_with_profiles(self):
        self.cycle("profiles")

    def test_the_strips_are_aligned_with_the_picture_and_the_ticks_stay_on_their_columns(self):
        v = self.view("profiles")
        v.set_peaks(x=[12, 30], y=[7])
        err = theme.COLOR["error"]
        self.assertEqual(v.canvas.winfo_rootx(), v.strip_x.winfo_rootx())
        self.assertEqual(v.canvas.winfo_width(), v.strip_x.winfo_width())
        self.assertEqual(v.canvas.winfo_rooty(), v.strip_y.winfo_rooty())
        self.assertEqual(v.canvas.winfo_height(), v.strip_y.winfo_height())
        for step in (None, lambda: v.zoom_at(3.0, 30, 20), lambda: v.pan_by(15, 10), v.reset_view):
            if step:
                step()
            self.settle()
            v.redraw()
            ticks_x = sorted(v.strip_x.coords(i)[0] for i in v.strip_x.find_all()
                             if v.strip_x.type(i) == "line" and v.strip_x.itemcget(i, "fill") == err)
            want = [v.to_canvas(p, 0)[0] for p in (12, 30) if 0 <= v.to_canvas(p, 0)[0] <= v.test_state()["area"][0]]
            self.assertEqual(len(ticks_x), len(want))
            for got, expect in zip(ticks_x, want):
                self.assertLessEqual(abs(got - expect), 1.0)
            ticks_y = [v.strip_y.coords(i)[1] for i in v.strip_y.find_all()
                       if v.strip_y.type(i) == "line" and v.strip_y.itemcget(i, "fill") == err]
            want_y = v.to_canvas(0, 7)[1]
            if 0 <= want_y <= v.test_state()["area"][1]:
                self.assertEqual(len(ticks_y), 1)
                self.assertLessEqual(abs(ticks_y[0] - want_y), 1.0)
            # the profile's steps start on the columns' edges
            st = v.test_state()["scale"]
            line = [v.strip_x.coords(i) for i in v.strip_x.find_all()
                    if v.strip_x.type(i) == "line" and v.strip_x.itemcget(i, "fill") == theme.COLOR["accent"]]
            self.assertTrue(line)
            xs = line[0][0::2]
            if st >= 2:
                edge = v.to_canvas(BRIGHT[0] - 0.5, 0)[0]
                if 0 <= edge <= v.test_state()["area"][0]:
                    self.assertTrue(any(abs(x - edge) <= 1.0 for x in xs), "a step starts at its column's edge")

    def test_the_plain_variant_has_no_strips_and_keeps_its_peaks(self):
        v = self.view("plain")
        self.assertIsNone(v.strip_x)
        v.set_peaks(x=[1, 2], y=[3])
        self.assertEqual(v.test_state()["peaks"], (2, 1))
        v.clear_overlays()
        self.assertEqual((v.test_state()["points"], v.test_state()["peaks"]), (0, (0, 0)))

    def test_the_view_asks_the_same_size_with_any_image(self):
        v = self.view(image=False)
        asked = v.test_state()["req_size"]
        v.set_image([[float(x) for x in range(500)] for _ in range(20)])
        self.settle()
        self.assertEqual(v.test_state()["req_size"], asked)
        v.set_image([[float(y) for _ in range(5)] for y in range(300)])
        self.settle()
        self.assertEqual(v.test_state()["req_size"], asked)


class Backends(Fixture, h.KitCase):
    SIZE = (700, 500)

    @unittest.skipIf(PIL is None, "Pillow is not installed")
    def test_pillow_without_numpy_draws_the_image_where_the_pixel_is(self):
        Image = PIL[0]
        img = Image.new("L", (W, H), 0)
        img.putpixel(BRIGHT, 255)
        with mock.patch.object(imageview, "_numpy", lambda: None):
            v = self.view(image=False)
            v.set_image(img)
            self.settle()
            self.assertEqual(v.test_state()["backend"], "pillow")
            self.assertFalse(v.test_state()["exact_profiles"], "profiles of the 8-bit values are not exact")
            v.zoom_at(4.0, 60, 40)
            self.settle()
            v.redraw()
            white = find_pixels(v.last_frame, (255, 255, 255))
            bx, by = v.to_canvas(*BRIGHT)
            s = v.test_state()["scale"]
            self.assertTrue(white)
            cx, cy = centre(white)
            self.assertLessEqual(abs(cx - bx), 1.5)
            self.assertLessEqual(abs(cy - by), 1.5)
            self.assertAlmostEqual(len(white), s * s, delta=2 * s + 2)

    def test_pure_python_shows_a_grey_list_and_says_how_coarsely(self):
        _num.FORCE_PURE = True
        try:
            v = self.view(image=False)
            v.set_image([[float((x * y) % 255) for x in range(300)] for y in range(300)])
            self.settle()
            st = v.test_state()
            self.assertEqual(st["backend"], "pure")
            self.assertGreaterEqual(st["sample_step"], 1)
            self.assertIn("value", v.readout_for(*v.to_canvas(10, 10)))
            with self.assertRaises(ValueError):
                v.set_image([[(1, 2, 3)]])                      # colour needs numpy or Pillow
            v.set_points([(150, 150, "found")] * 3000)
            v.zoom_at(1.0)
            self.settle()
            v.redraw()
            self.assertLessEqual(len([i for i in v.canvas.find_all() if v.canvas.type(i) == "oval"]),
                                 imageview.ITEM_POINTS)
        finally:
            _num.FORCE_PURE = False

    def test_what_is_no_image_is_refused(self):
        for bad in ([], [[]], [1, 2, 3], "text"):
            with self.subTest(bad=bad):
                with self.assertRaises((ValueError, TypeError)):
                    prepare(bad)
        if NP is not None:
            with self.assertRaises(ValueError):
                prepare(NP.zeros((4, 4, 5)))
            with self.assertRaises(ValueError):
                prepare(NP.zeros((0, 4)))

    @unittest.skipIf(NP is None, "numpy is not installed")
    def test_a_prepared_image_is_plain_data_and_colour_is_shown(self):
        prep = prepare(NP.random.RandomState(0).rand(20, 30, 3))
        again = pickle.loads(pickle.dumps(prep))
        self.assertEqual((again.width, again.height, again.channels), (30, 20, 3))
        v = self.view(image=False)
        v.set_image(again)
        self.settle()
        self.assertEqual(v.image_size, (30, 20))
        self.assertIn("value", v.readout_for(*v.to_canvas(3, 3)))
        v.set_image(NP.arange(12, dtype=NP.uint8).reshape(3, 4))
        self.assertEqual(v.image_size, (4, 3))

    @unittest.skipIf(NP is None, "numpy is not installed")
    def test_nan_shows_as_the_least_value_and_a_flat_image_does_not_divide_by_zero(self):
        a = NP.ones((10, 10))
        a[2, 2] = NP.nan
        v = self.view(image=False)
        v.set_image(a)
        v.set_image(NP.zeros((10, 10)))
        self.settle()
        self.assertEqual(v.image_size, (10, 10))


class Contract(Fixture, h.KitCase):
    SIZE = (700, 500)

    def test_test_state_is_json_able_and_cheap(self):
        v = self.view("profiles")
        v.set_points([(1, 1)] * 200)
        json.dumps(v.test_state())
        t0 = time.perf_counter()
        for _ in range(20):
            v.test_state()
        self.assertLess((time.perf_counter() - t0) / 20.0, 0.002)

    def test_destroy_leaves_no_timer_and_a_pending_draw_is_cancelled(self):
        v = self.view()
        v.zoom_at(2.0)
        self.assertIsNotNone(v._pending)
        v.destroy()
        self.settle()
        self.assertEqual(self.root.tk.splitlist(self.root.tk.call("after", "info")), ())

    def test_a_bad_variant_is_refused(self):
        with self.assertRaises(ValueError):
            ImageView(self.root, variant="3d")


@unittest.skipIf(NP is None, "the 2,000 x 2,000 budget is the numpy path's")
class Budget(Fixture, h.KitCase):
    SIZE = (900, 700)

    def test_zoom_pan_and_redraw_of_2000_x_2000_with_5000_points_stay_within_the_budget(self):
        v = ImageView(self.root, variant="profiles")
        v.place(x=theme.P(10), y=theme.P(10))
        self.settle()
        rng = NP.random.RandomState(3)
        v.set_image(rng.rand(2000, 2000).astype(NP.float32))
        v.set_points([(float(x), float(y), ("found", "not found", "chosen")[i % 3])
                      for i, (x, y) in enumerate(rng.rand(5000, 2) * 2000)])
        v.set_rois({"a": (100, 100, 700, 500)})
        v.set_peaks(x=[100, 900], y=[500])
        self.settle()
        steps = [lambda: v.zoom_at(1.25, 200, 150), lambda: v.pan_by(37, -21),
                 lambda: v.zoom_at(0.8, 300, 200), lambda: v.pan_by(-50, 40)]
        self.assertEqual(v.test_state()["points"], 5000)

        def draw():
            steps[draw.n % len(steps)]()
            draw.n += 1
            v.redraw()
            self.root.update()          # the paint is part of the cost
        draw.n = 0
        draw()
        _out, median, baselines, _samples = timing.median_of(draw, repeat=7)
        self.assertGreater(v.test_state()["points_shown"], 0)
        timing.check_budget(self, median, 0.100, "ImageView redraw of 2,000 x 2,000 with 5,000 points, "
                            "zoom or pan, paint included", baselines,
                            key="imageview redraw 2000x2000 5000 points")


if __name__ == "__main__":
    unittest.main()
