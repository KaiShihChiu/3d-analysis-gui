"""The sketchpad's desk (its server on this machine) and its page.

The page's own walk through every tool runs in a browser without a window (headless): nothing
is shown and nothing takes the foreground. It is skipped where no such browser is installed.

    python -B -m unittest sketchpad.tests.test_server
"""
import http.client
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

import numpy as np
from PIL import Image

from sketchpad import server, store

BROWSERS = ("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
            "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
            "C:/Program Files/Google/Chrome/Application/chrome.exe")
BROWSER = next((p for p in BROWSERS if os.path.exists(p)), None)
MARKS = [{"kind": "dim", "pts": [200, 350, 400, 350], "text": "28 nm"},
         {"kind": "roi", "pts": [180, 180, 300, 320], "text": "sidewall"},
         {"kind": "point", "pts": [300, 250], "text": "best point"}]


def painted() -> bytes:
    """A dark sheet with one bright box, as the page would send it."""
    a = np.full((store.SHEET_H, store.SHEET_W), 64, dtype=np.uint8)
    a[200:300, 200:400] = 255
    out = io.BytesIO()
    Image.fromarray(a, "L").convert("RGBA").save(out, "PNG")
    return out.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="sketchpad-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.server = server.make_server(self.base, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self._stop)

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def ask(self, method, path, body=None, headers=None, raw=False):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        send = {} if method == "GET" else {"X-Sketchpad": "1"}
        send.update(headers or {})
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        conn.request(method, path, body=body, headers=send)
        r = conn.getresponse()
        data = r.read()
        conn.close()
        return r.status, (data if raw else json.loads(data.decode("utf-8")))

    def new(self) -> str:
        status, got = self.ask("POST", "/api/cases", {})
        self.assertEqual(status, 200)
        return got["case"]["id"]


class DeskTest(Base):
    def test_the_page_is_served_and_asks_nothing_of_another_machine(self):
        status, page = self.ask("GET", "/", raw=True)
        self.assertEqual(status, 200)
        self.assertIn(b"Sketchpad", page)
        for outside in (b"http://", b"https://", b"//cdn", b"@import"):
            self.assertNotIn(outside, page, "the page loads everything from this machine")

    def test_a_case_is_kept_painted_imaged_sent_and_answered(self):
        cid = self.new()
        self.assertEqual([c["id"] for c in self.ask("GET", "/api/cases")[1]], [cid])
        self.assertEqual(self.ask("POST", "/api/case/%s/send" % cid, {})[1]["ok"], False, "nothing drawn yet")
        page = {"title": "  pads  ", "nm_per_grid": "50", "note": "bright pads",
                "sem": {"blur_nm": 0, "edge": 0, "noise": 0}, "painted": {"XY": True}, "background": {"XY": 1},
                "sheets": {"XY": MARKS + [{"kind": "rect", "pts": [0, 0, 9, 9]}, {"kind": "dim", "pts": ["a"]}, 7]},
                "status": "confirmed", "id": "other"}
        status, state = self.ask("PUT", "/api/case/" + cid, page)
        self.assertEqual((status, state["title"], state["status"], state["drawn"]), (200, "pads", "draft", ["XY"]))
        case = store.load_case(self.base, cid)
        self.assertEqual((case["id"], case["sheets"]["XY"]), (cid, MARKS), "only marks, and never the server's own fields")
        self.assertEqual(self.ask("PUT", "/api/case/%s/layer/XY" % cid, painted())[0], 200)
        layer = np.asarray(Image.open(io.BytesIO(self.ask("GET", "/api/case/%s/layer/XY" % cid, raw=True)[1])))
        self.assertEqual((layer.shape, int(layer[250, 300]), int(layer[10, 10])), ((800, 1200), 255, 64))
        sem = np.asarray(Image.open(io.BytesIO(self.ask("GET", "/api/case/%s/sem.png" % cid, raw=True)[1])))
        self.assertTrue(np.array_equal(sem, layer), "with no blur, glow or noise the image is the paint")
        self.ask("PUT", "/api/case/" + cid, {"sem": {"blur_nm": 10, "edge": 0, "noise": 0}})
        sem = np.asarray(Image.open(io.BytesIO(self.ask("GET", "/api/case/%s/sem.png" % cid, raw=True)[1])))
        self.assertTrue(64 < int(sem[250, 196]) < 255, "blurred by the numbers kept")

        state = self.ask("POST", "/api/case/%s/send" % cid, {})[1]
        self.assertEqual((state["ok"], state["status"], state["rev"]), (True, "sent", 1))
        folder = store.case_dir(self.base, cid)
        self.assertEqual(sorted(n for n in os.listdir(folder) if n.endswith(".png")), ["SEM.png", "XY.png", "sem_raw.png"])
        self.assertEqual(Image.open(os.path.join(folder, "XY.png")).getpixel((380, 220)), (255, 255, 255))
        self.assertEqual(Image.open(os.path.join(folder, "XY.png")).getpixel((300, 250)), (225, 29, 72), "the best point")
        with open(store.pending(self.base)[0], encoding="utf-8") as f:
            note = json.load(f)
        self.assertEqual((note["kind"], note["planes"], len(note["files"])), ("sent", ["XY"], 3))

        self.assertEqual(self.ask("POST", "/api/case/%s/feedback" % cid, {"right": True})[1]["why"], "no reading")
        with open(store.reply_path(self.base, cid), "w", encoding="utf-8") as f:
            f.write("Bright pads.")
        Image.new("RGB", (40, 30), "#336699").save(os.path.join(folder, "claude.png"))
        state = self.ask("GET", "/api/case/%s/state" % cid)[1]
        self.assertEqual((state["reply"], state["fresh"], state["status"]), ("Bright pads.", True, "answered"))
        self.assertTrue(state["picture"] > 0 and not state["watching"])
        self.assertEqual(Image.open(io.BytesIO(self.ask("GET", "/api/case/%s/claude.png" % cid, raw=True)[1])).size, (40, 30))
        self.assertEqual(self.ask("POST", "/api/case/%s/feedback" % cid, {"right": False})[1]["why"], "no comment")
        state = self.ask("POST", "/api/case/%s/feedback" % cid, {"right": False, "comment": "pitch is 28 nm"})[1]
        self.assertEqual((state["ok"], state["status"]), (True, "not right"))
        with open(store.pending(self.base)[-1], encoding="utf-8") as f:
            self.assertEqual(json.load(f)["comment"], "pitch is 28 nm")

    def test_a_copy_takes_the_paint_and_the_marks_and_starts_as_a_draft(self):
        cid = self.new()
        self.ask("PUT", "/api/case/" + cid, {"title": "pads", "painted": {"XY": True}, "sheets": {"XY": MARKS}})
        self.ask("PUT", "/api/case/%s/layer/XY" % cid, painted())
        self.ask("POST", "/api/case/%s/send" % cid, {})
        status, got = self.ask("POST", "/api/cases", {"copy": cid})
        self.assertEqual((status, got["case"]["title"], got["state"]["status"], got["case"]["sheets"]["XY"]),
                         (200, "pads (copy)", "draft", MARKS))
        self.assertNotEqual(got["case"]["id"], cid)
        self.assertEqual(int(np.asarray(store.load_layer(self.base, got["case"]["id"], "XY"))[250, 300]), 255)

    def test_structure_drawn_as_shapes_before_is_painted_into_the_sheet_when_the_case_is_opened(self):
        case = store.new_case("first case")
        case["sheets"]["XY"] = [{"kind": "rect", "pts": [200, 200, 400, 300], "gray": 4, "fill": True}] + MARKS
        store.save_case(self.base, case)
        got = self.ask("GET", "/api/case/" + case["id"])[1]
        self.assertEqual((got["case"]["sheets"]["XY"], got["case"]["painted"]["XY"], got["state"]["drawn"]),
                         (MARKS, True, ["XY"]))
        layer = np.asarray(store.load_layer(self.base, case["id"], "XY"))
        self.assertEqual((int(layer[250, 300]), int(layer[100, 100])), (255, 64))
        self.ask("PUT", "/api/case/" + case["id"], {"sheets": {"XY": MARKS[:1]}})
        self.assertEqual(int(np.asarray(store.load_layer(self.base, case["id"], "XY"))[250, 300]), 255, "kept")

    def test_what_is_not_the_pages_own_request_is_refused(self):
        cid = self.new()
        self.assertEqual(self.ask("POST", "/api/cases", {}, headers={"X-Sketchpad": "0"})[0], 403)
        self.assertEqual(self.ask("GET", "/api/cases", headers={"Host": "elsewhere.example"})[0], 403)
        self.assertEqual(self.ask("GET", "/api/case/..%2F..%2Foutbox")[0], 404)
        self.assertEqual(self.ask("GET", "/api/case/..")[0], 404)
        self.assertEqual(self.ask("POST", "/api/cases", {"copy": "nope"})[0], 404)
        self.assertEqual(self.ask("PUT", "/api/case/%s/layer/AB" % cid, painted())[0], 404)
        self.assertEqual(self.ask("PUT", "/api/case/%s/layer/XY" % cid, b"not a picture")[0], 400)
        small = io.BytesIO()
        Image.new("L", (10, 10)).save(small, "PNG")
        self.assertEqual(self.ask("PUT", "/api/case/%s/layer/XY" % cid, small.getvalue())[0], 400)
        self.assertEqual(self.ask("PUT", "/api/case/" + cid, b"[1, 2]")[0], 400)
        self.assertEqual(self.ask("GET", "/api/case/%s/layer/XY" % cid)[0], 404, "nothing was kept")
        self.assertEqual(self.ask("POST", "/api/selftest", {})[0], 404, "only a test's server takes the walk's report")


@unittest.skipUnless(BROWSER, "no Edge or Chrome to run the page without a window")
class PageTest(Base):
    def test_the_page_walks_every_tool_and_sends_a_case(self):
        self.server.selftest = []
        profile = tempfile.mkdtemp(prefix="sketchpad-browser-")
        proc = subprocess.Popen([BROWSER, "--headless=new", "--disable-gpu", "--no-first-run",
                                 "--no-default-browser-check", "--disable-extensions", "--user-data-dir=" + profile,
                                 "--window-size=1640,920", "http://127.0.0.1:%d/?selftest" % self.port],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            end = time.time() + 90
            while not self.server.selftest and time.time() < end:
                time.sleep(0.25)
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
            time.sleep(0.5)
            shutil.rmtree(profile, True)
        self.assertTrue(self.server.selftest, "the page reported nothing in 90 s")
        report = self.server.selftest[0]
        self.assertEqual(report["errors"], [], "\n".join(report["steps"]))
        self.assertGreaterEqual(len(report["steps"]), 21)
        sent = [c for c in store.list_cases(self.base) if c["status"] == "sent"]
        self.assertEqual(len(sent), 1)
        folder = store.case_dir(self.base, sent[0]["id"])
        self.assertEqual(sorted(n for n in os.listdir(folder) if n.endswith(".png")),
                         ["PX.png", "SEM.png", "XY.png", "sem_raw.png"])
        raw = np.asarray(Image.open(os.path.join(folder, "sem_raw.png")))
        self.assertEqual(raw.shape, (store.SHEET_H, store.SHEET_W))
        self.assertGreater(int(raw[200, 300]), int(raw[300, 200]) + 20, "a pad is brighter than the ground between pads")
        self.assertEqual((sent[0]["title"], sent[0]["nm_per_grid"]), ("selftest pads", "10"))


if __name__ == "__main__":
    unittest.main()
