"""A person does not read test logs, and a green line says nothing about a table column that is
too narrow or a capture of the wrong view. The report puts every result on one page beside the
picture it belongs to: pass or fail on top, then each tab in each state with its capture, the
geometry that moved, the chart rules broken, the timing verdicts with their numbers, the scan
findings.

    path = build_report(results, "report")       # report/index.html (+ report/results.json)
    counts = summarize(results)                    # the numbers of the summary; counts["ok"]

`results` is plain data (dicts and lists, JSON-safe), so any tool can fill it:

    {"title", "project", "generated", "command", "interpreter",
     "tests":  [{"name", "ok", "ran", "seconds", "not_passed": [..], "blocks": [..],
                 "skipped": [[test, reason]..], "problems": [..]}],
     "timing": [{"test", "verdict", "text"}],   verdict: met | noted | outlier | not shown | not measured
     "scans":  {"files": n, "findings": [{"file", "line", "rule", "text", "message"}]},
     "windows": {"polls": n, "violations": [..]},
     "walks":  [{"label", "size": [w, h], "dpi", "errors": [..], "identical": [[step id..]..],
                 "steps": [{"id", "n", "tab", "state", "actions", "seconds", "errors": [..],
                            "capture": {"file", "size", "sha256", "uniform"} | None, "capture_note",
                            "expected": [{"key", "expected", "got", "ok"}],
                            "layout": [{"name", "x", "y", "w", "h", "mapped", "status", "delta"}],
                            "overflow": [{"text"}], "cut": [{"name", "text", "need", "room"}],
                            "charts": [{"name", "violations": [..], "left_out": [..]}],
                            "stall": {"p50", "p95", "p99", "max", "over_50", "over_100", "n",
                                      "source"}}]}]}

A timing line that was not measured (a stub, a missing premise) is counted and shown apart, in
amber: it is never among the met ones.

Every key is optional. The page is one file with its CSS inline and no network request; the
captures are files beside it (`captures/...png`), referenced by relative path, so the folder can
be opened from disk, zipped or attached. Light and dark follow the viewer's setting. Each count of
the summary carries `data-count="<name>"`, and the same numbers are embedded as JSON in
`<script id="summary">`, so a test (or another tool) reads the page back.

Standard library only.
"""
import html
import json
import os
import time

VERDICTS = ("met", "noted", "outlier", "not shown", "not measured")
WARN_COUNTS = ("not_measured", "not_shown", "noted")     # amber when above zero: not a failure, not green
# name, label, whether a number above zero fails the report
COUNTS = (
    ("steps", "steps walked", False),
    ("captures", "captures", False),
    ("test_failures", "tests not passed", True),
    ("windows", "windows seen", True),
    ("moved", "widgets moved", True),
    ("overflow", "children outside their parent", True),
    ("cut", "texts cut", True),
    ("chart_violations", "chart rule violations", True),
    ("identical", "identical captures", True),
    ("step_errors", "walk errors", True),
    ("outliers", "timing outliers", True),
    ("scan_findings", "scan findings", True),
    ("noted", "timings noted", False),
    ("not_shown", "timings not shown", False),
    ("not_measured", "timings not measured", False),
    ("met", "timings met", False),
    ("skipped", "tests skipped", False),
)


def _steps(results):
    for walk in results.get("walks", []):
        for step in walk.get("steps", []):
            yield walk, step


def step_problems(step):
    """How many things are wrong in one step of a walk: moved widgets, children outside their
    parent, cut texts, chart rule violations and errors."""
    return (sum(1 for r in step.get("layout", []) if r.get("status") == "moved")
            + len(step.get("overflow", [])) + len(step.get("cut", []))
            + sum(len(c.get("violations", [])) for c in step.get("charts", []))
            + len(step.get("errors", [])))


def summarize(results):
    """The numbers of the summary as a dict (the names of `COUNTS`, plus "tests_ran", "suites",
    "problems" and "ok"). `ok` is True when no failing count is above zero and no suite reported a
    problem."""
    c = dict((name, 0) for name, _, _ in COUNTS)
    c["tests_ran"], c["suites"] = 0, 0
    problems = 0
    for suite in results.get("tests", []):
        c["suites"] += 1
        c["tests_ran"] += int(suite.get("ran", 0))
        c["test_failures"] += len(suite.get("not_passed", []))
        c["skipped"] += len(suite.get("skipped", []))
        if not suite.get("ok", True) and not suite.get("not_passed"):
            problems += 1                 # timed out, ran nothing, or a window: no test to name
    for walk, step in _steps(results):
        c["steps"] += 1
        c["captures"] += 1 if step.get("capture") else 0
        c["moved"] += sum(1 for r in step.get("layout", []) if r.get("status") == "moved")
        c["overflow"] += len(step.get("overflow", []))
        c["cut"] += len(step.get("cut", []))
        c["chart_violations"] += sum(len(ch.get("violations", [])) for ch in step.get("charts", []))
        c["step_errors"] += len(step.get("errors", []))
    for walk in results.get("walks", []):
        c["step_errors"] += len(walk.get("errors", []))
        c["identical"] += sum(len(group) for group in walk.get("identical", []))
    for t in results.get("timing", []):
        v = t.get("verdict", "")
        if v in ("outlier", "missed"):    # "missed": a budget of several numbers, none named
            c["outliers"] += 1
        elif v == "noted":
            c["noted"] += 1
        elif v == "not shown":
            c["not_shown"] += 1
        elif v == "met":
            c["met"] += 1
        else:
            c["not_measured"] += 1        # "not measured", and any verdict this page does not know
    c["scan_findings"] = len(results.get("scans", {}).get("findings", []))
    c["windows"] = len(results.get("windows", {}).get("violations", []))
    c["problems"] = problems
    c["ok"] = problems == 0 and not any(c[name] for name, _, fails in COUNTS if fails)
    return c


# ---- HTML -------------------------------------------------------------------------------------------

CSS = """
:root { color-scheme: light dark;
  --bg:#f6f7f9; --panel:#ffffff; --line:#d9dde3; --text:#1c2430; --muted:#5d6878;
  --ok:#17734a; --ok-bg:#e3f4ea; --bad:#b3261e; --bad-bg:#fbe6e4; --warn:#8a5a00; --warn-bg:#fbefd2;
  --info:#1f5fae; --info-bg:#e4eefb; --code:#f0f2f5; --shadow:0 1px 2px rgba(20,30,50,.08); }
@media (prefers-color-scheme: dark) { :root {
  --bg:#14171c; --panel:#1c2027; --line:#313846; --text:#e6e9ee; --muted:#9aa5b5;
  --ok:#6fd19c; --ok-bg:#16382a; --bad:#ff8a80; --bad-bg:#4a1f1c; --warn:#f0c264; --warn-bg:#42340f;
  --info:#8ab8f5; --info-bg:#1b3151; --code:#232832; --shadow:none; } }
* { box-sizing: border-box; }
html { scroll-behavior: smooth; scroll-padding-top: 56px; }
body { margin:0; background:var(--bg); color:var(--text);
  font: 15px/1.5 "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif; }
a { color: var(--info); }
main { max-width: 1240px; margin: 0 auto; padding: 0 20px 64px; }
header.top { max-width:1240px; margin:0 auto; padding: 28px 20px 8px; }
h1 { font-size: 24px; margin: 0 0 4px; }
h2 { font-size: 19px; margin: 40px 0 12px; padding-top: 8px; border-top: 1px solid var(--line); }
h3 { font-size: 16px; margin: 0; }
h4 { font-size: 13px; margin: 14px 0 6px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }
p { margin: 6px 0; }
.meta, .muted { color: var(--muted); font-size: 13px; }
code, pre, .mono { font-family: Consolas, "Cascadia Mono", Menlo, monospace; font-size: 13px; }
pre { background: var(--code); border:1px solid var(--line); border-radius:6px; padding:10px 12px;
  overflow-x:auto; margin: 8px 0; white-space: pre-wrap; word-break: break-word; }
nav.toc { position: sticky; top: 0; z-index: 5; background: var(--bg); border-bottom: 1px solid var(--line); }
nav.toc div { max-width:1240px; margin:0 auto; padding: 10px 20px; display:flex; gap:16px; flex-wrap:wrap; font-size:14px; }
.verdict { display:flex; align-items:center; gap:14px; margin: 16px 0 6px; padding: 14px 16px;
  border-radius: 8px; border:1px solid var(--line); background: var(--panel); box-shadow: var(--shadow); }
.verdict.pass { border-left: 6px solid var(--ok); }
.verdict.fail { border-left: 6px solid var(--bad); }
.verdict strong { font-size: 22px; letter-spacing: .02em; }
.verdict.pass strong { color: var(--ok); } .verdict.fail strong { color: var(--bad); }
.tiles { display:grid; grid-template-columns: repeat(auto-fill, minmax(168px, 1fr)); gap:10px; margin: 14px 0 0; }
.tile { background: var(--panel); border:1px solid var(--line); border-radius:8px; padding:10px 12px; box-shadow: var(--shadow); }
.tile b { display:block; font-size: 24px; line-height:1.2; font-variant-numeric: tabular-nums; }
.tile span { color: var(--muted); font-size: 13px; }
.tile.bad { border-color: var(--bad); background: var(--bad-bg); } .tile.bad b { color: var(--bad); }
.tile.fine b { color: var(--ok); }
.tile.warn { border-color: var(--warn); background: var(--warn-bg); } .tile.warn b { color: var(--warn); }
tr.unmet td { background: var(--bad-bg); }
.chip { display:inline-block; padding: 1px 8px; border-radius: 999px; font-size: 12px; font-weight: 600;
  border:1px solid transparent; white-space: nowrap; }
.chip.ok { color: var(--ok); background: var(--ok-bg); } .chip.bad { color: var(--bad); background: var(--bad-bg); }
.chip.warn { color: var(--warn); background: var(--warn-bg); } .chip.info { color: var(--info); background: var(--info-bg); }
table { border-collapse: collapse; width: 100%; font-size: 13px; background: var(--panel); }
th, td { text-align:left; padding: 5px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { color: var(--muted); font-weight: 600; background: var(--code); position: sticky; top: 44px; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
tr.moved td { background: var(--bad-bg); } tr.moved td.name { color: var(--bad); font-weight: 600; }
tr.allowed td { background: var(--warn-bg); }
.tablewrap { border:1px solid var(--line); border-radius: 6px; overflow-x:auto; }
.step { background: var(--panel); border:1px solid var(--line); border-radius: 8px; margin: 14px 0;
  box-shadow: var(--shadow); overflow: hidden; }
.step.bad { border-color: var(--bad); }
.step > .head { display:flex; gap:10px; align-items:center; flex-wrap:wrap; padding: 10px 14px;
  border-bottom: 1px solid var(--line); }
.step .body { display:grid; grid-template-columns: minmax(0, 5fr) minmax(0, 4fr); gap: 16px; padding: 14px; }
@media (max-width: 900px) { .step .body { grid-template-columns: 1fr; } }
.shot img { width:100%; height:auto; display:block; border:1px solid var(--line); border-radius:4px; background:#fff; }
.shot .none { padding: 28px 12px; text-align:center; border:1px dashed var(--line); border-radius:4px; color: var(--muted); }
ul.plain { list-style:none; margin: 4px 0; padding:0; } ul.plain li { padding: 3px 0; }
li.bad, .badtext { color: var(--bad); }
details { margin: 8px 0; } summary { cursor: pointer; color: var(--muted); font-size: 13px; }
.hash { color: var(--muted); font-size: 12px; word-break: break-all; }
footer { color: var(--muted); font-size: 12px; margin-top: 40px; }
"""


def _e(value):
    return html.escape("" if value is None else str(value), quote=True)


def _chip(kind, text):
    return '<span class="chip %s">%s</span>' % (kind, _e(text))


def _num(v, unit=""):
    if v is None:
        return "-"
    if isinstance(v, float):
        return ("%.1f" % v) + unit
    return str(v) + unit


def _stall_line(stall):
    if not stall:
        return ""

    def get(*names):
        for n in names:
            if n in stall and stall[n] is not None:
                return stall[n]
        return None
    p99, worst = get("p99", "p99_ms"), get("max", "max_ms")
    over50, over100 = get("over_50") or 0, get("over_100") or 0
    kind = "bad" if over100 else ("warn" if over50 else "ok")
    return ('<p class="stall">%s Tk thread lateness: p50 %s, p95 %s, p99 %s, max %s ms; '
            '%s tick(s) over 50 ms, %s over 100 ms <span class="muted">(%s sample(s), read by %s)'
            '</span></p>' % (
                _chip(kind, "stall"), _e(_num(get("p50", "p50_ms"))), _e(_num(get("p95", "p95_ms"))),
                _e(_num(p99)), _e(_num(worst)), _e(over50), _e(over100), _e(get("n") or "?"),
                _e(get("source") or "an unnamed monitor")))


def _expected_table(rows):
    if not rows:
        return ""
    out = ['<h4>Expected before the capture</h4><div class="tablewrap"><table class="expected"><thead>'
           '<tr><th>value</th><th>expected</th><th>read from the app</th><th></th></tr></thead><tbody>']
    for r in rows:
        ok = bool(r.get("ok"))
        out.append('<tr%s><td class="mono">%s</td><td class="mono">%s</td><td class="mono">%s</td>'
                   '<td>%s</td></tr>' % ("" if ok else ' class="unmet"', _e(r.get("key")),
                                         _e(r.get("expected")), _e(r.get("got")),
                                         _chip("ok", "as expected") if ok else _chip("bad", "differs")))
    out.append("</tbody></table></div>")
    return "".join(out)


def _layout_table(rows):
    if not rows:
        return '<p class="muted">no layout recorded for this step</p>'
    moved = sum(1 for r in rows if r.get("status") == "moved")
    allowed = sum(1 for r in rows if r.get("status") == "allowed")
    out = ['<details%s><summary>layout: %d widget(s), %d moved, %d allowed to change</summary>'
           % (" open" if moved else "", len(rows), moved, allowed),
           '<div class="tablewrap"><table class="layout"><thead><tr><th>widget</th><th class="num">x</th>'
           '<th class="num">y</th><th class="num">w</th><th class="num">h</th><th>on window</th>'
           '<th>against the first state</th></tr></thead><tbody>']
    for r in rows:
        status = r.get("status", "same")
        cls = ' class="%s"' % status if status in ("moved", "allowed") else ""
        mark = {"moved": "MOVED: ", "allowed": "allowed: ", "first": "first state"}.get(status, "same")
        out.append('<tr%s><td class="name mono">%s</td><td class="num">%s</td><td class="num">%s</td>'
                   '<td class="num">%s</td><td class="num">%s</td><td>%s</td><td>%s%s</td></tr>' % (
                       cls, _e(r.get("name")), _e(_num(r.get("x"))), _e(_num(r.get("y"))),
                       _e(_num(r.get("w"))), _e(_num(r.get("h"))), "yes" if r.get("mapped") else "no",
                       _e(mark), _e(r.get("delta", "")) if status in ("moved", "allowed") else ""))
    out.append("</tbody></table></div></details>")
    return "".join(out)


def _step_html(step):
    bad = step_problems(step)
    sid = _e(step.get("id", "step"))
    out = ['<article class="step %s" id="%s" data-step="%s">' % ("bad" if bad else "ok", sid, sid),
           '<div class="head"><h3><a href="#%s">%s. %s</a></h3>' % (
               sid, _e(step.get("n", "")),
               _e(" / ".join(str(v) for v in (step.get("tab"), step.get("state")) if v))),
           _chip("bad", "%d problem(s)" % bad) if bad else _chip("ok", "ok"),
           '<span class="muted">%s</span></div><div class="body">' % _e(step.get("actions", ""))]
    cap = step.get("capture")
    out.append('<div class="shot">')
    if cap:
        f = _e(cap.get("file", ""))
        size = cap.get("size") or ("?", "?")
        out.append('<a href="%s"><img src="%s" alt="capture of %s" loading="lazy"></a>' % (
            f, f, _e("%s / %s" % (step.get("tab"), step.get("state")))))
        out.append('<p class="hash">%s x %s px; sha256 <span class="mono">%s</span>%s</p>' % (
            _e(size[0]), _e(size[1]), _e(cap.get("sha256", "")),
            ' <span class="badtext">one flat colour: nothing was painted</span>' if cap.get("uniform") else ""))
    else:
        out.append('<div class="none">no capture: %s</div>' % _e(step.get("capture_note", "not taken")))
    out.append("</div><div>")
    errors = step.get("errors", [])
    if errors:
        out.append('<h4>Errors</h4><ul class="plain errors">%s</ul>' % "".join(
            '<li class="bad">%s</li>' % _e(x) for x in errors))
    out.append(_expected_table(step.get("expected", [])))
    out.append(_stall_line(step.get("stall")))
    if step.get("seconds") is not None:
        out.append('<p class="muted">step took %.2f s</p>' % float(step["seconds"]))
    charts = step.get("charts", [])
    if charts:
        out.append("<h4>Charts</h4><ul class=\"plain charts\">")
        for ch in charts:
            vio = ch.get("violations", [])
            out.append("<li>%s <span class=\"mono\">%s</span>" % (
                _chip("bad", "%d violation(s)" % len(vio)) if vio else _chip("ok", "clean"), _e(ch.get("name"))))
            if ch.get("note"):
                out.append(' <span class="muted">%s</span>' % _e(ch["note"]))
            if vio:
                out.append('<ul class="plain">%s</ul>' % "".join(
                    '<li class="bad violation">%s</li>' % _e(v) for v in vio))
            if ch.get("left_out"):
                out.append('<ul class="plain">%s</ul>' % "".join(
                    '<li class="muted">left out: %s</li>' % _e(v) for v in ch["left_out"]))
            out.append("</li>")
        out.append("</ul>")
    for key, title in (("overflow", "Children outside their parent"), ("cut", "Texts cut")):
        rows = step.get(key, [])
        if rows:
            out.append('<h4>%s</h4><ul class="plain %s">' % (title, key))
            for r in rows:
                text = r.get("text") if key == "overflow" else "%s: %r needs %s px, has %s" % (
                    r.get("name"), r.get("text"), r.get("need"), r.get("room"))
                out.append('<li class="bad">%s</li>' % _e(text))
            out.append("</ul>")
    out.append("</div></div>")
    out.append('<div style="padding:0 14px 12px">%s</div>' % _layout_table(step.get("layout", [])))
    out.append("</article>")
    return "".join(out)


def _tests_html(results):
    suites = results.get("tests", [])
    if not suites:
        return ""
    out = ['<h2 id="tests">Tests</h2>']
    for s in suites:
        out.append("<p>%s <strong>%s</strong> <span class=\"muted\">%d test(s) in %.1f s, %d skipped</span></p>" % (
            _chip("ok", "passed") if s.get("ok") else _chip("bad", "failed"), _e(s.get("name")),
            int(s.get("ran", 0)), float(s.get("seconds", 0.0)), len(s.get("skipped", []))))
        for p in s.get("problems", []):
            out.append('<p class="badtext problem">%s</p>' % _e(p))
        for block in s.get("blocks", []):
            out.append('<pre class="failure">%s</pre>' % _e(block))
        if s.get("skipped"):
            out.append("<details><summary>%d skipped</summary><ul class=\"plain\">%s</ul></details>" % (
                len(s["skipped"]), "".join("<li><span class=\"mono\">%s</span>: %s</li>" % (_e(a), _e(b))
                                           for a, b in s["skipped"])))
    return "".join(out)


def _timing_html(results):
    rows = results.get("timing", [])
    if not rows:
        return ""
    kinds = {"met": "ok", "noted": "warn", "outlier": "bad", "missed": "bad", "not shown": "info",
             "not measured": "warn"}
    out = ['<h2 id="timing">Timing</h2><p class="muted">met: within the budget. noted: over it on a quiet '
           'machine, inside the median + 5 standard deviations of its own history. outlier: beyond that; '
           'fails. not shown: the machine was loaded; proves nothing either way. not measured: there is '
           'no number yet (a stub, a missing premise); not met.</p>',
           '<div class="tablewrap"><table class="timing"><thead><tr><th>verdict</th><th>test</th>'
           '<th>measured</th></tr></thead><tbody>']
    for t in rows:
        v = t.get("verdict", "")
        out.append('<tr data-verdict="%s"><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (
            _e(v), _chip(kinds.get(v, "warn"), v), _e(t.get("test")), _e(t.get("text"))))
    out.append("</tbody></table></div>")
    return "".join(out)


def _scans_html(results):
    scans = results.get("scans")
    if scans is None:
        return ""
    found = scans.get("findings", [])
    out = ['<h2 id="scans">Scans</h2><p>%s <span class="muted">%d file(s) scanned</span></p>' % (
        _chip("bad", "%d finding(s)" % len(found)) if found else _chip("ok", "no finding"),
        int(scans.get("files", 0)))]
    if found:
        out.append('<div class="tablewrap"><table class="scans"><thead><tr><th>where</th><th>rule</th>'
                   '<th>what</th><th>the line</th></tr></thead><tbody>')
        for f in found:
            out.append('<tr class="finding"><td class="mono">%s:%s</td><td>%s</td><td>%s</td>'
                       '<td class="mono">%s</td></tr>' % (
                           _e(f.get("file")), _e(f.get("line")), _chip("bad", f.get("rule")),
                           _e(f.get("message")), _e(f.get("text"))))
        out.append("</tbody></table></div>")
    return "".join(out)


def _windows_html(results):
    win = results.get("windows")
    if win is None:
        return ""
    vio = win.get("violations", [])
    out = ['<h2 id="windows">Windows</h2><p>%s <span class="muted">the watcher looked at the desktop '
           '%d time(s) while the checks ran</span></p>' % (
               _chip("bad", "%d seen" % len(vio)) if vio else _chip("ok", "none seen"), int(win.get("polls", 0)))]
    if not win.get("polls"):
        out.append('<p class="muted">0 polls: the watcher does not work on this platform, or nothing ran.</p>')
    if "proved" in win:
        out.append('<p class="watcher-proof">%s</p>' % {
            True: _chip("ok", "watcher proved") + " before the run it reported a probe window that "
                  "was on the screen, and no window that was not",
            False: _chip("bad", "watcher not proved") + " it did not report a probe window that was "
                   "on the screen: the count above means nothing",
        }.get(win.get("proved"), _chip("warn", "watcher not checked") + " it sees nothing on this platform"))
    if vio:
        out.append('<ul class="plain">%s</ul>' % "".join('<li class="bad window">%s</li>' % _e(v) for v in vio))
    return "".join(out)


def _walks_html(results):
    out = []
    for i, walk in enumerate(results.get("walks", []), 1):
        wid = "walk-%d" % i
        out.append('<h2 id="%s">Walk: %s</h2>' % (wid, _e(walk.get("label", "walk %d" % i))))
        for err in walk.get("errors", []):
            out.append('<p class="badtext walk-error">%s</p>' % _e(err))
        for group in walk.get("identical", []):
            out.append('<p class="badtext identical">Identical captures: %s. The view did not change between '
                       'these steps: the capture, or the step, shows nothing.</p>' % ", ".join(
                           '<a href="#%s">%s</a>' % (_e(s), _e(s)) for s in group))
        steps = walk.get("steps", [])
        out.append('<p class="muted">%s</p>' % " &middot; ".join(
            '<a href="#%s">%s%s</a>' % (_e(s.get("id")), _e("%s/%s" % (s.get("tab"), s.get("state"))),
                                        " (!)" if step_problems(s) else "") for s in steps))
        out += [_step_html(s) for s in steps]
    return "".join(out)


def render(results):
    """The whole page as one HTML string (inline CSS, no script that runs, no network)."""
    c = summarize(results)
    title = results.get("title") or "Walk-through report"
    tiles = []
    for name, label, fails in COUNTS:
        n = c[name]
        cls = "bad" if (fails and n) else ("fine" if fails else ("warn" if n and name in WARN_COUNTS else ""))
        tiles.append('<div class="tile %s"><b data-count="%s">%d</b><span>%s</span></div>' % (cls, name, n, _e(label)))
    toc = ['<a href="#summary-top">Summary</a>']
    for key, label in (("tests", "Tests"), ("timing", "Timing"), ("scans", "Scans"), ("windows", "Windows")):
        if results.get(key):
            toc.append('<a href="#%s">%s</a>' % (key, label))
    for i, walk in enumerate(results.get("walks", []), 1):
        toc.append('<a href="#walk-%d">%s</a>' % (i, _e(walk.get("label", "walk %d" % i))))
    verdict = "PASS" if c["ok"] else "FAIL"
    why = ("%d test(s) ran in %d suite(s); %d step(s) walked; nothing failed" % (
        c["tests_ran"], c["suites"], c["steps"])) if c["ok"] else ", ".join(
            "%d %s" % (c[name], label) for name, label, fails in COUNTS if fails and c[name]) or "a suite reported a problem"
    parts = [
        "<!DOCTYPE html>", '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>%s: %s</title><style>%s</style></head><body>" % (_e(title), verdict, CSS),
        '<header class="top" id="summary-top"><h1>%s</h1>' % _e(title),
        '<p class="meta">%s</p>' % " &middot; ".join(_e(v) for v in (
            results.get("project"), results.get("generated"), results.get("interpreter"),
            results.get("command")) if v),
        '<div class="verdict %s" id="verdict" data-verdict="%s"><strong>%s</strong><span>%s</span></div>' % (
            verdict.lower(), verdict, verdict, _e(why)),
        '<div class="tiles">%s</div></header>' % "".join(tiles),
        '<nav class="toc"><div>%s</div></nav><main>' % "".join(toc),
        _tests_html(results), _timing_html(results), _scans_html(results), _windows_html(results),
        _walks_html(results),
        '<footer>One file, no network. Captures are the PNG files beside this page; equal sha256 '
        'means equal pixels.</footer></main>',
        '<script type="application/json" id="summary">%s</script>' % json.dumps(c, sort_keys=True).replace("</", "<\\/"),
        "</body></html>",
    ]
    return "\n".join(p for p in parts if p)


def build_report(results, out_dir="report", name="index.html"):
    """Write the page to `<out_dir>/<name>` and the data to `<out_dir>/results.json`; returns the
    page's path. Captures named in the results are expected beside the page already (the walk
    writes them into `<out_dir>/captures/`)."""
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    results = dict(results)
    results.setdefault("generated", time.strftime("%Y-%m-%d %H:%M"))
    results["summary"] = summarize(results)
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render(results))
    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(results, fh, indent=1, sort_keys=True, default=str)
    return path
