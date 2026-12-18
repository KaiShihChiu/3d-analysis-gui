"""The files of the sketchpad: cases, what was sent, what was answered.

    <base>/cases/<id>/case.json      title, note, scale, the marks of each sheet, the SEM numbers
    <base>/cases/<id>/layers/<PLANE>.png   what is painted on a sheet: gray levels, SHEET_W x SHEET_H
    <base>/cases/<id>/<PLANE>.png    one picture per sheet that holds something, made on Send
    <base>/cases/<id>/reply.md       the assistant's reading (written by the assistant)
    <base>/cases/<id>/claude.png     the assistant's own picture of what it understood (optional)
    <base>/outbox/<stamp>-<id>-<kind>.json   one file per thing sent: the notification
    <base>/outbox/seen/              the notifications the assistant has read
    <base>/outbox/.watching          touched every few seconds while the assistant waits
"""
import io
import json
import os
import re
import time

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(os.path.dirname(HERE), "docs", "owner-sketches")

PLANES = (("XY", "XY  top view (the SEM image)"),
          ("XZ", "XZ  cross section"),
          ("YZ", "YZ  cross section"),
          ("PX", "Profile along x"),
          ("PY", "Profile along y"))
PLANE_KEYS = tuple(k for k, _ in PLANES)
SHEET_W, SHEET_H = 1200, 800        # the sheet's own units; the window scales it to fit
GRID = 50                           # one grid square, in sheet units
GRAYS = ("#000000", "#404040", "#808080", "#c0c0c0", "#ffffff")
GRAY_NAMES = ("black", "dark", "mid", "bright", "white")
MARK = "#e11d48"                    # dimensions, ROI boxes, the best point, labels
WATCH_FRESH_S = 15.0                # a heartbeat older than this means nobody is waiting


def new_case(title="") -> dict:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return {"id": stamp, "title": title or "case " + stamp, "note": "", "nm_per_grid": "",
            "status": "draft", "created": stamp, "updated": stamp, "sent": "", "rev": 0,
            "background": {"XY": 1, "XZ": 1, "YZ": 1, "PX": 4, "PY": 4},
            "sheets": {k: [] for k in PLANE_KEYS}, "painted": {k: False for k in PLANE_KEYS}}


def good_id(cid) -> bool:
    """A case id is a folder name of letters, digits and dashes: nothing that walks a path."""
    return bool(re.match(r"^[0-9A-Za-z][0-9A-Za-z-]{0,63}$", str(cid)))


def case_dir(base, cid) -> str:
    return os.path.join(base, "cases", cid)


def _write(path, text) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def save_case(base, case) -> None:
    case["updated"] = time.strftime("%Y%m%d-%H%M%S")
    _write(os.path.join(case_dir(base, case["id"]), "case.json"),
           json.dumps(case, ensure_ascii=False, indent=1))


def load_case(base, cid) -> dict:
    with open(os.path.join(case_dir(base, cid), "case.json"), encoding="utf-8") as f:
        case = json.load(f)
    blank = new_case()
    for key in ("background", "sheets", "painted"):
        for plane in PLANE_KEYS:
            case.setdefault(key, {}).setdefault(plane, blank[key][plane])
    return case


def list_cases(base) -> list:
    """Every case, newest first, as dicts (unreadable folders are skipped)."""
    root = os.path.join(base, "cases")
    out = []
    for name in sorted(os.listdir(root), reverse=True) if os.path.isdir(root) else []:
        try:
            out.append(load_case(base, name))
        except (OSError, ValueError):
            continue
    return out


def drawn(case) -> list:
    """The planes of the case that hold paint or at least one shape, in the order of PLANES."""
    return [k for k in PLANE_KEYS if case["sheets"].get(k) or case.get("painted", {}).get(k)]


def layer_path(base, cid, plane) -> str:
    return os.path.join(case_dir(base, cid), "layers", plane + ".png")


def save_layer(base, cid, plane, data) -> None:
    """Keep the painted sheet (png bytes) as gray levels of the sheet's size; anything else
    raises ValueError."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        raise ValueError("not a picture")
    if img.size != (SHEET_W, SHEET_H):
        raise ValueError("a sheet is %d x %d" % (SHEET_W, SHEET_H))
    if img.mode in ("RGBA", "LA"):                       # a clear pixel is a white one
        white = Image.new("RGBA", img.size, "#ffffff")
        img = Image.alpha_composite(white, img.convert("RGBA"))
    path = layer_path(base, cid, plane)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.convert("L").save(path + ".tmp", "PNG")
    os.replace(path + ".tmp", path)


def load_layer(base, cid, plane):
    """The painted sheet as a gray picture, or None when nothing was painted on it."""
    try:
        with Image.open(layer_path(base, cid, plane)) as img:
            return img.convert("L")
    except OSError:
        return None


def reply_path(base, cid) -> str:
    return os.path.join(case_dir(base, cid), "reply.md")


def reply_of(base, case) -> tuple:
    """(text, fresh): the assistant's last answer for the case ("" when there is none) and
    whether it was written after what the owner asked last (a Send or a "Not right")."""
    path = reply_path(base, case["id"])
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        return text, os.path.getmtime(path) >= case.get("asked_at", 0)
    except OSError:
        return "", False


def status_of(base, case) -> str:
    """draft | sent | answered | confirmed | not right, as the list shows it."""
    status = case.get("status", "draft")
    if status in ("sent", "not right") and reply_of(base, case)[1]:
        return "answered"
    return status


def post(base, case, kind, files=(), comment="") -> str:
    """Write one notification file and return its path. kind: sent | confirmed | feedback."""
    now = time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now)) + "-%03d" % int(now % 1 * 1000)
    path = os.path.join(base, "outbox", "%s-%s-%s.json" % (stamp, case["id"], kind))
    while os.path.exists(path):                 # two in one millisecond: keep both, in order
        path = path[:-5] + "x.json"
    _write(path, json.dumps({"case": case["id"], "title": case["title"], "kind": kind,
                             "rev": case.get("rev", 0), "planes": drawn(case),
                             "files": list(files), "comment": comment, "at": stamp},
                            ensure_ascii=False, indent=1))
    return path


def pending(base) -> list:
    """The notification files nobody has read yet, oldest first."""
    root = os.path.join(base, "outbox")
    if not os.path.isdir(root):
        return []
    return [os.path.join(root, n) for n in sorted(os.listdir(root)) if n.endswith(".json")]


def mark_seen(path) -> str:
    seen = os.path.join(os.path.dirname(path), "seen")
    os.makedirs(seen, exist_ok=True)
    target = os.path.join(seen, os.path.basename(path))
    os.replace(path, target)
    return target


def heartbeat(base) -> None:
    path = os.path.join(base, "outbox", ".watching")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(str(time.time()))


def watching(base) -> bool:
    try:
        return time.time() - os.path.getmtime(os.path.join(base, "outbox", ".watching")) < WATCH_FRESH_S
    except OSError:
        return False
