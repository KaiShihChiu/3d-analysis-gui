"""A screen set is a folder that holds one folder per round:

    docs/wireframes/recipe/round-1/{wireframe.json, feedback.json, feedback.md}
                           round-2/{wireframe.json, changes.md, ...}
                           index.html            (written by render: every round in one file)

Round N's comments are answered in round N+1's `changes.md`. Everything here is read with UTF-8.
"""
import io
import json
import os
import re

ROUND_RE = re.compile(r"^round-(\d+)$")


def read_text(path):
    with io.open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def write_text(path, text):
    """UTF-8, LF line ends on every system, written whole or not at all."""
    tmp = path + ".part"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    if os.path.exists(path):
        os.remove(path)
    os.rename(tmp, path)


def round_number(path):
    """3 for '.../round-3' (a trailing separator is fine), None for any other folder."""
    m = ROUND_RE.match(os.path.basename(os.path.normpath(path)))
    return int(m.group(1)) if m else None


def set_folder(path):
    """The screen-set folder for a set folder or one of its round folders."""
    path = os.path.abspath(path)
    return os.path.dirname(path) if round_number(path) is not None else path


def list_rounds(set_dir):
    """[(number, folder)] of the round folders that hold a wireframe.json, in order."""
    out = []
    if os.path.isdir(set_dir):
        for name in os.listdir(set_dir):
            m = ROUND_RE.match(name)
            p = os.path.join(set_dir, name)
            if m and os.path.isfile(os.path.join(p, "wireframe.json")):
                out.append((int(m.group(1)), p))
    return sorted(out)


def round_dir(set_dir, n):
    return os.path.join(set_dir, "round-%d" % n)


def read_feedback(folder):
    """The parsed feedback.json of a round folder, or None when there is none. A file that does not
    parse or does not follow the schema raises ValueError naming the file."""
    from tools.wireframe import feedback
    path = os.path.join(folder, "feedback.json")
    if not os.path.isfile(path):
        return None
    try:
        data = json.loads(read_text(path))
    except ValueError as e:
        raise ValueError("%s is not valid JSON: %s" % (path, e))
    try:
        return feedback.validate(data)
    except feedback.FeedbackError as e:
        raise ValueError("%s: %s" % (path, e))


def round_state(fb):
    """'open' (no feedback yet), 'commented' or 'approved'."""
    if fb is None:
        return "open"
    return "approved" if fb.get("approved") else "commented"


ANSWER_RE = re.compile(r"^\s*(not\s+done|done)\b[\s:.,;-]*(.*)$", re.I)


def parse_changes(text):
    """changes.md -> {comment or mark id: {"answer": "done" | "not done" | "", "note": text}}.
    Each entry starts with `## <id> ...`; it holds `Answer: done` or `Answer: not done` and the
    words after `Note:` (or after the answer on its line)."""
    out, cur = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            parts = line[3:].split()
            cur = {"answer": "", "note": [], "in_note": False}
            if parts:
                out[parts[0]] = cur
            continue
        if cur is None or line.startswith(">"):
            continue
        low = line.strip().lower()
        if low.startswith("answer:"):
            m = ANSWER_RE.match(line.split(":", 1)[1])
            if m:
                cur["answer"] = re.sub(r"\s+", " ", m.group(1).lower())
                if m.group(2).strip():
                    cur["note"].append(m.group(2).strip())
            cur["in_note"] = False
        elif low.startswith("note:"):
            cur["in_note"] = True
            if line.split(":", 1)[1].strip():
                cur["note"].append(line.split(":", 1)[1].strip())
        elif cur["in_note"] and line.strip():
            cur["note"].append(line.strip())
    return {k: {"answer": v["answer"], "note": " ".join(v["note"])} for k, v in out.items()}


def read_changes(folder):
    path = os.path.join(folder, "changes.md")
    return parse_changes(read_text(path)) if os.path.isfile(path) else {}
