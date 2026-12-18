"""The sketchpad's desk: a small web server on this machine only (127.0.0.1), the page it
serves, and what the page asks of it. Nothing here talks to anything outside the machine.

    GET  /                               the page
    GET  /api/cases                      every case: id, title, status
    POST /api/cases                      a new case                 {"copy": "<id>"} copies one
    GET  /api/case/<id>                  the case and its state
    PUT  /api/case/<id>                  what the page keeps of the case
    GET  /api/case/<id>/layer/<PLANE>    the paint of a sheet (png)
    PUT  /api/case/<id>/layer/<PLANE>    keep the paint of a sheet (png)
    GET  /api/case/<id>/sem.png          the top view as a SEM image, as kept now
    GET  /api/case/<id>/state            status, the reading, whether somebody waits
    GET  /api/case/<id>/claude.png       the assistant's picture
    POST /api/case/<id>/send             make the pictures and the notification
    POST /api/case/<id>/feedback         {"right": bool, "comment": str}

A request that changes something must carry the header X-Sketchpad (a page of another site
cannot send it), and every request must name this machine as its host.
"""
import io
import json
import os
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw

from . import render, simulate, store
from .store import PLANE_KEYS

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PAGE_KEYS = ("title", "note", "nm_per_grid", "background", "sheets", "sem", "painted")
MARKS = ("text", "dim", "roi", "point")
MAX_BODY = 24 * 1024 * 1024
LOCK = threading.Lock()                 # one change of the files at a time


class Refused(Exception):
    def __init__(self, code, words):
        Exception.__init__(self, words)
        self.code, self.words = code, words


# ------------------------------------------------------------------ what the page asks

def state_of(base, case) -> dict:
    text, fresh = store.reply_of(base, case)
    picture = os.path.join(store.case_dir(base, case["id"]), "claude.png")
    return {"id": case["id"], "title": case["title"], "status": store.status_of(base, case),
            "reply": text, "fresh": fresh, "sent": case.get("sent", ""), "rev": case.get("rev", 0),
            "picture": int(os.path.getmtime(picture)) if os.path.exists(picture) else 0,
            "drawn": store.drawn(case), "watching": store.watching(base)}


def settle(base, cid) -> dict:
    """The case, with any structure that was drawn as shapes (the first sketchpad's boxes,
    ellipses and pen lines) painted into its sheet, so the page shows and keeps it."""
    case = store.load_case(base, cid)
    changed = False
    for plane in PLANE_KEYS:
        drawn = [s for s in case["sheets"][plane] if s.get("kind") in simulate.STRUCTURE]
        if not drawn:
            continue
        level = int(store.GRAYS[case["background"][plane]][1:3], 16)
        layer = store.load_layer(base, cid, plane) or Image.new("L", (store.SHEET_W, store.SHEET_H), level)
        layer = layer.convert("RGB")
        d = ImageDraw.Draw(layer)
        for s in drawn:
            render.draw_shape(d, s)
        out = io.BytesIO()
        layer.save(out, "PNG")
        store.save_layer(base, cid, plane, out.getvalue())
        case["sheets"][plane] = [s for s in case["sheets"][plane] if s not in drawn]
        case["painted"][plane] = changed = True
    if changed:
        store.save_case(base, case)
    return case


def clean_marks(shapes) -> list:
    """The marks a page may keep on a sheet: known kinds, numbers for points, short words."""
    out = []
    for s in shapes if isinstance(shapes, list) else []:
        if not isinstance(s, dict) or s.get("kind") not in MARKS:
            continue
        try:
            pts = [float(v) for v in s.get("pts", [])][:4]
        except (TypeError, ValueError):
            continue
        if len(pts) >= (2 if s["kind"] in ("text", "point") else 4):
            out.append({"kind": s["kind"], "pts": pts, "text": str(s.get("text", ""))[:120]})
    return out


def keep(base, cid, page) -> dict:
    """Take what the page holds of the case into the stored one; the rest (status, what was
    sent and when) stays the server's."""
    case = store.load_case(base, cid)
    if isinstance(page.get("title"), str) and page["title"].strip():
        case["title"] = page["title"].strip()[:120]
    for key in ("note", "nm_per_grid"):
        if isinstance(page.get(key), (str, int, float)):
            case[key] = str(page[key])[:4000].strip()
    for plane in PLANE_KEYS:
        background = (page.get("background") or {}).get(plane)
        if isinstance(background, int) and 0 <= background < len(store.GRAYS):
            case["background"][plane] = background
        if isinstance(page.get("sheets"), dict) and plane in page["sheets"]:
            case["sheets"][plane] = clean_marks(page["sheets"][plane])
        if isinstance(page.get("painted"), dict) and plane in page["painted"]:
            case["painted"][plane] = bool(page["painted"][plane])
    if isinstance(page.get("sem"), dict):
        case["sem"] = simulate.settings({"sem": page["sem"]})
    store.save_case(base, case)
    return case


def new_case(base, copy="") -> dict:
    case = store.new_case()
    while os.path.exists(store.case_dir(base, case["id"])):      # two made in one second
        case["id"] += "a"
    if copy:
        old = store.load_case(base, copy)
        for key in PAGE_KEYS:
            if key in old:
                case[key] = json.loads(json.dumps(old[key]))
        case["title"] = (old["title"] + " (copy)")[:120]
        layers = os.path.join(store.case_dir(base, copy), "layers")
        if os.path.isdir(layers):
            shutil.copytree(layers, os.path.join(store.case_dir(base, case["id"]), "layers"))
    store.save_case(base, case)
    return case


def sem_png(base, cid) -> bytes:
    case = store.load_case(base, cid)
    out = io.BytesIO()
    Image.fromarray(simulate.simulate(case, layer=store.load_layer(base, cid, "XY")), "L").save(out, "PNG")
    return out.getvalue()


def send(base, cid) -> dict:
    """Make the picture of every sheet that holds something, the top view as a SEM image, and
    one notification. Returns the state, with "sent": False when nothing is drawn."""
    case = store.load_case(base, cid)
    planes = store.drawn(case)
    if not planes:
        return dict(state_of(base, case), ok=False)
    folder = store.case_dir(base, cid)
    files = []
    for plane in PLANE_KEYS:
        path = os.path.join(folder, plane + ".png")
        if plane in planes:
            render.sheet_image(case, plane, store.load_layer(base, cid, plane)).save(path)
            files.append(path)
        elif os.path.exists(path):
            os.remove(path)
    sem = simulate.simulate(case, layer=store.load_layer(base, cid, "XY")) if "XY" in planes else None
    for name in ("SEM.png", "sem_raw.png"):
        path = os.path.join(folder, name)
        if sem is not None:
            (simulate.picture(case, sem) if name == "SEM.png" else Image.fromarray(sem, "L")).save(path)
            files.append(path)
        elif os.path.exists(path):
            os.remove(path)
    case.update(rev=case.get("rev", 0) + 1, status="sent", sent=time.strftime("%Y-%m-%d %H:%M"),
                asked_at=time.time())
    store.save_case(base, case)
    store.post(base, case, "sent", files)
    return dict(state_of(base, case), ok=True)


def feedback(base, cid, right, comment) -> dict:
    case = store.load_case(base, cid)
    comment = str(comment or "").strip()[:2000]
    if not store.reply_of(base, case)[0]:
        return dict(state_of(base, case), ok=False, why="no reading")
    if not right and not comment:
        return dict(state_of(base, case), ok=False, why="no comment")
    case.update(status="confirmed" if right else "not right", asked_at=time.time())
    store.save_case(base, case)
    store.post(base, case, "confirmed" if right else "feedback", comment=comment)
    return dict(state_of(base, case), ok=True)


# ------------------------------------------------------------------ the server

class Handler(BaseHTTPRequestHandler):
    server_version = "sketchpad"
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):               # a quiet console
        pass

    def _reply(self, code, body, kind="application/json; charset=utf-8") -> None:
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> bytes:
        size = int(self.headers.get("Content-Length") or 0)
        if size > MAX_BODY:
            raise Refused(413, "too large")
        return self.rfile.read(size) if size else b""

    def _json(self) -> dict:
        raw = self._body()
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError:
            raise Refused(400, "not json")
        if not isinstance(data, dict):
            raise Refused(400, "not an object")
        return data

    def _serve(self, method) -> None:
        base = self.server.base
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            raise Refused(403, "this machine only")
        if method != "GET" and self.headers.get("X-Sketchpad") != "1":
            raise Refused(403, "the page's own requests only")
        parts = [p for p in self.path.split("?")[0].split("/") if p]
        if method == "GET" and not parts:
            with open(os.path.join(WEB, "index.html"), "rb") as f:
                return self._reply(200, f.read(), "text/html; charset=utf-8")
        if parts == ["api", "selftest"] and method == "POST" and self.server.selftest is not None:
            self.server.selftest.append(self._json())           # the page's own walk reports here
            return self._reply(200, {"ok": True})
        if parts[:2] == ["api", "cases"] and len(parts) == 2:
            if method == "GET":
                return self._reply(200, [{"id": c["id"], "title": c["title"],
                                          "status": store.status_of(base, c)} for c in store.list_cases(base)])
            if method == "POST":
                copy = self._json().get("copy", "")
                if copy and not (store.good_id(copy) and os.path.isdir(store.case_dir(base, copy))):
                    raise Refused(404, "no such case")
                with LOCK:
                    case = new_case(base, copy)
                return self._reply(200, {"case": case, "state": state_of(base, case)})
        if parts[:2] != ["api", "case"] or len(parts) < 3:
            raise Refused(404, "nothing here")
        cid, rest = parts[2], parts[3:]
        if not store.good_id(cid) or not os.path.isfile(os.path.join(store.case_dir(base, cid), "case.json")):
            raise Refused(404, "no such case")
        if not rest:
            if method == "GET":
                with LOCK:
                    case = settle(base, cid)
                return self._reply(200, {"case": case, "state": state_of(base, case)})
            if method == "PUT":
                page = self._json()
                with LOCK:
                    case = keep(base, cid, page)
                return self._reply(200, state_of(base, case))
        elif rest[0] == "layer" and len(rest) == 2 and rest[1] in PLANE_KEYS:
            if method == "GET":
                try:
                    with open(store.layer_path(base, cid, rest[1]), "rb") as f:
                        return self._reply(200, f.read(), "image/png")
                except OSError:
                    raise Refused(404, "nothing painted")
            if method == "PUT":
                data = self._body()
                try:
                    with LOCK:
                        store.save_layer(base, cid, rest[1], data)
                except ValueError as e:
                    raise Refused(400, str(e))
                return self._reply(200, {"ok": True})
        elif rest == ["sem.png"] and method == "GET":
            return self._reply(200, sem_png(base, cid), "image/png")
        elif rest == ["state"] and method == "GET":
            return self._reply(200, state_of(base, store.load_case(base, cid)))
        elif rest == ["claude.png"] and method == "GET":
            try:
                with open(os.path.join(store.case_dir(base, cid), "claude.png"), "rb") as f:
                    return self._reply(200, f.read(), "image/png")
            except OSError:
                raise Refused(404, "no picture")
        elif rest == ["send"] and method == "POST":
            self._body()
            with LOCK:
                return self._reply(200, send(base, cid))
        elif rest == ["feedback"] and method == "POST":
            data = self._json()
            with LOCK:
                return self._reply(200, feedback(base, cid, bool(data.get("right")), data.get("comment", "")))
        raise Refused(404, "nothing here")

    def _run(self, method) -> None:
        try:
            self._serve(method)
        except Refused as e:
            self._reply(e.code, {"error": e.words})
        except (ConnectionError, BrokenPipeError):
            pass
        except Exception as e:                          # said to the page, never a silent hang
            self._reply(500, {"error": "%s: %s" % (type(e).__name__, e)})

    def do_GET(self):
        self._run("GET")

    def do_POST(self):
        self._run("POST")

    def do_PUT(self):
        self._run("PUT")


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):       # a closed tab is no fault
            ThreadingHTTPServer.handle_error(self, request, client_address)


def make_server(base=store.BASE, port=8765) -> ThreadingHTTPServer:
    """A server on this machine's own address; port 0 takes a free one."""
    server = Server(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.base = base
    server.selftest = None              # a list, in the tests: what the page's walk reported
    return server


def main(argv=None) -> int:
    import argparse
    import webbrowser
    ap = argparse.ArgumentParser(prog="python -m sketchpad")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--base", default=store.BASE)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)
    try:
        server = make_server(args.base, args.port)
    except OSError:
        url = "http://127.0.0.1:%d/" % args.port
        print("The sketchpad is already running (or the port is taken): " + url)
        if not args.no_browser:
            webbrowser.open(url)
        return 1
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("Sketchpad: %s   (this machine only; Ctrl+C ends it)" % url)
    if not args.no_browser:
        threading.Timer(0.4, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()
    return 0
