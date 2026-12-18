"""Serve a screen set on this machine only, so that the page's Submit can save its feedback.

    python -m tools.wireframe.serve docs/wireframes/recipe          (or its round-N folder)

- Binds to 127.0.0.1 on a free port and prints the URL; it never opens a browser.
- Refuses any client that is not on the loopback address, and any request whose Host or Origin
  is not this address and port.
- Serves index.html only. No other file and no directory listing.
- POST /submit writes feedback.json and feedback.md into the LATEST round's folder, builds index.html
  again so that a reload shows the new feedback, and then the server stops by itself.
  Ctrl+C stops it earlier.
"""
import argparse
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from tools.wireframe import feedback, render, rounds

LOOPBACK = ("127.0.0.1", "::1", "::ffff:127.0.0.1")
MAX_BODY = 8 * 1024 * 1024


def client_allowed(address):
    """True only for the loopback address."""
    return address in LOOPBACK


class Handler(BaseHTTPRequestHandler):
    server_version = "wireframe"
    protocol_version = "HTTP/1.0"

    def log_message(self, fmt, *args):             # quiet: one line per submit is printed by the server
        pass

    def _send(self, code, body, ctype="text/plain; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _guard(self):
        """True when the request may go on; otherwise the refusal has been sent."""
        if not self.server.client_ok(self.client_address[0]):
            self._send(403, "this server answers the machine it runs on only")
            return False
        host = (self.headers.get("Host") or "").lower()
        if host not in self.server.own_hosts():
            self._send(403, "unexpected Host header")
            return False
        origin = self.headers.get("Origin")
        if origin and origin.lower() not in ("http://" + h for h in self.server.own_hosts()):
            self._send(403, "unexpected Origin")
            return False
        return True

    def do_GET(self):
        if not self._guard():
            return
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            index = os.path.join(self.server.set_dir, "index.html")
            if not os.path.isfile(index):
                self._send(404, "index.html is not there yet: run python -m tools.wireframe.render first")
                return
            with open(index, "rb") as fh:
                self._send(200, fh.read(), "text/html; charset=utf-8")
        else:
            self._send(404, "not found")

    do_HEAD = do_GET

    def do_POST(self):
        if not self._guard():
            return
        if self.path.split("?", 1)[0] != "/submit":
            self._send(404, "not found")
            return
        try:
            n = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_BODY:
            self._send(400, "a body of 1 byte to %d MB is expected" % (MAX_BODY // (1024 * 1024)))
            return
        try:
            fb = json.loads(self.rfile.read(n).decode("utf-8"))
            feedback.validate(fb)
        except (ValueError, UnicodeDecodeError) as e:       # FeedbackError is a ValueError
            self._send(400, str(e))
            return
        found = rounds.list_rounds(self.server.set_dir)
        latest_n, latest = found[-1]
        if fb["round"] != latest_n:
            self._send(409, "the page is for round %d but the latest round is %d: reload the page"
                       % (fb["round"], latest_n))
            return
        paths = feedback.write(latest, fb)
        try:
            render.render(self.server.set_dir)
        except (ValueError, OSError):
            pass                                          # the feedback is saved; render can be run again
        self.server.saved = paths
        self._send(200, json.dumps({"ok": True, "saved": [os.path.basename(p) for p in paths]}),
                   "application/json; charset=utf-8")
        threading.Thread(target=self.server.shutdown, daemon=True).start()


class Server(HTTPServer):
    def __init__(self, set_dir, host="127.0.0.1", port=0):
        if host not in ("127.0.0.1", "localhost"):
            raise ValueError("the wireframe server binds to 127.0.0.1 only (got %r)" % host)
        HTTPServer.__init__(self, ("127.0.0.1", port), Handler)
        self.set_dir = set_dir
        self.saved = None

    def client_ok(self, address):
        return client_allowed(address)

    def own_hosts(self):
        port = self.server_address[1]
        return ("127.0.0.1:%d" % port, "localhost:%d" % port)


def make_server(folder, port=0):
    """A server for a screen-set folder (or one of its round folders); not started."""
    set_dir = rounds.set_folder(folder)
    if not rounds.list_rounds(set_dir):
        raise ValueError("no round-N/wireframe.json under %s" % set_dir)
    return Server(set_dir, "127.0.0.1", port)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m tools.wireframe.serve", description=__doc__.split("\n")[0])
    p.add_argument("folder", help="the screen-set folder (or one of its round folders)")
    p.add_argument("--port", type=int, default=0, help="a fixed port (default: a free one)")
    a = p.parse_args(argv)
    try:
        server = make_server(a.folder, a.port)
    except (ValueError, OSError) as e:
        print("serve: %s" % e)
        return 2
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    latest = rounds.list_rounds(server.set_dir)[-1][0]
    if not os.path.isfile(os.path.join(server.set_dir, "index.html")):
        render.render(server.set_dir)
    print("Round %d is at %s" % (latest, url))
    print("Open it in a browser (nothing is opened for you). Submit saves into round-%d and stops this server; "
          "Ctrl+C stops it earlier." % latest)
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")
    finally:
        server.server_close()
    if server.saved:
        print("saved %s and %s" % server.saved)
    return 0


if __name__ == "__main__":
    sys.exit(main())
