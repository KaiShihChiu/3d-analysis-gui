"""What the layout test of D-55 records of a tab (not a test module; tests/ui/test_layout_stable.py drives it).

D-55 (the owner, 2026-12-17): a layout does not move when data comes in. The place and size of every panel, card,
row of controls and table is the same before data, while a job runs, with the result and with an error; a text
that follows the data has a fixed room or is cut with a tooltip.

    record(app, name) -> {"boxes": {key: (x, y, w, h)}, "mapped": set, "columns": {key: [w, ...]}, "extra": {...},
                          "outside": [...], "cut": [...]}
    diff(a, b, keys) -> ["key: (x, y, w, h) -> (x, y, w, h)", ...]

Keys are "<owner>.<attribute>" of the App, of each tab (every tk widget the tab keeps as an attribute, its cards
as "cards.<name>"), of the Folders card of the two image tabs ("folders.<attribute>"), of the Predict page under
Experiments ("page.<attribute>") and of the Place and Position features pages under Image features ("place.<attribute>",
"posfeat.<attribute>"). Boxes are in root coordinates.
"""
import tkinter as tk
from typing import Any, Dict, List, Optional, Tuple

# what every tab must hold still, by the brief's list (the rest is recorded and reported, not asserted)
FIXED = {
    "app": ["context_bar", "notebook", "tab_stack", "status_bar", "status_bar.message", "status_bar.slot",
            "status_bar.indicator"],
    "registry": ["top", "main", "table", "summary_label", "colls", "coll_note", "sources", "cards.*"],
    "features": ["left", "cards.*", "chart_host", "options_bar", "selection", "views", "flist", "diagram_host"],
    "alignment": ["cards.*", "status_host", "notice_frame", "table", "dis_list", "msg_label", "in_use_label",
                  "groups_label", "map_host", "pos_frame", "fit_frame", "wmap", "diagram", "fit", "flist",
                  "status_table"],
    "model": ["setup_canvas", "cards.*", "ready_frame", "run_btn", "cancel_btn", "run_bar", "result_switch",
              "summary_label", "base_label", "cross_label", "warn_label", "ref_row", "train_tree", "pool_list",
              "rows_frame", "res_host", "page_seg", "charts.*", "runs_host", "notes_row", "run_label"],
    "images": ["left", "ex_card", "ex_msg", "ex_ch_frame", "main", "page_bar", "grid_w", "pc_chart",
               # W8 (D-50, D-52): the folder's csv and its coverage line (the Folders card of tabs/folderpane.py,
               # "folders.<attribute>"), the viewer, the Positions side
               "folders.card", "folders.ftree", "folders.csv_cb", "folders.cover_label",
               "view", "viewer", "pos_side", "pos_map", "pos_bar", "pos_words"],
    # W11-ui-split: the Image features tab; the Place page ("place.<attribute>" of tabs/placing.py PlacePage)
    "imgfeat": ["left", "main", "steps", "folders.card", "folders.ftree", "folders.csv_cb", "folders.cover_label",
                "place.bar", "place.bar2", "place.hand", "place.views", "place.img", "place.yprof", "place.xprof",
                "place.side", "place.csv_host", "place.side_sum", "place.pane_host", "place.words", "place.act_row",
                "place.stored_label", "place.csv_label", "place.hand_note", "place.sites_tree", "place.fit_words",
                "place.mean_view", "place.refine_words", "place.pos_tree", "place.score_words", "place.map_view",
                "place.map_words", "place.proof_label",
                # W8-ui-position-features: the flip offered (B 4), the scale field (B 1)
                "place.flip_cb", "place.scale_unit", "place.scale_entry", "place.pixel_entry", "place.pixel_src",
                # W8-ui-posfeat-rest: "Turn 0 ok" (always there beside Flip), the best point's words
                "place.turn_ok_btn", "place.best_label",
                # W13-profile-export (D-61): Save profile... in the Refine pane's first row
                "place.save_btn",
                # the Position features page ("posfeat.<attribute>" of tabs/posfeat_page.py PosFeatPage)
                "posfeat.bar", "posfeat.left", "posfeat.right", "posfeat.roi_panel", "posfeat.keep_btn",
                "posfeat.act_row", "posfeat.mean_view",
                "posfeat.roi_tree", "posfeat.roi_words", "posfeat.table_seg", "posfeat.corr_table",
                "posfeat.jump_table", "posfeat.table_words", "posfeat.kept_label", "posfeat.csv_label",
                "posfeat.ch_btn", "posfeat.norm_cb", "posfeat.compute_btn"],
    "experiments": ["list_host", "filter_row", "table", "pagebar", "notes_row", "page_host", "cards.*",
                    "page.target_bar", "page.msg_label", "page.score_label", "page.wafer_table", "page.chart_col",
                    "page.view_seg", "page.counts_label"],
    "models": ["cards.*", "list_table"],
}


def _is_widget(v: Any) -> bool:
    return isinstance(v, tk.Misc) and not isinstance(v, tk.Tk)


def _box(w: Any, root: Any) -> Optional[Tuple[int, int, int, int]]:
    try:
        if not w.winfo_ismapped():
            return None
        return (w.winfo_rootx() - root.winfo_rootx(), w.winfo_rooty() - root.winfo_rooty(),
                w.winfo_width(), w.winfo_height())
    except tk.TclError:
        return None


def _widgets_of(obj: Any, prefix: str = "") -> Dict[str, Any]:
    out = {}
    for k, v in list(vars(obj).items()):
        if _is_widget(v):
            out[prefix + k] = v
        elif k == "cards" and isinstance(v, dict):
            for n, c in v.items():
                if _is_widget(c):
                    out[prefix + "cards." + str(n)] = c
        elif k == "charts" and isinstance(v, dict):
            for n, c in v.items():
                if _is_widget(c):
                    out[prefix + "charts." + str(n)] = c
    return out


def _under_canvas(w: Any, stop: Any) -> bool:
    """A widget inside a scrolled canvas window (its place follows the scroll, not the layout)."""
    p = w.master
    while p is not None and p is not stop:
        if isinstance(p, tk.Canvas):
            return True
        p = p.master
    return False


def _walk(w: Any):
    for c in w.winfo_children():
        yield c
        for d in _walk(c):
            yield d


def record(app: Any, name: str) -> Dict[str, Any]:
    root = app.root
    root.update_idletasks()
    if name == "app":
        ws = {"context_bar": app.context_bar, "notebook": app.notebook, "tab_stack": app.tab_stack,
              "status_bar": app.status_bar, "status_bar.message": app.status_bar.message,
              "status_bar.notes": app.status_bar.notes, "status_bar.slot": app.status_bar.slot,
              "status_bar.indicator": app.status_bar.indicator,
              "tem_line": app.tem_line}
        frame = None
    else:
        tab = app.tab(name)
        ws = _widgets_of(tab)
        page = getattr(tab, "page", None)
        if name == "experiments" and page is not None and not isinstance(page, str):
            ws.update(_widgets_of(page, "page."))
        if name in ("images", "imgfeat") and getattr(tab, "folders", None) is not None:
            ws.update(_widgets_of(tab.folders, "folders."))
        if name == "imgfeat" and getattr(tab, "place", None) is not None:
            ws.update(_widgets_of(tab.place, "place."))
        if name == "imgfeat" and getattr(tab, "posfeat", None) is not None:
            ws.update(_widgets_of(tab.posfeat, "posfeat."))
        frame = tab.frame
    boxes, mapped, columns, extra = {}, set(), {}, {}
    for k, w in ws.items():
        b = _box(w, root)
        if b is None:
            continue
        mapped.add(k)
        if frame is not None and _under_canvas(w, frame) and not isinstance(w, tk.Canvas):
            extra["scrolled." + k] = b         # follows its canvas' scroll: reported only
            continue
        boxes[k] = b
        cols = getattr(w, "columns", None)
        if isinstance(cols, (list, tuple)) and cols and hasattr(cols[0], "width"):
            columns[k] = [int(c.width) for c in cols]
            body = getattr(w, "body", None)
            if body is not None:
                extra["fit." + k] = (sum(columns[k]), int(body.winfo_width()))
        if hasattr(w, "_buttons") and isinstance(getattr(w, "_buttons"), dict):      # a Segmented: its rows
            ys = set()
            for b2 in w._buttons.values():
                if b2.winfo_ismapped():
                    ys.add(b2.winfo_y())
            extra["rows." + k] = len(ys)
        shown = getattr(w, "shown", None)
        if shown is not None and hasattr(shown, "size"):
            extra["plot." + k] = (tuple(shown.size), getattr(shown, "what", None))
    outside, cut = [], []
    if name == "images":
        # W7-ui-layout-rest: the grid's empty message stands whole in the canvas (it ran past the right edge at 1280)
        g = getattr(app.tab(name), "grid_w", None)
        if g is not None and g.winfo_ismapped() and str(g.canvas.itemcget(g.empty, "text")):
            c = g.canvas
            bb = c.bbox(g.empty)
            if bb:
                x0, x1 = c.canvasx(0), c.canvasx(c.winfo_width())
                extra["empty_text.grid_w"] = (bb[0] - x0, bb[2] - x0, c.winfo_width())
                if bb[0] < x0 - 1 or bb[2] > x1 + 1:
                    outside.append("grid_w empty text %s ends outside the canvas %s" % (bb, (x0, x1)))
    if frame is not None:
        fb = _box(frame, root)
        for w in _walk(frame):
            try:
                if not w.winfo_ismapped() or _under_canvas(w, frame):
                    continue
                if isinstance(w, tk.Toplevel) or w.winfo_toplevel() is not root:
                    continue
                b, pb = _box(w, root), _box(w.master, root)
                if b is None or pb is None or b[2] <= 1 or b[3] <= 1:
                    continue
                if w.winfo_manager() == "place":
                    continue           # an overlay on purpose (busy words, the no-row note)
                if b[0] + b[2] > pb[0] + pb[2] + 1 or b[1] + b[3] > pb[1] + pb[3] + 1:
                    outside.append("%s %s ends outside %s %s" % (_name(w, ws), b, _name(w.master, ws), pb))
                elif fb is not None and (b[0] + b[2] > fb[0] + fb[2] + 1 or b[1] + b[3] > fb[1] + fb[3] + 1):
                    outside.append("%s %s ends outside the tab %s" % (_name(w, ws), b, fb))
                cls = w.winfo_class()
                if cls in ("TLabel", "Label", "TButton", "TCheckbutton", "TRadiobutton"):
                    wl = 0
                    try:
                        wl = int(float(str(w.cget("wraplength")) or 0))
                    except (tk.TclError, ValueError):
                        wl = 0
                    if not wl and str(w.cget("text")) and w.winfo_width() + 1 < w.winfo_reqwidth():
                        cut.append("%s %r: %d px of %d" % (_name(w, ws), str(w.cget("text"))[:40], w.winfo_width(),
                                                          w.winfo_reqwidth()))
            except tk.TclError:
                continue
    return {"boxes": boxes, "mapped": mapped, "columns": columns, "extra": extra, "outside": outside, "cut": cut}


def _name(w: Any, ws: Dict[str, Any]) -> str:
    for k, v in ws.items():
        if v is w:
            return k
    return str(w)


def fixed_keys(name: str, rec: Dict[str, Any]) -> List[str]:
    """The keys of FIXED[name] in `rec` (a "cards.*" entry stands for every card)."""
    want = FIXED.get(name, [])
    keys = set()
    for k in list(rec["boxes"]):
        for p in want:
            if p == k or (p.endswith(".*") and k.startswith(p[:-1])):
                keys.add(k)
    return sorted(keys)


def diff(a: Dict[str, Any], b: Dict[str, Any], keys: List[str]) -> List[str]:
    out = []
    for k in keys:
        x, y = a["boxes"].get(k), b["boxes"].get(k)
        if x != y:
            out.append("%s: %s -> %s" % (k, x, y))
    return out


def all_fixed_keys(name: str, recs: List[Dict[str, Any]]) -> List[str]:
    """The FIXED keys mapped in any of `recs` (a widget shown only in some states counts too)."""
    keys = set()
    for r in recs:
        keys.update(fixed_keys(name, r))
    return sorted(keys)
